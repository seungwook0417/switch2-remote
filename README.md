# switch2-remote

**English** · [한국어](README.ko.md)

Self-hosted remote play for the Nintendo Switch 2 in a browser (PWA).
One Linux box captures the Switch's HDMI output and streams it over WebRTC, and **emulates a Pro Controller over Bluetooth** to send your input straight to the Switch 2. No extra controller receiver is needed.

```
[Switch 2 dock] ─HDMI→ [capture card] ─USB→ ┌────────────── Linux box (Docker) ──────────────┐
                                            │ encoder : ffmpeg VAAPI H.264 + Opus → RTSP      │
                                            │ mediamtx: RTSP → WebRTC (WHEP)                  │
[Switch 2] ←── Bluetooth (Pro Controller) ──│ nxbt    : input bridge + PWA + /whep proxy      │
                                            └──────────────────── :8080 ───────────────────────┘
                                                              │ http://server:8080  (optional: HTTPS proxy · Tailscale)
                                                              ▼
                                       Phone · tablet · PC browser (DualSense or on-screen controller)
```

## What you need

**Required**

| Item | Notes |
|---|---|
| Nintendo Switch 2 + dock | Docked (TV) mode, so the picture goes out over HDMI |
| HDMI capture card | USB Video Class (driverless on Linux) with MJPEG 1080p60 output. Plug it into a **USB 3 port**: on USB 2 it gives no picture. Tested: Genki ShadowCast 3 Pro |
| Bluetooth adapter | Built-in or a USB dongle that BlueZ supports. The container **takes over this adapter**, so other Bluetooth devices on it stop working. Keep it within a few meters of the Switch. Tested: Intel AX201; other chipsets untested |
| Linux machine with Docker | Always on, next to the Switch. Tested: Ubuntu, i7-10700 |

**Recommended**

