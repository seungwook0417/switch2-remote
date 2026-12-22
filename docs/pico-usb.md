# USB seats through a Raspberry Pi Pico (experimental)

[← README](../README.md) · **English** · [한국어](pico-usb.ko.md)

> [!WARNING]
> **Not tested on a real Switch 2 yet.** The code is tested against a fake serial port and the firmware's own packet parser, not with the parts below. Off by default: nothing changes until you set `PICO_SERIAL`.

Normally every seat needs its own Bluetooth adapter. With this, 1P stays on Bluetooth and one Raspberry Pi Pico 2 W, plugged into the dock, adds the seats after it as wired USB gamepads.

```mermaid
flowchart LR
    BROWSER["Browser / Moonlight"] --> NXBT["nxbt"]
    NXBT -->|"Bluetooth: 1P"| SW["Switch 2 (Dock)"]
    NXBT -->|USB| UART["USB-UART adapter"]
    UART -->|"serial, 3 wires"| PICO["Pico 2 W"]
    PICO -->|"USB: 2P, 3P, 4P ..."| SW
```

## Parts

| Part | Notes |
|---|---|
| Raspberry Pi **Pico 2 W** with pin headers | It must be the 2 W: the released firmware file is built for that board only. It does not run on the first Pico or Pico W, and is not built for the Pico 2 without W |
| USB-UART adapter with **3.3 V** signals | For example a CP2102 board, with its jumper on 3.3 V. It must support 921600 baud |
| 3 jumper wires | Female to female for most boards |
| Micro-USB **data** cable | From the Pico to a USB-A port of the dock. Also used once for flashing |

## Flash the firmware

The Pico runs the firmware of [s2pipe](https://github.com/8borane8/s2pipe) (MIT, by Borane), unchanged. It is not part of this repository or its images.

1. Download `s2pipe-pico-v0.1.6.uf2` from the [s2pipe v0.1.6 release](https://github.com/8borane8/s2pipe/releases/tag/v0.1.6). Use this version: another one may expect a different packet format.

   SHA-256: `4b86f47128017327fb4b4274e267ca1a2bbe4e3f2ee99ae2d9c7ba1cb6d96123`
2. Hold the **BOOTSEL** button on the Pico while you plug it into a PC. A USB drive appears.
3. Copy the `.uf2` file onto that drive. The drive disappears when it is done.
4. Unplug the Pico from the PC.

## Wiring

Three wires between the Pico and the adapter. TX and RX cross over:

| Pico 2 W | USB-UART adapter |
|---|---|
| GP5 (pin 7) | TX |
| GP4 (pin 6) | RX |
| GND (pin 8) | GND |

> [!CAUTION]
> Leave the adapter's VCC (5V / 3V3) pin unconnected: the dock powers the Pico. Signals above 3.3 V can damage the Pico, so check the adapter's jumper first.

Then plug the adapter into the server and the Pico into the dock.

## Turn it on

1. Find the adapter on the server. Use the `by-id` name: unlike `/dev/ttyUSB0`, it stays the same when you plug the adapter in again.

   ```sh
   ls /dev/serial/by-id/
   ```

2. Put it in `.env` next to the compose file:

   ```sh
   PICO_SERIAL=/dev/serial/by-id/usb-Silicon_Labs_CP2102_...-if00-port0
   PICO_SLOTS=3
   ```

   `PICO_SLOTS` is the number of USB seats (default 3). They come after the Bluetooth seats, at most 8 seats together. `SLOTS` still limits only the Bluetooth seats, so `SLOTS=1` keeps extra adapters unused.
3. Run `docker compose up -d`. The compose file must be from a release that lists `PICO_SERIAL`.
4. **Settings → Diagnostics** shows **USB port open** in the **USB seats (Pico)** line, and the seats show **USB · no rumble or motion**.
5. On the Switch, open **Change Grip/Order**, pick a USB seat in the web UI, and press **L+R**. If the Switch does not react, turn on **System Settings → Controllers and Accessories → [Pro Controller Wired Communication](https://en-americas-support.nintendo.com/app/answers/detail/a_id/26315/)** and try again.

The adapter can be unplugged and plugged in again while everything runs. The server opens it again within a few seconds, without a restart.

## Limits

- **No rumble and no motion** on USB seats. **Follow the Turn** needs rumble, so it never moves to a USB seat.
- **"USB port open" does not mean the Switch sees the gamepad.** The firmware sends nothing back, so the server only knows that the serial port works.
- No Re-pair, Reconnect, or controller type for USB seats: they are always a wired gamepad.
- At least one Bluetooth adapter is still needed for 1P.
- The Pico always shows eight gamepads to the Switch, whatever `PICO_SLOTS` is. The ones without a seat stay neutral.
- The Pico does not wake the console. [Wake Switch](../README.md#wake-the-switch-2) still works over Bluetooth.
- The dock's USB ports have no power while the console is out of the dock or fully off, so the Pico is off too.

Buttons are not left pressed: a device that leaves its seat releases its buttons at once, and when frames stop arriving (server stopped, wire or adapter unplugged), the firmware releases every button after 0.25 seconds.

A [seat link](configuration.md#links-for-friends-watch--seat) works for a USB seat the same way, without the HOME and Capture Buttons.
