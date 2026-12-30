# Configuration and remote access

[← README](../README.md) · **English** · [한국어](configuration.ko.md)

## Environment Variables

Put these in a `.env` file next to the compose file. [`.env.example`](../.env.example) lists every one of them, commented out, with its default and an example: copy it to `.env` and uncomment what you need.

| Variable | Service | Default | Description |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 video capture device (also passed into the container) |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA audio capture device (`arecord -l`) |
| `ENCODER` | `encoder` | `auto` | H.264 encoder: `auto` (VAAPI → NVENC → x264, the first that works), or force `vaapi`, `nvenc`, or `x264`. See [Video Encoder](#video-encoder) |
| `LADDER` | `encoder` | `auto` | Encode all quality presets at once, so a quality change does not pause the video and auto quality works per device: `auto` (with VAAPI or NVENC), `on` (also with x264), `off`. See [Changing quality without a pause](#changing-quality-without-a-pause) |
| `VAAPI_DEVICE` | `encoder`, `wolf` | `/dev/dri/renderD128` | DRM render node for VAAPI encoding (Intel, AMD) |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 capture pixel format: `auto` (probes `nv12` → `yuyv422` → `mjpeg` at 1080p60 and caches the result) or force `nv12`, `yuyv422`, or `mjpeg` |
| `HOST` | `nxbt`, `moonlight-bridge` | `0.0.0.0` | Bridge bind address. Set to `127.0.0.1` when serving only through a local reverse proxy or Tailscale |
| `PORT` | `nxbt`, `moonlight-bridge` | `8080` | Bridge port for the PWA, WebSocket (`/ws`), and WHEP proxy (`/whep`) |
| `TOKEN` | `nxbt`, `moonlight-bridge` | (unset) | Access token. When set, only devices that send a matching `?k=<token>` can watch and control, and you can hand out [watch and seat links](#links-for-friends-watch--seat). See [Security Notice](#security-notice) |
| `ICE_URL` | `nxbt`, `mediamtx` | (unset) | One STUN or TURN server (`stun:`, `turn:`, or `turns:` address) for connecting from outside your home. Unset means direct connection only, as before. See [Access from outside your home](#access-from-outside-your-home) |
| `ICE_USERNAME`, `ICE_PASSWORD` | `nxbt`, `mediamtx` | (unset) | Username and password for a TURN server in `ICE_URL` |
| `PUBLIC_HOST` | `mediamtx` | (unset) | Public IP address or DNS name of your router, when you forward `8189/udp` to the host |
| `PAIR` | `nxbt` | (unset) | Set to `1` to ignore the saved Switch address and wait for pairing |
| `SLOTS` | `nxbt` | `4` | Maximum number of seats (one per Bluetooth adapter) |
| `TURN_FOLLOW` | `moonlight-bridge` | (on) | Set to `0` to stop an idle Moonlight gamepad from moving to its seat that rumbles. See [Seats](#4-seats) |
| `COMPOSE_PROFILES` | Docker Compose | (unset) | Set to `moonlight` to also start `wolf` and `moonlight-bridge`. See [Connect with Moonlight](#connect-with-moonlight-optional) |

## Volumes and Ports

- **`bt` volume** (`/var/lib/bluetooth` in `nxbt`): Preserves the BlueZ Switch address cache for automatic reconnection and stores controller type, pairing state, and the [Wake Switch](../README.md#wake-the-switch-2) signal (`switch2-remote.json`).
- **`config` volume** (`/config` shared by `nxbt` and `encoder`): Stores the quality preset the encoder is running (`/config/quality`: `1080p60`, `1080p60-low`, `720p60`, `720p30`, `540p30`; always the picked one when the encoder sends all presets at once), the preset picked in settings (`/config/quality-user`, the ceiling for auto quality), the auto quality toggle (`/config/autoq`: `on` / `off`), low-latency encoding toggle (`/config/lowlat`: `on` / `off`), detected capture format cache (`/config/capture_format_detected`), and the [links for friends](#links-for-friends-watch--seat) (`/config/links`; it holds their tokens). When `/config/quality` or `/config/lowlat` changes, `encoder/run.sh` detects it and restarts `ffmpeg` (not for a quality change when it sends all presets at once).
- **Network ports**: `8080/tcp` (web UI, `/ws` signaling/fallback, `/whep` proxy), `8189/udp` (`mediamtx` WebRTC media), and OS-assigned ephemeral host UDP ports (`nxbt` `aiortc` DataChannel for input/rumble, host ICE candidates only unless `ICE_URL` is set). RTSP (`127.0.0.1:8554`), mediamtx WHEP (`127.0.0.1:8889`), the mediamtx API (`127.0.0.1:9997`), and encoder progress (`127.0.0.1:8990/udp`) stay on loopback; the last two feed **Settings → Diagnostics**. Allow UDP between client and host on your LAN or Tailscale firewall so input uses `UDP` instead of falling back to `WS`.

## Video Encoder

The `encoder` service picks the H.264 encoder by itself when it starts. It encodes a short test picture with each candidate in this order and uses the first one that works:

1. **VAAPI**: Intel GPUs (`iHD` driver), then AMD GPUs (`radeonsi` driver)
2. **NVENC**: NVIDIA GPUs
3. **x264**: on the CPU, on any machine

The encoder log (`docker compose logs encoder`) and **Settings → Diagnostics** show which one is in use, for example `vaapi(iHD)` or `x264`. If `ffmpeg` then fails three times in a row right after starting, the candidates are tested again.

To force one, set `ENCODER` in `.env` to `vaapi`, `nvenc`, or `x264` (default `auto`). A forced encoder is used even when its test fails, so the log shows the real error.

The quality presets mean the same on every encoder: same resolution, frame rate, and bitrate. So do the rules of automatic quality. It works per device when the encoder sends all presets at once, which is the default with a GPU encoder ([below](#changing-quality-without-a-pause)). Low-latency encoding uses constant bitrate with a quarter-second buffer on every encoder. x264 always runs with `-preset veryfast -tune zerolatency`.

| Machine | What to do |
|---|---|
| Intel GPU | Nothing. This is the tested setup (UHD 630) |
| AMD GPU | Nothing: VAAPI with the `radeonsi` driver. **Not tested on real hardware** |
| NVIDIA GPU | Install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) on the host, then uncomment the `deploy:` block under `encoder` in the compose file (shown below). **Not tested on real hardware** |
| No GPU | Nothing: x264 on the CPU. 1080p60 needs a few fast cores; pick a 720p preset if the diagnostics show less than 60 fps. If the host has no `/dev/dri`, delete the `- /dev/dri` line under `encoder`, or the container does not start |
| arm64 (Raspberry Pi 5 and similar) | Nothing: the images are built for arm64 and encode with x264. Pick 720p30 or 720p60. The Moonlight profile is x86-64 only. **Not tested on real hardware** |

The NVIDIA block in the compose file:

```yaml
  encoder:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              capabilities: [gpu, video]
```

### Changing quality without a pause

With a GPU encoder (VAAPI or NVENC) the `encoder` service encodes all five quality presets at the same time and sends each to its own address in `mediamtx`. When the quality changes, by hand or by automatic quality, `ffmpeg` keeps running: the browser connects to the new quality first, waits for its first picture, and only then switches, so the picture does not freeze or go black. If the picture is already frozen, it closes the old connection first, so that a slow network is free for the new quality. The new quality shows about a second after the change.

- **Each device on its own:** [auto quality](usage.md#auto-quality) lowers only the device with the bad connection. The others keep their picture, and the encoder does no extra work for it.
- **Cost:** the GPU encodes about 2.8 times as many pixels as with one 1080p60 stream (two 1080p60 streams, 720p60, 720p30, and 540p30). With VAAPI each picture is uploaded to the GPU once and all five share it. On the tested Intel UHD 630 a 30-minute run of all five kept full speed (60 fps) next to the running service.
- **x264 (CPU, arm64):** five encodes are too much for a CPU, so only the current preset is encoded, every device gets the same quality, and a quality change restarts `ffmpeg` as before (a 1–3 second pause). `LADDER=on` turns it on anyway, for a fast CPU.
- **Turn it off:** `LADDER=off`. The encoder also falls back to one preset by itself when the test encode of all five fails at start (for example an NVIDIA driver that limits the number of encodes).
- **Moonlight** reads the 1080p60 stream, which no longer changes with the quality setting.
- Changing **Low-latency encoding** still restarts `ffmpeg`.

## HTTPS (Optional)

Browsers allow the **Gamepad API**, **Screen Wake Lock**, and **Device Motion** (`DeviceMotionEvent`) only over HTTPS (a secure context). Over plain `http://<server-ip>:8080`, video, keyboard input, and the on-screen controller work, but physical gamepads, screen wake lock, and tilt motion controls do not.

Choose one of the following to add HTTPS:

- **Tailscale**: Run the command below on the Linux host, then open `https://<host>.example.ts.net` (using your tailnet domain). Certificates are automatic and access stays within your tailnet. If Tailscale is your only access path, set `HOST=127.0.0.1` to keep port `8080` off the LAN.

  ```sh
  sudo tailscale serve --bg http://127.0.0.1:8080
  ```

- **Reverse proxy** (Caddy, nginx, etc.): Proxy HTTPS (including WebSocket upgrades on `/ws`) to `http://127.0.0.1:8080` and keep `8189/udp` (WebRTC media) and host UDP reachable for the `aiortc` input DataChannel (if UDP is blocked, input falls back to `/ws`). If accessible outside your LAN, require authentication at the proxy. The bridge refuses `/ws`, `/whep`, `/ice`, `/diag`, and `/diag/bundle` requests sent by pages from other sites (403 when the request `Origin` differs from `Host`), so the proxy must pass the original `Host` through or add `X-Forwarded-Host` (nginx: `proxy_set_header Host $host;`).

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

There are two ways to play, and both can be on at the same time.

<img src="images/wiki/fig-two-ways.svg" alt="Two ways to play: in a browser, with nothing to install, the touch controller, keyboard or a gamepad, HD rumble and links for friends; or in the Moonlight app, a native app made for a physical gamepad, paired with a PIN. Both reach the same Linux host, which talks to the Switch 2." width="100%">

- **Browser** (always on): nothing to install, touch controller and keyboard, HD rumble, watch and seat links for friends.
- **[Moonlight](https://moonlight-stream.org) app** (off until you turn it on): a native app for Windows, macOS, Linux, Android, iOS, Apple TV, and Steam Deck. Good when you play with a physical gamepad and prefer an app over a browser tab.

Turning Moonlight on changes nothing for the browser. Settings, pairing with the Switch, and Wake Switch stay in the web app.

<img src="images/wiki/fig-moonlight.svg" alt="Four steps to connect with Moonlight, and the path from the Moonlight app through wolf, moonlight-bridge and nxbt to the Switch 2" width="100%">

### 1. Turn it on

1. Add one line to `.env` next to the compose file ([`.env.example`](../.env.example) has it ready to uncomment):

   ```sh
   COMPOSE_PROFILES=moonlight
   ```

2. Set `TOKEN` in the same file if you have not yet. **Without `TOKEN`, anyone who can open the web app can pair a Moonlight device.**
3. Start as usual: `docker compose up -d` (add `--build` when you build from source).

Two more services start: `wolf` ([Wolf](https://github.com/games-on-whales/wolf), the Moonlight host) and `moonlight-bridge` (passes gamepad input to `nxbt`). Without that line in `.env`, nothing changes.

The host needs `/dev/uinput` and `/dev/uhid` (`sudo modprobe uinput uhid` if they are missing) and, a VAAPI GPU (`VAAPI_DEVICE`): the Moonlight host decodes and encodes on it, whichever encoder the `encoder` service picked. Its image exists for x86-64 only, so this profile does not run on arm64.

### 2. Pair with a PIN

<img src="images/wiki/fig-moonlight-pair.svg" alt="Add the server in the Moonlight app, which shows a 4-digit PIN. Type that PIN into the waiting request under Settings, Share links · Moonlight in the web app and press Pair. Then start the app Switch 2." width="100%">

1. **In Moonlight, add the server.** On the same LAN it shows up by itself as **Switch 2**. Otherwise add the host by hand (the **+** button) and type the server's LAN or Tailscale address. Moonlight shows a 4-digit PIN.
2. **In the web app, open Settings → Share links · Moonlight.** The request appears within a few seconds. Type the PIN and press **Pair**.
3. **Back in Moonlight, start the app Switch 2** and press a button on the gamepad.

Keep Moonlight's PIN window open until you have pressed **Pair**. A request stays in the list after Moonlight stops waiting for it (you closed the PIN window, or the app was put in the background for too long). A PIN typed into such a leftover request does nothing, and Moonlight's next attempt then fails once with **error 400**. The easy way is a second device for the web app; on one phone, switch to the browser, enter the PIN, and switch straight back.

The same screen lists the paired devices and can unpair one. Only an admin sees it: with `TOKEN` set that is whoever opened the page with the token, and without `TOKEN` it is everyone.

### 3. Ports and network

Use Moonlight **on your LAN or over Tailscale only**. Nothing needs to be opened on the router.

> [!WARNING]
> Do not forward the Moonlight ports on your router. `wolf` listens on every interface of the host, and `TOKEN` and the watch and seat links do not apply to Moonlight: a paired device can watch and play until you unpair it.

If a host firewall is on, allow these from your LAN or tailnet: `47984/tcp` and `47989/tcp` (pairing, app list), `48010/tcp` (session setup), `47999/udp` (control, input), `48100/udp` and `48200/udp` (video, audio).

### 4. Seats

Seats follow the Moonlight controller number: controller 1 is the first free seat, controller 2 the next, up to the number of Bluetooth adapters. A gamepad that disconnects and reconnects gets its number, and so its seat, back. Seats taken by browsers are skipped while free ones remain. Rumble goes only to the gamepad on that seat.

One gamepad can play several seats: hold − and press L / R to reach a seat (the same shortcut as in the browser) and press any button there. Unlike in the browser, the shortcut still reaches free seats after that. The gamepad buzzes the seat number when it moves, and while it is idle it moves to its seat that rumbles ([how it decides](usage.md#multiple-players-experimental)). Unlike in the browser, this is on from the start, a single gamepad too moves only between the seats where you pressed a button, and rumble in the first 5 seconds after the Switch connects a seat counts. Set `TURN_FOLLOW=0` to stop the automatic moves. The shortcut goes to the next free seat. When no seat is free, it swaps with another Moonlight gamepad, and only when there is none it joins a seat a browser is playing. Wolf does not tell the bridge the controller number, so the bridge counts the same way Moonlight does (lowest free number); it writes the numbers down (volume `bridge`), so the gamepads keep their seats when `moonlight-bridge` restarts mid-session. A sideways Joy-Con seat works as well: the server turns the input the same way it does for a browser.

### What is different from the browser

- **Rumble:** two-motor rumble (low and high band strength) instead of HD rumble.
- **Touch:** our on-screen controller is not there. Moonlight's own on-screen controls work as a gamepad. Keyboard and mouse are not sent to the Switch.
- **Buttons:** by position (the bottom button is B) until you change it. An admin remaps them per Moonlight controller number under **Settings → Share links · Moonlight → Moonlight button remapping**: pick which gamepad button sends each Switch button, or press **Match Xbox letters** once to swap A/B and X/Y. The table is saved on the server (`switch2-remote.json` in the `bt` volume) and `moonlight-bridge` applies it within a second, with no restart. The seat shortcut (hold −, press L / R) keeps using the gamepad's own buttons. Capture works only if the gamepad shows up as a Nintendo type.
- **Access:** PIN pairing per device instead of an address or a link. There is no watch-only mode.
- **Motion:** the gyro of a gamepad that Moonlight reports with motion sensors, such as a DualSense. Experimental: the axes are not yet checked with a real controller.
- **Video:** it depends on the **Video codec** you pick in the Moonlight app. With **H.264**, `wolf` sends the encoder's H.264 as it is, with no second encode: less delay, no second quality loss, and less GPU load. In return, the resolution, frame rate, and bitrate are those of the stream `wolf` reads (Moonlight's own values are ignored): always 1080p60 at 10 Mbps when the encoder sends all presets at once (GPU encoders, see [Changing quality without a pause](#changing-quality-without-a-pause)), otherwise the quality preset in Settings, and then a change of preset or auto quality reaches Moonlight too, and after packet loss that error correction cannot repair the picture can freeze until the next keyframe, up to 2 seconds. With **HEVC** or **AV1**, `wolf` decodes the picture and encodes it again as before: Moonlight's resolution and bitrate apply, lost frames recover at once, and the stream `wolf` reads is the upper limit. Moonlight's automatic setting usually picks HEVC, so choose H.264 yourself to skip the second encode, and go back to HEVC on a network that drops packets. HEVC and AV1 depend on the GPU and are not tested. In our one test on a LAN (made with the second encode), Moonlight showed the picture 40 to 58 ms earlier than the browser (median 55 ms over 22 runs, compared by screen capture on one PC). Glass-to-glass delay has not been measured.

### If it does not work

- **The server is not found:** check `docker compose ps` for `wolf`, then add the host by address. The device and the server must be on the same LAN or tailnet.
- **No request in Moonlight Pairing:** the row shows only on a server started with the profile, and only for an admin. Start pairing again in Moonlight.
- **Pairing does not finish, or Moonlight shows error 400:** the PIN was wrong, or it went to a request Moonlight was no longer waiting for. Start pairing again in Moonlight. If it shows error 400 at once, start once more: the host refuses one attempt after an unfinished one. Then enter the new PIN while Moonlight still shows it. moonlight-embedded uses a 4096-bit client certificate, which never pairs: create a 2048-bit one first.
- **A device you unpaired shows the server as offline:** remove the server in the Moonlight app and add it again, then pair.
- **Moonlight connects but the screen stays black** (the browser shows the game): the HEVC (H.265) encoder failed. In 0.5.0 the host's default HEVC setting does not work on some Intel GPUs, such as UHD 630. Download the compose file of a newer version and run `docker compose up -d`: it corrects the setting at the next start. Until then, set **Video codec** to **H.264** in the Moonlight app's settings. `docker compose logs wolf` shows `Failed to encode the frame` when this is the cause.
- **Picture but no input:** press a button again, then see `docker compose logs moonlight-bridge`: it should show `nxbt 연결됨` (connected) and a line for the gamepad once you press a button. `TOKEN`, `HOST`, and `PORT` must be the same for `nxbt` and `moonlight-bridge` (the same `.env`).

More cases are in [Troubleshooting](troubleshooting.md). `wolf` keeps its certificate and paired devices in the `wolf` volume and opens its API socket at `/run/wolf/wolf.sock` in the `wolf-api` volume, which only `nxbt` (the pairing screen) shares. To start over, remove the volume: `docker compose down` and `docker volume rm <project>_wolf`.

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

The token travels in the address, so on plain `http://` other devices on the same network can read it. Use HTTPS when connecting from outside your network. The token guards `/ws`, `/whep`, `/ice`, `/diag`, and `/diag/bundle` only; the static page still loads.

### Links for Friends (Watch / Seat)

The token above gives full control: input on every seat, settings, pairing. To let a friend in without that, create a link with a narrower role under **Settings → Share links · Moonlight**. This is available only when `TOKEN` is set. Without `TOKEN` everyone who can reach the page is an admin, as before, and there are no links.

| Link | Can do | Cannot do |
|---|---|---|
| **Watch** | Video and sound | Send any input, take a seat, change settings |
| **Play 1P** to **Play 4P** | Video and sound, input on that seat only | Input on other seats, the HOME and Capture Buttons, change settings |

- Only someone who opened the page with `TOKEN` (the admin) can create, copy, and delete links. Each link gets its own random token: `http://<server-ip>:8080/?k=<link token>`.
- The server enforces the role, not just the page: input over WebSocket and DataChannel, quality, low-latency encoding, auto quality, controller type, re-pairing, reconnect, wake, `/diag`, and `/diag/bundle` are refused for link users. Their screen hides what they cannot use.
- Only the admin can press the HOME and Capture Buttons. On a seat link the server drops those two buttons from the input (touch, keyboard, and gamepad alike) and passes the rest, so a friend cannot leave the game, open the console menu, or take screenshots. The on-screen controller does not show them.
- A link can expire: pick **1 hour**, **24 hours**, **7 days**, or **Never** (the default) when you create it. The list shows the time left. At the expiry time the server deletes the link and disconnects everyone using it, the same way as **Delete**. The time is counted on the server's clock, so keep the host's clock right. Links created before this option have no expiry.
- Deleting a link disconnects everyone who came in through it (input and video) and the link stops working. Links are stored in `/config/links` and survive restarts. Up to 32 links.
- A link is stored in the friend's browser like the admin token. Do not open a link in the browser you use as admin: it replaces the stored admin token, and you would have to open your admin address again.
- A spectator's bad connection never lowers the quality for the people playing. With a GPU encoder [auto quality](usage.md#auto-quality) works per device, so it lowers only the spectator's own picture. With x264 or `LADDER=off` every device shares one quality: a player on a seat link counts like any viewer, a watch link does not.
- One link carries up to 16 video sessions at a time; opening more closes the oldest.

Note that the `nxbt` container runs with `network_mode: host` and `privileged: true` so it can access the host Bluetooth HCI socket directly.
