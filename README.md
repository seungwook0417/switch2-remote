# switch2-remote

Self-hosted browser (PWA) remote play for Nintendo Switch 2 using WebRTC video streaming and direct Bluetooth controller emulation.

**English** · [한국어](README.ko.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) ![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white) ![WebRTC](https://img.shields.io/badge/WebRTC-WHEP-333333?logo=webrtc&logoColor=white) ![PWA](https://img.shields.io/badge/PWA-ready-5A0FC8?logo=pwa&logoColor=white)

<p align="center"><img src="docs/images/tablet.png" alt="Playing a Switch 2 game in a tablet browser with the on-screen controller" width="820"></p>

- Emulates a Pro Controller or sideways Joy-Con L/R directly over Bluetooth via NXBT (no external receiver needed)
- Streams 1080p60 HDMI and USB audio over WebRTC (Intel VAAPI H.264 + Opus via mediamtx WHEP)
- Supports physical gamepads, a customizable on-screen touch controller, and keyboard input
- Includes an in-browser settings panel for controller type, web re-pairing, 4 quality presets, A/B swap, deadzone, and Korean/English UI
- Relays Switch rumble to supported gamepads and phones, with automatic visual edge feedback for devices without hardware rumble (such as iPad)
- Provides a real-time stats overlay showing resolution, FPS, bitrate, jitter, buffer delay, packet loss, and input RTT

**Contents**

- [Screenshots](#screenshots)
- [Overview](#overview)
- [How It Works](#how-it-works)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Usage](#usage)
- [Configuration](#configuration)
- [HTTPS (Optional)](#https-optional)
- [Troubleshooting](#troubleshooting)
- [Security Notice](#security-notice)
- [File Structure](#file-structure)
- [Trademarks](#trademarks)
- [License](#license)

## Screenshots

| Phone (landscape) | Settings panel and stats overlay |
|---|---|
| <img src="docs/images/phone.png" alt="Phone in landscape with the on-screen controller" width="400"> | <img src="docs/images/settings.png" alt="Settings panel with the stats overlay in the top-left corner" width="400"> |

## Overview

`switch2-remote` runs on a single Linux host placed next to a docked Nintendo Switch 2. The host captures HDMI video and USB audio, streams them to a browser on your phone, tablet, or PC, and sends inputs back to the Switch 2 as a Bluetooth controller.

The web client works as an installable fullscreen PWA. In addition to Pro Controller mode, it supports sideways Joy-Con L and Joy-Con R modes for games that require one sideways Joy-Con per player (such as two-player play on one system in *Clubhouse Games: 51 Worldwide Classics*).

One Bluetooth adapter emulates one controller. Remote multiplayer uses one adapter per seat (up to 4); see [Multiple Players (Experimental)](#multiple-players-experimental).

## How It Works

```mermaid
flowchart LR
    SW["Switch 2 (Dock)"] -->|HDMI| CAP["Capture Card"]
    CAP -->|USB| ENC["encoder (ffmpeg VAAPI)"]
    ENC -->|RTSP| MTX["mediamtx (WHEP)"]
    MTX -->|WebRTC| BROWSER["Browser (PWA)"]

    BROWSER -->|WebSocket| NXBT["nxbt Bridge"]
    NXBT -->|Bluetooth| SW
```

### Services

| Service | Role | Ports / Volumes |
|---|---|---|
| `encoder` | Captures MJPEG 1080p60 video and 48 kHz stereo USB audio, encodes Intel VAAPI H.264 (no B-frames) + Opus (`128k`, low-delay) to RTSP, and restarts `ffmpeg` when `/config/quality` changes | Loopback RTSP (`127.0.0.1:8554`), `config` volume |
| `mediamtx` | Receives RTSP and serves WebRTC (WHEP). Signaling listens on `127.0.0.1:8889` only and is proxied by `nxbt` at `/whep` | `127.0.0.1:8889`, `8189/udp` (WebRTC media) |
| `nxbt` | Emulates the controller via [NXBT](https://github.com/Brikwerk/nxbt) with its own `dbus` and `bluetoothd`, and runs an `aiohttp` server for the PWA, `/ws` input bridge, and `/whep` proxy | `8080/tcp` (default), `bt` and `config` volumes |

### NXBT Container Patches

`nxbt/Dockerfile` builds on Python 3.11 and applies four patches to NXBT:

- Installs NXBT with `--no-deps` plus only the runtime packages needed, avoiding pinned dependencies that fail on Python 3.11
- Changes the hardcoded 180-second discoverable timeout to unlimited (`0`)
- Records the 8-byte Switch rumble payload in shared state when it changes instead of discarding it
- Adds a `systemctl` shim to restart `bluetoothd` inside a container without systemd

## Requirements

| Category | Item | Details |
|---|---|---|
| Required | Nintendo Switch 2 + dock | Must be in docked (TV) mode for HDMI output |
| Required | HDMI capture card | UVC device (driverless on Linux) outputting MJPEG 1080p60. Connect to a **USB 3 port** (USB 2 gives no picture). Tested: Genki ShadowCast 3 Pro |
| Required | Bluetooth adapter | Built-in or BlueZ-compatible USB dongle within a few meters of the Switch. The `nxbt` container **takes exclusive control** of the adapter, so other Bluetooth devices on it stop working. Tested: Intel AX201. Recommended extra dongle: ASUS USB-BT400 |
| Required | Linux host with Docker | Always-on machine next to the Switch with Docker Compose. Tested: Ubuntu, Intel i7-10700 |
| Recommended | Intel iGPU (VAAPI) | Used by default for hardware H.264 encoding. Without it, see [Without an Intel GPU](#without-an-intel-gpu) |
| Recommended | Physical gamepad | Any controller recognized by the browser (DualSense tested). Optional if using keyboard or on-screen controls |
| Recommended | HTTPS | Required by browsers for the Gamepad API and Screen Wake Lock. See [HTTPS (Optional)](#https-optional) |
| Not needed | Extra receivers or streaming software | No third-party controller adapter (such as 8BitDo), HDMI dummy plug, or Moonlight/Sunshine required |

## Quick Start

1. Check your capture card device paths if they differ from `/dev/video0` and `hw:CARD=S3,DEV=0`:

   ```sh
   v4l2-ctl --list-devices
   arecord -l
   ```

   Pass custom paths using `VIDEO_DEVICE`, `AUDIO_DEVICE`, and `VAAPI_DEVICE` (see [Environment Variables](#environment-variables)). If your video device is not `/dev/video0`, also update `devices` under `encoder` in `compose.yml`.

2. Run the environment check (Bluetooth, capture card, VAAPI, and optional Tailscale):

   ```sh
   docker compose run --rm nxbt check
   ```

   Do not run `check` while the services are up, because both need exclusive access to Bluetooth and the capture card.

3. Build and start the services:

   ```sh
   docker compose up -d --build --remove-orphans
   ```

4. Pair with the Switch 2:

   - On a fresh `bt` volume with no saved Switch address, the bridge automatically starts in pairing wait mode as a Pro Controller.
   - Open **System Settings → Controllers and Accessories → Change Grip/Order** on the Switch 2, wait for the Pro Controller to register, and press **A** to close the screen.
   - To re-pair later, either use **Settings → Re-pair** in the web UI or run:

     ```sh
     PAIR=1 docker compose up -d
     ```

     Once paired via `PAIR=1`, return to normal reconnect mode:

     ```sh
     docker compose up -d
     ```

   Because direct Switch connections leave no Bluetooth bond, the bridge reconnects on future restarts using the `Nintendo Switch` entry preserved in the `bt` volume. If it stays disconnected for more than 45 seconds, it exits and Docker restarts it to retry.

5. Open `http://<server-ip>:8080` in a browser (or your HTTPS URL for physical gamepads) and press **Start** to unmute audio and enter fullscreen. Add the page to your home screen to launch it like a fullscreen app (iPad: Safari Share → Add to Home Screen).

## Usage

### Controls

- **Physical gamepad (requires HTTPS)**: Uses standard Gamepad API mapping by button position by default (`bottom = B`, `right = A`, `left = Y`, `top = X`). Press **`−` (Create) + `+` (Options)** together for **HOME**, since Android intercepts the PS button.
- **On-screen controller**: Appears automatically on touch devices when no gamepad is connected and hides when a gamepad connects. Use the top-right controller button to toggle it manually (connecting a gamepad resets to auto). On near-square screens (aspect ratio 4:3 or narrower, such as a Galaxy Fold inner display), it sits below the video; on wider screens, it overlays the video. Supports multi-touch buttons, an 8-way slide D-pad, and analog sticks.
- **Keyboard**: Enabled by default and works over both HTTP and HTTPS. Input is ignored while dialogs or form fields are focused or when `Ctrl`, `Alt`, or `Meta` is held.
- **Input behavior**: The bridge sends packets to the Switch at 120 Hz. Active clients send on change and every 100 ms; if no input arrives for 0.3 seconds, the bridge returns to neutral so a disconnect cannot leave buttons held. Window blur or tab switching also clears active touch and keyboard state. For sticks, non-zero input takes priority in order: touch → keyboard → gamepad.

### Settings Panel

Open the settings dialog from the gear button at the top right.

| Section | Setting | Behavior / Default |
|---|---|---|
| Controller | Controller type | Switch between Pro Controller, Joy-Con L (sideways), and Joy-Con R (sideways). Saved in the `bt` volume; restarts the bridge in pairing wait mode |
| Controller | Re-pair | Restarts the bridge in pairing wait mode while keeping the current controller type (web alternative to `PAIR=1`) |
| Controller | Swap A/B layout (includes X/Y) | Switches physical gamepad face buttons from positional (`B/A/Y/X`, default off) to label-based (`A/B/X/Y`). Saved per browser |
| Controller | Stick deadzone | Gamepad analog stick deadzone from `0%` to `25%` (default `8%`). Saved per browser |
| On-screen controller | Button size | Scales touch buttons and sticks from `70%` to `140%` (default `100%`). Saved per browser |
| On-screen controller | Opacity | Sets overlay opacity from `20%` to `100%` (default `60%`). Saved per browser |
| Keyboard | Keyboard input | Enables or disables keyboard input (default on) and shows the default key mapping table |
| Quality | Quality preset | Selects `1080p 60fps · 10Mbps` (default), `1080p 60fps · 6Mbps`, `720p 60fps · 5Mbps`, or `720p 30fps · 2.5Mbps`. Saved in the `config` volume; restarts `ffmpeg`, causing a 1–3 second video pause |
| Display | Stats overlay | Shows resolution, FPS, bitrate, jitter, buffer delay, packet loss, and input RTT (via WebSocket ping/pong), updated every 1 second (default off) |
| Display | Visual rumble feedback | Flashes a blue inner screen border scaled by rumble intensity. Automatically enabled on devices without hardware rumble (such as iPad Safari); can be toggled manually |
| General | Language | Switches UI between Korean and English. Defaults to browser language (`ko*` → Korean, otherwise English) |

### Keyboard Mapping

| Switch Input | Key |
|---|---|
| Left stick | `W` `A` `S` `D` |
| Right stick | `↑` `←` `↓` `→` |
| D-Pad | `T` (↑), `F` (←), `G` (↓), `H` (→) |
| A | `Enter`, `L` |
| B | `Backspace`, `K` |
| X | `I` |
| Y | `J` |
| L / R | `Q` / `E` |
| ZL / ZR | `1` / `3` |
| Left / Right stick click (LS / RS) | `C` / `V` |
| `+` / `−` | `=` / `-` |
| HOME / Capture | `Home` / `End` |

### Controller Types

Select **Pro Controller**, **Joy-Con L (Sideways)**, or **Joy-Con R (Sideways)** in **Settings → Controller**. Sideways Joy-Con modes are designed for games that require one sideways Joy-Con per player (for example, two players on one system in *Clubhouse Games: 51 Worldwide Classics*).

- Changing the controller type re-creates only that seat's controller and waits for registration. Open **Change Grip/Order** or the game's controller screen on the Switch, then press **L+R** (mapped to **SL+SR** in Joy-Con modes).
- Inputs stay screen-relative (`right = A`, pushing up = up). The bridge rotates stick and face-button coordinates for the sideways Joy-Con, maps the D-pad (including diagonals) to the stick, maps `L`/`ZL` to `SL` and `R`/`ZR` to `SR`, and ignores buttons not present on that Joy-Con (such as `HOME` on Joy-Con L or `Capture` on Joy-Con R).
- Switch back to Pro Controller the same way from a controller registration screen.

### Multiple Players (Experimental)

Each Bluetooth adapter emulates one controller, so the number of seats equals the number of adapters (up to 4). Add USB Bluetooth dongles and restart the `nxbt` container; each new seat starts in pairing mode, so open **Change Grip/Order** on the Switch.

- Seats, their state, and per-seat controller type / re-pair appear in the settings panel only when there are two or more adapters.
- Each input source (on-screen controller + keyboard, and each gamepad) can be sent to any seat. Two gamepads in one browser can drive 1P and 2P, or several people can join from their own browsers.
- One device, several players taking turns: tap **1P / 2P / 3P** in the bar at the top, or on a gamepad hold the select button + press the left stick, then `L`/`R` (Xbox: View + LS + LB/RB, DualSense: Create + L3 + L1/R1). Keyboard: `[` / `]`. The **!** button next to the bar shows this with a picture.
- Several devices: each device asks for its seat once and remembers it, so each player just uses their own gamepad on their turn. Seats picked by other devices are marked.
- Inputs from different people on the same seat are merged, so one idle client no longer overrides another.
- Rumble plays only on the gamepad driving that seat.
- Recommended dongle: **ASUS USB-BT400** (Broadcom BCM20702). Avoid cheap CSR8510 clones: they often share the same Bluetooth address and conflict when several are plugged in.
- The BCM20702 works best with its firmware patch on the **host**. If `dmesg` shows `BCM: firmware Patch file not found`, copy `BCM20702A1-0b05-17cb.hcd` from [winterheart/broadcom-bt-firmware](https://github.com/winterheart/broadcom-bt-firmware) to `/lib/firmware/brcm/` and replug the dongle.

> [!NOTE]
> Tested with one adapter only. Multi-adapter operation is implemented but not yet verified on hardware.

### Rumble

| Client | Gamepad rumble | On-screen / fallback |
|---|---|---|
| Android Chrome (Fold, DeX) | Supported | Phone vibration (fixed strength; weak rumble ignored) |
| PC Chrome / Edge, macOS Safari | Supported | — |
| iPad Safari | Not supported (WebKit lacks `vibrationActuator` on iOS/iPadOS) | Visual rumble feedback enabled automatically |

Switch HD Rumble waveforms are approximated by intensity only (left = strong motor, right = weak motor).

## Configuration

### Environment Variables

| Variable | Service | Default | Description |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 video capture device. If not `/dev/video0`, also update `devices` in `compose.yml` |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA audio capture device (`arecord -l`) |
| `VAAPI_DEVICE` | `encoder` | `/dev/dri/renderD128` | Intel VAAPI DRM render node for hardware H.264 encoding |
| `HOST` | `nxbt` | `0.0.0.0` | Bridge bind address. Set to `127.0.0.1` when serving only through a local reverse proxy or Tailscale |
| `PORT` | `nxbt` | `8080` | Bridge port for the PWA, WebSocket (`/ws`), and WHEP proxy (`/whep`) |
| `PAIR` | `nxbt` | (unset) | Set to `1` to ignore the saved Switch address and wait for pairing |
| `SLOTS` | `nxbt` | `4` | Maximum number of seats (one per Bluetooth adapter) |

### Volumes and Ports

- **`bt` volume** (`/var/lib/bluetooth` in `nxbt`): Preserves the BlueZ Switch address cache for automatic reconnection and stores controller type/pairing state (`switch2-remote.json`).
- **`config` volume** (`/config` shared by `nxbt` and `encoder`): Stores the selected quality preset (`/config/quality`, values `1080p60`, `1080p60-low`, `720p60`, `720p30`). When `nxbt` writes a new value, `encoder/run.sh` detects it and restarts `ffmpeg`.
- **Network ports**: `8080/tcp` (web UI, WebSocket input, WHEP signaling) and `8189/udp` (WebRTC media). RTSP (`127.0.0.1:8554`) and mediamtx WHEP (`127.0.0.1:8889`) stay on loopback.

### Without an Intel GPU

To encode on the CPU instead of Intel VAAPI (untested; expect higher CPU usage and latency), replace the VAAPI flags in `encoder/run.sh`:

```sh
# Replace VAAPI encoding:
-vaapi_device "$VAAPI_DEVICE" -vf "$vf" -c:v h264_vaapi -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"

# With software x264 (and use scale=1280:720 instead of scale_vaapi for 720p presets):
-c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"
```

## HTTPS (Optional)

Browsers allow the **Gamepad API** and **Screen Wake Lock** only over HTTPS (a secure context). Over plain `http://<server-ip>:8080`, video, keyboard input, and the on-screen controller work, but physical gamepads and screen wake lock do not.

Choose one of the following to add HTTPS:

- **Tailscale**: Run the command below on the Linux host, then open `https://<host>.example.ts.net` (using your tailnet domain). Certificates are automatic and access stays within your tailnet. If Tailscale is your only access path, set `HOST=127.0.0.1` to keep port `8080` off the LAN.

  ```sh
  sudo tailscale serve --bg http://127.0.0.1:8080
  ```

- **Reverse proxy** (Caddy, nginx, etc.): Proxy HTTPS (including WebSocket upgrades on `/ws`) to `http://127.0.0.1:8080` and keep `8189/udp` reachable for WebRTC media. If accessible outside your LAN, require authentication at the proxy.

## Troubleshooting

| Symptom | Cause | Resolution |
|---|---|---|
| No video from capture card | Connected to a USB 2 port, or device paths do not match | Plug into a **USB 3 port**. Check `v4l2-ctl --list-devices` and `arecord -l`, then set `VIDEO_DEVICE` / `AUDIO_DEVICE` (and `devices` in `compose.yml` if needed) |
| Gamepad not detected or screen turns off | Opened over plain `http://`, or gamepad is asleep | Use HTTPS (see [HTTPS (Optional)](#https-optional)) and press a button on the gamepad to wake it. Check the `Secure` / `API` / `Events` readout in the status bar |
| Switch does not see controller or dropped registration | First setup, controller type changed, holding `−` or `+` (Search for Controllers), or adapter too far | Keep the Bluetooth adapter within a few meters of the Switch. Open **Change Grip/Order** on the Switch and run **Settings → Re-pair** (or `PAIR=1 docker compose up -d`), then press **L+R** (**SL+SR** for Joy-Con) |
| "Update Controllers" stalls at 0% | Emulated controllers cannot accept Nintendo firmware updates | **Do not run "Update Controllers"** on the Switch. Stop the bridge (`docker compose stop nxbt`) to cancel |
| Video pauses for 1–3 seconds after changing quality | Switching presets restarts `ffmpeg` and reconnects WebRTC | Expected behavior. If frames stall for more than 3 seconds at any time, the player automatically reconnects WebRTC |
| No rumble on iPad | WebKit does not implement `vibrationActuator` on iOS/iPadOS | **Visual rumble feedback** activates automatically on devices without hardware rumble; verify it is enabled under Settings → Display |
| `nxbt check` fails while stack is running | Bluetooth adapter and capture card require exclusive access | Run `docker compose down` before `docker compose run --rm nxbt check` |
| Other Bluetooth devices on the Linux host disconnect | `nxbt` runs its own `bluetoothd` and claims `hci0` exclusively | Expected behavior; use a dedicated host or Bluetooth adapter |

Important caveats:

- **Do not run "Update Controllers"** on the Switch while this controller is connected.
- **Avoid holding `−` or `+` (Search for Controllers)**, as the Switch may drop the controller registration (recover via **Settings → Re-pair** or `PAIR=1`).
- HDCP-protected game screens and end-to-end latency have not been formally verified.

## Security Notice

> [!WARNING]
> **No built-in authentication.** `switch2-remote` has no login, password, or token check. Anyone who can reach port `8080` (or its proxied URL) can watch your Switch screen, send controller inputs, change video quality, and trigger Bluetooth re-pairing.
>
> Use this only inside a trusted **LAN** or private **Tailscale** network. Do not expose port `8080` directly to the public internet. If you expose it through a reverse proxy, enforce authentication on the proxy and bind the bridge with `HOST=127.0.0.1`.

Note that the `nxbt` container runs with `network_mode: host` and `privileged: true` so it can access the host Bluetooth HCI socket directly.

## File Structure

```text
compose.yml               Docker Compose stack (nxbt, mediamtx, encoder)
encoder/
  Dockerfile              ffmpeg image bundling the quality-preset watcher
  run.sh                  Watches /config/quality and runs VAAPI H.264 + Opus ffmpeg
nxbt/
  Dockerfile              Python 3.11 + NXBT install and patches
  entrypoint.sh           Starts dbus and bluetoothd, then runs check | pair | serve
  systemctl               bluetoothd restart shim (container has no systemd)
  check.sh                Environment check (Bluetooth, capture, VAAPI, Tailscale)
  pair_test.py            Standalone Pro Controller pairing test
  server.py               Input bridge, sideways Joy-Con rotation, rumble relay, WHEP proxy
  web/
    index.html            PWA UI, settings dialog, on-screen controller layout
    app.js                WebRTC (WHEP), WebSocket, gamepad, rumble, stats overlay
    i18n.js               Korean/English UI translations
    keyboard.js           Keyboard input and default key mapping
    touch.js              On-screen touch controller and size/opacity controls
    manifest.webmanifest  PWA manifest
    icon*.png, icon.svg   App icons
```

## Trademarks

Nintendo Switch, Joy-Con, and Pro Controller are trademarks of Nintendo. This project is not affiliated with or endorsed by Nintendo.

## License

[MIT](LICENSE)
