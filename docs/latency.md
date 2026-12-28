# Measuring latency

[← README](../README.md) · **English** · [한국어](latency.ko.md)

There are two ways to put a number on the delay: the values the web app shows, and a slow-motion video of the real screens. The first is quick and covers part of the path. The second covers all of it.

## What the app shows

Open **Settings → Diagnostics**. Two lines show delay, updated every 2 seconds while the screen is open:

| Line | How it is computed | Example |
|---|---|---|
| **Video delay** | receive buffer + decode time + half the video round-trip time | `38 ms (buffer 20 + decode 4 + network 14)` |
| **Input delay (to server)** | half the round-trip time of a small ping sent over the input path (UDP DataChannel, or WebSocket when UDP is blocked) | `6 ms` |

- **buffer**: how long frames wait in the browser's receive buffer (`jitterBufferDelay / jitterBufferEmittedCount` from WebRTC `getStats`). **Settings → Video & sound → Receive buffer** sets its target.
- **decode**: time the browser spends decoding one frame (`totalDecodeTime / framesDecoded`).
- **network**: half of the round-trip time of the video connection (`currentRoundTripTime`), as an estimate of the one-way trip.

The first reading averages over the whole connection; later readings average the last 2 seconds. A line is left out while it cannot be measured, for example the video line in Controller only mode. Both lines are part of **Copy Diagnostics**.

### Where the delay comes from: p50 and p95 per segment

Turn on **Settings → Video & sound → Stats overlay**. Its last two lines show each segment's median (p50) and 95th percentile (p95) over the last 60 seconds, in ms:

```
60 s p50/p95 ms · RTT 15/34 · Jitter 3.3/11 · Buffer 24/50 · Decode 4.2/7.7 · Input RTT 7.3/17 · Dropped 3
Capture and encoding are not included
```

p50 is the usual value. p95 is the value that the worst 5% of the seconds go above: a p95 far above p50 means spikes, which you feel as stutter.

| Segment | What it measures | When it is high, look at |
|---|---|---|
| **RTT** | Round trip of the video connection (`currentRoundTripTime` of the selected candidate pair) | The network between your device and the server: Wi-Fi signal, cellular, a VPN, or a relay. Diagnostics shows the ICE server type |
| **Jitter** | How unevenly video packets arrive (`jitter` of the video `inbound-rtp`) | Wi-Fi interference or a busy network. Use 5 GHz or a cable. If it stays high but no packets are lost, set **Receive buffer** to `40 ms`. When packets are lost, `Auto` is better |
| **Buffer** | Time frames wait in the browser's receive buffer (`jitterBufferDelay / jitterBufferEmittedCount`) | It follows jitter and the **Receive buffer** target. Far above the target means the network is uneven. Check that **Keep sound and video in sync** is off |
| **Decode** | Time to decode one frame (`totalDecodeTime / framesDecoded`) | Your device. Pick a lower quality preset and close other apps. Line 1 of the overlay names the decoder in use |
| **Input RTT** | Round trip of a ping over the input path (the whole round trip, not half) | The same network as RTT. If it is far above RTT, line 5 probably shows `WS`: UDP is blocked and input goes over WebSocket |
| **Dropped** | Frames the browser dropped in the 60 seconds (`framesDropped`). A count, not ms | Your device cannot keep up: pick a lower quality preset |

- One sample per second while the overlay is on and the tab is visible. Turning the overlay off stops collecting and discards the samples.
- `—` means the browser does not report that value (Safari and Firefox leave some out) or nothing has been measured yet.
- Capture and encoding on the server are not included: the browser cannot measure them.
- While the overlay is on, **Settings → Diagnostics** shows the same line as **Delay by segment**, and **Copy Diagnostics** includes it. **Download Log Bundle** does not: the server builds it and never sees the browser's numbers.

### What these values leave out

The browser cannot see these parts, so they are **not** in the numbers above:

- Capture card processing and encoding on the server (before the frame leaves).
- Drawing the decoded frame and the display's own delay (after decode). The stats overlay's display delay line covers part of this.
- Bluetooth from the server to the Switch (about 8–16 ms) and the game's own reaction time, for input.

Halving a round-trip time also assumes both directions take equally long. Treat the lines as a lower bound and as a way to compare networks, settings, and devices. For the real end-to-end number, film it.

## Glass-to-glass delay with a phone's slow-motion camera

Glass-to-glass is the time from a picture appearing on the Switch's own output to the same picture appearing on your device. You need a second phone that records 240 fps slow motion (one frame = 4.2 ms).

1. Show the Switch picture on a TV or monitor at the same time as on your device. Capture cards with HDMI passthrough do this. Turn on the TV's game mode so that its own delay stays small.
2. Put your device next to the TV so that one camera sees both screens.
3. Show something that changes abruptly, such as moving the cursor on the HOME menu or opening a menu.
4. Record in 240 fps slow motion.
5. Step through the recording frame by frame. Count the frames from the change on the TV to the same change on your device, and multiply by 4.2 ms.
6. Repeat 5–10 times and take the median. One reading is only accurate to about one frame of the camera plus one frame of each screen.

The result still contains the difference between the two screens' own delays. A TV outside game mode can be slower than the stream, which gives a number that is too small or even negative.

**Without passthrough** you can measure the whole loop instead: film your thumb on the controller and your device's screen in one shot, and count the frames from the button reaching the bottom to the first change on screen. This includes the input path, Bluetooth, the game's reaction, and the video path. Do the same with a real controller and the Switch on a TV to see how much the remote path adds.

