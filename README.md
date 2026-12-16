# switch2-remote

Self-hosted browser (PWA) remote play for Nintendo Switch 2 using WebRTC video streaming and direct Bluetooth controller emulation.

**English** · [한국어](README.ko.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) ![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white) ![WebRTC](https://img.shields.io/badge/WebRTC-WHEP-333333?logo=webrtc&logoColor=white) ![PWA](https://img.shields.io/badge/PWA-ready-5A0FC8?logo=pwa&logoColor=white)

<p align="center"><img src="docs/images/tablet.png" alt="Playing a Switch 2 game in a tablet browser with the on-screen controller" width="820"></p>

> **No custom firmware, no console modification.** It works with a stock Switch 2 on its official firmware: video comes from the HDMI output through a capture card, and input arrives as a regular Bluetooth controller. Nothing is installed on the Switch.

- Emulates a Pro Controller or sideways Joy-Con L/R directly over Bluetooth via NXBT (no external receiver needed), with multi-player seat switching up to 4 adapters
- Streams 1080p60 HDMI (`nv12` / `yuyv422` / `mjpeg` auto-detected) and 10 ms Opus USB audio over WebRTC (Intel VAAPI H.264 + Opus via mediamtx WHEP), with low-latency encoding and A/V unsync options
- Supports physical gamepads (250 Hz polling), a customizable on-screen touch controller, and keyboard input over WebRTC DataChannel (UDP) with WebSocket fallback
- Includes an in-browser settings panel for controller type, web re-pairing, 4 quality presets, low-latency options, A/B swap, deadzone, motion controls, and Korean/English UI
- Decodes Switch HD Rumble (low/high frequency bands) and relays it over UDP to supported gamepads and phones, with automatic visual edge feedback for devices without hardware rumble (such as iPad)
- Supports motion shake triggers (gamepad, on-screen button, keyboard) and phone/tablet tilt controls (HTTPS)
- Provides a real-time stats overlay showing resolution, FPS, bitrate, decoder, WebRTC RTT, jitter, buffer/decode/processing/display delay, packet loss, input path and RTT, and A/V sync state

**Contents**

- [Screenshots](#screenshots)
- [Overview](#overview)
- [How It Works](#how-it-works)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Usage](#usage)
- [Latency](#latency)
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

    BROWSER -->|WebRTC DC (UDP) / WS| NXBT["nxbt Bridge"]
    NXBT -->|Bluetooth| SW
```

### Services

| Service | Role | Ports / Volumes |
|---|---|---|
| `encoder` | Captures 1080p60 video (`CAPTURE_FORMAT=auto`: `nv12` → `yuyv422` → `mjpeg`) and 48 kHz stereo USB audio, encodes Intel VAAPI H.264 (no B-frames; optional CBR low-latency mode) + Opus (`128k`, low-delay, 10 ms frames) to RTSP, and restarts `ffmpeg` when `/config/quality` or `/config/lowlat` changes | Loopback RTSP (`127.0.0.1:8554`), `config` volume |
| `mediamtx` | Receives RTSP and serves WebRTC (WHEP) with a `1200`-byte UDP payload limit (for Tailscale MTU 1280). Signaling listens on `127.0.0.1:8889` only and is proxied by `nxbt` at `/whep` | `127.0.0.1:8889`, `8189/udp` (WebRTC media) |
| `nxbt` | Emulates the controller via [NXBT](https://github.com/Brikwerk/nxbt) with its own `dbus` and `bluetoothd`, runs an `aiohttp` server for the PWA, `/ws` signaling/fallback bridge, and `/whep` proxy, and uses `aiortc` for WebRTC DataChannel (UDP) input and rumble relay | `8080/tcp` (default), ephemeral host UDP ports (`aiortc` DataChannel), `bt` and `config` volumes |

> [!NOTE]
> `mediamtx` uses fixed port `8189/udp` for video/audio, while `nxbt` (`aiortc` with `network_mode: host` and host-only ICE candidates, no external STUN) binds OS-assigned ephemeral UDP ports for the input/rumble DataChannel. If a host firewall blocks inbound UDP to those ports, input falls back automatically to WebSocket (`/ws`).

### NXBT Container Patches

`nxbt/Dockerfile` builds on Python 3.11 and applies the following patches to NXBT:

- Installs NXBT with `--no-deps` plus only the runtime packages needed (including `aiohttp` and `aiortc`), avoiding pinned dependencies that fail on Python 3.11
- Changes the hardcoded 180-second discoverable timeout to unlimited (`0`)
- Sends idle input reports every 4 ticks (~16 ms, 60 Hz) instead of 132 ticks (~0.5 s) and fixes the vibration-enable (`0x48`) ACK byte (`0x82` → `0x80`) so the Switch delivers rumble reports reliably
- Streams 8-byte Switch rumble reports immediately over a non-blocking pipe (`rumble_pipe`) instead of polling shared state
- Injects 36-byte IMU data into `0x30` input reports over a non-blocking pipe (`imu_pipe`), fixes the `replace_subarray` length (`49` → `36`), adds the `0x41` IMU sensitivity ACK, and normalizes SPI IMU calibration offsets
- Adds a `systemctl` shim to restart `bluetoothd` inside a container without systemd

## Requirements

| Category | Item | Details |
|---|---|---|
| Required | Nintendo Switch 2 + dock | Must be in docked (TV) mode for HDMI output |
| Required | HDMI capture card | UVC device (driverless on Linux) outputting 1080p60 (`nv12`, `yuyv422`, or `mjpeg`, auto-detected). Connect to a **USB 3 port** (USB 2 gives no picture). Tested: Genki ShadowCast 3 Pro |
| Required | Bluetooth adapter | Built-in or BlueZ-compatible USB dongle within a few meters of the Switch. The `nxbt` container **takes exclusive control** of the adapter, so other Bluetooth devices on it stop working. Tested: Intel AX201. Recommended extra dongle: ASUS USB-BT400 |
| Required | Linux host with Docker | Always-on machine next to the Switch with Docker Compose. Tested: Ubuntu, Intel i7-10700 |
| Recommended | Intel iGPU (VAAPI) | Used by default for hardware H.264 encoding. Without it, see [Without an Intel GPU](#without-an-intel-gpu) |
| Recommended | Physical gamepad | Any controller recognized by the browser (DualSense tested). Optional if using keyboard or on-screen controls |
| Recommended | HTTPS | Required by browsers for the Gamepad API, Screen Wake Lock, and Device Motion (`DeviceMotionEvent`). See [HTTPS (Optional)](#https-optional) |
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
   - To re-pair later, either use **Settings → Controller → Re-pair** in the web UI or run:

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

- **Physical gamepad (requires HTTPS)**: Uses standard Gamepad API mapping by button position by default (`bottom = B`, `right = A`, `left = Y`, `top = X`), polled at 250 Hz (every 4 ms). Press **`−` (Create) + `+` (Options)** together for **HOME**, since Android intercepts the PS button. For shake motion, hold the DualSense touchpad click (where exposed by the browser) or **`−` + `R3`**.
- **On-screen controller**: Appears automatically on touch devices when no gamepad is connected and hides when a gamepad connects. Use the top-right controller button to toggle it manually (connecting a gamepad resets to auto). On near-square screens (aspect ratio 4:3 or narrower, such as a Galaxy Fold inner display), it sits below the video; on wider screens, it overlays the video. Supports multi-touch buttons, an 8-way slide D-pad, analog sticks, and a top-center **Shake** button, sending immediately on touch events.
- **Keyboard**: Enabled by default and works over both HTTP and HTTPS, sending immediately on key events. Input is ignored while dialogs or form fields are focused or when `Ctrl`, `Alt`, or `Meta` is held.
- **Input behavior**: The client prefers an unordered, no-retransmit WebRTC DataChannel (UDP via `aiortc`) and falls back to WebSocket (`/ws`) automatically. Return-to-neutral packets and 100 ms keepalives are also sent over WebSocket (deduplicated by sequence number) so a lost UDP packet cannot leave buttons held. On the bridge, incoming inputs are applied immediately to NXBT, while a 120 Hz loop maintains held packets and resets to neutral if no input arrives for 0.3 seconds. Window blur or tab switching also clears active touch and keyboard state. For sticks, non-zero input takes priority in order: touch → keyboard → gamepad.

### Settings Panel

Open the settings dialog from the gear button at the top right.

| Section | Setting | Behavior / Default |
|---|---|---|
| Slots | Device default seat / Reset / Source routing / Per-seat status | Shown only when 2 or more Bluetooth adapters are present. Sets the device's default seat, resets the first-visit seat prompt, routes each input source to a seat, switches per-seat controller type / re-pair, and links to the seat-switching guide |
| Controller | Controller type | Switch between Pro Controller, Joy-Con L (sideways), and Joy-Con R (sideways). Saved in the `bt` volume; restarts that seat in pairing wait mode (moves into Slots when 2+ adapters are present) |
| Controller | Re-pair | Restarts the seat in pairing wait mode while keeping the current controller type (web alternative to `PAIR=1`) |
| Controller | Swap A/B layout (includes X/Y) | Switches physical gamepad face buttons from positional (`B/A/Y/X`, default off) to label-based (`A/B/X/Y`). Saved per browser |
| Controller | Stick deadzone | Gamepad analog stick deadzone from `0%` to `25%` (default `8%`). Saved per browser |
| Motion | Tilt device to control (Motion) | Sends phone/tablet accelerometer and gyroscope data as Pro Controller motion (default off, requires HTTPS) |
| Motion | Calibrate zero | Sets the current holding angle as level and zeroes gyro bias (shown when tilt motion is on) |
| Motion | How to shake & motion | Opens a quick reference dialog for gamepad, touch, keyboard shake triggers and tilt controls |
| On-screen controller | Button size | Scales touch buttons and sticks from `70%` to `140%` (default `100%`). Saved per browser |
| On-screen controller | Opacity | Sets overlay opacity from `20%` to `100%` (default `60%`). Saved per browser |
| Keyboard | Keyboard input | Enables or disables keyboard input (default on) and shows the collapsible default key mapping table |
| Quick settings | Quality preset | Selects `1080p 60fps · 10Mbps` (default), `1080p 60fps · 6Mbps`, `720p 60fps · 5Mbps`, or `720p 30fps · 2.5Mbps`. Saved in `/config/quality`; restarts `ffmpeg`, causing a 1–3 second video pause |
| Latency & stutter | Low-latency encoding | Enables VAAPI CBR (`-async_depth 1`, small VBV buffer) for lower encode delay (default on). Saved in `/config/lowlat`; restarts `ffmpeg` and falls back automatically if the GPU driver rejects the flags |
| Latency & stutter | Disable A/V sync (low latency) | Decouples the audio stream's SDP `msid` onto a separate `<audio>` element to skip browser lip-sync buffering (default on; audio may drift slightly). Saved per browser |
| Quick settings | Stats overlay | Shows resolution, FPS, bitrate, decoder, WebRTC RTT, jitter, buffer delay, packet loss, decode/processing/display delay, input path (`UDP`/`WS`) and RTT, and A/V sync state, updated every 1 second (default off) |
| Display & language | Visual rumble feedback | Flashes a blue inner screen border scaled by rumble intensity. Automatically enabled on devices without hardware rumble (such as iPad Safari); can be toggled manually |
| Display & language | Language | Switches UI between Korean and English. Defaults to browser language (`ko*` → Korean, otherwise English) |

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
| Shake (Motion) | `M` (hold) |
| Switch seat (Prev / Next) | `[` / `]` |

### Controller Types

Select **Pro Controller**, **Joy-Con L (Sideways)**, or **Joy-Con R (Sideways)** in **Settings → Controller**. Sideways Joy-Con modes are designed for games that require one sideways Joy-Con per player (for example, two players on one system in *Clubhouse Games: 51 Worldwide Classics*).

- Changing the controller type re-creates only that seat's controller and waits for registration. Open **Change Grip/Order** or the game's controller screen on the Switch, then press **L+R** (mapped to **SL+SR** in Joy-Con modes).
- Inputs stay screen-relative (`right = A`, pushing up = up). The bridge rotates stick and face-button coordinates for the sideways Joy-Con, maps the D-pad (including diagonals) to the stick, maps `L`/`ZL` to `SL` and `R`/`ZR` to `SR`, and ignores buttons not present on that Joy-Con (such as `HOME` on Joy-Con L or `Capture` on Joy-Con R).
- Switch back to Pro Controller the same way from a controller registration screen.

### Multiple Players (Experimental)

Each Bluetooth adapter emulates one controller, so the number of seats equals the number of adapters (up to 4). Add USB Bluetooth dongles and restart the `nxbt` container; each new seat starts in pairing mode, so open **Change Grip/Order** on the Switch.

- Seats, their state, and per-seat controller type / re-pair appear in the settings panel only when there are two or more adapters.
- Each input source (on-screen controller + keyboard, and each gamepad) can be routed to any seat. Two gamepads in one browser can drive 1P and 2P, or several people can join from their own browsers.
- **One device, taking turns**: Use the top-center **1P–4P** switcher bar (fades after 4 s idle during play) or the gamepad shortcut (button names adapt automatically to the connected controller: Xbox `View + LS + LB/RB`, DualSense `Create + L3 + L1/R1`, Pro `− + L-Stick + L/R`; keyboard `[` / `]`). The **!** button next to the bar opens a visual guide with Xbox, DualSense, and Pro Controller diagrams.
- **Several devices**: On first visit, each device shows a seat picker and remembers the chosen default seat in `localStorage` (changeable or resettable in **Settings → Slots**). Seats currently claimed by other devices are marked in the top bar, seat picker, and settings.
- Inputs from different clients on the same seat are merged, so one idle client does not override another. Rumble plays only on the gamepad driving that seat.
- **UI preview (dev)**: Append `?demoSlots=3` (values `2`–`4`) to the URL to preview the multi-seat UI with mock slot states without extra adapters (actual input transmission is unchanged).
- Recommended dongle: **ASUS USB-BT400** (Broadcom BCM20702). Avoid cheap CSR8510 clones: they often share the same Bluetooth address and conflict when several are plugged in.
- The BCM20702 works best with its firmware patch on the **host**. If `dmesg` shows `BCM: firmware Patch file not found`, copy `BCM20702A1-0b05-17cb.hcd` from [winterheart/broadcom-bt-firmware](https://github.com/winterheart/broadcom-bt-firmware) to `/lib/firmware/brcm/` and replug the dongle.

> [!NOTE]
> Tested with one adapter only. Multi-adapter operation is implemented but not yet verified on hardware.

### Rumble

| Client | Gamepad rumble | On-screen / fallback |
|---|---|---|
| Android Chrome (Fold, DeX) | Supported | Phone vibration (fixed intensity; strong `>= 0.5` plays 100 ms, mid `0.15–0.5` plays 20 ms, weaker ignored) |
| PC Chrome / Edge, macOS Safari | Supported | — |
| iPad Safari | Not supported (WebKit lacks `vibrationActuator` on iOS/iPadOS) | Visual rumble feedback enabled automatically |

NXBT sends idle input reports at 60 Hz with a fixed `0x48` ACK so the Switch streams 8-byte HD Rumble reports continuously. The bridge reads them immediately over a non-blocking pipe, decodes them with a stateful HD Rumble decoder ported from MissionControl (`nxbt/hd_rumble.py`), maps the low-frequency band to the strong motor and the high-frequency band to the weak motor, and sends updates over the UDP DataChannel (with WebSocket fallback and WebSocket backup on stop). The client applies Xbox ERM low-amplitude compensation (`(a + a^0.35) / 2`) and plays `dual-rumble` in 100 ms segments refreshed every 60 ms.

Limitations:
- The browser Gamepad API (`dual-rumble`) cannot control vibration frequency, so Joy-Con HD Rumble textures cannot be reproduced (only approximated by low/high-band intensity).
- Phone vibration (`navigator.vibrate`) does not support variable intensity (duration/on-off only).

### Motion

The bridge injects 36-byte IMU payloads into NXBT `0x30` reports over a non-blocking pipe.

- **Shake** (synthesizes a 6 Hz shake wave while held):
  - **Gamepad**: Hold the DualSense touchpad click (when exposed by the browser), or on any gamepad hold **`−` (Create / View) + `R3`** (right stick click; not sent to Switch)
  - **On-screen controller**: Hold the top-center **Shake** button
  - **Keyboard**: Hold `M`
- **Tilt device to control (Motion)**: Enable **Settings → Motion → Tilt device to control (Motion)** (default off, requires HTTPS) to stream phone or tablet accelerometer and gyroscope data (`DeviceMotionEvent`) as Pro Controller motion (~60 Hz over UDP DataChannel, ~30 Hz over WebSocket). Use **Calibrate zero** to set your current holding angle as level. On Android, screen orientation locks to landscape while active; on iOS, enable Orientation Lock in Control Center.

Limitations:
- Browsers cannot read a physical gamepad's built-in IMU via the Gamepad API, so gyro on a connected gamepad itself is not supported.
- Axis orientation and sensitivity are still being tuned on real hardware.

## Latency

### Pipeline and Optimizations

| Path | Key settings / behavior | Notes |
|---|---|---|
| Capture & encode | `CAPTURE_FORMAT=auto` (`nv12` → `yuyv422` → `mjpeg`), **Low-latency encoding** (default on: VAAPI CBR, `-async_depth 1`, small VBV buffer), Opus 10 ms frames | Prefers uncompressed 1080p60 when the capture card supports it; avoids B-frame and encoder queue buffering |
| Video transport | `mediamtx` WHEP over `8189/udp` with `MTX_UDPMAXPAYLOADSIZE=1200` | Fits within Tailscale's 1280-byte MTU to avoid UDP fragmentation |
| Client playback | **Disable A/V sync (low latency)** (default on), `jitterBufferTarget = 0`, `playoutDelayHint = 0` | Splits audio SDP `msid` to a separate `<audio>` element so the browser skips lip-sync buffering. Measured on a tablet over Wi-Fi: display delay ~62 ms → ~34 ms, jitter buffer ~39 ms → ~10 ms |
| Input path | Event-driven keyboard/touch, 250 Hz gamepad polling, WebRTC DataChannel (UDP via `aiortc`, WS fallback), immediate bridge push to NXBT | Avoids TCP head-of-line blocking and bridge tick wait. Typical LAN/Tailscale Wi-Fi input RTT is a few ms to ~15 ms; Bluetooth HID adds ~8–16 ms |

### Measuring Latency

Enable **Settings → Stats overlay** to view live browser-side measurements updated every second:
- Line 1: resolution, FPS, bitrate, active decoder (`decoderImplementation`)
- Line 2: WebRTC RTT, jitter, jitter buffer delay, packet loss
- Line 3: decode time, processing delay, display delay (`requestVideoFrameCallback` `expectedDisplayTime - receiveTime`)
- Line 4: input transport (`UDP` or `WS`), input RTT (ping/pong over active input channel), A/V sync (`Off` / `On`)

Note that the overlay measures network, browser decode/display, and input RTT; it does not include capture card HDMI processing or Bluetooth HID latency.

## Configuration

### Environment Variables

| Variable | Service | Default | Description |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 video capture device. If not `/dev/video0`, also update `devices` in `compose.yml` |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA audio capture device (`arecord -l`) |
| `VAAPI_DEVICE` | `encoder` | `/dev/dri/renderD128` | Intel VAAPI DRM render node for hardware H.264 encoding |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 capture pixel format: `auto` (probes `nv12` → `yuyv422` → `mjpeg` at 1080p60 and caches the result) or force `nv12`, `yuyv422`, or `mjpeg` |
| `HOST` | `nxbt` | `0.0.0.0` | Bridge bind address. Set to `127.0.0.1` when serving only through a local reverse proxy or Tailscale |
| `PORT` | `nxbt` | `8080` | Bridge port for the PWA, WebSocket (`/ws`), and WHEP proxy (`/whep`) |
| `TOKEN` | `nxbt` | (unset) | Access token. When set, only devices that send a matching `?k=<token>` can watch and control. See [Security Notice](#security-notice) |
| `PAIR` | `nxbt` | (unset) | Set to `1` to ignore the saved Switch address and wait for pairing |
| `SLOTS` | `nxbt` | `4` | Maximum number of seats (one per Bluetooth adapter) |

### Volumes and Ports

- **`bt` volume** (`/var/lib/bluetooth` in `nxbt`): Preserves the BlueZ Switch address cache for automatic reconnection and stores controller type/pairing state (`switch2-remote.json`).
- **`config` volume** (`/config` shared by `nxbt` and `encoder`): Stores the quality preset (`/config/quality`: `1080p60`, `1080p60-low`, `720p60`, `720p30`), low-latency encoding toggle (`/config/lowlat`: `on` / `off`), and detected capture format cache (`/config/capture_format_detected`). When `/config/quality` or `/config/lowlat` changes, `encoder/run.sh` detects it and restarts `ffmpeg`.
- **Network ports**: `8080/tcp` (web UI, `/ws` signaling/fallback, `/whep` proxy), `8189/udp` (`mediamtx` WebRTC media), and OS-assigned ephemeral host UDP ports (`nxbt` `aiortc` DataChannel for input/rumble, host ICE candidates only). RTSP (`127.0.0.1:8554`) and mediamtx WHEP (`127.0.0.1:8889`) stay on loopback. Allow UDP between client and host on your LAN or Tailscale firewall so input uses `UDP` instead of falling back to `WS`.

### Without an Intel GPU

To encode on the CPU instead of Intel VAAPI (untested; expect higher CPU usage and latency), replace the VAAPI flags in `encoder/run.sh`:

```sh
# Replace VAAPI encoding:
-vaapi_device "$VAAPI_DEVICE" -vf "$vf" -c:v h264_vaapi -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"

# With software x264 (and use scale=1280:720 instead of scale_vaapi for 720p presets):
-c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"
```

## HTTPS (Optional)

Browsers allow the **Gamepad API**, **Screen Wake Lock**, and **Device Motion** (`DeviceMotionEvent`) only over HTTPS (a secure context). Over plain `http://<server-ip>:8080`, video, keyboard input, and the on-screen controller work, but physical gamepads, screen wake lock, and tilt motion controls do not.

Choose one of the following to add HTTPS:

- **Tailscale**: Run the command below on the Linux host, then open `https://<host>.example.ts.net` (using your tailnet domain). Certificates are automatic and access stays within your tailnet. If Tailscale is your only access path, set `HOST=127.0.0.1` to keep port `8080` off the LAN.

  ```sh
  sudo tailscale serve --bg http://127.0.0.1:8080
  ```

- **Reverse proxy** (Caddy, nginx, etc.): Proxy HTTPS (including WebSocket upgrades on `/ws`) to `http://127.0.0.1:8080` and keep `8189/udp` (WebRTC media) and host UDP reachable for the `aiortc` input DataChannel (if UDP is blocked, input falls back to `/ws`). If accessible outside your LAN, require authentication at the proxy. The bridge refuses `/ws` and `/whep` requests sent by pages from other sites (403 when the request `Origin` differs from `Host`), so the proxy must pass the original `Host` through or add `X-Forwarded-Host` (nginx: `proxy_set_header Host $host;`).

## Troubleshooting

| Symptom | Cause | Resolution |
|---|---|---|
| No video from capture card | Connected to a USB 2 port, or device paths do not match | Plug into a **USB 3 port**. Check `v4l2-ctl --list-devices` and `arecord -l`, then set `VIDEO_DEVICE` / `AUDIO_DEVICE` (and `devices` in `compose.yml` if needed) |
| Gamepad not detected or screen turns off | Opened over plain `http://`, or gamepad is asleep | Use HTTPS (see [HTTPS (Optional)](#https-optional)) and press a button on the gamepad to wake it. Check the `Secure` / `API` / `Events` readout in the status bar |
| Input shows `WS` instead of `UDP` | Host firewall/NAT blocks inbound ephemeral UDP ports, or `aiortc` failed to initialize | Allow UDP between client and host (LAN/Tailscale) and check `nxbt` container logs for `aiortc` messages. Input still works over WebSocket (`WS`) as a fallback |
| Audio drifts slightly from video | **Disable A/V sync (low latency)** is on by default | Turn off **Settings → Latency & stutter → Disable A/V sync (low latency)** if you prefer lip-sync over lower display delay |
| Tilt motion toggle is disabled or does not respond | Opened over plain `http://`, browser lacks `DeviceMotionEvent`, or iOS motion permission was denied | Use HTTPS, allow motion sensor permission when prompted, and on iOS turn on Orientation Lock in Control Center |
| Switch does not see controller or dropped registration | First setup, controller type changed, holding `−` or `+` (Search for Controllers), or adapter too far | Keep the Bluetooth adapter within a few meters of the Switch. Open **Change Grip/Order** on the Switch and run **Settings → Controller → Re-pair** (or `PAIR=1 docker compose up -d`), then press **L+R** (**SL+SR** for Joy-Con) |
| "Update Controllers" stalls at 0% | Emulated controllers cannot accept Nintendo firmware updates | **Do not run "Update Controllers"** on the Switch. Stop the bridge (`docker compose stop nxbt`) to cancel |
| Video pauses for 1–3 seconds after changing quality or low-latency encoding | Changing encoder settings restarts `ffmpeg` and reconnects WebRTC | Expected behavior. If frames stall for more than 3 seconds at any time, the player automatically reconnects WebRTC |
| No rumble on iPad | WebKit does not implement `vibrationActuator` on iOS/iPadOS | **Visual rumble feedback** activates automatically on devices without hardware rumble; verify it is enabled under Settings → Display & language |
| `nxbt check` fails while stack is running | Bluetooth adapter and capture card require exclusive access | Run `docker compose down` before `docker compose run --rm nxbt check` |
| Other Bluetooth devices on the Linux host disconnect | `nxbt` runs its own `bluetoothd` and claims `hci0` exclusively | Expected behavior; use a dedicated host or Bluetooth adapter |

Important caveats:

- **Do not run "Update Controllers"** on the Switch while this controller is connected.
- **Avoid holding `−` or `+` (Search for Controllers)**, as the Switch may drop the controller registration (recover via **Settings → Controller → Re-pair** or `PAIR=1`).
- HDCP-protected game screens have not been verified, and motion axis orientation/sensitivity are still being tuned on hardware.

## Security Notice

> [!WARNING]
> **No authentication by default.** `switch2-remote` has no login or password, and the access token only works once you turn it on (below). Anyone who can reach port `8080` (or its proxied URL) can watch your Switch screen, send controller inputs, change video quality, and trigger Bluetooth re-pairing.
>
> Use this only inside a trusted **LAN** or private **Tailscale** network. Do not expose port `8080` directly to the public internet. If you expose it through a reverse proxy, enforce authentication on the proxy and bind the bridge with `HOST=127.0.0.1`.

### Access Token (Optional)

With a token set, only devices that know it can watch and control. It is off by default.

1. Pick a hard-to-guess value and deploy with it (for example `openssl rand -hex 16`). Put `TOKEN=<token>` in `.env` to avoid typing it each time.

   ```bash
   TOKEN=<token> docker --context home compose up -d --build --remove-orphans
   ```

2. On each device, open the address once with the token appended: `http://<server-ip>:8080/?k=<token>`. The browser stores the token and removes it from the address bar, so afterwards the plain address or the home screen app works (open it once in the same browser before adding it to the home screen).
3. Without a token, or with a wrong one, the status line at the top left shows `Access token required`. After changing the token, open the new address once on each device.

The token travels in the address, so on plain `http://` other devices on the same network can read it. Use HTTPS when connecting from outside your network. The token guards `/ws` and `/whep` only; the static page still loads.

Note that the `nxbt` container runs with `network_mode: host` and `privileged: true` so it can access the host Bluetooth HCI socket directly.

## File Structure

```text
compose.yml               Docker Compose stack (nxbt, mediamtx, encoder)
encoder/
  Dockerfile              ffmpeg image bundling the quality-preset watcher
  run.sh                  Watches /config/quality and /config/lowlat, auto-detects capture format, runs VAAPI H.264 + Opus ffmpeg
nxbt/
  Dockerfile              Python 3.11 + NXBT install and patches (aiortc, 60 Hz reports, rumble/IMU pipes)
  entrypoint.sh           Starts dbus and bluetoothd, then runs check | pair | serve
  systemctl               bluetoothd restart shim (container has no systemd)
  check.sh                Environment check (Bluetooth, capture, VAAPI, Tailscale)
  pair_test.py            Standalone Pro Controller pairing test
  hd_rumble.py            Stateful Switch HD Rumble decoder (MissionControl port) and dual-rumble mapper
  server.py               Input/IMU bridge (aiortc UDP DataChannel + WS), sideways Joy-Con rotation, rumble relay, WHEP proxy
  web/
    index.html            PWA UI, seat bar, settings and help dialogs, on-screen controller layout
    app.js                WebRTC (WHEP & input DC), WebSocket, gamepad, rumble, motion, seat UX, stats overlay
    i18n.js               Korean/English UI translations
    keyboard.js           Keyboard input, shake and seat-cycling shortcuts, default key mapping
    touch.js              On-screen touch controller (including Shake button) and size/opacity controls
    manifest.webmanifest  PWA manifest
    icon*.png, icon.svg   App icons
```

## Trademarks

Nintendo Switch, Joy-Con, and Pro Controller are trademarks of Nintendo. This project is not affiliated with or endorsed by Nintendo.

## License

[MIT](LICENSE)
