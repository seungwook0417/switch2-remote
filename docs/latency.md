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
| **Jitter** | How unevenly video packets arrive (`jitter` of the video `inbound-rtp`) | Wi-Fi interference or a busy network. Use 5 GHz or a cable. If it stays high, set **Receive buffer** to `40 ms` |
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
