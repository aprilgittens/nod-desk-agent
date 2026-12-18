#!/usr/bin/env python3
"""Nod light bridge: lights the desk ring while the Nod desktop app is waiting on you.

How it works
  The Nod desktop app keeps its state in a local Postgres database. When Nod (or one of
  its agents) stops to ask you a question, ask for approval or ask for a sign-in, it
  marks that turn status='waiting'. When you answer, the turn moves on. This script
  checks for such turns once a second (read-only) and sends "1" or "0" to the device.

Setup
  pip install "psycopg[binary]" pyserial
  python3 nod_light.py                  # auto-detects the board
  python3 nod_light.py --port /dev/tty.usbmodem1101
  python3 nod_light.py --dry-run        # no board: just print the state

Nod is a research preview, so its database layout can change between releases.
"""

from __future__ import annotations  # lets this run on macOS's built-in Python 3.9

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import psycopg
import serial
from serial.tools import list_ports

# Nod needs you when either:
#  1. an approval card ("Send it" / "Dismiss") is still pending in the active chat, or
#  2. a turn is paused waiting on you (a question or a sign-in). This mirrors Nod's own
#     check (waitingTurnSql in src/server/turn-chain.ts): a waiting turn in the active
#     thread that no newer turn in the same session has replaced.
ACTIVE_THREAD = "EXISTS (SELECT 1 FROM threads t WHERE t.id = {a}.thread_id AND t.owner_id = {a}.owner_id AND t.archived_at IS NULL)"

PENDING_APPROVALS_SQL = f"""
SELECT a.id, a.action, a.created_at FROM approvals a
WHERE a.status = 'pending' AND {ACTIVE_THREAD.format(a='a')}
"""

WAITING_TURNS_SQL = f"""
SELECT u.id, u.waiting_reason, u.created_at FROM turns u
WHERE u.status = 'waiting' AND {ACTIVE_THREAD.format(a='u')}
  AND NOT EXISTS (SELECT 1 FROM turns newer
                  WHERE newer.owner_id = u.owner_id AND newer.session_id = u.session_id
                    AND newer.id <> u.id AND newer.started_at >= u.started_at)
"""

# 3. a draft card ("Send it" / "Ask for a change") that you haven't answered yet: an
#    assistant message carrying a draft presentation, with no later message from you in
#    the same chat. Nod's web app uses the same "a later reply answers it" logic.
OPEN_DRAFTS_SQL = f"""
SELECT m.id, m.presentation->>'title', m.created_at FROM messages m
WHERE m.role = 'assistant' AND m.hidden_at IS NULL AND {ACTIVE_THREAD.format(a='m')}
  AND m.presentation->>'type' = 'draft' AND m.presentation->>'status' = 'draft'
  AND NOT EXISTS (SELECT 1 FROM messages later
                  WHERE later.owner_id = m.owner_id AND later.thread_id = m.thread_id
                    AND later.role = 'user' AND later.created_at > m.created_at
                    AND later.bot_id IS NOT DISTINCT FROM m.bot_id)
"""

WAITING_SQL = f"""
SELECT (SELECT count(*) FROM ({PENDING_APPROVALS_SQL}) p)
     + (SELECT count(*) FROM ({WAITING_TURNS_SQL}) w)
     + (SELECT count(*) FROM ({OPEN_DRAFTS_SQL}) d)
"""


