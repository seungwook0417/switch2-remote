# Architecture and latency

[← README](../README.md) · **English** · [한국어](architecture.ko.md)

## How It Works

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

Three containers always run: `encoder`, `mediamtx`, and `nxbt`. With `COMPOSE_PROFILES=moonlight`, two more start (dotted lines): `wolf` and `moonlight-bridge`.

### Services

| Service | Role | Ports / Volumes |
|---|---|---|
| `encoder` | Captures 1080p60 video (`CAPTURE_FORMAT=auto`: `nv12` → `yuyv422` → `mjpeg`) and 48 kHz stereo USB audio, encodes H.264 with VAAPI, NVENC, or x264, whichever works first (no B-frames; optional CBR low-latency mode) + Opus (`128k`, low-delay, 10 ms frames) to RTSP. With a GPU encoder it sends all five quality presets at once (`switch`, `switch-1080p60-low`, `switch-720p60`, `switch-720p30`, `switch-540p30`), so a quality change needs no restart and auto quality works per device; otherwise it restarts `ffmpeg` when `/config/quality` changes. It always restarts when `/config/lowlat` changes, or when no new video frame comes out for 20 seconds | Loopback RTSP (`127.0.0.1:8554`), `config` volume |
| `mediamtx` | Receives RTSP and serves WebRTC (WHEP) with a `1200`-byte UDP payload limit (for Tailscale MTU 1280). Signaling listens on `127.0.0.1:8889` only and is proxied by `nxbt` at `/whep` | `127.0.0.1:8889`, `8189/udp` (WebRTC media) |
| `nxbt` | Emulates the controller via [NXBT](https://github.com/Brikwerk/nxbt) with its own `dbus` and `bluetoothd`, runs an `aiohttp` server for the PWA, `/ws` signaling/fallback bridge, and `/whep` proxy (opens the quality each device asks for, up to the picked one), and uses `aiortc` for WebRTC DataChannel (UDP) input and rumble relay. The rumble decoder (`hd_rumble.py`, GPL-2.0-only) runs as a separate program: `server.py` sends it reports and reads the values back over a pipe | `8080/tcp` (default), ephemeral host UDP ports (`aiortc` DataChannel), `bt`, `config`, and `wolf-api` volumes (the last holds Wolf's pairing API socket, empty without Moonlight) |
| `wolf` (profile `moonlight`) | [Wolf](https://github.com/games-on-whales/wolf) as the Moonlight host: reads the encoder's RTSP stream and sends its H.264 as it is when Moonlight asks for H.264 (for HEVC and AV1 it decodes and encodes again per session), and creates a virtual gamepad (uinput/uhid) per Moonlight controller. Its config is generated on first start from Wolf's defaults with one app, "Switch 2" | `47984`, `47989`, `48010/tcp`; `47999`, `48100`, `48200/udp`; `wolf` and `wolf-api` volumes |
| `moonlight-bridge` (profile `moonlight`) | Finds Wolf's virtual gamepads in `/dev/input`, gives each a seat by controller number, and sends their state to `nxbt` as a local `/ws` client (`{b,l,r,m,held,s,seq}`); plays `nxbt`'s rumble back as force feedback | No ports (host network, connects to `127.0.0.1:8080`), `bridge` volume (controller numbers), and the host's `/dev/input` |

> [!NOTE]
> `mediamtx` uses fixed port `8189/udp` for video/audio, while `nxbt` (`aiortc` with `network_mode: host` and host-only ICE candidates and no external STUN unless `ICE_URL` is set) binds OS-assigned ephemeral UDP ports for the input/rumble DataChannel. If a host firewall blocks inbound UDP to those ports, input falls back automatically to WebSocket (`/ws`).

### NXBT Container Patches

`nxbt/Dockerfile` builds on Python 3.11 and applies the following patches to NXBT:

- Installs NXBT with `--no-deps` plus only the runtime packages needed (including `aiohttp` and `aiortc`), avoiding pinned dependencies that fail on Python 3.11
- Changes the hardcoded 180-second discoverable timeout to unlimited (`0`)
- Sends idle input reports every 4 ticks (~16 ms, 60 Hz) instead of 132 ticks (~0.5 s) and fixes the vibration-enable (`0x48`) ACK byte (`0x82` → `0x80`) so the Switch delivers rumble reports reliably
- Streams 8-byte Switch rumble reports immediately over a non-blocking pipe (`rumble_pipe`) instead of polling shared state
- Injects 36-byte IMU data into `0x30` input reports over a non-blocking pipe (`imu_pipe`), fixes the `replace_subarray` length (`49` → `36`), adds the `0x41` IMU sensitivity ACK, and normalizes SPI IMU calibration offsets
- Keeps the error names of a failed reconnect in the controller state (`reconnect_errors`, without the address), so the server can tell a Switch that gives no answer from one that refuses
- Reads the player number from the pattern of the player lights (1P to 8P, also the mirrored lights of a sideways Joy-Con R) and keeps it in the controller state (`player`), so the page can show it when it is not the seat's own number
- Sends the `SL`/`SR` of a sideways Joy-Con as its own buttons (NXBT had the two Joy-Con swapped)
- Adds a `systemctl` shim to restart `bluetoothd` inside a container without systemd

## Latency

### Pipeline and Optimizations

| Path | Key settings / behavior | Notes |
|---|---|---|
| Capture & encode | `CAPTURE_FORMAT=auto` (`nv12` → `yuyv422` → `mjpeg`), **Low-latency encoding** (default on: CBR with a small VBV buffer; on VAAPI also `-async_depth 1`), Opus 10 ms frames | Prefers uncompressed 1080p60 when the capture card supports it; avoids B-frame and encoder queue buffering |
| Video transport | `mediamtx` WHEP over `8189/udp` with `MTX_UDPMAXPAYLOADSIZE=1200` | Fits within Tailscale's 1280-byte MTU to avoid UDP fragmentation |
| Client playback | **Keep sound and video in sync** (default off), **Receive buffer** (`jitterBufferTarget`: auto 20 ms on Wi-Fi, 40 ms on cellular, plus one round trip up to 120 ms in total while lost packets arrive late) | While it is off, splits audio SDP `msid` to a separate `<audio>` element so the browser skips lip-sync buffering. Measured on a tablet over Wi-Fi: display delay ~62 ms → ~34 ms, jitter buffer ~39 ms → ~10 ms |
| Input path | Event-driven keyboard/touch, 250 Hz gamepad polling, WebRTC DataChannel (UDP via `aiortc`, WS fallback), immediate bridge push to NXBT | Avoids TCP head-of-line blocking and bridge tick wait. Typical LAN/Tailscale Wi-Fi input RTT is a few ms to ~15 ms; Bluetooth HID adds ~8–16 ms |

### Measuring Latency

Enable **Settings → Video & sound → Stats overlay** to view live browser-side measurements updated every second:
- Line 1: resolution, FPS, bitrate, active decoder (`decoderImplementation`)
- Line 2: WebRTC RTT, jitter, jitter buffer delay, packet loss
- Line 3: decode time, processing delay, display delay (`requestVideoFrameCallback` `expectedDisplayTime - receiveTime`)
- Line 4: freezes, dropped frames, NACK and PLI counts, receive buffer target and network type (Wi-Fi / cellular)
- Line 5: input transport (`UDP` or `WS`), input RTT (ping/pong over active input channel), A/V sync (`Off` / `On`)
- Lines 6–7: p50/p95 of the last 60 seconds per segment (RTT, jitter, buffer, decode, input RTT) and frames dropped in that time; capture and encoding are not included. See [Measuring latency](latency.md#where-the-delay-comes-from-p50-and-p95-per-segment)

**Settings → Diagnostics** sums the main parts into one video delay line and one input delay line. What they mean, what they leave out, and how to measure glass-to-glass delay with a slow-motion camera are in [Measuring latency](latency.md).

Note that the overlay measures network, browser decode/display, and input RTT; it does not include capture card HDMI processing or Bluetooth HID latency.

## File Structure

```text
compose.yml               Docker Compose stack (nxbt, mediamtx, encoder; wolf and moonlight-bridge with the moonlight profile), builds locally
compose.image.yml         Same stack using the published images (kept in step by tests/test_compose.py)
encoder/
  Dockerfile              ffmpeg image bundling the quality-preset watcher
  run.sh                  Watches /config/quality and /config/lowlat, picks the encoder and capture format, runs H.264 + Opus ffmpeg
moonlight-bridge/
  Dockerfile              Debian with python3-evdev and python3-aiohttp
  bridge.py               Wolf virtual gamepads (evdev) to nxbt seat input, rumble back as force feedback
nxbt/
  Dockerfile              Python 3.11 + NXBT install and patches (aiortc, 60 Hz reports, rumble/IMU pipes)
  entrypoint.sh           Starts dbus and bluetoothd, then runs check | pair | serve
  systemctl               bluetoothd restart shim (container has no systemd)
  check.sh                Environment check (Bluetooth, capture, GPU, Tailscale)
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
