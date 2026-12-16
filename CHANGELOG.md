# Changelog

## v0.2.0 — 2026-12-16

### Video and audio
- Low-latency encoding toggle in Settings (default on; VAAPI CBR with `-async_depth 1` and small VBV buffer, with automatic fallback if unsupported)
- Automatic capture pixel format detection (`CAPTURE_FORMAT=auto`: probes `nv12` → `yuyv422` → `mjpeg` at 1080p60 and caches the result)
- Reduced Opus audio frame duration to 10 ms (`-frame_duration 10`) with packet flushing
- Set `mediamtx` UDP max payload size to 1200 bytes for Tailscale's 1280-byte MTU
- Disable A/V sync (low latency) toggle in Settings (default on; splits audio SDP `msid` to a separate `<audio>` element, cutting measured tablet Wi-Fi display delay from ~62 ms to ~34 ms and jitter buffer from ~39 ms to ~10 ms)
- Expanded stats overlay with decoder name, WebRTC RTT, decode/processing/display delay (`requestVideoFrameCallback`), input transport (`UDP`/`WS`), input RTT, and A/V sync state

### Controller
- WebRTC DataChannel (UDP, unordered, no retransmits) input and rumble transport via `aiortc`, with automatic WebSocket fallback and sequence-numbered deduplication
- Immediate bridge input push on packet receipt, event-driven keyboard and touch sending, and 250 Hz gamepad polling
- Rumble pipeline overhaul: 60 Hz idle NXBT input reports and `0x48` vibration-enable ACK fix, non-blocking rumble pipe, stateful HD Rumble decoder ported from MissionControl (`hd_rumble.py`), low/high-frequency to strong/weak motor mapping, Xbox ERM low-amplitude compensation, and 100 ms segment playback over UDP
- Motion support: synthesized shake trigger (DualSense touchpad click where supported, universal `−` + `R3` combo, on-screen Shake button, keyboard `M`) and phone/tablet tilt-to-control mode (`DeviceMotionEvent`, HTTPS required, zero-point calibration) via a non-blocking IMU pipe into NXBT `0x30` reports

### Web app
- Multi-seat UX: top-center `1P`–`4P` seat switcher bar, first-visit seat picker remembered per device, other-device seat occupancy badges, per-gamepad shortcut hints, `?demoSlots=N` UI preview parameter, and `!` help dialog with Xbox, DualSense, and Pro Controller diagrams
- Motion settings section with tilt toggle, zero-point calibration, iOS orientation lock note, and shake/motion help dialog

### Known limitations
- Browser Gamepad API cannot control vibration frequency (Joy-Con HD Rumble textures cannot be reproduced) or read physical gamepad IMUs (gamepad gyro is not supported)
- Phone vibration (`navigator.vibrate`) does not support variable intensity
- Motion axis orientation and sensitivity are still being tuned on hardware
- Input DataChannel uses OS-assigned ephemeral host UDP ports; if blocked by a firewall, input falls back to WebSocket

## v0.1.0 — 2026-12-16

First public release.

### Video and audio
- 1080p60 HDMI capture and USB audio, encoded with Intel VAAPI H.264 and Opus, served over WebRTC (mediamtx WHEP)
- Four quality presets (1080p60 10 Mbps to 720p30 2.5 Mbps); the encoder restarts with the new setting
- Stats overlay: resolution, FPS, bitrate, jitter, buffer delay, packet loss, input round-trip time

### Controller
- Pro Controller and sideways Joy-Con L/R emulation over Bluetooth with NXBT, no external receiver
- Automatic reconnect to the Switch, re-pair from the web UI
- Physical gamepads, on-screen touch controller (size and opacity), keyboard input
- A/B swap and stick deadzone
- Rumble relay to gamepads and phones, with an on-screen edge effect where vibration is not available (iPad)
- Multiple players (experimental): one seat per Bluetooth adapter, up to 4; seat per input source, seat cycling

### Web app
- Installable PWA, Korean and English UI, settings panel
- Plain http on the LAN by default; HTTPS (for example `tailscale serve`) enables gamepads and screen wake lock

### Known limitations
- No built-in authentication: keep it on a trusted LAN or Tailscale
- Multiple players tested with one adapter only
- Requires an Intel GPU with VAAPI by default
