#!/usr/bin/env python3
"""Nod light bridge: lights the desk ring while the Nod desktop app is waiting on you.

How it works
  The Nod desktop app keeps its state in a local Postgres database. When Nod (or one of
  its agents) stops to ask you a question, ask for approval or ask for a sign-in, it
  marks that turn status='waiting'. When you answer, the turn moves on. This script
  checks for such turns once a second (read-only) and sends "1" or "0" to the device.

Setup
  pip install "psycopg[binary]" pyserial OR
  python3 -m pip install --user "psycopg[binary]" pyserial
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

# Mirrors Nod's own "is this turn waiting on the user" check
# (waitingTurnSql in src/server/turn-chain.ts): a waiting turn, in the active
# thread, not superseded by a newer turn in the same session.
WAITING_SQL = """
SELECT count(*) FROM turns u
WHERE u.status = 'waiting'
  AND EXISTS (SELECT 1 FROM threads wt
              WHERE wt.id = u.thread_id AND wt.owner_id = u.owner_id AND wt.archived_at IS NULL)
  AND NOT EXISTS (SELECT 1 FROM turns newer
                  WHERE newer.owner_id = u.owner_id AND newer.session_id = u.session_id
                    AND newer.id <> u.id AND newer.started_at >= u.started_at)
"""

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


def find_board(explicit: str | None) -> str:
    if explicit:
        return explicit
    for port in list_ports.comports():
        if port.vid in BOARD_VENDOR_IDS:
            return port.device
    sys.exit("No board found. Plug it in or pass --port (see: python3 -m serial.tools.list_ports).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", help="serial port of the board")
    parser.add_argument("--nod-dir", type=Path, help="Nod's data folder, if not the default")
    parser.add_argument("--dry-run", action="store_true", help="print state instead of using the board")
    args = parser.parse_args()

    user_data = args.nod_dir or nod_user_data()
    device = None if args.dry_run else serial.Serial(find_board(args.port), 115200, timeout=1)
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
        if device:
            device.write(b"1\n" if waiting else b"0\n")  # sent every second as a heartbeat
        time.sleep(1 if connection else 3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass