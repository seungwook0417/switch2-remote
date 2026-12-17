# Troubleshooting

[← README](../README.md) · **English** · [한국어](troubleshooting.ko.md)

Start with **Settings → Diagnostics** in the web UI. It reads the state of the running services (nothing is stopped) and marks the capture device, Bluetooth adapter, Switch connection, encoder, video stream, input path, and access method as OK, Check, or Fail. **Copy Diagnostics** gives you text to paste into a [bug report](https://github.com/seungwook0417/switch2-remote/issues/new/choose); it contains no addresses, IPs, or tokens.

| Symptom | Cause | Resolution |
|---|---|---|
| No video from capture card | Connected to a USB 2 port, or device paths do not match | Plug into a **USB 3 port**. Check `v4l2-ctl --list-devices` and `arecord -l`, then set `VIDEO_DEVICE` / `AUDIO_DEVICE` |
| Gamepad not detected or screen turns off | Opened over plain `http://`, or gamepad is asleep | Use HTTPS (see [HTTPS](configuration.md#https-optional)) and press a button on the gamepad to wake it. Check the `Secure` / `API` / `Events` readout in the status bar |
| Input shows `WS` instead of `UDP` | Host firewall/NAT blocks inbound ephemeral UDP ports, or `aiortc` failed to initialize | Allow UDP between client and host (LAN/Tailscale) and check `nxbt` container logs for `aiortc` messages. Input still works over WebSocket (`WS`) as a fallback |
| Audio drifts slightly from video | **Disable A/V sync (low latency)** is on by default | Turn off **Settings → Latency & stutter → Disable A/V sync (low latency)** if you prefer lip-sync over lower display delay |
| Tilt motion toggle is disabled or does not respond | Opened over plain `http://`, browser lacks `DeviceMotionEvent`, or iOS motion permission was denied | Use HTTPS, allow motion sensor permission when prompted, and on iOS turn on Orientation Lock in Control Center |
| Switch does not see controller or dropped registration | First setup, controller type changed, holding `−` or `+` (Search for Controllers), or adapter too far | Keep the Bluetooth adapter within a few meters of the Switch. Open **Change Grip/Order** on the Switch and run **Settings → Controller → Re-pair** (or `PAIR=1 docker compose up -d`), then press **L+R** (**SL+SR** for Joy-Con) |
| "Update Controllers" stalls at 0% | Emulated controllers cannot accept Nintendo firmware updates | **Do not run "Update Controllers"** on the Switch. Stop the bridge (`docker compose stop nxbt`) to cancel |
| Wake Switch does nothing, or registration finds no signal | The adapter lacks extended advertising, the Switch was not asleep during registration, or the Switch is off or out of range | See [Wake the Switch 2](../README.md#wake-the-switch-2). Register again with the Switch asleep, using the HOME Button of a Switch 2 controller registered on that console |
| Video pauses for 1–3 seconds after changing quality or low-latency encoding | Changing encoder settings restarts `ffmpeg` and reconnects WebRTC | Expected behavior. If frames stall for more than 3 seconds at any time, the player automatically reconnects WebRTC |
| No rumble on iPad | WebKit does not implement `vibrationActuator` on iOS/iPadOS | **Visual rumble feedback** activates automatically on devices without hardware rumble; verify it is enabled under Settings → Display & language |
| Diagnostics shows "Video stream: Unknown" | The `mediamtx` API is off (compose file from before this screen existed) | Update `compose.yml` (`MTX_API: "yes"`, `MTX_APIADDRESS: 127.0.0.1:9997`) and run `docker compose up -d` |
| `nxbt check` fails while stack is running | Bluetooth adapter and capture card require exclusive access | Run `docker compose down` before `docker compose run --rm nxbt check` |
| Other Bluetooth devices on the Linux host disconnect | `nxbt` runs its own `bluetoothd` and claims `hci0` exclusively | Expected behavior; use a dedicated host or Bluetooth adapter |
| Moonlight connects but the screen stays black, while the browser shows the game | The host's HEVC (H.265) encoder fails: the default setting in 0.5.0 does not work on some Intel GPUs (UHD 630). `docker compose logs wolf` shows `Failed to encode the frame` | Update the compose file and run `docker compose up -d`; the setting is corrected at the next start. Or set **Video codec** to **H.264** in the Moonlight app |
| Moonlight connects but the gamepad does nothing | `moonlight-bridge` is not running, cannot reach `nxbt`, or `TOKEN` differs | `docker compose logs moonlight-bridge` should show `nxbt 연결됨` (connected) and a line for the gamepad once you press a button. `TOKEN`, `HOST`, and `PORT` must be the same for `nxbt` and `moonlight-bridge` (one `.env`) |
| Moonlight shows error 400 when pairing | The attempt before it did not finish: the PIN went to a request Moonlight had stopped waiting for, or the PIN was wrong. The host (Wolf) refuses the next attempt once | Start pairing in Moonlight once more, and enter the new PIN in **Settings → Moonlight Pairing** while Moonlight still shows it. Use a second device for the web app if the phone closes the PIN window when you leave Moonlight |
| Moonlight pairing never finishes | The PIN was wrong or too old, or the client uses a 4096-bit certificate (moonlight-embedded) | Start pairing again in Moonlight and enter the new PIN in **Settings → Moonlight Pairing**. For moonlight-embedded, create a 2048-bit client certificate first |

Important caveats:

- **Do not run "Update Controllers"** on the Switch while this controller is connected.
- **Avoid holding `−` or `+` (Search for Controllers)**, as the Switch may drop the controller registration (recover via **Settings → Controller → Re-pair** or `PAIR=1`).
- HDCP-protected game screens have not been verified, and motion axis orientation/sensitivity are still being tuned on hardware.