| Item | Notes |
|---|---|
| Intel iGPU (VAAPI) | Hardware H.264 encoding, as configured. Without it, see [No Intel GPU](#no-intel-gpu) |
| Gamepad on the client | Any controller the browser sees (DualSense tested). Without one, use the on-screen controller |
| HTTPS | Needed for gamepads in the browser. Use Tailscale or a reverse proxy, see [HTTPS](#https-required-for-gamepads) |

**Not needed:** a third-party controller adapter (such as 8BitDo), an HDMI dummy plug, Moonlight or Sunshine.

## Services

| Service | Role |
|---|---|
| `nxbt` | Pro Controller emulation via [NXBT](https://github.com/Brikwerk/nxbt). An aiohttp server serves the PWA, the input WebSocket (`/ws`) and a WHEP proxy (`/whep`). Runs its own dbus and bluetoothd |
| `mediamtx` | Takes RTSP and serves WebRTC. Signaling listens on 127.0.0.1 only; media goes over UDP `:8189` |
| `encoder` | Capture card MJPEG 1080p60 + USB audio → Intel VAAPI H.264 (10 Mbps, no B-frames) + Opus |

### NXBT patches (Dockerfile)
- Installed with `--no-deps`, plus only what it needs, because its pinned dependencies break on Python 3.11
- The hardcoded 180-second discoverable timeout is set to unlimited (0)
- The 8 rumble bytes the Switch sends are kept in shared state instead of being dropped
- A `systemctl` shim fakes `systemctl restart bluetooth`, since the container has no systemd

## Install and deploy

```sh
# 1) Check the environment (Bluetooth · capture · VAAPI · optional Tailscale)
docker compose run --rm nxbt check

# 2) Deploy
docker compose up -d --build --remove-orphans
```

Open `http://<server IP>:8080` in a browser and press **Start** (turns on sound and goes full screen).
Add it to the home screen to open it full screen like an app (iPad: Safari Share → Add to Home Screen).

> Change the ALSA device (`hw:CARD=S3`) and `/dev/video0` in `encoder` to match your capture card (`arecord -l`, `v4l2-ctl --list-devices`).

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `0.0.0.0` | Bridge bind address. Use `127.0.0.1` when only a reverse proxy should reach it |
| `PORT` | `8080` | Bridge port |
| `PAIR` | (unset) | `1` ignores the saved Switch and waits for pairing |

Ports: `8080/tcp` (page, input, signaling), `8189/udp` (WebRTC media).

### HTTPS (required for gamepads)

Browsers allow the **Gamepad API and the screen wake lock only over HTTPS** (a secure context). On plain `http://IP:8080` only the video and the **on-screen controller** work. To use a gamepad, add HTTPS in one of these ways:

- **Reverse proxy** (Caddy, nginx, …) to `http://127.0.0.1:8080`. If you expose it to the internet, also forward `8189/udp`, and **put authentication on the proxy**: the bridge has none, so anyone with the address can control your Switch.
- **Tailscale (optional):** on the server run `sudo tailscale serve --bg http://127.0.0.1:8080`, then open `https://<server>.<tailnet>.ts.net`. Only your tailnet devices can reach it, and the certificate is automatic. If this is your only way in, set `HOST=127.0.0.1` to keep it off the LAN.

### No Intel GPU

Replace the video encoder in `encoder` with CPU encoding (untested; expect more CPU load and latency):

```
-vaapi_device /dev/dri/renderD128 -vf format=nv12,hwupload -c:v h264_vaapi ...
→ -c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -bf 0 -g 120 -b:v 8M -maxrate 8M
```

## Pairing

The first time, or after the Switch has dropped the controller:

1. Switch: System Settings → Controllers and Accessories → **Change Grip/Order**
2. Server: `PAIR=1 docker compose up -d`. It registers as a Pro Controller
3. Close the screen with A, then `docker compose up -d` (back to normal mode)

After that it reconnects on its own when restarted. No Bluetooth bond is kept, so it reconnects to the "Nintendo Switch" address in the BlueZ cache (the `bt` volume). If it stays disconnected for more than 45 seconds, the bridge restarts itself and tries again.

## Controls

- **Gamepad:** the browser's standard mapping, matched by position (bottom = B, right = A, left = Y, top = X).
  **− (Create) and + (Options) together** = HOME, because Android takes the PS button for itself.
- **On-screen controller:** shown on touch devices with no gamepad, hidden when a gamepad connects; the button at the top right switches it by hand.
  On a near-square screen (the inner screen of a Galaxy Fold) it sits in the empty space under the video; on a long screen it overlays the video, half transparent.
- Input is re-sent to the Switch at 120 Hz; after 0.3 seconds without input it returns to neutral, so a dropped connection can't leave a button held.

## Controller type

The selector at the top right switches between **Pro Controller**, **Joy-Con L (sideways)** and **Joy-Con R (sideways)**, for games that want one sideways Joy-Con per player (such as two players on one system in *Clubhouse Games: 51 Worldwide Classics*).

- Switching restarts the bridge and waits to be registered again: have **Change Grip/Order** or the game's controller screen open, then press **SL+SR** (the L+R buttons in the app).
- Input stays screen-relative: the right face button is A and pushing up is up; the bridge rotates it for the sideways Joy-Con. The D-pad drives the stick, L/ZL = SL, R/ZR = SR.
- One Bluetooth adapter emulates one controller. Two remote players need a second adapter (not supported yet).
- Switch back to Pro the same way, from a registration screen.

## Rumble

| Client | DualSense rumble | On-screen controller |
|---|---|---|
| Android Chrome (Fold, DeX) | Yes | Phone vibration (no strength control) |
| Chrome · Edge on PC, Safari on Mac | Yes | — |
| Safari on iPad | **No** (WebKit has not implemented `vibrationActuator` on iOS) | — |

The Switch's HD Rumble waveform is approximated by strength only (left = strong motor, right = weak motor).

## Caveats

- **Do not run "Update Controllers"** on the Switch. The emulated controller can't take firmware and stalls at 0%; stopping the bridge cancels it.
- **Holding − or + (Search for Controllers)** can make the Switch drop this controller. Recover with the pairing steps above.
- Screens under HDCP during games and real-world latency are not verified.
- Don't run `check` while the services are running: both need exclusive use of the Bluetooth adapter and the capture card.

## Files

```
compose.yml               the three services
nxbt/Dockerfile           NXBT install + patches
nxbt/entrypoint.sh        starts dbus and bluetoothd, then check | pair | serve
nxbt/systemctl            bluetoothd restart shim
nxbt/check.sh             environment check
nxbt/pair_test.py         standalone pairing test
nxbt/server.py            input bridge · rumble relay · static files · WHEP proxy
nxbt/web/                 PWA (index.html, app.js, touch.js, manifest, icons)
```

Nintendo Switch is a trademark of Nintendo. This project is not affiliated with or endorsed by Nintendo.
