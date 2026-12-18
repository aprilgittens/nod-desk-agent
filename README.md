# Nodling

Nod is great at getting work done, until it stops and politely waits for you to answer, and you don't notice because it's in a window behind three other windows. Nodling fixes that. It's a physical little Nod agent that sits on your desk with a ring of LEDs in its belly. When your Nod agent needs an answer or your OK, the Nodling glows! And when you answer, the glowing stops.
No notifications to miss and no tab to check. Just a small glowing friend in the corner of your eye.

![A pink Nodling with black eyes. The Nodling is held in two hands. There is a label to the left that says Nodling.](nodling.png)

> *Note: Built as a hackathon proof of concept, so it aims for "works and is easy to follow" over "production grade."*

## How it works

![Diagram of the Nod Light pipeline: the Nod desktop app stores drafts, approvals and questions in a local database; nod_light.py on your Mac reads it (read-only) once a second; it sends a 1 or 0 over USB serial to a Pico 2 W inside Nod running main.py; the Pico drives a NeoPixel ring on pin GP0 that breathes pink until you answer, then goes dark. The ring also turns off after 10 seconds without a signal.](how-it-works.png)

- **`nod_light.py`** runs on your Mac. Once a second it reads the Nod desktop app's local database (read-only, it never changes anything) and asks: is Nod waiting on me?
- It sends `1` (Nod needs you) or `0` (all clear) to the Pico over USB serial.
- **`main.py`** runs on the Pico and turns that into a slow pink "breathing" glow on the ring.
- If the Pico stops hearing from the Mac for 10 seconds (laptop asleep, script stopped), the ring switches itself off.

Nod counts as "needing you" when any of these is true:

| What you see in Nod | What the script looks for |
|---|---|
| A draft card with **Send it** (an email, a message) | A draft message you haven't replied to yet |
| An approval card for an action | A pending approval |
| A question, or a request to sign in to something | A step paused waiting on you |

## What you need

