# switch2-remote

Play a Nintendo Switch 2 from a browser on your phone, tablet, or PC. A small Linux box next to the dock streams the HDMI picture over WebRTC and acts as a Bluetooth controller. Self-hosted, with nothing to install on the Switch or on the device you play from.

<p align="center"><img src="docs/images/wiki/hero.svg" alt="switch2-remote: a Switch 2 streamed to a browser" width="820"></p>

**English** · [한국어](README.ko.md)

[![release](https://img.shields.io/github/v/release/seungwook0417/switch2-remote)](https://github.com/seungwook0417/switch2-remote/releases/latest) [![test](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml/badge.svg)](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[Wiki](https://github.com/seungwook0417/switch2-remote/wiki)** · [Project site](https://seungwook0417.github.io/switch2-remote/) · [Installation](https://github.com/seungwook0417/switch2-remote/wiki/Installation) · [User Guide](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide) · [Docs](#documentation)

<p align="center"><img src="docs/images/play-phone-landscape.webp" alt="The Switch 2 HOME menu streamed to a phone browser in landscape, with the on-screen controller over the picture" width="820"></p>

**Recommended setup: iPad + DualSense.** A real controller is more comfortable than the on-screen one.

1. Hold **PS + Create** on the DualSense until the light bar flashes, then select it in **Settings → Bluetooth** on the iPad (iPadOS 14.5 or later).
2. Open the page in Safari over **HTTPS** (browsers need it for physical gamepads, see [Remote access](#remote-access)) and add it to the Home Screen.
3. Press any button on the DualSense. It is picked up automatically and the on-screen controller hides.

HOME is **Create + Options**, and controller rumble does not work in iPad Safari. Button mapping and known limits are in [Usage](docs/usage.md#ipad--dualsense).

> **No custom firmware, no console modification.** It works with a stock Switch 2 on its official firmware: video comes from the HDMI output through a capture card, and input arrives as a regular Bluetooth controller. Nothing is installed on the Switch.

## Features

- **Controller over Bluetooth, no receiver**: emulates a Pro Controller or a sideways Joy-Con L/R with [NXBT](https://github.com/Brikwerk/nxbt). Up to 4 seats, one Bluetooth adapter each (experimental).
- **1080p60 video and audio over WebRTC**: Intel VAAPI H.264 and Opus, four quality presets, low-latency encoding, and a selectable receive buffer.
- **Any input**: physical gamepad, on-screen touch controller, or keyboard, with button remapping. Rumble and tilt control on phones.
- **Installable web app**: fullscreen PWA with Korean and English UI. Settings live in the browser.
- **Made for bad networks**: reconnects by itself, lowers quality by itself when packets are lost, and has a controller-only mode that receives no video.
- **Wake the Switch 2 from the page**: a Wake Switch button shows when the console sleeps. Needs a one-time [registration](#wake-the-switch-2).
- **Links for friends**: with an access token set, hand out a watch link or a single-seat link that cannot change settings. See [Links for Friends](docs/configuration.md#links-for-friends-watch--seat).
- **Play away from home**: works over Tailscale, or without it by forwarding a port or using a STUN/TURN server (`ICE_URL`, `PUBLIC_HOST`). See [Remote access](#remote-access).
- **Moonlight, if you prefer an app**: an optional compose profile adds a Moonlight host, so the native [Moonlight](https://moonlight-stream.org) clients connect with PIN pairing. See [Connect with Moonlight](docs/configuration.md#connect-with-moonlight-optional).
- **Stats and Diagnostics**: a stats overlay, plus a Diagnostics screen that checks every part of the setup and shows delay in ms.

## Screenshots

| Stats overlay | Settings | Phone (portrait) |
|---|---|---|
| <img src="docs/images/stats-overlay.webp" alt="Stats overlay at the top left showing resolution, frame rate, bitrate, delays, packet loss, and input round-trip time" width="320"> | <img src="docs/images/settings-home.webp" alt="Settings home in two columns: quality preset, stats overlay, controller only, and reconnect on the left, the list of sections with current values on the right" width="320"> | <img src="docs/images/play-phone-portrait.webp" alt="Phone in portrait: video at the top, status line and buttons below it, and the on-screen controller underneath" width="150"> |

More views (foldable, controller only, section screens) are on the [Wiki](https://github.com/seungwook0417/switch2-remote/wiki). The UI is shown in English; Korean is also available.

## What you need

| | Item | Notes |
|---|---|---|
| Required | Nintendo Switch 2 + dock | Docked (TV) mode, for HDMI output |
| Required | HDMI capture card | UVC device with 1080p60 output, on a **USB 3 port**. Tested: Genki ShadowCast 3 Pro |
| Required | Bluetooth adapter | Built-in or BlueZ-compatible USB dongle within a few meters of the Switch. The `nxbt` container takes the adapter over completely. Tested: Intel AX201 |
| Required | Linux host with Docker Compose | Always-on x86-64 machine next to the Switch (no arm64 image: encoding uses Intel VAAPI). Tested: Ubuntu, Intel i7-10700 |
| Recommended | Intel iGPU (VAAPI) | Hardware H.264 encoding. [Without an Intel GPU](docs/configuration.md#without-an-intel-gpu) |
| Recommended | HTTPS | Browsers need it for physical gamepads, screen wake lock, and tilt control. See [Remote access](#remote-access) |

No third-party controller adapter, HDMI dummy plug, or Moonlight/Sunshine is needed.

## Quick start

Prebuilt images are published to the GitHub Container Registry (x86-64), so there is nothing to clone or build.

1. Download the compose file into an empty folder.

   ```sh
   curl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.4.0/compose.image.yml
   ```

2. Check the environment (Bluetooth, capture card, VAAPI). Run this while the services are stopped, because it needs the same devices.

   ```sh
   docker compose run --rm nxbt check
   ```

   If your capture card is not `/dev/video0` and `hw:CARD=S3,DEV=0`, find it with `v4l2-ctl --list-devices` and `arecord -l`, then set `VIDEO_DEVICE` and `AUDIO_DEVICE` ([environment variables](docs/configuration.md#environment-variables)).

3. Start.

   ```sh
   docker compose up -d
   ```

4. Pair. On the Switch 2, open **System Settings → Controllers and Accessories → Change Grip/Order**. The first start waits for pairing as a Pro Controller; when it registers, press **A** to close the screen. Later restarts reconnect by themselves.

5. Open `http://<server-ip>:8080` in a browser and press **Start**. Add the page to your home screen to launch it like a fullscreen app.

To pair again later, use **Settings → Controller → Re-pair** in the web UI, or run `PAIR=1 docker compose up -d` once. To update, download the compose file of the new version and run `docker compose up -d` again; the image tag is pinned to the release (`0.4.0`).


### Build from source

To change the code or build the images yourself, clone the repository and use its `compose.yml`, which builds locally:

```sh
git clone https://github.com/seungwook0417/switch2-remote.git
cd switch2-remote
docker compose up -d --build --remove-orphans
```

## Documentation

The step-by-step guides are on the [Wiki](https://github.com/seungwook0417/switch2-remote/wiki) ([Installation](https://github.com/seungwook0417/switch2-remote/wiki/Installation), [User Guide](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide)). The reference pages live in this repository:

- [Usage](docs/usage.md): controls, every setting, keyboard mapping, button remapping, controller types, multiple players, rumble, motion
- [Configuration](docs/configuration.md): environment variables, volumes, ports, HTTPS, access from outside your home, connecting with Moonlight, access token, links for friends, encoding without an Intel GPU
- [Troubleshooting](docs/troubleshooting.md) and [Measuring latency](docs/latency.md)
- [Architecture](docs/architecture.md): services, NXBT patches, file layout

The gear button opens settings. The first screen holds what you change most (quality preset, auto quality, stats overlay, controller only, reconnect now). **Diagnostics** shows the capture device, Bluetooth adapter, Switch connection, encoder, video stream, input path, and access method on one screen, each marked OK, Check, or Fail.

## Wake the Switch 2

When the Switch 2 is asleep, the page shows a **Wake Switch** button in the middle of the screen. Press it, and the server turns the console on and reconnects the controller, so you do not have to walk to the console.

**How it works.** A Switch 2 wakes on a Bluetooth LE signal from a controller registered on it. This project emulates a Switch 1 controller, which cannot send that signal. So the server records the wake signal of one of your own Switch 2 controllers once, and repeats it for 2 seconds each time you press **Wake Switch**.

**What you need**

- One Switch 2 controller that is registered on the console you want to wake (Joy-Con 2 or Switch 2 Pro Controller)
- A Bluetooth adapter on the server with extended advertising (Bluetooth 5.0 or later)
- A Switch 2. The first Nintendo Switch does not wake this way

**Register once**

<img src="docs/images/wake-help.webp" alt="The in-page help for Register Switch Wake: what you need, a drawing of the three steps (console asleep, press Register Switch Wake, press the HOME Button within 30 seconds), and what to do when it does not work" width="300" align="right">

1. Put the Switch 2 to sleep.
2. On the page, open **Settings → Controller** and press **Register Switch Wake**. The **!** button next to it shows these steps with a drawing.
3. Within 30 seconds, press the HOME Button on that controller. The console turns on, and the row changes from **Not registered** to **Registered**.

The signal is saved in the `/config` volume, so it survives restarts and works from every device that opens the page. To use a different controller, register again.

**Use it**

The **Wake Switch** button shows whenever a seat has a saved Switch address but is not connected. Press it. The console turns on, the server reconnects the controller, and the button disappears. If the page says it is not connected yet, press the button again.

**Limits**

- If the real controller you registered is on and connected at the same moment, the two can conflict. Wake the console while that controller is idle.
- The server cannot tell sleep from other reasons a seat is disconnected (console powered off, out of range, pairing removed on the console). The button shows in all of those cases, and waking only works from sleep.
- After the console wakes, the controller usually connects within 10 seconds. For 60 seconds after a wake the server tries again as soon as a reconnect attempt fails.
- The controller's address is never shown on the page, in logs, or in Diagnostics.

If registration finds no signal or the button does nothing, see [Troubleshooting](docs/troubleshooting.md).

<br clear="right">

## Remote access

Over plain `http://` on your LAN, video, the on-screen controller, and the keyboard work. Physical gamepads, screen wake lock, and tilt control need HTTPS. With [Tailscale](https://tailscale.com) on the host, one command gives you HTTPS at `https://<host>.<tailnet>.ts.net` from anywhere in your tailnet:

```sh
sudo tailscale serve --bg http://127.0.0.1:8080
```

> [!WARNING]
> There is no login by default. Anyone who can reach port `8080` can watch the screen and send inputs. Keep it on a trusted LAN or a private tailnet, and do not expose the port to the internet. An optional [access token](docs/configuration.md#access-token-optional) limits access to devices that know it.

Reverse proxy setup and the full security notes are in [Configuration](docs/configuration.md#https-optional). Without Tailscale, set `ICE_URL` (a STUN or TURN server) and `PUBLIC_HOST` as described in [Access from outside your home](docs/configuration.md#access-from-outside-your-home).

### Connect with Moonlight

The [Moonlight](https://moonlight-stream.org) apps can connect too. It is optional and the browser keeps working next to it.

1. Add `COMPOSE_PROFILES=moonlight` to `.env` and run `docker compose up -d`. This starts a Moonlight host ([Wolf](https://github.com/games-on-whales/wolf)) and an input bridge.
2. Add the host in Moonlight. It shows a 4-digit PIN.
3. Enter the PIN in the web app under **Settings → Moonlight Pairing**, then start the app **Switch 2**.

Use it on your LAN or over Tailscale only, and do not forward its ports (`47984`, `47989`, `48010/tcp`; `47999`, `48100`, `48200/udp`) on your router. Compared with the browser, HD rumble becomes two-motor rumble, there is no touch controller of ours, and devices pair with a PIN instead of opening a link. Details are in [Connect with Moonlight](docs/configuration.md#connect-with-moonlight-optional).

## Latency

Measured on our own setup (1080p60, low-latency encoding on, receive buffer 20 ms, server on wired Ethernet). These are the on-screen values of **Settings → Diagnostics**: they cover the path from the server to the decoded frame and leave out capture, encoding, and the display. Glass-to-glass delay has not been measured yet.

| Client | Network | Video delay | Input delay | Glass-to-glass |
|---|---|---|---|---|
| Desktop Chrome, Windows PC, wired | LAN | about 10 ms (buffer 10 + decode <1 + network <1) | about 1 ms | not measured |
| Desktop Chrome, Windows PC, wired | Tailscale, direct connection on the same LAN | about 11 ms (buffer 10 + decode <1 + network 1) | about 1 ms | not measured |

Video is a 20-second average while only receiving video. Input is half the median of 20 pings over the WebSocket path, to the server only (Bluetooth to the Switch adds about 8–16 ms). Your numbers depend on your network and device: read them under **Settings → Diagnostics**, and see [Measuring latency](docs/latency.md) for what they mean and how to measure glass-to-glass delay with a phone's slow-motion camera.

## Troubleshooting

- **Not sure what is wrong**: open **Settings → Diagnostics**. Each failing line shows a one-line fix, and **Copy Diagnostics** gives you text for a bug report.
- **No picture**: plug the capture card into a USB 3 port and check `VIDEO_DEVICE` / `AUDIO_DEVICE`.
- **Gamepad not detected**: open the page over HTTPS and press a button on the gamepad to wake it.
- **Switch does not see the controller**: open **Change Grip/Order** on the Switch, then **Settings → Controller → Re-pair**.
- **Do not run "Update Controllers"** on the Switch while this controller is connected. It stalls at 0%.

More cases are in [Troubleshooting](docs/troubleshooting.md).

## How it works

```mermaid
flowchart LR
    SW["Switch 2 (Dock)"] -->|HDMI| CAP["Capture Card"]
    CAP -->|USB| ENC["encoder (ffmpeg VAAPI)"]
    ENC -->|RTSP| MTX["mediamtx (WHEP)"]
    MTX -->|WebRTC| BROWSER["Browser (PWA)"]

    BROWSER -->|WebRTC DC (UDP) / WS| NXBT["nxbt Bridge"]
    NXBT -->|Bluetooth| SW
```

Three containers run from one `compose.yml`: `encoder` (ffmpeg capture and encode), `mediamtx` (WebRTC video), and `nxbt` (web app, input bridge, Bluetooth controller). Details are in [Architecture](docs/architecture.md).

## License and credits

[MIT](LICENSE), except `nxbt/hd_rumble.py`, which is [GPL-2.0-only](nxbt/LICENSE-GPL-2.0.txt). Anything that ships that file, including the `nxbt` Docker image, is distributed under the GPL-2.0 terms. Release notes are in [CHANGELOG.md](CHANGELOG.md).

This project builds on:

- [NXBT](https://github.com/Brikwerk/nxbt) (MIT): Bluetooth controller emulation, installed and patched in `nxbt/Dockerfile`
- [MediaMTX](https://github.com/bluenviron/mediamtx) (MIT): WebRTC (WHEP) server
- [FFmpeg](https://ffmpeg.org) (LGPL/GPL), through the [linuxserver/ffmpeg](https://github.com/linuxserver/docker-ffmpeg) image: capture and encoding
- [aiortc](https://github.com/aiortc/aiortc) (BSD-3-Clause) and [aiohttp](https://github.com/aio-libs/aiohttp) (Apache-2.0): input DataChannel and web server
- [MissionControl](https://github.com/ndeadly/MissionControl) (GPL-2.0-only): `nxbt/hd_rumble.py` is a Python port of its HD Rumble decoder
- yuzu (GPL-2.0-or-later): the rumble frequency attenuation in `nxbt/hd_rumble.py` follows its SDL driver

Nintendo Switch, Joy-Con, and Pro Controller are trademarks of Nintendo. This project is not affiliated with, endorsed by, or sponsored by Nintendo.
