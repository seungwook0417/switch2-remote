# Usage

[← README](../README.md) · **English** · [한국어](usage.ko.md)

## Controls

- **Physical gamepad (requires HTTPS)**: Uses standard Gamepad API mapping by button position by default (`bottom = B`, `right = A`, `left = Y`, `top = X`), polled at 250 Hz (every 4 ms). Press **`−` (Create) + `+` (Options)** together for **HOME**, since Android intercepts the PS button. For shake motion, hold the DualSense touchpad click (where exposed by the browser) or **`−` + `R3`**.
- **On-screen controller**: Appears automatically on touch devices when no gamepad is connected and hides when a gamepad connects. Use the top-right controller button to toggle it manually (connecting a gamepad resets to auto). On near-square screens (aspect ratio 4:3 or narrower, such as a Galaxy Fold inner display), it sits below the video; on wider screens, it overlays the video. Supports multi-touch buttons, an 8-way slide D-pad, analog sticks, and a top-center **Shake** button (a vibrating-phone icon), sending immediately on touch events.
- **Keyboard**: Enabled by default and works over both HTTP and HTTPS, sending immediately on key events. Input is ignored while dialogs or form fields are focused or when `Ctrl`, `Alt`, or `Meta` is held.
- **Input behavior**: The client prefers an unordered, no-retransmit WebRTC DataChannel (UDP via `aiortc`) and falls back to WebSocket (`/ws`) automatically. Return-to-neutral packets and 100 ms keepalives are also sent over WebSocket (deduplicated by sequence number) so a lost UDP packet cannot leave buttons held. On the bridge, incoming inputs are applied immediately to NXBT, while a 120 Hz loop maintains held packets and resets to neutral if no input arrives for 0.3 seconds. Window blur or tab switching also clears active touch and keyboard state. For sticks, non-zero input takes priority in order: touch → keyboard → gamepad.
- **Top buttons and status line**: During play on landscape phones, tablets, and PC windows, the top buttons, status line, and seat bar hide after 3 seconds and return on a tap, click, mouse move, or state change; the first tap only reveals them. On screens where the controller sits below the video, they move off the picture and stay visible. A small **Unstable network** mark appears at the top left when video packet loss reaches 2%, or video or input round-trip time reaches 150 ms (checked every 5 seconds, even with the stats overlay off). With **Auto quality** on (the default), the quality drops one step when the video loss or video round-trip time stays that high for 15 seconds: see [Auto quality](#auto-quality).

## iPad + DualSense

The recommended way to play: pair a DualSense with the iPad (hold **PS + Create** until the light bar flashes, then select it in **Settings → Bluetooth**; iPadOS 14.5 or later), open the page in Safari over HTTPS, and press any button on the controller.

| DualSense | Switch |
|---|---|
| Cross / Circle / Square / Triangle | `B` / `A` / `Y` / `X` (by position; **Swap A/B layout** makes it `A` / `B` / `X` / `Y`) |
| L1 / R1 | `L` / `R` |
| L2 / R2 | `ZL` / `ZR` |
| Create / Options | `−` / `+` |
| L3 / R3, D-pad, sticks | Same |
| Create + Options | `HOME` |
| Create + R3 (hold) | Shake |

Known limits on iPad:

- **PS button**: iPadOS uses it for its own functions, so use **Create + Options** for HOME.
- **Capture**: no controller button. Show the on-screen controller with the top-right controller button and tap Capture there.
- **Rumble**: not supported, because WebKit has no `vibrationActuator` on iPadOS ([WebKit bug 263022](https://bugs.webkit.org/show_bug.cgi?id=263022)). Visual rumble feedback turns on instead.
- **Motion**: iPad browsers cannot read the DualSense gyro (no WebHID). Shake works with **Create + R3**; tilt control uses the iPad's own sensors, not the controller's. To use the DualSense gyro on an iPad, connect with Moonlight instead.

## Settings Panel

Open settings from the gear button at the top right. The first screen (home) holds the settings you change most, followed by a list of sections; each section row shows its current value and opens its own screen. Back (`Esc`, Android back, or a tap outside) returns from a section to home. On wide screens (phone in landscape, unfolded foldable) home uses two columns.

| Screen | Setting | Behavior / Default |
|---|---|---|
| Home | Quality preset | Selects `1080p 60fps · 10Mbps` (default), `1080p 60fps · 6Mbps`, `720p 60fps · 5Mbps`, `720p 30fps · 2.5Mbps`, or `540p 30fps · 1.2Mbps` (for very slow networks). Server-wide setting: every device moves to it, and it is the ceiling for auto quality. Saved in `/config/quality-user`. With a GPU encoder the picture switches without a pause; with x264 `ffmpeg` restarts and the video pauses 1–3 seconds ([details](configuration.md#changing-quality-without-a-pause)) |
| Home | Auto quality | Lowers the preset one step on a bad connection and raises it again when the connection recovers. With a GPU encoder only the device with the bad connection changes. The switch itself is a server-wide setting (default on). See [Auto quality](#auto-quality) |
| Home | Stats overlay | Shows resolution, FPS, bitrate, decoder, WebRTC RTT, jitter, buffer delay, packet loss, decode/processing/display delay, freezes, dropped frames, NACK, PLI, receive buffer target, input path (`UDP`/`WS`) and RTT, and A/V sync state, updated every 1 second, plus the p50/p95 of the last 60 seconds per segment: see [Measuring latency](latency.md#where-the-delay-comes-from-p50-and-p95-per-segment) (default off) |
| Home | Controller Only (Video Off) | Receives no video or audio, so the device works as a pad only while you watch on a TV or PC. Saves battery and data (default off). Saved per browser |
| Home | Reconnect Now / Cancel Pairing | One button that follows the seat state. **Reconnect Now** retries the Switch connection immediately instead of waiting for the automatic retry (45 seconds after the connection drops, then doubling up to 5 minutes while it stays down; opening the page also retries right away). **Cancel Pairing** appears while a seat waits for pairing and restores the previous Switch address, undoing an accidental **Re-pair** |
| Slots | Device default seat / Reset / Source routing / Follow the Turn / Per-seat status | Shown only when 2 or more Bluetooth adapters are present. Sets the device's default seat, resets the first-visit seat prompt, routes each input source to a seat, turns on **Follow the Turn** (one idle gamepad moves to the seat that rumbles, default off; see [Multiple players](#multiple-players-experimental)), switches per-seat controller type / re-pair, and links to the seat-switching guide |
| Controller | Controller type | Switch between Pro Controller, Joy-Con L (sideways), and Joy-Con R (sideways). Saved in the `bt` volume; restarts that seat in pairing wait mode (moves into Slots when 2+ adapters are present) |
| Controller | Re-pair | Restarts the seat in pairing wait mode while keeping the current controller type (web alternative to `PAIR=1`) |
| Controller | Register Switch Wake | Shows Registered or Not registered. Starts the one-time registration for [Wake the Switch 2](../README.md#wake-the-switch-2). The **!** button next to it opens the how-to: what you need, the steps with a drawing, and what to check when it fails |
| Controller | Swap A/B layout (includes X/Y) | Switches physical gamepad face buttons from positional (`B/A/Y/X`, default off) to label-based (`A/B/X/Y`). Saved per browser |
| Controller | Stick deadzone | Opens a slider screen for the gamepad analog stick deadzone, `0%` to `25%` (default `8%`). Saved per browser |
| Motion | Tilt device to control (Motion) | Sends phone/tablet accelerometer and gyroscope data as Pro Controller motion (default off, requires HTTPS) |
| Motion | Connect gamepad gyro | Reads the gyro of a DualSense, DualShock 4 or Switch Pro Controller (Chrome or Edge on a PC or Mac; hidden where the browser has no WebHID) |
| Motion | Calibrate zero | Sets the current holding angle as level and zeroes gyro bias (shown when tilt motion is on) |
| Motion | How to shake & motion | Opens a quick reference dialog for gamepad, touch, keyboard shake triggers and tilt controls |
| On-screen controller | Button size | Scales touch buttons and sticks from `70%` to `140%` (default `100%`). The slider screen hides the settings list so the pad preview stays visible. Saved per browser |
| On-screen controller | Opacity | Sets overlay opacity from `20%` to `100%` (default `60%`). Saved per browser |
| On-screen controller | Edit Button Layout | Drag any button, stick, or the D-pad to move it; tap one to hide it or show it again. **Reset to Default** puts everything back, and **Finish Editing** or `Esc` leaves the mode. With a keyboard: `Tab` picks an item, the arrow keys move it (`Shift` for bigger steps), `Enter` hides or shows it. While you edit, the on-screen controller and the keyboard send no input (a gamepad still does). Saved per browser, separately for landscape and portrait, as a share of the screen size so the layout survives a resize |
| Keyboard | Keyboard input | Enables or disables keyboard input (default on) and shows a collapsible drawing of the keyboard with each key's Switch button (it follows your remapping) |
| Button remapping | (one row per Switch button) | Choose which keyboard key and gamepad button sends each Switch button; **Reset all to defaults** restores the built-in mapping (default: built-in mapping). Saved per browser, the keyboard and each kind of gamepad separately. See [Button remapping](#button-remapping) |
| Latency & stutter | Receive buffer | Video receive buffer target: `Auto` (default; 20 ms on Wi-Fi, 40 ms on cellular), `20 ms` (lowest latency), or `40 ms` (smoother). Saved per browser |
| Latency & stutter | Low-latency encoding | Constant bitrate with a small VBV buffer for lower encode delay, on every encoder (default on). Saved in `/config/lowlat`; restarts `ffmpeg` and falls back automatically if the encoder rejects the flags |
| Latency & stutter | Disable A/V sync (low latency) | Decouples the audio stream's SDP `msid` onto a separate `<audio>` element to skip browser lip-sync buffering (default on; audio may drift slightly). Saved per browser |
| Display & language | Fullscreen on start | Enters fullscreen when you press **Start** (default on for phones and tablets, off on PC). On PC, use the top-right fullscreen button, `Shift+F`, or `Alt+Enter` at any time |
| Display & language | Visual rumble feedback | Flashes a blue inner screen border scaled by rumble intensity. Automatically enabled on devices without hardware rumble (such as iPad Safari); can be toggled manually |
| Display & language | Sharpen | Draws each video frame on a WebGL2 canvas with AMD FidelityFX CAS (contrast adaptive sharpening), so a soft picture at low quality such as 720p looks crisper. Default off: off shows the plain `<video>` as before. Drawing takes about 1 ms per frame on an integrated GPU and the picture can show up to one screen refresh later; the measured values are in Diagnostics. Without WebGL2, or if drawing fails, the plain video is shown |
| Display & language | Sharpen strength | 0–100% (default 50%), shown while Sharpen is on. High values can make compression banding more visible |
| Display & language | Language | Switches UI between Korean and English. Defaults to browser language (`ko*` → Korean, otherwise English) |
| Diagnostics | Status list | Every part of the setup on one screen, each line marked **OK**, **Check**, or **Fail**, while the services keep running. See [Diagnostics](#diagnostics) |
| Diagnostics | Copy Diagnostics | Copies the list as text for a bug report. It contains no addresses, IPs, or tokens. Over plain `http://`, where the browser has no clipboard access, the text is shown for manual copying |
| Diagnostics | Download Log Bundle | Saves one zip file for a bug report: the diagnostics as JSON (`diag.json`), the last lines the `nxbt` server logged (`nxbt.log`, up to 2000 lines kept in memory since it started), and what `nxbt` can see of the encoder, mediamtx, and Moonlight (`services.json`). The access token, link tokens, TURN address and credentials, the address you opened the page with, Bluetooth / Switch / Joy-Con MAC addresses, and public IPs are hidden; private LAN IPs stay. Admin only. `nxbt` cannot read other containers' logs: for those, run `docker compose logs --tail 200 encoder` (or `mediamtx`, `moonlight-bridge`, `wolf`) on the host, and check the output for private values before you post it |
| Moonlight Pairing | PIN and paired devices | Shown only to an admin when the server runs the `moonlight` profile. Enter the PIN that the Moonlight app shows, see the paired devices, and unpair one. **Button remapping** below them changes the buttons of Moonlight gamepads per controller number, with one button to swap A/B and X/Y (default: by position; saved on the server). See [Connect with Moonlight](configuration.md#connect-with-moonlight-optional) |
| Share Links | Links for friends | Shown only when the server has `TOKEN` set and you opened the page with it. Create a **Watch** link (video and sound only) or a **Play Seat N** link (input on that seat only), copy it, or delete it; deleting disconnects whoever is using it. A link can expire after 1 hour, 24 hours, or 7 days (default: never), and the list shows the time left. Neither kind can change settings, and a seat link cannot press the HOME and Capture Buttons (admin only). See [Links for Friends](configuration.md#links-for-friends-watch--seat) |

### Auto quality

On by default. The switch and the quality preset are server-wide settings: the preset you pick is the ceiling for every device, and changing either one brings every device back to that preset.

- **Lowers one step** when video packet loss of 2% or more, or a video round-trip time of 150 ms or more, lasts 15 seconds (the same thresholds as the unstable network mark). A short notice shows on the device that changed. A long round-trip time without loss lowers one step at most.
- **Raises one step** after 60 seconds without them, never above the preset you picked. If it has to lower again soon after raising, the next raise waits twice as long (up to 8 minutes).
- **Several viewers with a GPU encoder:** each device has its own step, so only the one with the bad connection goes down. This includes devices on a watch link.
- **Several viewers with x264 or `LADDER=off`:** the encoder sends one preset, so every device changes together and the one with the worst connection decides. Devices on a watch link, in Controller Only mode, or in the background are not counted.
- **Reconnecting with a GPU encoder:** a lowered device keeps its step when it drops off or reloads the page and is back within 8 minutes. To recognize the device, the page keeps a random number in the browser. The server holds that number in memory only and never shows it in Diagnostics or the log.
- Each change works like a manual preset change: no pause with a GPU encoder, a 1–3 second pause with x264 or `LADDER=off`.

### Diagnostics

**Settings → Diagnostics** shows the current state while the services keep running, and refreshes every 2 seconds while open. Each line is marked **OK**, **Check**, or **Fail**; lines that are not OK show a one-line fix and a link to [Troubleshooting](troubleshooting.md). The home row shows the summary.

- **Capture device:** name, format, actual fps
- **Bluetooth adapter** and **Switch connection** per seat, with the reason when a seat cannot reconnect (no answer, refused, not accepted by the game, or the error name)
- **Encoder:** codec, preset, fps, bitrate
- **Video stream:** publishing, viewers
- **Input path:** `UDP DataChannel` or `WebSocket` fallback
- **Access:** HTTPS, token
- **Auto quality:** on, with the number of devices on each preset, or off. With x264 or `LADDER=off`, the preset it lowered to
- **Video delay** (receive buffer + decode + half the round-trip time) and **input delay** (half the round-trip time to the server) in ms: see [Measuring latency](latency.md)
- **ICE server** type if `ICE_URL` is set (`STUN` / `TURN`, never the address), and **version**

## Wake the Switch 2

When the Switch 2 is asleep, the page shows a **Wake Switch** button in the middle of the screen. It needs a one-time registration under **Settings → Controller → Register Switch Wake**; the **!** button next to that row shows the steps with a drawing. How it works, what you need, the steps, and the limits are in the README: [Wake the Switch 2](../README.md#wake-the-switch-2).

## Keyboard Mapping

These are the defaults. Button keys can be changed under [Button remapping](#button-remapping).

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
| Toggle fullscreen | `Shift+F`, `Alt+Enter` |

## Button Remapping

**Settings → Button remapping** changes which keyboard key or gamepad button sends each Switch button (`A`, `B`, `X`, `Y`, `L`, `R`, `ZL`, `ZR`, `+`, `−`, stick clicks, D-pad, HOME, Capture).

1. Tap the row of the Switch button you want to change. The row is highlighted while it waits.
2. Press the keyboard key or the gamepad button to use. Whichever you press is assigned, and each row shows its current key and gamepad button. A gamepad with the standard layout shows its own button names (`×` `○` `L1` on a DualSense, `A` `B` `LB` on an Xbox controller); others show `Pad button N`.
3. Press `Esc` or `Tab`, or tap the same row again, to cancel.

- If the key or button you press already belongs to another Switch button, the two trade places, so no button is left without an input. A remapped keyboard button uses only the new key (the defaults give `A` and `B` two keys each).
- The mapping is saved in this browser only. The keyboard has one table and each kind of gamepad (by the name the browser reports) has its own, so a DualSense and an Xbox controller can differ.
- **Reset all to defaults** clears the keyboard table and every gamepad table on this device.
- Stick keys (`W` `A` `S` `D`, arrows), shake (`M`), seat switching (`[` `]`), `Esc`, `Tab`, `Ctrl`, `Alt`, `Meta`, and the DualSense touchpad click (shake) cannot be assigned. Sticks, the on-screen controller, motion, and rumble are not affected.
- Gamepad shortcuts (seat switching, shake) keep using the same physical buttons whatever they are mapped to, and **Swap A/B layout** still applies on top of your mapping.
- While a row is waiting, gamepad input is not sent to the Switch.

## Controller Types

Select **Pro Controller**, **Joy-Con L (Sideways)**, or **Joy-Con R (Sideways)** in **Settings → Controller**. Sideways Joy-Con modes are designed for games that require one sideways Joy-Con per player (for example, two players on one system in *Clubhouse Games: 51 Worldwide Classics*).

- Changing the controller type re-creates only that seat's controller and waits for registration. Open **Change Grip/Order** or the game's controller screen on the Switch, then press **L+R** (mapped to **SL+SR** in Joy-Con modes).
- Inputs stay screen-relative (`right = A`, pushing up = up). The bridge rotates stick and face-button coordinates for the sideways Joy-Con, maps the D-pad (including diagonals) to the stick, maps `L`/`ZL` to `SL` and `R`/`ZR` to `SR`, and ignores buttons not present on that Joy-Con (such as `HOME` on Joy-Con L or `Capture` on Joy-Con R).
- Switch back to Pro Controller the same way from a controller registration screen.

## Multiple Players (Experimental)

Each Bluetooth adapter emulates one controller, so the number of seats equals the number of adapters (up to 4). Add USB Bluetooth dongles and restart the `nxbt` container; each new seat starts in pairing mode, so open **Change Grip/Order** on the Switch.

- Seats, their state, and per-seat controller type / re-pair appear in the settings panel only when there are two or more adapters.
- The server remembers each adapter by its address, so a seat and its settings stay with the same adapter after a reboot or when an adapter is unplugged and plugged back in. While an adapter is missing, the seats behind it keep their numbers. A new adapter gets the next seat. If you removed an adapter for good, set `SLOTS` to the number of adapters left, and they fill the seats from 1P.
- Seats reconnect one at a time from 1P, because the Switch numbers players in the order they connect. After registering several seats at once the numbers can differ: open **Change Grip/Order** again, and the seats come back in order.
- Each input source (on-screen controller + keyboard, and each gamepad) can be routed to any seat. Two gamepads in one browser can drive 1P and 2P, or several people can join from their own browsers.
- **One device, taking turns**: Use the top-center **1P–4P** switcher bar (fades after 4 s idle during play) or the gamepad shortcut (button names adapt automatically to the connected controller: Xbox `View + LS + LB/RB`, DualSense `Create + L3 + L1/R1`, Pro `− + L-Stick + L/R`; keyboard `[` / `]`). The **!** button next to the bar opens a visual guide with Xbox, DualSense, and Pro Controller diagrams.
- **Several devices**: On first visit, each device shows a seat picker and remembers the chosen default seat in `localStorage` (changeable or resettable in **Settings → Slots**). Seats currently claimed by other devices are marked in the top bar, seat picker, and settings.
- **Several gamepads on one device**: gamepads get 1P, 2P, 3P in the order they connect, and the page remembers it, so the same gamepad returns to the same seat after a reconnect or a reload. A seat you pick yourself (bar, shortcut, or **Settings → Slots**) wins over the automatic one, and a seat link always uses the seat the server gave it. On a device opened without a seat link, the first gamepad skips seats other devices already hold. Gamepads do not end up on one seat by themselves: when you put a gamepad on a seat yourself, a gamepad that was there automatically moves to a free one (pick that seat for both to share it), and a gamepad whose remembered seat was taken while it was away, by another gamepad or another device, gets the next free one.
- **Follow the Turn** (off by default, **Settings → Slots**): for one gamepad playing several seats in a turn-based game. While the gamepad has been idle for a second, it moves to the seat that rumbles. It does not move when your own seat or two seats rumble together (an effect for everyone, not a turn), and it only acts when one gamepad is connected. Games that rumble for other reasons can still move it: the shortcut above moves it back.
- **Start without touching the screen**: on the start screen, press any gamepad button. Chrome and Edge count a gamepad button as a user action, which is what unmuted video needs. Other browsers show "needs one tap" and wait for it. Moonlight needs no tap.

<img src="images/wiki/fig-multipad.svg" alt="Gamepads get 1P, 2P and 3P in the order they connect. Rumble goes only to the gamepad on that seat. With Follow the Turn on, one idle gamepad moves to the seat that rumbles." width="100%">

Limits: one Bluetooth adapter on the server per seat. A browser can only tell identical gamepads apart by the order they connected, so after all of them reconnect in a different order the seats follow that order. iPad Safari has no gamepad rumble; use the [Moonlight app](configuration.md#connect-with-moonlight-optional) there.

- Inputs from different clients on the same seat are merged, so one idle client does not override another. Rumble plays only on the gamepad driving that seat.
- **UI preview (dev)**: Append `?demoSlots=3` (values `2`–`4`) to the URL to preview the multi-seat UI with mock slot states without extra adapters (actual input transmission is unchanged).
- Recommended dongle: **ASUS USB-BT400** (Broadcom BCM20702). Avoid cheap CSR8510 clones: they often share the same Bluetooth address and conflict when several are plugged in.
- The BCM20702 works best with its firmware patch on the **host**. If `dmesg` shows `BCM: firmware Patch file not found`, copy `BCM20702A1-0b05-17cb.hcd` from [winterheart/broadcom-bt-firmware](https://github.com/winterheart/broadcom-bt-firmware) to `/lib/firmware/brcm/` and replug the dongle.

> [!NOTE]
> Tested with one adapter only. Multi-adapter operation is implemented but not yet verified on hardware.

## Rumble

| Client | Gamepad rumble | On-screen / fallback |
|---|---|---|
| Android Chrome (Fold, DeX) | Supported | Phone vibration (fixed intensity; strong `>= 0.5` plays 100 ms, mid `0.15–0.5` plays 20 ms, weaker ignored) |
| PC Chrome / Edge, macOS Safari | Supported | — |
| iPad Safari | Not supported (WebKit lacks `vibrationActuator` on iOS/iPadOS) | Visual rumble feedback enabled automatically |

NXBT sends idle input reports at 60 Hz with a fixed `0x48` ACK so the Switch streams 8-byte HD Rumble reports continuously. The bridge reads them immediately over a non-blocking pipe, decodes them with a stateful HD Rumble decoder ported from MissionControl (`nxbt/hd_rumble.py`), maps the low-frequency band to the strong motor and the high-frequency band to the weak motor, and sends updates over the UDP DataChannel (with WebSocket fallback and WebSocket backup on stop). The client applies Xbox ERM low-amplitude compensation (`(a + a^0.35) / 2`) and plays `dual-rumble` in 100 ms segments refreshed every 60 ms.

Limitations:
- The browser Gamepad API (`dual-rumble`) cannot control vibration frequency, so Joy-Con HD Rumble textures cannot be reproduced (only approximated by low/high-band intensity).
- Phone vibration (`navigator.vibrate`) does not support variable intensity (duration/on-off only).

## Motion

The bridge injects 36-byte IMU payloads into NXBT `0x30` reports over a non-blocking pipe.

- **Shake** (synthesizes a 6 Hz shake wave while held):
  - **Gamepad**: Hold the DualSense touchpad click (when exposed by the browser), or on any gamepad hold **`−` (Create / View) + `R3`** (right stick click; not sent to Switch)
  - **On-screen controller**: Hold the top-center **Shake** button (vibrating-phone icon)
  - **Keyboard**: Hold `M`
- **Tilt device to control (Motion)**: Enable **Settings → Motion → Tilt device to control (Motion)** (default off, requires HTTPS) to stream phone or tablet accelerometer and gyroscope data (`DeviceMotionEvent`) as Pro Controller motion (~60 Hz over UDP DataChannel, ~30 Hz over WebSocket). Use **Calibrate zero** to set your current holding angle as level. On Android, screen orientation locks to landscape while active; on iOS, enable Orientation Lock in Control Center.
- **Gamepad gyro**: in Chrome or Edge on a PC or Mac (HTTPS or `localhost`), **Settings → Motion → Connect gamepad gyro** reads the gyro and accelerometer of a DualSense, DualShock 4 or Switch Pro Controller over WebHID and sends them as Pro Controller motion to that gamepad's seat. Pick the gamepad in the browser's list once; after that it reconnects without asking. Put the gamepad down for about a second to set the gyro's zero point. **Disconnect gamepad gyro** turns it off and withdraws the permission.

Limitations:
- Gamepad gyro needs WebHID, which iPad and iPhone browsers, Firefox and Chrome on Android do not have. On an iPad, connect with Moonlight to use the DualSense gyro ([Moonlight](configuration.md#connect-with-moonlight-optional)).
- Two gamepads of the same model are matched to their gyro by connection order, since a browser does not say which HID device is which gamepad.
- Gamepad gyro is not yet checked with real controllers: the axes follow the Moonlight bridge's mapping, and the Switch Pro Controller uses nominal scale without its factory calibration.
- Axis orientation and sensitivity are still being tuned on real hardware.
