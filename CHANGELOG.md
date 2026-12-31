# Changelog

## Unreleased

### Changed
- The `encoder` image is no longer published. Its ffmpeg comes from the LinuxServer image, which is built with parts that may not be redistributed (`--enable-nonfree`). `docker compose up -d` now builds it on your host the first time: Docker downloads the same image from LinuxServer and adds one script. Install and update commands stay the same, but the host needs `git`
- New app icon, drawn for this project, and the installed app is called **switch2-remote**. An app already on your home screen keeps working, so you do not have to do anything. Chrome on Android updates the icon and name by itself if the app was installed over HTTPS, and may ask you first. On iPhone and iPad they change only when you remove the app and add it again. That can delete the settings saved in it, such as the access token, button mapping, and on-screen controller layout
- Rumble on Xbox gamepads uses a new curve that raises weak values. From 10% strength up it stays within 3 points of the old one; weaker rumble is a little softer

### Added
- `THIRD_PARTY_NOTICES.md` in `nxbt/` and `moonlight-bridge/`, also inside the images: code by others, the license of each package, and where to get the source code. The AMD notice for the Sharpen filter was missing
- Four screenshots in the README and the Wiki show a drawn picture instead of game covers. The demo on the project site and at the top of the README still shows game covers, but they are blurred

### Fixed
- In the Moonlight app, an idle gamepad no longer moves to a seat because the Switch buzzes that seat once as it connects. Rumble on a seat now counts as a turn from 5 seconds after it connects, as in the browser since v0.8.1

## v0.8.1 — 2026-12-28

### Changed
- Smoother picture on connections that lose packets. The **Auto** receive buffer now waits long enough for packets that are sent again: while they arrive too late and the picture stutters, it adds one round trip, up to 120 ms in total, and goes back a little over 30 seconds after that stops. In our tests, frames per second on the screen went from 40 to 49 on poor Wi-Fi, 42 to 57 on LTE, and 41 to 49 on a far away connection, and the picture came 40 to 90 ms later during that time. Sound does not wait with it, so it runs up to about 90 ms further ahead of the picture then. Good connections keep the delay they had. If you prefer the lowest delay everywhere, pick `20 ms` in **Settings → Video & sound → Receive buffer**
- An automatic seat is now one that the Switch has connected, if such a seat is free. This goes for the first seat of a gamepad, and for the keyboard or the on-screen controller when you start using it. Before, they took the first free seat even when it was not connected. A seat you picked, or one the gamepad remembers, stays as it is
- Settings stay open after you change the controller type, so you can go on with the next seat

### Fixed
- Follow the Turn no longer mistakes the rumble of a seat that has just connected for a turn. The Switch buzzes such a seat once, and when the server was busy the buzz could look long enough to pull an idle gamepad there. Rumble on a seat now counts from 5 seconds after it connects
- On a phone held upright, the **!** button no longer slides out of the seat bar while another device is playing. The bar now says **Others** instead of **Other devices (1)**. The number of devices is still in Settings, and screen readers read it on the bar
- **Assign seats** and the window that a tap on the bar opens now say when another device takes a seat you are assigning, and leave that seat out. Before, it was saved for both without a word. To share a seat on purpose, tap it again
- Giving a gamepad one more seat on screen no longer saves the seats it had only learned with the shortcut
- When the server comes back with fewer seats because an adapter is unplugged, only the gamepads on the missing seats move, and they return with the seats. Before, the others went back to the first of their seats
- After a short Wi-Fi drop, your own seats no longer show as used by another device. The server keeps a dropped connection for about 7 seconds, and the page counted it as somebody else
- `nxbt` uses much less CPU: in our tests 12% of one CPU core instead of 66% with four seats waiting for a sleeping Switch, and 31% instead of 94% with one seat playing. The server reads each seat's state hundreds of times a second, and every read opened three new internal connections. Now it keeps one open
- The published `encoder` image gives video again. The 0.7.1 and 0.8.0 images gave none: ffmpeg 9.1 in them refuses an option that the encoder uses for the capture card (`-thread_queue_size`), so `ffmpeg` stopped at once and was started again every 2 seconds. The images up to 0.7.0 contain ffmpeg 9.0.2 and are not affected. An image you built yourself has the same problem if Docker downloaded the ffmpeg base image on or after 2026-12-22. The image now stays on ffmpeg 9.0.2, and a new one is published only if its ffmpeg accepts the capture options
- `encoder` uses much less CPU with VAAPI (Intel and AMD GPUs): 22% of one CPU core instead of 60% in our test on an Intel UHD 630 with a 30 fps picture. With a 60 fps picture, as a real capture card sends it, it now uses 38%. Each of the five quality presets copied the same picture to the GPU. Now it is copied once and shared. Resolutions, bitrates, keyframes, and sound stay the same. NVIDIA, x264, and `LADDER=off` work as before
- A seat no longer comes back late and with another player number when you press **Wake Switch** within about 20 seconds of the Switch going to sleep. The server was still calling the Switch for the lost seats, and it stopped that call just as the Switch woke up and answered. The next calls from that seat then failed for about 20 seconds. Now the server stops calling before it sends the wake signal, and starts again from 1P after it. A seat that the Switch refuses up to three times after waking keeps its turn too
- **Reconnect 4 seats** keeps the order from 1P, also while the server is making one of those seats again. That seat used to connect first. A seat that waits for pairing is left alone
- Passing a lost seat with the gamepad shortcut while you hold a button no longer makes that seat call the Switch. Only a new press does, in the browser and in Moonlight. A page that was already open during the update needs a reload for this
- The `moonlight-bridge` container stops in under a second instead of 11. It ignored the stop signal, so Docker waited 10 seconds and then killed it. A button held at that moment is still released

