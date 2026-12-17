# Nod Physical Agent

## Setup

1. Hold BOOTSEL and plug in the Pico. When the **RP2350** drive appears, drag the Pico 2 W MicroPython `.uf2` onto it (from micropython.org/download/RPI_PICO2_W).The board restarts into MicroPython on its own.
1. Run `pip3 install mpremote`, then:
   ```
   python3 -m pip install --user mpremote
   mpremote cp main.py :main.py
   mpremote reset
   ```
   If you'd rather not use the terminal, Thonny is a free editor that can save `main.py` to the Pico.
1. Optional: wire up the ring and run `echo 1 > /dev/cu.usbmodem*` to check it lights up. That command works on a Mac. On Windows, the board shows up as a COM port instead.

**Back on your work Mac:** plug in the Pico and run `python3 nod_light.py`. If macOS asks whether to allow the accessory, approve it. If it opens the keyboard setup assistant, just close it.