- A **Raspberry Pi Pico 2 W** (a plain Pico or Pico 2 works too)
- An **Adafruit NeoPixel Ring, 16 LEDs** ([product 1463](https://www.adafruit.com/product/1463))
- A **USB cable that carries data**, not just charge
- A soldering iron, three wires, and a 3D-printed Nod body to put it all in
- A Mac running the **Nod desktop app**, with Python 3

## Files

| File | Where it goes |
|---|---|
| `main.py` | On the Pico |
| `nod_light.py` | On your Mac |
| `install_nod_light.sh` | On your Mac, next to `nod_light.py` (optional, runs it automatically) |

## Setup

### 1. Put MicroPython on the Pico

> **On a company-managed Mac?** It may block USB drives. If the Pico's drive never appears in Finder (or `diskutil mount` fails), do steps 1 and 2 on another computer. You only have to do it once. After that, your work Mac only needs USB serial, which is usually allowed.

1. Download the latest MicroPython `.uf2` for the **Pico 2 W** from [micropython.org/download/RPI_PICO2_W](https://micropython.org/download/RPI_PICO2_W/).
2. Hold the **BOOTSEL** button on the Pico and plug it in. Keep holding until a drive called **RP2350** appears.
3. Drag the `.uf2` onto that drive.

The Pico restarts into MicroPython by itself and the drive disappears. If your computer complains that the disk wasn't ejected properly, ignore it. That's normal.

### 2. Copy `main.py` onto the Pico

MicroPython has no drive, so files go over USB with `mpremote`. In a terminal in the folder with `main.py` run the following commands:

```
python3 -m pip install --user mpremote
python3 -m mpremote cp main.py :main.py
python3 -m mpremote reset
```

Using `python3 -m mpremote` (rather than just `mpremote`) avoids "command not found" errors. On Windows, use `py` instead of `python3`.

Prefer not to use the terminal? [Thonny](https://thonny.org) is a free editor that can save `main.py` to the Pico.

### 3. Wire up the ring

**Unplug the Pico first.** Then solder three wires:

| Ring pad | Pico 2 W pin |
|---|---|
| **5V DC Power** | **VBUS** (pin 40) |
| **GND** | **GND** (pin 38, or any GND) |
| **Data Input** | **GP0** (pin 1) |

The ring has two data pads. Use **Data Input**, not Data Output. That's the number one reason a ring stays dark.

To check it works, plug the Pico into a Mac and run:

```
echo 1 > /dev/cu.usbmodem*
```

The ring should glow for about 10 seconds, then switch off. (On Windows, the Pico shows up as a COM port instead.)

### 4. Run the bridge on your Mac

Plug in the Pico. If macOS asks whether to allow the accessory, allow it. If the Keyboard Setup Assistant pops up, just close it.

Then, in the folder with `nod_light.py`:

```
python3 -m pip install --user "psycopg[binary]" pyserial
python3 nod_light.py
```

You should see **Connected to Nod.** and **All clear**. Ask Nod to draft and send you an email: when the draft card appears, the terminal prints **Nod needs you** and the ring lights up. Click **Send it** and it goes dark.

### 5. Optional: start it automatically

So you never have to run it by hand again:

```
bash install_nod_light.sh
```

It now starts every time you log in, waits quietly while Nod is closed, and reconnects if you unplug the Pico. macOS may show a "Background Items Added" notice for python3, that's expected.

| To… | Run |
|---|---|
| See what it's doing | `tail -f ~/Library/Logs/nod-light.log` |
| Update after editing `nod_light.py` | `bash install_nod_light.sh` again |
| Remove it | `bash install_nod_light.sh uninstall` |

## Customising

- **Colour, brightness, LED count, data pin:** edit the settings at the top of `main.py`, then copy it to the Pico again with `python3 -m mpremote cp main.py :main.py`. Stop `nod_light.py` first, since only one program can use the Pico's USB connection at a time.
- **Nod's data in a different place:** pass `--nod-dir` to `nod_light.py`.
- **More than one serial device plugged in:** pass `--port /dev/cu.usbmodemXXXX` (list them with `python3 -m serial.tools.list_ports`).

## Troubleshooting

**See what Nod's database says right now:**

```
python3 nod_light.py --status
```

It lists pending draft cards, approvals and waiting steps, plus the last few of each. Stop the background version first if it's running and you want a quiet terminal.

| Symptom | Likely cause |
|---|---|
| "Can't reach Nod…" | The Nod desktop app isn't open. It retries on its own. |
| "Board not found" | Pico unplugged, or a charge-only cable. |
| Terminal says "Nod needs you" but the ring is dark | Wiring: check Data **Input**, VBUS and GND. |
| Ring stays on after you dealt with the card | See "Known limitations" below. Run `--status` and check. |
| Pico's drive never shows up on your Mac | Your Mac blocks USB drives. Set up the Pico on another computer (step 1). |
| `mpremote` says no device found | `nod_light.py` is using the port. Stop it first, or unplug and replug the Pico. |

## Known limitations

- **Nod is a research preview and its internals can change.** This project reads tables inside Nod's local database (`turns`, `approvals`, `messages`), which aren't a public API. A Nod update could rename or reshape them and break the light. If it stops lighting up after an update, `--status` is the first place to look.
- **Dismissing a draft card** may not clear the light right away. A draft counts as answered once you send any reply in that chat, so the light may stay on until your next message.
- **Desktop app only, macOS first.** The script looks for the Nod desktop app's data folder. Windows and Linux paths are included but untested, and running Nod from source or with Docker isn't supported.
- **One-way.** The Pico only listens. A "button on Nod's head that answers for you" would be a fun next step, since USB serial works in both directions.

## A better long-term home

Reading another app's database is a hackathon shortcut. The cleaner approach is inside the Nod desktop app itself: it already reacts to every state change (it uses this to update its unread badge in `desktop/main/main.mjs`), so a small change there could tell the light directly, with no polling and no reliance on table layouts.

Nod is open source: [github.com/n8n-io/nod](https://github.com/n8n-io/nod).