## v0.8.0 — 2026-12-23

### Added
- The page now says why a seat cannot reconnect to the Switch, instead of only "Connecting": **No answer (asleep or off)**, or **Refused (pairing problem)**. Any other error shows its Linux name. The text stays the same while the server keeps retrying. After a refusal the admin is asked to re-pair and **Wake Switch** is not shown, because that Switch is awake. When the Switch keeps dropping a seat right after it connects, the page says **Not accepted (player count or controller type)** and does not ask to re-pair: the game does not use that seat, or not with that controller type. Watch and seat links show only the reason. Diagnostics and the log bundle include the reason, and the `nxbt` log gets one line each time it changes, never the address
- New lowest quality preset for very slow networks: `540p 30fps · 1.2Mbps` (960x540), on every encoder. Auto quality can go down to it. With a GPU encoder it adds about 5% more pixels to encode
- Press a button on a seat that lost the Switch, and it reconnects right away, like a real controller. Before, you waited for the next automatic try (45 to 300 seconds) or pressed **Reconnect Now**. It works from the browser and from Moonlight, at most once every 10 seconds per seat. Sticks and a button you keep holding do not count
- When the Switch gave a seat another player number than its own, the page says so: **Game 4P** on the seat button, and **Player 4 on the Switch** in the seat's row in Settings, with a line on how to match the numbers
- `tests/net_profiles.py` measures a running server on ten emulated connections (from wired down to 1 Mbps, an outage, a network change): picture, sound, input delay, auto quality, and recovery. It only watches, prints the tables in `docs/latency.md`, and is not part of CI
- Two gamepads for 3 or 4 players: a gamepad can play several seats. Reach a seat with the shortcut and press any button there, in the browser or in the Moonlight app. In the browser you can also tap a seat in the bar, or use Settings → Seats & Switch connection → Assign seats, and press L1 + R1 on the gamepad that should play it
- A gamepad buzzes its seat number when it gets or changes a seat (1P once, 4P four times)
- Settings → Seats & Switch connection → Assign seats asks for every seat from 1P in large type, and saves them together at the end
- When a second new gamepad connects, a message says which seat it got and where to change it

### Changed
- When the Switch goes to sleep and drops the connection, the `nxbt` log shows one line instead of a full traceback. Other errors still log the full traceback
- With a GPU encoder, auto quality now works per device: only the device with the bad connection goes down, and only that device shows the notice. Before, the worst connection lowered the quality for everyone. Devices on a watch link are included now, for their own picture only. The preset picked in Settings and the auto quality switch are still server-wide: the preset is the ceiling for every device, and changing either one brings every device back to it. A lowered device keeps its step when it reconnects or reloads the page within 8 minutes. For this the page keeps a random number in the browser, and the server holds it in memory only. Diagnostics shows how many devices are on each preset. With x264 or `LADDER=off` every device still changes together, as before. A page that was open during the update stays on the picked preset until you reload it
- The gamepad shortcut for changing seats is now two buttons: hold Create / View / − and press L1 / R1. The left stick click is no longer needed, but still works. Same in Moonlight
- With two or more seats, − is sent to the Switch when you release it, or once you have held it for 0.8 s, so the shortcut does not open a menu in the game. With one seat, or on a seat link, − is sent right away as before
- With several gamepads on one device, the seat shortcut moves only the gamepad you press it on. It goes to a free seat first, then swaps with your other gamepad, and joins another device's seat only when nothing else is left. Same for Moonlight gamepads
- The settings window now has a short first screen and four groups instead of eleven menus. The first screen keeps quality, auto quality, video off, and the language. While a seat is lost, it also has a button that reconnects the seat in one press. The groups are **Seats & Switch connection**, **Controls**, **Video & sound**, and **Share links · Moonlight**. Apart from the seat settings under **Removed**, every setting is still there, and what you saved stays as it was
- **Seats & Switch connection** has one line per seat with its state and one button: **Reconnect**, or **Cancel** while the seat waits for pairing. Press a button on a gamepad and its row lights up, so you can tell two gamepads of the same model apart
- **Disable A/V sync** is now **Keep sound and video in sync**, with the switch the other way round. Your choice stays the same
- When the game does not take a seat that this device uses, the first screen of the settings says so (`1P not accepted`), and the seats page says what to change. Such a seat does not count as lost, because reconnecting does not help it
- Diagnostics and share links now call seats **1P** to **4P**, like the rest of the page (**Play 3P** instead of **Play Seat 3**)
- In settings, Back, `Esc`, and a tap outside go up one level, and Back and Close stay on screen while a long page scrolls
- Follow the Turn works with several gamepads: only the gamepad that plays the rumbling seat moves. It turns on by itself when several gamepads share the seats, and stays off once you turn it off
- Follow the Turn tells a turn from other rumble by rules taken from real recordings, so effects and answers to your own input no longer move a gamepad
- Moonlight: `TURN_FOLLOW` is now on by default, and a gamepad moves only to seats where you pressed a button on it. With one gamepad, press a button once on each seat first. `TURN_FOLLOW=0` turns it off
- With two or more gamepads, tapping a seat on the top bar asks who plays it. The gamepad that presses L1 + R1 takes that seat too, or swaps all its seats with the gamepad sitting there. A seat a gamepad already has is reached without asking. It used to move the first gamepad, whoever tapped

### Removed
- Settings: the seat picker for each gamepad, the default seat, and the seat reset. Use the seat bar or Assign seats; running it again starts over

