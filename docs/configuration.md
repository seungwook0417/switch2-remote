# Configuration and remote access

[← README](../README.md) · **English** · [한국어](configuration.ko.md)

## Environment Variables

| Variable | Service | Default | Description |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 video capture device (also passed into the container) |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA audio capture device (`arecord -l`) |
| `VAAPI_DEVICE` | `encoder`, `wolf` | `/dev/dri/renderD128` | Intel VAAPI DRM render node for hardware H.264 encoding |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 capture pixel format: `auto` (probes `nv12` → `yuyv422` → `mjpeg` at 1080p60 and caches the result) or force `nv12`, `yuyv422`, or `mjpeg` |
| `HOST` | `nxbt` | `0.0.0.0` | Bridge bind address. Set to `127.0.0.1` when serving only through a local reverse proxy or Tailscale |
| `PORT` | `nxbt` | `8080` | Bridge port for the PWA, WebSocket (`/ws`), and WHEP proxy (`/whep`) |
| `TOKEN` | `nxbt` | (unset) | Access token. When set, only devices that send a matching `?k=<token>` can watch and control, and you can hand out [watch and seat links](#links-for-friends-watch--seat). See [Security Notice](#security-notice) |
| `ICE_URL` | `nxbt`, `mediamtx` | (unset) | One STUN or TURN server (`stun:`, `turn:`, or `turns:` address) for connecting from outside your home. Unset means direct connection only, as before. See [Access from outside your home](#access-from-outside-your-home) |
| `ICE_USERNAME`, `ICE_PASSWORD` | `nxbt`, `mediamtx` | (unset) | Username and password for a TURN server in `ICE_URL` |
| `PUBLIC_HOST` | `mediamtx` | (unset) | Public IP address or DNS name of your router, when you forward `8189/udp` to the host |
| `PAIR` | `nxbt` | (unset) | Set to `1` to ignore the saved Switch address and wait for pairing |
| `SLOTS` | `nxbt` | `4` | Maximum number of seats (one per Bluetooth adapter) |
| `COMPOSE_PROFILES` | Docker Compose | (unset) | Set to `moonlight` to also start `wolf` and `moonlight-bridge`. See [Connect with Moonlight](#connect-with-moonlight-optional) |

## Volumes and Ports

- **`bt` volume** (`/var/lib/bluetooth` in `nxbt`): Preserves the BlueZ Switch address cache for automatic reconnection and stores controller type/pairing state (`switch2-remote.json`).
- **`config` volume** (`/config` shared by `nxbt` and `encoder`): Stores the quality preset the encoder is running (`/config/quality`: `1080p60`, `1080p60-low`, `720p60`, `720p30`), the preset picked in settings (`/config/quality-user`, the ceiling for auto quality), the auto quality toggle (`/config/autoq`: `on` / `off`), low-latency encoding toggle (`/config/lowlat`: `on` / `off`), detected capture format cache (`/config/capture_format_detected`), and the [links for friends](#links-for-friends-watch--seat) (`/config/links`; it holds their tokens). When `/config/quality` or `/config/lowlat` changes, `encoder/run.sh` detects it and restarts `ffmpeg`.
- **Network ports**: `8080/tcp` (web UI, `/ws` signaling/fallback, `/whep` proxy), `8189/udp` (`mediamtx` WebRTC media), and OS-assigned ephemeral host UDP ports (`nxbt` `aiortc` DataChannel for input/rumble, host ICE candidates only unless `ICE_URL` is set). RTSP (`127.0.0.1:8554`), mediamtx WHEP (`127.0.0.1:8889`), the mediamtx API (`127.0.0.1:9997`), and encoder progress (`127.0.0.1:8990/udp`) stay on loopback; the last two feed **Settings → Diagnostics**. Allow UDP between client and host on your LAN or Tailscale firewall so input uses `UDP` instead of falling back to `WS`.

## Without an Intel GPU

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

- **Reverse proxy** (Caddy, nginx, etc.): Proxy HTTPS (including WebSocket upgrades on `/ws`) to `http://127.0.0.1:8080` and keep `8189/udp` (WebRTC media) and host UDP reachable for the `aiortc` input DataChannel (if UDP is blocked, input falls back to `/ws`). If accessible outside your LAN, require authentication at the proxy. The bridge refuses `/ws`, `/whep`, and `/ice` requests sent by pages from other sites (403 when the request `Origin` differs from `Host`), so the proxy must pass the original `Host` through or add `X-Forwarded-Host` (nginx: `proxy_set_header Host $host;`).

## Access from outside your home

By default the browser connects straight to the host's own addresses, so video and UDP input work on your LAN or over a VPN. There are three ways to play from elsewhere:

1. **Tailscale (recommended)**: Install Tailscale on the host and on each device, then follow [HTTPS](#https-optional). No port forwarding and nothing below is needed.
2. **Port forwarding**: Works when your router has a public IP address (not behind carrier-grade NAT).
   - Serve the page over HTTPS through a reverse proxy ([HTTPS](#https-optional)) and set an [access token](#access-token-optional).
   - Forward `8189/udp` on the router to the host and set `PUBLIC_HOST` to the router's public IP address or DNS name. This carries video and audio.
   - Optionally set `ICE_URL` to a STUN server (for example `ICE_URL=stun:stun.l.google.com:19302`) so input can also use UDP. Without it, or when the phone's network blocks it, input falls back to the WebSocket and still works.
3. **TURN relay**: For networks where the above fails (carrier-grade NAT, strict firewalls). All traffic passes through the relay, so run it close to home. Example with [coturn](https://github.com/coturn/coturn) on a machine with a public address, with `3478` (UDP and TCP) and `49160-49200/udp` open:

   ```sh
   docker run -d --network host coturn/coturn -n --lt-cred-mech --fingerprint \
     --realm=<turn-host> --user=<user>:<password> --external-ip=<public-ip> \
     --min-port=49160 --max-port=49200
   ```

   Then put this in `.env` and deploy again. The page still needs HTTPS and an access token as in route 2.

   ```sh
   ICE_URL=turn:<turn-host>:3478
   ICE_USERNAME=<user>
   ICE_PASSWORD=<password>
   ```

The same `ICE_URL` is used by the browser, by `mediamtx` (video), and by the bridge (input). The browser receives it, including the TURN password, from `/ice`, which answers only requests that pass the access token and Origin checks. Set `TOKEN` whenever you set a TURN password: without a token, anyone who can open the page can read it.

Cloudflare Realtime TURN is not supported: its credentials expire and must be issued again through an API, while `ICE_URL` holds one fixed credential that `mediamtx` reads only at start.

## Connect with Moonlight (Optional)

You can also play from the [Moonlight](https://moonlight-stream.org) app (Windows, macOS, Linux, Android, iOS, Apple TV, Steam Deck) instead of the browser. It is off by default and the browser keeps working next to it.

<img src="images/wiki/fig-moonlight.svg" alt="Four steps to connect with Moonlight, and the path from the Moonlight app through wolf, moonlight-bridge and nxbt to the Switch 2" width="100%">

Two more services start with the compose profile `moonlight`:

| Service | Role |
|---|---|
| `wolf` | [Wolf](https://github.com/games-on-whales/wolf), the Moonlight host. It reads the encoder's RTSP stream, encodes it again for each Moonlight session, and creates a virtual gamepad on the host for each Moonlight controller |
| `moonlight-bridge` | Reads those virtual gamepads and sends them to `nxbt` the same way a browser does. Rumble from the Switch goes back to the gamepad |

### Turn it on

1. Check that the host has `/dev/uinput` and `/dev/uhid` (`sudo modprobe uinput uhid` if not). Like the encoder, `wolf` needs the Intel GPU (`VAAPI_DEVICE`).
2. Add `COMPOSE_PROFILES=moonlight` to `.env` next to the compose file, then start as usual: `docker compose up -d` (add `--build` when you build from source). Without that line, nothing changes.
3. In Moonlight, add the host. On the same LAN it shows up by itself as **Switch 2**; otherwise type the host's LAN or Tailscale address. Moonlight shows a 4-digit PIN.
4. In the web app open **Settings → Moonlight Pairing**. The request appears there within a few seconds. Enter the PIN and press **Pair**.
5. Start the app **Switch 2** in Moonlight.

**Settings → Moonlight Pairing** also lists the paired devices and can unpair one. Only an admin sees it (everyone when `TOKEN` is unset).

### Ports

| Port | Use |
|---|---|
| `47984/tcp`, `47989/tcp` | Pairing and app list (HTTPS, HTTP) |
| `48010/tcp` | Session setup (RTSP) |
| `47999/udp` | Control and input |
| `48100/udp`, `48200/udp` | Video, audio |

> [!WARNING]
> Use Moonlight on your LAN or over Tailscale only. Do not forward these ports on your router. `wolf` listens on every interface of the host. `TOKEN` and the watch and seat links do not apply to Moonlight: a paired device can watch and play until you unpair it.

### What is different from the browser

| | Browser | Moonlight |
|---|---|---|
| Access | Address, optional `TOKEN`, watch and seat links | PIN pairing per device. No watch-only mode |
| Input | Gamepad, on-screen controller, keyboard | Gamepads only. Moonlight's own on-screen controls work as a gamepad; keyboard and mouse are not sent to the Switch |
| Buttons | By position, with remapping | By position (bottom button → B), no remapping. Capture only if the gamepad shows up as a Nintendo type |
| Rumble | HD rumble on phones and gamepads that support it | Two-motor rumble (low and high band strength) |
| Motion | Phone or tablet tilt | Gyro of a gamepad that Moonlight reports with motion sensors, such as a DualSense. Experimental: the axes are not yet checked with a real controller |
| Seats | You pick the seat | Each controller takes the first free seat, up to the number of Bluetooth adapters. When every seat is taken it shares one |
| Video | The quality preset in Settings | Resolution, frame rate and bitrate from Moonlight's settings. H.264 is tested; HEVC and AV1 depend on the GPU and are not tested. The picture is encoded a second time by `wolf`, so the preset in Settings is still the upper limit |
| Wake, pairing with the Switch, settings | In the page | Still in the page |

`wolf` keeps its certificate and paired devices in the `wolf` volume and opens its API socket at `/config/wolf.sock` for the pairing screen. To start over, remove the volume: `docker compose down` and `docker volume rm <project>_wolf`.

## Security Notice

> [!WARNING]
> **No authentication by default.** `switch2-remote` has no login or password, and the access token only works once you turn it on (below). Anyone who can reach port `8080` (or its proxied URL) can watch your Switch screen, send controller inputs, change video quality, and trigger Bluetooth re-pairing.
>
> Use this only inside a trusted **LAN** or private **Tailscale** network. Do not expose port `8080` directly to the public internet. If you expose it through a reverse proxy, enforce authentication on the proxy and bind the bridge with `HOST=127.0.0.1`.

### Access Token (Optional)

With a token set, only devices that know it can watch and control. It is off by default.

1. Pick a hard-to-guess value and deploy with it (for example `openssl rand -hex 16`). Put `TOKEN=<token>` in `.env` to avoid typing it each time.

   ```bash
   TOKEN=<token> docker compose up -d --build --remove-orphans
   ```

2. On each device, open the address once with the token appended: `http://<server-ip>:8080/?k=<token>`. The browser stores the token and removes it from the address bar, so afterwards the plain address or the home screen app works (open it once in the same browser before adding it to the home screen).
3. Without a token, or with a wrong one, the status line at the top left shows `Access token required`. After changing the token, open the new address once on each device.

The token travels in the address, so on plain `http://` other devices on the same network can read it. Use HTTPS when connecting from outside your network. The token guards `/ws`, `/whep`, `/ice`, and `/diag` only; the static page still loads.

### Links for Friends (Watch / Seat)

The token above gives full control: input on every seat, settings, pairing. To let a friend in without that, create a link with a narrower role under **Settings → Share Links**. This is available only when `TOKEN` is set. Without `TOKEN` everyone who can reach the page is an admin, as before, and there are no links.

| Link | Can do | Cannot do |
|---|---|---|
| **Watch** | Video and sound | Send any input, take a seat, change settings |
| **Play Seat N** | Video and sound, input on seat N only | Input on other seats, change settings |

- Only someone who opened the page with `TOKEN` (the admin) can create, copy, and delete links. Each link gets its own random token: `http://<server-ip>:8080/?k=<link token>`.
- The server enforces the role, not just the page: input over WebSocket and DataChannel, quality, low-latency encoding, auto quality, controller type, re-pairing, reconnect, wake, and `/diag` are refused for link users. Their screen hides what they cannot use.
- Deleting a link disconnects everyone who came in through it (input and video) and the link stops working. Links are stored in `/config/links` and survive restarts. Up to 32 links.
- A link is stored in the friend's browser like the admin token. Do not open a link in the browser you use as admin: it replaces the stored admin token, and you would have to open your admin address again.
- A player on a seat link counts for [auto quality](usage.md#settings-panel) like any viewer. A watch link does not: a spectator's bad connection never lowers the quality for the people playing.
- One link carries up to 16 video sessions at a time; opening more closes the oldest.

Note that the `nxbt` container runs with `network_mode: host` and `privileged: true` so it can access the host Bluetooth HCI socket directly.