def print_status(url: str) -> None:
    """Show what Nod's database says right now, then exit."""
    with psycopg.connect(url, connect_timeout=3) as connection:
        connection.read_only = True
        print("Pending approval cards:")
        rows = connection.execute(PENDING_APPROVALS_SQL).fetchall()
        for row in rows:
            print(f"  {row[1]}  (since {row[2].astimezone():%H:%M:%S})")
        print("  none" if not rows else "")
        print("Turns waiting on you:")
        rows = connection.execute(WAITING_TURNS_SQL).fetchall()
        for row in rows:
            print(f"  {row[1] or 'waiting'}  (since {row[2].astimezone():%H:%M:%S})")
        print("  none" if not rows else "")
        print("Draft cards waiting for 'Send it':")
        rows = connection.execute(OPEN_DRAFTS_SQL).fetchall()
        for row in rows:
            print(f"  {row[1] or 'draft'}  (since {row[2].astimezone():%H:%M:%S})")
        print("  none" if not rows else "")
        print("Last 5 approvals (any status):")
        for row in connection.execute(
            "SELECT action, status, created_at FROM approvals ORDER BY created_at DESC LIMIT 5"
        ):
            print(f"  {row[0]:<30} {row[1]:<12} {row[2].astimezone():%H:%M:%S}")
        print("Last 5 turns (any status):")
        for row in connection.execute(
            "SELECT status, waiting_reason, created_at FROM turns ORDER BY created_at DESC LIMIT 5"
        ):
            print(f"  {row[0]:<12} {row[1] or '':<12} {row[2].astimezone():%H:%M:%S}")

# Adafruit, Raspberry Pi (Pico), Arduino, Arduino.org, and the CH340 / CP210x / FTDI
# USB chips used on many Arduino clones
BOARD_VENDOR_IDS = {0x239A, 0x2E8A, 0x2341, 0x2A03, 0x1A86, 0x10C4, 0x0403}


def nod_user_data() -> Path:
    """Electron's userData folder for the app named 'Nod'."""
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Nod"
    if system == "Windows":
        return Path(os.environ["APPDATA"]) / "Nod"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Nod"


def database_url(user_data: Path) -> str:
    root = user_data / "profiles" / "local" / "database"
    password = json.loads((root / "state.json").read_text())["password"]
    # Nod picks a new port at each launch; Postgres writes it on line 4 of postmaster.pid.
    port = int((root / "data" / "postmaster.pid").read_text().splitlines()[3])
    return f"postgresql://nod:{password}@127.0.0.1:{port}/nod"


def find_board(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    for port in list_ports.comports():
        if port.vid in BOARD_VENDOR_IDS:
            return port.device
    return None


def open_board(explicit: str | None) -> serial.Serial | None:
    """Open the board's serial port, or return None if it isn't plugged in."""
    port = find_board(explicit)
    if not port:
        return None
    try:
        device = serial.Serial(port, 115200, timeout=1, write_timeout=1)
    except serial.SerialException:
        return None
    print(f"Board connected on {port}.")
    return device


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", help="serial port of the board")
    parser.add_argument("--nod-dir", type=Path, help="Nod's data folder, if not the default")
    parser.add_argument("--dry-run", action="store_true", help="print state instead of using the board")
    parser.add_argument("--status", action="store_true", help="show what Nod's database says right now, then exit")
    args = parser.parse_args()

    user_data = args.nod_dir or nod_user_data()
    if args.status:
        print_status(database_url(user_data))
        return
    device = None
    board_missing_reported = False
    connection = None
    last = None
    last_error = None

    while True:
        try:
            if connection is None or connection.closed:
                connection = psycopg.connect(database_url(user_data), autocommit=True, connect_timeout=3)
                connection.read_only = True
                print("Connected to Nod.")
                last_error = None
            waiting = connection.execute(WAITING_SQL).fetchone()[0] > 0
        except (OSError, KeyError, IndexError, ValueError, psycopg.Error) as error:
            reason = f"{error.__class__.__name__}: {error}".splitlines()[0]
            if reason != last_error:
                print(f"Can't reach Nod ({reason}). Is the Nod app open? Retrying…")
                last_error = reason
            connection = None
            waiting = False  # Nod not running: light off

        if waiting != last:
            print("Nod needs you" if waiting else "All clear")
            last = waiting
        if not args.dry_run:
            if device is None:
                device = open_board(args.port)
                if device is None and not board_missing_reported:
                    print("Board not found; plug it in. Waiting…")
                board_missing_reported = device is None
            if device is not None:
                try:
                    device.write(b"1\n" if waiting else b"0\n")  # sent every second as a heartbeat
                except (serial.SerialException, OSError):
                    print("Board disconnected. Waiting for it to come back…")
                    device.close()
                    device = None
                    board_missing_reported = True
        time.sleep(1 if connection else 3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass