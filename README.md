# switch2-remote

Play a Nintendo Switch 2 from a browser on your phone, tablet, or PC, or from the Moonlight app. A small Linux box next to the dock streams the HDMI picture and acts as a Bluetooth controller. Self-hosted, with nothing to install on the Switch, and nothing to install on the device you play from when you use the browser.

<p align="center"><img src="docs/images/wiki/hero.svg" alt="switch2-remote: a Switch 2 streamed to a browser" width="820"></p>

**English** · [한국어](README.ko.md)

[![release](https://img.shields.io/github/v/release/seungwook0417/switch2-remote)](https://github.com/seungwook0417/switch2-remote/releases/latest) [![test](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml/badge.svg)](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[How to use it: the step-by-step guide on the Wiki](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide)** · [Installation](https://seungwook0417.github.io/switch2-remote/install/) · [Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight) · [API](https://seungwook0417.github.io/switch2-remote/api/) · [Wiki home](https://github.com/seungwook0417/switch2-remote/wiki) · [Project site](https://seungwook0417.github.io/switch2-remote/) · [Docs](#documentation)

<p align="center"><a href="docs/media/demo.mp4"><img src="docs/images/demo.webp" alt="A 34-second demo: the Switch 2 HOME menu played in a browser, the settings with the keyboard map and Moonlight pairing, then the same Switch in the Moonlight app. Game art and the user icon are blurred." width="820"></a><br><sub>34-second demo, game art blurred. <a href="docs/media/demo.mp4">Watch it as a sharper MP4</a>.</sub></p>

## Why switch2-remote

<p align="center"><img src="docs/images/wiki/fig-why.svg" alt="One Switch 2 stays in its dock and several people play it, each on their own device: a phone in a browser, a PC in the Moonlight app, a tablet with a gamepad, and a friend who watches through a link. A Wake Switch button turns the sleeping console on." width="820"></p>

- **Friends without a Switch play along.** Each person joins from their own phone, tablet, PC, or TV, in a browser or in Moonlight. Hand out a [seat link or a watch link](docs/configuration.md#links-for-friends-watch--seat). Seats 1–4 need one Bluetooth adapter each ([multiple players](docs/usage.md#multiple-players-experimental), experimental).
- **Wake the sleeping Switch 2 from the page.** Press [Wake Switch](#wake-the-switch-2) and play, without walking to the console.
- **The Switch stays in its dock.** Play from another room, or away from home over [Tailscale](#remote-access). Nothing to carry or charge.
- **No mods.** A stock Switch 2 on official firmware. Nothing is installed on the console.
- **Just a browser, or the Moonlight app.** The browser needs no install and can be added to the home screen. In our one test on a LAN, Moonlight showed the picture about 55 ms earlier than the browser (median of 22 runs, relative comparison on one PC while `wolf` still re-encoded the video).
- **The controller and screen you already have.** DualSense, Xbox pad, keyboard, or touch, on a phone, tablet, monitor, or TV. HD rumble and phone tilt control work in the browser.
- **Self-hosted.** No cloud account and no relay server of ours: video goes from your box to your device.

A Switch is a handheld, but there is only one of it. Docked at home, it can be played from any room, by a friend in another city, on the screen and controller each person already has.

## Two ways to play

<p align="center"><img src="docs/images/wiki/fig-two-ways.svg" alt="Two ways to play: in a browser, with nothing to install, the touch controller, keyboard or a gamepad, HD rumble and links for friends; or in the Moonlight app, a native app made for a physical gamepad, paired with a PIN. Both reach the same Linux host, which talks to the Switch 2." width="820"></p>

| Play in a browser | Play in the Moonlight app |
|---|---|
| Open `http://<server-ip>:8080` and press **Start**. | Add the server in [Moonlight](https://moonlight-stream.org), enter its PIN under **Settings → Share links · Moonlight**, start **Switch 2**. |
| Good for: no install, phones (touch controller), keyboard, HD rumble, watch and seat links for friends. | Good for: a native app on a PC, TV, phone, or handheld, played with a physical gamepad. |
| Always on. | Off until you add one line to `.env` ([Play with Moonlight](#play-with-moonlight)). |

Both can be on at the same time, and both drive the same Switch 2. Step by step: [browser](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide#play-in-a-browser) · [Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight).

**Recommended setup: iPad + DualSense.** A real controller is more comfortable than the on-screen one.

1. Hold **PS + Create** on the DualSense until the light bar flashes, then select it in **Settings → Bluetooth** on the iPad (iPadOS 14.5 or later).
2. Open the page in Safari over **HTTPS** (browsers need it for physical gamepads, see [Remote access](#remote-access)) and add it to the Home Screen.
3. Press any button on the DualSense. It is picked up automatically and the on-screen controller hides.

HOME is **Create + Options**, and controller rumble does not work in iPad Safari. Button mapping and known limits are in [Usage](docs/usage.md#ipad--dualsense).

> **No custom firmware, no console modification.** It works with a stock Switch 2 on its official firmware: video comes from the HDMI output through a capture card, and input arrives as a regular Bluetooth controller. Nothing is installed on the Switch.

## Features

- **Controller over Bluetooth, no receiver**: emulates a Pro Controller or a sideways Joy-Con L/R with [NXBT](https://github.com/Brikwerk/nxbt). Up to 4 seats by default, one Bluetooth adapter each (experimental).
- **1080p60 video and audio over WebRTC**: H.264 (Intel/AMD VAAPI, NVIDIA NVENC, or x264 on the CPU, picked automatically) and Opus, five quality presets, low-latency encoding, and a selectable receive buffer.
- **Any input**: physical gamepad, on-screen touch controller, or keyboard, with button remapping. Rumble and tilt control on phones.
- **Several gamepads**: gamepads take 1P, 2P, 3P in the order they connect and keep their seat. Only the gamepad on a seat gets its rumble, so you feel your turn, and two gamepads can play for 3 or 4 people: each moves to its seat when the turn comes. In Chrome and Edge, a gamepad button also starts play from the start screen. See [Multiple players](docs/usage.md#multiple-players-experimental).
- **Installable web app**: fullscreen PWA with Korean and English UI. Settings live in the browser.
- **Made for bad networks**: reconnects by itself, lowers quality by itself when packets are lost (with a GPU encoder, only on the device that loses them), and has a controller-only mode that receives no video.
- **Wake the Switch 2 from the page**: a Wake Switch button shows when the console sleeps. Needs a one-time [registration](#wake-the-switch-2).
- **Links for friends**: with an access token set, hand out a watch link or a single-seat link that cannot change settings or press the HOME and Capture Buttons. See [Links for Friends](docs/configuration.md#links-for-friends-watch--seat).
- **Play away from home**: works over Tailscale, or without it by forwarding a port or using a STUN/TURN server (`ICE_URL`, `PUBLIC_HOST`). See [Remote access](#remote-access).
- **Moonlight, if you prefer an app**: one line in `.env` adds a Moonlight host next to the browser, and the native [Moonlight](https://moonlight-stream.org) apps connect with PIN pairing. See [Play with Moonlight](#play-with-moonlight).
- **Stats and Diagnostics**: a stats overlay, plus a Diagnostics screen that checks every part of the setup and shows delay in ms.

## Screenshots

| Stats overlay | Settings | Phone (portrait) |
|---|---|---|
| <img src="docs/images/stats-overlay.webp" alt="Stats overlay at the top left showing resolution, frame rate, bitrate, delays, packet loss, and input round-trip time" width="320"> | <img src="docs/images/settings-home.webp" alt="Settings first screen in two columns: quality, auto quality, video off, and reconnect on the left, four groups on the right" width="320"> | <img src="docs/images/play-phone-portrait.webp" alt="Phone in portrait: video at the top, status line and buttons below it, and the on-screen controller underneath" width="150"> |

More views (foldable, controller only, settings group screens) are on the [Wiki](https://github.com/seungwook0417/switch2-remote/wiki). The UI is shown in English; Korean is also available.

## What you need

| | Item | Notes |
|---|---|---|
| Required | Nintendo Switch 2 + dock | Docked (TV) mode, for HDMI output |
| Required | HDMI capture card | UVC device with 1080p60 output, on a **USB 3 port**. Tested: Genki ShadowCast 3 Pro |
| Required | Bluetooth adapter | Built-in or BlueZ-compatible USB dongle within a few meters of the Switch. The `nxbt` container takes the adapter over completely. Tested: Intel AX201 |
| Required | Linux host with Docker Compose and `git` | Always-on x86-64 or arm64 machine next to the Switch (arm64 is untested on real hardware and has no Moonlight). Tested: Ubuntu, Intel i7-10700 |
| Recommended | GPU with H.264 encoding | Intel iGPU (tested), AMD, or NVIDIA. Without one the CPU encodes (x264). [Video encoder](docs/configuration.md#video-encoder) |
| Recommended | HTTPS | Browsers need it for physical gamepads, screen wake lock, and tilt control. See [Remote access](#remote-access) |

No third-party controller adapter, HDMI dummy plug, or gaming PC running Sunshine is needed. Moonlight is optional: its host runs in the same compose stack.

## Quick start

Prebuilt images are published to the GitHub Container Registry (x86-64 and arm64), so there is nothing to clone. Only the `encoder` image is built on your host, by the same command, the first time you start: its ffmpeg may not be passed on by others, so Docker gets it from [LinuxServer](https://github.com/linuxserver/docker-ffmpeg). This needs `git` on the host (`git --version`).

1. **Download two files** into an empty folder: the compose file and the settings file.

   ```sh
   curl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.8.1/compose.image.yml -o .env https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.8.1/.env.example
   ```

2. **Edit `.env`** if you need to. Every line is commented out and explained, so the defaults work as they are. The usual changes:
   - the capture card, if it is not `/dev/video0` and `hw:CARD=S3,DEV=0` (find it with `v4l2-ctl --list-devices` and `arecord -l`)
   - `TOKEN`, when anyone else can reach the server
   - `COMPOSE_PROFILES=moonlight`, to also [play with Moonlight](#play-with-moonlight)

3. **Start.**

   ```sh
   docker compose up -d
   ```

Then, the first time only:

- **Pair.** On the Switch 2, open **System Settings → Controllers and Accessories → Change Grip/Order**. The first start waits for pairing as a Pro Controller; when it registers, press **A** to close the screen. Later restarts reconnect by themselves.
- **Open** `http://<server-ip>:8080` in a browser and press **Start**. Add the page to your home screen to launch it like a fullscreen app.

If something does not start, stop the services and run the built-in check of Bluetooth, the capture card, and the GPU: `docker compose down && docker compose run --rm nxbt check`.

To pair again later, use **Settings → Switch connection → Re-pair** in the web UI, or run `PAIR=1 docker compose up -d` once. The image tags are pinned to the release (`0.8.1`), never `latest`. To update, download only the compose file of the new version (`curl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/<new tag>/compose.image.yml`) and run `docker compose up -d` again. Do not download `.env` again: that would overwrite your settings. The compose file needs Docker Compose 2.23.1 or newer (`docker compose version`).

Every step with pictures: [Installation guide](https://seungwook0417.github.io/switch2-remote/install/).

### Build from source

To change the code or build the images yourself, clone the repository and use its `compose.yml`, which builds locally:

```sh
git clone https://github.com/seungwook0417/switch2-remote.git
cd switch2-remote
docker compose up -d --build --remove-orphans
```

## Documentation

The step-by-step [Installation guide](https://seungwook0417.github.io/switch2-remote/install/) and the [API reference](https://seungwook0417.github.io/switch2-remote/api/), for building your own page or app, are on the project site. The [User Guide](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide) and [Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight) are on the [Wiki](https://github.com/seungwook0417/switch2-remote/wiki). The reference pages live in this repository:

- [Usage](docs/usage.md): controls, every setting, keyboard mapping, button remapping, controller types, multiple players, rumble, motion
- [Configuration](docs/configuration.md) and [`.env.example`](.env.example): environment variables, volumes, ports, HTTPS, access from outside your home, connecting with Moonlight, access token, links for friends, the video encoder (Intel, AMD, NVIDIA, CPU)
- [Troubleshooting](docs/troubleshooting.md) and [Measuring latency](docs/latency.md)
- [Architecture](docs/architecture.md): services, NXBT patches, file layout

The gear button opens settings. The first screen holds what you change most (quality, auto quality, video off) and the language, and while a seat is lost it shows a button that reconnects it. The rest is in four groups: Seats & Switch connection, Controls, Video & sound, and Share links · Moonlight. **Diagnostics** shows the capture device, Bluetooth adapter, Switch connection, encoder, video stream, input path, and access method on one screen, each marked OK, Check, or Fail.

Every screen, step by step: [User Guide on the Wiki](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide).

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
2. On the page, open **Settings → Switch connection** and press **Register Switch Wake**. The **!** button next to it shows these steps with a drawing.
3. Within 30 seconds, press the HOME Button on that controller. The console turns on, and the row changes from **Not registered** to **Registered**.

The signal is saved in the `bt` volume, so it survives restarts and works from every device that opens the page. To use a different controller, register again.

**Use it**

The **Wake Switch** button shows whenever a seat has a saved Switch address but is not connected, unless the Switch refuses the connection or drops it at once. Press it. The console turns on, the server reconnects the controller, and the button disappears. If the page says it is not connected yet, press the button again.

**Limits**

- If the real controller you registered is on and connected at the same moment, the two can conflict. Wake the console while that controller is idle.
- The server cannot tell sleep from the console being powered off or out of range: the Switch gives no answer in all three. The button shows, but waking only works from sleep. When the Switch answers and refuses (for example, pairing removed on the console), the page asks you to re-pair instead.
- After the console wakes, the controller usually connects within 10 seconds. For 60 seconds after a wake the server tries again as soon as a reconnect attempt fails.
- The controller's address is never shown on the page, in logs, or in Diagnostics.

If registration finds no signal or the button does nothing, see [Troubleshooting](docs/troubleshooting.md). With pictures: [Wake the Switch 2 on the Wiki](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide#wake-the-switch-2).

<br clear="right">

## Remote access

Over plain `http://` on your LAN, video, the on-screen controller, and the keyboard work. Physical gamepads, screen wake lock, and tilt control need HTTPS. With [Tailscale](https://tailscale.com) on the host, one command gives you HTTPS at `https://<host>.<tailnet>.ts.net` from anywhere in your tailnet:

```sh
sudo tailscale serve --bg http://127.0.0.1:8080
```

> [!WARNING]
> There is no login by default. Anyone who can reach port `8080` can watch the screen and send inputs. Keep it on a trusted LAN or a private tailnet, and do not expose the port to the internet. An optional [access token](docs/configuration.md#access-token-optional) limits access to devices that know it.

Reverse proxy setup and the full security notes are in [Configuration](docs/configuration.md#https-optional). Without Tailscale, set `ICE_URL` (a STUN or TURN server) and `PUBLIC_HOST` as described in [Access from outside your home](docs/configuration.md#access-from-outside-your-home).

More on HTTPS and playing away from home: [Installation guide](https://seungwook0417.github.io/switch2-remote/install/#https).

## Play with Moonlight

The [Moonlight](https://moonlight-stream.org) apps can connect too. It is optional, and the browser keeps working next to it.

<p align="center"><img src="docs/images/wiki/fig-moonlight-pair.svg" alt="Add the server in the Moonlight app, which shows a 4-digit PIN. Type that PIN into the waiting request under Settings, Share links · Moonlight in the web app and press Pair. Then start the app Switch 2." width="820"></p>

1. **Turn it on.** Uncomment `COMPOSE_PROFILES=moonlight` in `.env` and run `docker compose up -d`. Set `TOKEN` too: without it, anyone who can open the web app can pair a device.
2. **Add the server in Moonlight.** On the same LAN it shows up as **Switch 2**; otherwise type the server's address. Moonlight shows a 4-digit PIN.
3. **Enter the PIN** in the web app under **Settings → Share links · Moonlight** and press **Pair**.
4. **Start the app Switch 2** in Moonlight and press a button on the gamepad. Controller 1 takes the first free seat, controller 2 the next, and each keeps its seat when it reconnects.

Use it on your LAN or over Tailscale only, and do not forward its ports on your router. Compared with the browser: rumble is two-motor instead of HD rumble, Moonlight's own overlay replaces our touch controller, and devices pair with a PIN instead of opening a link.

Step by step, with what you should see on each screen: [Moonlight on the Wiki](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight). Ports, seats, and limits: [Connect with Moonlight](docs/configuration.md#connect-with-moonlight-optional).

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
- **Switch does not see the controller**: open **Change Grip/Order** on the Switch, then **Settings → Switch connection → Re-pair**.
- **Do not run "Update Controllers"** on the Switch while this controller is connected. It stalls at 0%.

- **Moonlight does not find the server, or pairing does not finish**: see [If it does not work](docs/configuration.md#if-it-does-not-work).

More cases are in [Troubleshooting](docs/troubleshooting.md) and in the [FAQ on the Wiki](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide#faq).

## How it works

```mermaid
flowchart LR
    SW["Switch 2 (Dock)"] -->|HDMI| CAP["Capture Card"]
    CAP -->|USB| ENC["encoder (ffmpeg)"]
    ENC -->|RTSP| MTX["mediamtx (WHEP)"]
    MTX -->|WebRTC| BROWSER["Browser (PWA)"]

    BROWSER -->|WebRTC DC (UDP) / WS| NXBT["nxbt Bridge"]
    NXBT -->|Bluetooth| SW

    MTX -.->|RTSP| WOLF["wolf (optional)"]
    WOLF -.->|Moonlight| ML["Moonlight app"]
    ML -.->|gamepad| WOLF
    WOLF -.->|virtual gamepad| MLB["moonlight-bridge"]
    MLB -.->|WS| NXBT
```

Three containers run from one `compose.yml`: `encoder` (ffmpeg capture and encode), `mediamtx` (WebRTC video), and `nxbt` (web app, input bridge, Bluetooth controller). With `COMPOSE_PROFILES=moonlight`, two more start (dotted lines): `wolf` (Moonlight host) and `moonlight-bridge` (gamepad input to `nxbt`). Details are in [Architecture](docs/architecture.md).

## License and credits

[MIT](LICENSE), except `nxbt/hd_rumble.py`, which is [GPL-2.0-only](nxbt/LICENSE-GPL-2.0.txt). Anything that ships that file, including the `nxbt` Docker image, is distributed under the GPL-2.0 terms. Release notes are in [CHANGELOG.md](CHANGELOG.md). To report a bug or send a pull request, see [CONTRIBUTING.md](CONTRIBUTING.md).

This project builds on:

- [NXBT](https://github.com/Brikwerk/nxbt) (MIT): Bluetooth controller emulation, installed and patched in `nxbt/Dockerfile`
- [MediaMTX](https://github.com/bluenviron/mediamtx) (MIT): WebRTC (WHEP) server
- [FFmpeg](https://ffmpeg.org), through the [linuxserver/ffmpeg](https://github.com/linuxserver/docker-ffmpeg) image: capture and encoding. That build contains GPL parts and FDK-AAC (`--enable-nonfree`), so its binaries may not be redistributed. This project does not publish it: your host downloads it from LinuxServer
- [Wolf](https://github.com/games-on-whales/wolf) (MIT): the optional Moonlight host, run from its own image
- [aiortc](https://github.com/aiortc/aiortc) (BSD-3-Clause) and [aiohttp](https://github.com/aio-libs/aiohttp) (Apache-2.0): input DataChannel and web server
- [MissionControl](https://github.com/ndeadly/MissionControl) (GPL-2.0-only): `nxbt/hd_rumble.py` is a Python port of its HD Rumble decoder
- yuzu (GPL-2.0-or-later): the rumble frequency attenuation in `nxbt/hd_rumble.py` follows its SDL driver
- [AMD FidelityFX CAS](https://github.com/GPUOpen-Effects/FidelityFX-CAS) (MIT): the Sharpen filter in `nxbt/web/sharpen.js`

Licenses of everything inside the published images, and where to get the source code: [`nxbt`](nxbt/THIRD_PARTY_NOTICES.md), [`moonlight-bridge`](moonlight-bridge/THIRD_PARTY_NOTICES.md).

Nintendo Switch, Joy-Con, and Pro Controller are trademarks of Nintendo. This project is not affiliated with, endorsed by, or sponsored by Nintendo.
