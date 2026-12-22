# Troubleshooting

[← README](../README.md) · **English** · [한국어](troubleshooting.ko.md)

Start with **Settings → Diagnostics** in the web UI. It reads the state of the running services (nothing is stopped) and marks the capture device, Bluetooth adapter, Switch connection, encoder, video stream, input path, and access method as OK, Check, or Fail. **Copy Diagnostics** gives you text to paste into a [bug report](https://github.com/seungwook0417/switch2-remote/issues/new/choose); it contains no addresses, IPs, or tokens.

| Symptom | Cause | Resolution |
|---|---|---|
| No video from capture card | Connected to a USB 2 port, or device paths do not match | Plug into a **USB 3 port**. Check `v4l2-ctl --list-devices` and `arecord -l`, then set `VIDEO_DEVICE` / `AUDIO_DEVICE` |
| No video after rebooting the server or plugging the capture card in again | The capture card sends broken frames, so `ffmpeg` runs but sends no video (the encoder log repeats `Dequeued v4l2 buffer contains corrupted data`) | From 0.7.1 the encoder notices after about 20 seconds and opens the card again by itself. Before 0.7.1, delete the cached capture format and restart the encoder: `docker compose exec encoder rm -f /config/capture_format_detected`, then `docker compose restart encoder` |
| Gamepad not detected or screen turns off | Opened over plain `http://`, or gamepad is asleep | Use HTTPS (see [HTTPS](configuration.md#https-optional)) and press a button on the gamepad to wake it. Check the `Secure` / `API` / `Events` readout in the status bar |
| Input shows `WS` instead of `UDP` | Host firewall/NAT blocks inbound ephemeral UDP ports, or `aiortc` failed to initialize | Allow UDP between client and host (LAN/Tailscale) and check `nxbt` container logs for `aiortc` messages. Input still works over WebSocket (`WS`) as a fallback |
| Audio drifts slightly from video | **Disable A/V sync (low latency)** is on by default | Turn off **Settings → Latency & stutter → Disable A/V sync (low latency)** if you prefer lip-sync over lower display delay |
| Tilt motion toggle is disabled or does not respond | Opened over plain `http://`, browser lacks `DeviceMotionEvent`, or iOS motion permission was denied | Use HTTPS, allow motion sensor permission when prompted, and on iOS turn on Orientation Lock in Control Center |
| Switch does not see controller or dropped registration | First setup, controller type changed, holding `−` or `+` (Search for Controllers), or adapter too far | Keep the Bluetooth adapter within a few meters of the Switch. Open **Change Grip/Order** on the Switch and run **Settings → Controller → Re-pair** (or `PAIR=1 docker compose up -d`), then press **L+R** (**SL+SR** for Joy-Con) |
| Status shows **No answer (asleep or off)** | The server called the Switch and nothing came back: it is asleep, powered off, or too far from the adapter | Turn the Switch on, or press **Wake Switch** if you [registered it](../README.md#wake-the-switch-2). The server keeps retrying and reconnects by itself |
| Status shows **Refused (pairing problem)**, or **Refused (re-pair in Settings)** for the admin | The Switch answered but did not accept the controller, usually because its registration was removed on the console | Re-pair: open **Change Grip/Order** on the Switch, run **Settings → Controller → Re-pair**, then press **L+R** (**SL+SR** for Joy-Con). Waking does not help |
| Status shows **Failed (NAME)** | Another error. `NAME` is the Linux error name; `EHOSTUNREACH`, for example, means there is no usable Bluetooth adapter | Check the Bluetooth adapter and `docker compose logs nxbt`. If it keeps happening, re-pair as above |
| "Update Controllers" stalls at 0% | Emulated controllers cannot accept Nintendo firmware updates | **Do not run "Update Controllers"** on the Switch. Stop the bridge (`docker compose stop nxbt`) to cancel |
| Wake Switch does nothing, or registration finds no signal | The adapter lacks extended advertising, the Switch was not asleep during registration, or the Switch is off or out of range | See [Wake the Switch 2](../README.md#wake-the-switch-2). Register again with the Switch asleep, using the HOME Button of a Switch 2 controller registered on that console |
| Video pauses for 1–3 seconds after changing quality or low-latency encoding | Low-latency encoding always restarts `ffmpeg`. Quality does so only when the encoder sends one preset (x264, or `LADDER=off`); **Settings → Diagnostics** shows the encoder in use | Expected behavior. If frames stall for more than 3 seconds at any time, the player automatically reconnects WebRTC |
| No rumble on iPad | WebKit does not implement `vibrationActuator` on iOS/iPadOS | **Visual rumble feedback** activates automatically on devices without hardware rumble; verify it is enabled under Settings → Display & language |
| Diagnostics shows "Video stream: Unknown" | The `mediamtx` API is off (compose file from before this screen existed) | Update `compose.yml` (`MTX_API: "yes"`, `MTX_APIADDRESS: 127.0.0.1:9997`) and run `docker compose up -d` |
| `nxbt check` fails while stack is running | Bluetooth adapter and capture card require exclusive access | Run `docker compose down` before `docker compose run --rm nxbt check` |
| Other Bluetooth devices on the Linux host disconnect | `nxbt` runs its own `bluetoothd` and claims `hci0` exclusively | Expected behavior; use a dedicated host or Bluetooth adapter |
| Diagnostics shows "USB port not open" for the [USB seats](pico-usb.md) | The USB-UART adapter is unplugged, or `PICO_SERIAL` does not match it | Compare `PICO_SERIAL` with `ls /dev/serial/by-id/` on the server. `docker compose logs nxbt` shows the reason (`Pico USB`). After plugging the adapter back in, wait a few seconds; no restart is needed |
| Moonlight: the server is not found, pairing fails or shows error 400, the screen stays black, or the gamepad does nothing | Each case has its own cause | See [Connect with Moonlight: If it does not work](configuration.md#if-it-does-not-work) |

Important caveats:

- **Do not run "Update Controllers"** on the Switch while this controller is connected.
- **Avoid holding `−` or `+` (Search for Controllers)**, as the Switch may drop the controller registration (recover via **Settings → Controller → Re-pair** or `PAIR=1`).
- HDCP-protected game screens have not been verified, and motion axis orientation/sensitivity are still being tuned on hardware.
