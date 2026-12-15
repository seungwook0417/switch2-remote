# Changelog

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