### Fixed
- With two or more Bluetooth adapters, the server starts right away and seats no longer block each other. Before, one seat waiting for pairing kept every other seat from starting, so the page on port 8080 never opened, and a seat that dropped could not reconnect until the waiting seat was paired.
- A seat reconnects through its own Bluetooth adapter. Before, Linux could pick another adapter, and the Switch never answered (`EHOSTDOWN`)
- Each seat has its own D-Bus connection. Sharing one could end in "Connection was disconnected before a reply was received" and restart the container. When an adapter cannot be opened, only that seat fails and retries
- When the Switch drops every seat at once (sleep, or opening **Change Grip/Order**), all seats are recreated, one after another. Before, some failed with a D-Bus error and came back only 45 seconds later, and saving the seat settings could fail
- Registering a sideways Joy-Con R now finishes. Before, the Switch showed it as registered, but the server stayed on "Connecting" and sent no input
- Registering a seat no longer gets stuck. In rare cases the Bluetooth adapter refused every call from the Switch although everything looked normal, and **Re-pair** did not help. The server now turns that seat's adapter off and on (about 0.1 seconds) each time the seat starts to wait for pairing. Other seats stay connected
- Registering is faster: about 7 seconds on average instead of 25 in our test (four seats, 12 tries). While a seat waits for pairing, its adapter listens for the Switch more often, and it goes back to normal once the seat is connected
- With several Bluetooth adapters, a seat now stays with its adapter. Seats were given out by `hci` number, which can change on a reboot, so 1P could move to another adapter together with the wrong controller type. The server now remembers each adapter's address in its settings file (`bt` volume only, never in logs or diagnostics). An unplugged adapter keeps its seat, and the seat comes back by itself within about a minute after you plug the adapter in again. The first start after this update keeps the order of that moment, so update before you reboot the server
- **Wake Switch** and its registration use the first seat adapter that supports extended advertising, instead of always the 1P adapter. Before, they failed when 1P was a Bluetooth 4.0 dongle
- When the Switch is awake (it answered and the reconnect failed, another seat is connected, the Switch just dropped or refused this seat, or a server restart cut its connection), a failed reconnect tries again after a few seconds (up to 3 times when the Switch answered, and once before letting the next seat go when there was no answer) instead of waiting 45 seconds. After that, and when the Switch is asleep, the wait is as before (45 seconds, doubling up to 300)
- With several seats, 1P reconnects first, then 2P and so on, after a restart, after sleep, when the Switch drops every seat at once, and when you reconnect several seats by hand at once; pressing **Wake Switch** while a later seat was being reconnected could connect that seat before 1P, and now also starts over from 1P. The Switch numbers players in the order they connect, so 1P to 4P now normally match its player numbers (before, the order was random, and 1P often came back last). A seat that gets no answer lets the next one go after that try
- Changing the controller type, **Re-pair**, and reconnecting by hand now work while the seat is reconnecting by itself. Before, the server dropped the command without telling you. It now runs right after the current attempt
- With several seats, a seat that the Switch drops within 10 seconds of connecting, 3 times in a row, waits longer before each new try (15 seconds, doubling up to 300). This happens in games that accept only Joy-Con. Before, it reconnected without end and kept the other seats from pairing. Pressing a button on that seat, opening the page, or pressing **Reconnect** on its line still tries right away
- A seat no longer reconnects over its old Bluetooth link. The link stays up for about 2 seconds after a seat closes, so after a server restart, or after cancelling a **Re-pair** right away, the new controller could attach to it. The page then said connected, but the Switch ignored the input or dropped the seat half a second later. The server now waits until that link is gone, 5 seconds at most
- **L** and **R** now work with a sideways Joy-Con. They were sent as the **SL** and **SR** of the other Joy-Con, so the Switch ignored them: no items or drift in *Mario Kart 8 Deluxe*, and no **SL+SR** on the controller screen
- Gamepads that the browser does not recognize as standard use the buttons picked in **Button remapping** for the seat and shake shortcuts. Before, the button numbers were fixed and could be the wrong ones
- In Safari, a press on **Register Switch Wake** was sometimes ignored. The page wrote the button's text again every second, and Safari drops a press when that happens under the finger. The text is now written only when it changes
- Opening the page no longer restarts a reconnect that is still running
- With several seats, a registered seat that waits for its turn to reconnect now says **Connecting** instead of **Waiting to pair**. It does not have to be registered again
- Auto quality now goes down on a connection that loses packets. Lost packets that were sent again were not counted, so a connection with 2% loss showed 0% and nothing changed. Loss is now measured over the last 10 seconds in whole percent and includes them. The **Unstable network** mark uses the same value
- On a connection too slow for the picked preset, the quality now goes down step by step until the picture plays. Before, the page gave up on every connection before it could report the problem, so the quality stayed at the top and the picture never came
- The page reconnects the video again when the picture freezes for 3 seconds while video data still arrives. This had stopped working, because current Chrome keeps the video clock running without new pictures. After a short outage the same connection goes on, which is faster
- When the picture is already frozen, a quality change closes the old stream first, so a slow connection is free for the new one
- A device that only has the page open no longer holds 1P. If another device has taken that seat when somebody starts using its keyboard, the keyboard moves to a free seat
- Two devices that join at the same moment no longer stay on the same seat
- Two gamepads that remember the same seat no longer start on it together. The one that connects later takes a free seat, and what it remembers stays

## v0.7.1 — 2026-12-22

### Fixed
- The encoder recovers by itself when the capture card sends no usable frames. After a server reboot or after plugging the card in again, `ffmpeg` could keep running without sending any video, and nothing restarted it. Now, when the encoded frame count does not grow for 20 seconds, the encoder logs the reason and opens the card again. After three times in a row without a new frame, it also detects the capture format again (`CAPTURE_FORMAT=auto` with a cached format)

## v0.7.0 — 2026-12-22

