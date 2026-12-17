# Nod light - MicroPython firmware for Raspberry Pi Pico / Pico 2 W
# Copy to the board as main.py:  mpremote cp main.py :main.py
#
# Listens on USB serial for "1" (Nod needs you) or "0" (all clear).
# The host script sends the state every second; if it stops, the ring
# turns itself off after TIMEOUT_MS.

import math
import select
import sys
import time

import neopixel
from machine import Pin

NUM_PIXELS = 16          # Adafruit #1463 is the 16-LED ring
PIN = 0                  # GP0 (physical pin 1) to the ring's "Data In"
COLOR = (255, 40, 110)   # pink
BRIGHTNESS = 0.3         # keep low on USB power
TIMEOUT_MS = 10000

ring = neopixel.NeoPixel(Pin(PIN), NUM_PIXELS)
poll = select.poll()
poll.register(sys.stdin, select.POLLIN)

on = False
last_seen = time.ticks_ms()

while True:
    while poll.poll(0):
        char = sys.stdin.read(1)
        if char in ("0", "1"):
            on = char == "1"
            last_seen = time.ticks_ms()

    if time.ticks_diff(time.ticks_ms(), last_seen) > TIMEOUT_MS:
        on = False

    if on:
        # slow "breathing" glow between 20% and 100%
        level = BRIGHTNESS * (0.2 + 0.8 * (math.sin(time.ticks_ms() / 400) + 1) / 2)
        color = tuple(int(c * level) for c in COLOR)
    else:
        color = (0, 0, 0)
    ring.fill(color)
    ring.write()
    time.sleep_ms(20)