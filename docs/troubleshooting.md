# Troubleshooting

[← README](../README.md) · **English** · [한국어](troubleshooting.ko.md)

| Symptom | Cause | Resolution |
|---|---|---|
| No video from capture card | Connected to a USB 2 port, or device paths do not match | Plug into a **USB 3 port**. Check `v4l2-ctl --list-devices` and `arecord -l`, then set `VIDEO_DEVICE` / `AUDIO_DEVICE` |
| Gamepad not detected or screen turns off | Opened over plain `http://`, or gamepad is asleep | Use HTTPS (see [HTTPS](configuration.md#https-optional)) and press a button on the gamepad to wake it. Check the `Secure` / `API` / `Events` readout in the status bar |
| Input shows `WS` instead of `UDP` | Host firewall/NAT blocks inbound ephemeral UDP ports, or `aiortc` failed to initialize | Allow UDP between client and host (LAN/Tailscale) and check `nxbt` container logs for `aiortc` messages. Input still works over WebSocket (`WS`) as a fallback |
| Audio drifts slightly from video | **Disable A/V sync (low latency)** is on by default | Turn off **Settings → Latency & stutter → Disable A/V sync (low latency)** if you prefer lip-sync over lower display delay |
| Tilt motion toggle is disabled or does not respond | Opened over plain `http://`, browser lacks `DeviceMotionEvent`, or iOS motion permission was denied | Use HTTPS, allow motion sensor permission when prompted, and on iOS turn on Orientation Lock in Control Center |
| Switch does not see controller or dropped registration | First setup, controller type changed, holding `−` or `+` (Search for Controllers), or adapter too far | Keep the Bluetooth adapter within a few meters of the Switch. Open **Change Grip/Order** on the Switch and run **Settings → Controller → Re-pair** (or `PAIR=1 docker compose up -d`), then press **L+R** (**SL+SR** for Joy-Con) |
| "Update Controllers" stalls at 0% | Emulated controllers cannot accept Nintendo firmware updates | **Do not run "Update Controllers"** on the Switch. Stop the bridge (`docker compose stop nxbt`) to cancel |
| A sleeping Switch 2 cannot be woken from the web page | The bridge emulates a Nintendo Switch (first generation) controller, and Nintendo states that the HOME Button on those controllers does not wake a Switch 2. Waking needs a Bluetooth LE signal from a controller registered as a Switch 2 controller, which the bridge does not send | Wake the console with its POWER Button or a Switch 2 controller. The bridge retries the connection every 45 seconds and reconnects by itself once the console is awake (or use **Reconnect Now**) |
| Video pauses for 1–3 seconds after changing quality or low-latency encoding | Changing encoder settings restarts `ffmpeg` and reconnects WebRTC | Expected behavior. If frames stall for more than 3 seconds at any time, the player automatically reconnects WebRTC |
| No rumble on iPad | WebKit does not implement `vibrationActuator` on iOS/iPadOS | **Visual rumble feedback** activates automatically on devices without hardware rumble; verify it is enabled under Settings → Display & language |
| `nxbt check` fails while stack is running | Bluetooth adapter and capture card require exclusive access | Run `docker compose down` before `docker compose run --rm nxbt check` |
| Other Bluetooth devices on the Linux host disconnect | `nxbt` runs its own `bluetoothd` and claims `hci0` exclusively | Expected behavior; use a dedicated host or Bluetooth adapter |

Important caveats:

- **Do not run "Update Controllers"** on the Switch while this controller is connected.
- **Avoid holding `−` or `+` (Search for Controllers)**, as the Switch may drop the controller registration (recover via **Settings → Controller → Re-pair** or `PAIR=1`).
- HDCP-protected game screens have not been verified, and motion axis orientation/sensitivity are still being tuned on hardware.