## Our measurements

The table in the [README](../README.md#latency) lists what we measured and how.

## Network conditions we tested

We opened the page of a running server in Chrome on a PC, emulated the connections below, and watched each for about one to three minutes. Every cell shows the server's LAN address / its Tailscale address. The server encodes on a GPU, the picked preset is `1080p 60fps · 10Mbps`, and auto quality is on.

| Connection | What was added | First picture | Frames per second (start → end) | Picture frozen | Input round trip | Auto quality and recovery |
|---|---|---|---|---|---|---|
| Wired | Nothing added | 3.7 / 2.8 s | 50 → 51 / 54 → 54 | 0 / 0 s (of 60 s) | 25 / 14 ms | no change |
| Poor Wi-Fi | 10–90 ms round trip that keeps changing, 2% loss | 3.9 / 2.9 s | 16 → 33 / 29 → 24 | 14 / 11 s (of 75 s) | 81 / 71 ms | first step at 23 s, down to 720p30 / first step at 24 s, down to 720p30 |
| 5G away from home | 40–60 ms round trip, 0.2% loss | 9.6 / 2.6 s | 26 → 50 / 50 → 49 | 6 / 0 s (of 60 s) | 60 / 69 ms | no change |
| LTE | 70–110 ms round trip, 0.5% loss | 1.9 / 2.6 s | 32 → 13 / 38 → 37 | 27 / 3 s (of 60 s) | 112 / 102 ms | no change |
| Narrow line (8 Mbps) | 8 Mbps, 40–60 ms round trip, 0.2% loss | 2.2 / 4.8 s | 2 → 51 / 0 → 16 | 31 / 38 s (of 90 s) | 68 / 197 ms | first step at 22 s, down to 1080p60 (6 Mbps) / first step at 20 s, down to 1080p60 (6 Mbps) |
| Crowded LTE | 3 Mbps, 100–160 ms round trip, 3% loss | 58 / 62 s | 0 → 14 / 0 → 15 | 72 / 64 s (of 90 s) | 175 / 165 ms | first step at 17 s, down to 540p30 / first step at 16 s, down to 540p30 |
| Far away or relayed | 200–220 ms round trip, 0.2% loss | 1.9 / 5.0 s | 24 → 35 / 20 → 30 | 28 / 38 s (of 60 s) | 227 / 235 ms | first step at 35 s, down to 1080p60 (6 Mbps) / first step at 37 s, down to 1080p60 (6 Mbps) |
| Very slow | 1 Mbps, 100–120 ms round trip | 93 / 86 s | 0 → 0 / 0 → 2 | 90 / 89 s (of 90 s) | 184 / 407 ms | first step at 17 s, down to 540p30 / first step at 18 s, down to 540p30 |
| 10 s outage | LTE that drops for 10 seconds | 2.7 / 1.8 s | 33 → 38 / 38 → 35 | 18 / 22 s (of 65 s) | 107 / 105 ms | video back in 4.0 s, input in 0.8 s / video back in 3.9 s, input in 0.8 s |
| Network change | Wi-Fi, 3 seconds offline, then LTE | 0.6 / 1.8 s | 53 → 40 / 54 → 34 | 6 / 10 s (of 58 s) | 96 / 97 ms | video back in 1.0 s, input in 0.5 s / video back in 1.1 s, input in 0.3 s |

- **50–54 fps on wired:** the server sends 60 fps and WebRTC receives and decodes 60 fps (`framesReceived` and `framesDecoded` in `inbound-rtp`), while the table counts frames composited to the screen (`presentedFrames` from `requestVideoFrameCallback`), where Chrome on the test PC dropped 6–7 decoded frames per second (`droppedVideoFrames`) before display.
- **A connection that loses packets, or is slower than the preset:** auto quality takes the first step down after 15 to 25 seconds. On a 3 Mbps connection it takes about a minute, step by step, until the first picture.
- **1 Mbps is too slow for video.** The lowest preset already needs 1.2 Mbps, plus 0.13 Mbps for sound. Turn on **Controller only (video off)** in Settings there.
- **A long round trip without loss** lowers one step at most. The picture still freezes often, because a lost packet takes a whole round trip to be sent again.
- **The receive buffer now helps with that.** The table is from v0.8.0, when **Receive buffer** `Auto` was always 20 ms (40 ms on cellular). While lost packets are sent again and arrive too late, `Auto` now adds one round trip, up to 120 ms in total. With the same connections and a test picture, frames per second went from 40 to 49 on poor Wi-Fi, 42 to 57 on LTE, and 41 to 49 far away, where the picture usually froze for about 1 instead of 16 seconds in a minute. During that time the picture came 40 to 90 ms later. Good connections did not change. Crowded LTE did not get better: there the quality has to come down first.
- **Poor Wi-Fi and LTE** changed the most from run to run: with the same settings, the picture was frozen for 10 to 35 seconds out of 75 on poor Wi-Fi, and for 3 to 27 seconds out of 60 on LTE.
- **After an outage** the same connection goes on: input is back within a second, the video within a few seconds. The frozen time in the last two rows includes the outage itself.
- The input path was UDP (DataChannel) almost all the time. It used WebSocket for a few seconds in two tests (far away, and after the 10 s outage) and then went back.

The connections are emulated, so a real mobile network can be better or worse. To measure your own server, run `python tests/net_profiles.py <address>` from the repository (needs Python, Playwright, and Chrome). It only watches and never presses a button.