### Added
- Settings → Display & language → Sharpen (off by default): draws the video on a WebGL2 canvas with AMD FidelityFX CAS, so a soft picture at low quality such as 720p looks crisper, with one strength slider. Off shows the plain video exactly as before. Diagnostics shows the drawing time per frame and how far the sharpened picture is behind the plain video (about 1 ms and under one screen refresh on an integrated GPU). Without WebGL2, or when drawing fails or the graphics context is lost, the plain video is shown
- A gamepad's own gyro now works in the browser: Settings → Motion → Connect gamepad gyro reads the gyro and accelerometer of a DualSense, DualShock 4 or Switch Pro Controller over WebHID (Chrome or Edge on a PC or Mac) and sends them as Pro Controller motion to that gamepad's seat. The gyro's zero point is set whenever the gamepad lies still for a second, so a resting gamepad does not drift. Browsers without WebHID (iPad and iPhone, Firefox, Chrome on Android) hide the button and say why; on an iPad, Moonlight carries the DualSense gyro. Not yet checked with real controllers
- Button remapping for Moonlight gamepads (Settings → Moonlight Pairing → Button remapping, admin only): per controller number, pick which gamepad button sends each Switch button, or press **Match Xbox letters** once to swap A/B and X/Y. Saved on the server and applied within a second without restarting anything. Defaults are unchanged (by position), and settings files from v0.6.1 load as before
- Stats overlay: two more lines show where the delay comes from, as the p50 and p95 of the last 60 seconds per segment (video round trip, jitter, receive buffer, decode, input round trip) and the frames dropped in that time. Sampled once a second only while the overlay is on. Values a browser does not report show `—`. Capture and encoding are not included. With the overlay on, Diagnostics and Copy Diagnostics show the same line. What each segment means and where to look when it is high: [Measuring latency](docs/latency.md)
- Share links can expire: pick 1 hour, 24 hours, 7 days, or Never (the default) when creating a watch or seat link. The list shows the time left. At the expiry time the server deletes the link, refuses its token on `/ws`, `/whep`, and `/ice`, and disconnects everyone using it. The server's clock decides; links created before have no expiry
- Diagnostics → Download Log Bundle (admin only): one zip with the diagnostics JSON, the `nxbt` server's recent log (the last 2000 lines, kept in memory), and the encoder, mediamtx, and Moonlight state that `nxbt` can see. Tokens, TURN address and credentials, MAC addresses, the page's host name, and public IPs are hidden. No new container permission: for other containers use `docker compose logs <service>`
- On-screen controller → Edit Button Layout: drag each button, stick, or the D-pad to move it, tap one to hide or show it, and reset to the default. Saved per device, separately for landscape and portrait, as a share of the screen size. A keyboard works too (Tab, arrow keys, Enter). The on-screen controller and the keyboard send no input while you edit. The size and opacity sliders work as before
- Images are now built for arm64 as well as x86-64 (`nxbt`, `encoder`, `moonlight-bridge`). On arm64 the encoder uses x264. The Moonlight profile stays x86-64 only, because the Wolf image has no arm64 build

### Changed
- Changing the quality no longer pauses the video with a GPU encoder (VAAPI, NVENC). The encoder now encodes all four presets at once, and the browser connects to the new quality before it switches, so the picture does not freeze or go black. Before, every change, by hand or by automatic quality, restarted `ffmpeg` and paused the video for 1–3 seconds. In a local test with synthetic video the longest gap between frames at a change went from 2.2–3.1 s to 50–67 ms. The GPU encodes about 2.7 times as many pixels for this. `LADDER=off` goes back to one preset. With x264 (CPU, arm64) it is off by default and a change still pauses the video. Moonlight now always reads the 1080p60 stream; the quality setting no longer restarts its picture
- The encoder no longer needs an Intel GPU. It picks the H.264 encoder by itself at start: Intel or AMD VAAPI (`iHD`, then `radeonsi`), then NVIDIA NVENC, then x264 on the CPU. It encodes a test picture with each and uses the first that works. The encoder log and Settings → Diagnostics show the one in use. `ENCODER=vaapi|nvenc|x264` forces one. Quality presets, automatic quality, and low-latency encoding mean the same on every encoder (same resolution, frame rate, bitrate, and buffer). NVIDIA: the compose file has a commented GPU block to uncomment (needs the NVIDIA Container Toolkit)
- Moonlight: no second encode with H.264. When **Video codec** in the Moonlight app is H.264, `wolf` now sends the encoder's H.264 as it is instead of decoding and encoding it again. Less delay and GPU load, and no second quality loss. The picture then follows the quality preset in Settings, not Moonlight's resolution and bitrate, and after packet loss it can freeze until the next keyframe (up to 2 seconds). HEVC and AV1 work as before (decode and encode again), so pick HEVC on a network that drops packets. An existing `wolf` volume is updated at the next start, and paired devices stay paired
- Seat links can no longer press the HOME and Capture Buttons; only the admin can. The server drops those two buttons from a seat link's input over WebSocket and DataChannel and passes the rest, and the on-screen controller hides them on a seat link. Installs without `TOKEN` and Moonlight are unchanged

### Fixed
- On-screen controller on a near-square screen (Galaxy Fold inner display): the controller, full screen, and settings buttons no longer stack up into the top-center row; they now sit in one row between the D-pad and ABXY, level with them. The D-pad arms now have the same size, gap, border, and rounded corners as ABXY, so the left side (stick + D-pad) mirrors the right side (ABXY + stick) on every screen. The **Shake** button is now a round icon button (a vibrating phone) like the other top-center buttons. Saved button layouts still apply
- `nxbt` no longer crashes with "Too many open files" after hours of retrying a sleeping Switch. Each retry recreates the controller, and `nxbt` kept about 4 file descriptors of every removed controller open, so after about 130 retries (10 hours) the server died and the controller disconnected. Removed controllers now release them
- `docker compose run --rm nxbt check` no longer fails when there is no Intel VAAPI: it reports it as skipped

### Upgrade notes
- Download the new compose file as usual (`compose.image.yml` at `v0.7.0`): the `encoder` service lost its fixed `LIBVA_DRIVER_NAME` and gained `ENCODER` and `LADDER`. Keep your `.env`
- AMD, NVIDIA, and arm64 are not tested on real hardware yet

## v0.6.1 — 2026-12-19

### Fixes
- Two devices no longer end up on the same seat by themselves: when the seat a gamepad remembers is held by another device, the gamepad takes the next free seat and remembers that one. Before, two devices that had each played alone both returned to 1P, 2P stayed empty, and both rumbled on 1P's turn. A seat you pick yourself can still be shared
- Moonlight: gamepads keep their seats when `moonlight-bridge` restarts mid-session. Before, the controller numbers were counted again from the device order, so seats could move up or swap. The bridge now writes the numbers to the new `bridge` volume. To update, download the new compose file as usual; it adds the volume

## v0.6.0 — 2026-12-18

### Several gamepads
- Gamepads get their seats by themselves: in a browser, each gamepad takes the next free seat (1P, 2P, 3P) in the order it connects and the page remembers it, so the same gamepad returns to the same seat after a reconnect or a reload. A seat you pick yourself wins over the automatic one, a seat link keeps the seat the server gave it, and the seat picker no longer opens once a gamepad has a seat
- Moonlight: seats follow the controller number (controller 1 is the first free seat), and a gamepad that reconnects returns to its seat. Before, a waiting gamepad could take over a seat another one had left
- Follow the Turn (off by default): one idle gamepad moves to the seat that rumbles, so one gamepad can play 2 or 3 seats in a turn-based game. It does not move when your own seat or two seats rumble together. Browser: Settings → Slots. Moonlight: `TURN_FOLLOW=1`
- Moonlight gamepads can change seat with the same shortcut as the browser (hold − + left stick click, press L / R)
- The start screen accepts a gamepad button where the browser counts it as a user action (Chrome, Edge); other browsers show that one tap is needed
- Docs: a figure and the limits (one Bluetooth adapter per seat, identical gamepads are told apart only by connection order in a browser, no gamepad rumble in iPad Safari)

### Fixes
- Two gamepads in one browser no longer end up on the same seat: a gamepad that sat on a seat automatically makes way when you put another gamepad there yourself, a gamepad set back to automatic does not return to a seat another one took meanwhile, and a gamepad that reconnects does not join a seat given away while it was gone
- When the server comes back with fewer seats (an adapter was removed), gamepads keep their remembered seats and return to them once the seats are back. Before, the remembered seat was overwritten
- A seat moved by Follow the Turn ends when a second gamepad connects or the gamepad disconnects, so the new gamepad does not land on the same seat
- Seat links: the seat shortcut and `[` / `]` no longer show "now on 2P" (input always stayed on the link's seat), and a seat link receives only its own seat's rumble
- Deleting a link disconnects its devices at once, also while the video server is slow to answer
- Moonlight: when the number of seats changes, gamepads are seated again by controller number, so two gamepads cannot be left sharing one seat while another has none
- Moonlight: the button that creates the gamepad (the first press) reaches the Switch even when it is released quickly
- Moonlight: a rumble stop that failed once is retried, so a gamepad cannot keep rumbling
- Moonlight: `TURN_FOLLOW=off`, `false` or `no` now mean off (only `1`, `true`, `yes`, `on` turn it on)
- Tests: several browsers against the real server (with a fake Bluetooth layer) cover seats per device, seat and watch links, link deletion, Follow the Turn, and seats shrinking and returning

### Moonlight
- Moonlight: fixed a black screen when the app picks HEVC (its default on many devices). Wolf's default HEVC setting (`target-usage=6`) fails from the first frame on some Intel GPUs such as UHD 630; the `wolf` service now sets a value that works at every start, also in a config that already exists
- Moonlight pairing: the pairing screen now says what to do when a PIN did not lead to a paired device (the request was one Moonlight had stopped waiting for, after which the app shows error 400 once), and the docs explain it

## v0.5.0 — 2026-12-18

### Moonlight
- Connect with [Moonlight](https://moonlight-stream.org) as well as the browser (optional, off by default): the compose profile `moonlight` adds [Wolf](https://github.com/games-on-whales/wolf) as the Moonlight host and a small input bridge. Wolf reads the encoder's existing RTSP stream, so the capture card is still opened once, and the browser path is unchanged
- `moonlight-bridge` reads the gamepad Wolf creates for each Moonlight controller and sends it to a seat the same way a browser does: each controller takes the first free seat, up to the number of Bluetooth adapters. Buttons map by position, rumble comes back as two-motor rumble, and a DualSense-type pad's gyro and accelerometer drive the Switch motion controls. It connects as an admin when `TOKEN` is set
- Settings → Moonlight Pairing (admin only, shown when the profile is on): enter the PIN from the Moonlight app, see paired devices, and unpair one. It talks to Wolf's API through a socket in the `wolf-api` volume, which only `nxbt` and `wolf` mount
- Joy-Con seats work from Moonlight as they do from a browser gamepad: the bridge sends the Pro layout and the server turns it sideways
- Docs: [Connect with Moonlight](docs/configuration.md#connect-with-moonlight-optional) with ports, the Tailscale/LAN-only warning, and what differs from the browser; a connection figure for the Wiki

### Setup and docs
- `.env.example` lists every setting the compose files read, grouped and commented out, with its default and an example. The quick start is now three steps: download `compose.yml` and `.env` with one command, edit `.env` if needed, `docker compose up -d`. Moonlight is one line to uncomment
- README, the project site, and the Wiki show the two ways to play side by side (browser and Moonlight) and lead with what the project is good at: friends without a Switch joining from their own devices, and waking the console from the page
- The compose files now need Docker Compose 2.23.1 or newer (inline `configs` content), also when Moonlight is off. To update an existing install, download only the compose file, not `.env`
- New animated figures: one Switch with players on their own devices, the two ways to play, and PIN pairing

### Web app
- Settings → Keyboard shows the key mapping as a keyboard picture instead of a long table: each key carries the Switch button it sends, colored by group as in the Wiki figure, and it follows Button remapping. On narrow screens only the picture scrolls sideways

## v0.4.0 — 2026-12-17

### Remote access
- Play from outside your home without Tailscale: `ICE_URL` (with `ICE_USERNAME` and `ICE_PASSWORD` for TURN) sets one STUN or TURN server for both video and input, and `PUBLIC_HOST` advertises a port-forwarded address. Unset by default, which keeps direct connections only
- TURN credentials reach the browser only through `/ice`, which requires the access token and refuses other sites

### Sharing
- Watch and seat links (Settings → Share Links, only when `TOKEN` is set): the admin, who opened the page with `TOKEN`, creates a link that only watches (video and sound, no input, takes no seat) or one that plays a single seat. Neither can change quality, low-latency encoding, auto quality, controller type, pairing, reconnect, or wake, and neither can read `/diag`. A watch link's connection does not count for auto quality. The server checks the role on every request; the page also hides what a link cannot use
- Deleting a link disconnects everyone using it. Links are stored in `/config/links`. Without `TOKEN` nothing changes: everyone is an admin and there are no links

### Video and audio
- Auto quality (Settings home, on by default): lowers the quality preset one step when video packet loss of 2% or more or a round-trip time of 150 ms or more lasts 15 seconds, and raises it again after 60 stable seconds, never above the preset you picked. With several viewers the worst connection decides. A short notice shows each change
- Other viewers now reattach to the video right away when someone changes the quality preset, instead of after the 3-second stall check

### Web app
- Settings → Diagnostics: one screen with the state of the capture device (name, format, actual fps), Bluetooth adapter, Switch connection per seat, encoder, video stream and viewers, input path, access method, and version, each marked OK, Check, or Fail with a one-line fix. It reads the running services without stopping them
- Diagnostics shows delay as numbers: video delay (receive buffer + decode + half the round-trip time) and input delay (half the round-trip time to the server), in ms. [Measuring latency](docs/latency.md) explains the values, their limits, and how to measure glass-to-glass delay with a phone's slow-motion camera; the README lists our own measurements
- Copy Diagnostics button gives text for a bug report, without addresses, IPs, or tokens; the bug report form asks for it

### Server
- `mediamtx` API enabled on `127.0.0.1:9997` and encoder progress sent to `127.0.0.1:8990/udp`, both loopback only, for the Diagnostics screen. If you keep your own compose file, add `MTX_API: "yes"` and `MTX_APIADDRESS: 127.0.0.1:9997`

### Controller
- Button remapping (Settings → Button remapping): tap a Switch button, then press the keyboard key or gamepad button that should send it. Saved in the browser, the keyboard and each kind of gamepad separately, with one button to reset everything. Defaults are unchanged
- Wake a sleeping Switch 2 from the page: a Wake Switch button shows first when the Switch looks asleep, sends the wake signal of one of your Switch 2 controllers, and reconnects right away. Register once under Settings → Controller → Register Switch Wake. Needs a Bluetooth adapter with extended advertising
- Register Switch Wake has a **!** button that opens a how-to: what you need, the three steps with a drawing, how to use it afterwards, and what to check when it fails. The README has a full Wake the Switch 2 section
- While the Switch stays unreachable (for example asleep), the reconnect retry now backs off from 45 seconds up to 5 minutes instead of recreating the controller every 45 seconds, which could stall the Bluetooth daemon and restart the bridge every few minutes. Opening the page retries right away, and the interval returns to 45 seconds once connected
- A failed controller recreation now logs its traceback
- Fixed the bridge restarting by itself while the Switch sleeps: a controller process removed while waiting for the Switch stayed alive and kept querying the Bluetooth daemon, which broke the shared D-Bus connection after a few retries. Removed processes now exit before the next one starts
- After Wake Switch, the reconnect is retried as soon as an attempt fails (at least 3 seconds apart) for 60 seconds, instead of once right away and again 15 seconds later, so the controller connects when the waking console first accepts it
- The server log now has a line when a seat connects to the Switch and when it disconnects

### Docs
- README (English and Korean) reorganized: a shorter feature list, Quick start and screenshots near the top, a Documentation section, and links to the new Wiki.

## v0.3.0 — 2026-12-17

### Video and audio
- Selectable video receive buffer in Settings → Latency & stutter: Auto (20 ms on Wi-Fi, 40 ms on cellular), 20 ms, or 40 ms
- Stats overlay adds freezes, dropped frames, NACK and PLI counts, and the receive buffer target with the network type
- Controller Only mode: receives no video or audio, for using the device as a pad while watching on a TV or PC
- Unstable network mark at the top left when video packet loss reaches 2% or video or input round-trip time reaches 150 ms, even with the stats overlay off
- Fixed video staying on "Reconnecting" after switching apps on Android: requests time out after 10 seconds, and the video connection restarts when it stays down for 15 seconds or when you return to the page
- Fixed the browser tab never finishing loading in Chromium

### Controller
- Reconnect Now button retries the Switch connection without waiting for the 45-second retry
- Cancel Pairing restores the previous Switch address, so an accidental Re-pair can be undone remotely
- Short taps are no longer lost when a UDP packet drops: button changes are also sent over WebSocket
- The input connection is replaced when it stays silent for 4 seconds (for example after the network changes)
- `VIDEO_DEVICE` now also passes that device into the `encoder` container
- The bridge exits and restarts when its input loop keeps failing, instead of staying up without responding

### Web app
- Settings reorganized: a home screen with quality preset, stats overlay, controller only, and reconnect, plus a list of sections that each open their own screen and show their current value. Two columns on wide screens; all on/off settings are switches
- Stick deadzone and on-screen controller size and opacity moved to their own slider screens, so scrolling settings cannot change them by accident
- Top buttons, status line, and seat bar stay off the game picture: placed below the video on portrait and near-square screens, hidden after 3 seconds elsewhere
- PC opens in a window by default, with a fullscreen button, `Shift+F` / `Alt+Enter`, and a "Fullscreen on start" setting
- Screen wake lock is requested again after returning from another app

### Security
- Optional access token: set `TOKEN` and only devices that open the page with a matching `?k=` can watch and control
- `/ws` and `/whep` requests from pages on other sites are refused (Origin check)

### Project
- Prebuilt Docker images on the GitHub Container Registry (`ghcr.io/seungwook0417/switch2-remote/nxbt` and `/encoder`, x86-64) and a `compose.image.yml` that runs them without cloning or building
- Tests run on every pull request (server tests and Playwright web UI tests)
- Pinned versions for pip packages, NXBT 0.1.4, and MediaMTX 1.22.1
- README shortened, with details moved to `docs/`

### Known limitations
- The access token travels in the address; use HTTPS when connecting from outside your network
- Multiple players are still tested with one adapter only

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
