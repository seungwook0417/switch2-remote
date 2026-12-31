"""Builds the Pages site: the home page from the template below, the installation guide from install.html and install.ko.html
and the API reference from openapi.yaml and api-example.html (all next to this file), each in English and Korean, and sitemap.xml.
Needs PyYAML. Run from the repo root: python docs/_src/site.py ."""
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(sys.argv[1])
GH = "https://github.com/seungwook0417/switch2-remote"
SITE = "https://seungwook0417.github.io/switch2-remote/"
WIKI = GH + "/wiki"
VER = re.search(r"^## v(\S+)", (REPO / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)  # latest release
REL = GH + "/releases/tag/v" + VER
GUIDE, API = "@install", "@api"  # links to the installation guide and the API reference, made relative to each page in build()
SWAGGER = "swagger-ui-5.36.0"  # unchanged files of the npm package swagger-ui-dist, in docs/assets/

KEYS = [  # code, key label, target, en, ko
    ("KeyW", "W", "LS up", "Left stick up", "왼쪽 스틱 위"),
    ("KeyA", "A", "LS left", "Left stick left", "왼쪽 스틱 왼쪽"),
    ("KeyS", "S", "LS down", "Left stick down", "왼쪽 스틱 아래"),
    ("KeyD", "D", "LS right", "Left stick right", "왼쪽 스틱 오른쪽"),
    ("ArrowUp", "↑", "RS up", "Right stick up", "오른쪽 스틱 위"),
    ("ArrowLeft", "←", "RS left", "Right stick left", "오른쪽 스틱 왼쪽"),
    ("ArrowDown", "↓", "RS down", "Right stick down", "오른쪽 스틱 아래"),
    ("ArrowRight", "→", "RS right", "Right stick right", "오른쪽 스틱 오른쪽"),
    ("KeyT", "T", "DU", "D-pad up", "방향 버튼 위"),
    ("KeyF", "F", "DL", "D-pad left", "방향 버튼 왼쪽"),
    ("KeyG", "G", "DD", "D-pad down", "방향 버튼 아래"),
    ("KeyH", "H", "DR", "D-pad right", "방향 버튼 오른쪽"),
    ("Enter", "Enter", "A", "A", "A"),
    ("KeyL", "L", "A", "A", "A"),
    ("Backspace", "Bksp", "B", "B", "B"),
    ("KeyK", "K", "B", "B", "B"),
    ("KeyI", "I", "X", "X", "X"),
    ("KeyJ", "J", "Y", "Y", "Y"),
    ("KeyQ", "Q", "L", "L", "L"),
    ("KeyE", "E", "R", "R", "R"),
    ("Digit1", "1", "ZL", "ZL", "ZL"),
    ("Digit3", "3", "ZR", "ZR", "ZR"),
    ("Minus", "-", "MINUS", "− (minus)", "− (마이너스)"),
    ("Equal", "=", "PLUS", "+ (plus)", "+ (플러스)"),
    ("Home", "Home", "HOME", "HOME", "HOME"),
    ("End", "End", "CAP", "Capture", "캡처"),
    ("KeyC", "C", "LS", "Left stick click", "왼쪽 스틱 누르기"),
    ("KeyV", "V", "RS", "Right stick click", "오른쪽 스틱 누르기"),
    ("KeyM", "M", "SHAKE", "Shake", "흔들기"),
]

PAD = """<svg class="pad" viewBox="0 0 640 330" role="img" aria-label="{label}">
<path class="body" d="M150 70H490C585 70 632 150 622 232C614 296 556 318 516 284L468 244H172L124 284C84 318 26 296 18 232C8 150 55 70 150 70Z"/>
<rect class="b" data-b="ZL" x="104" y="8" width="112" height="26" rx="9"/><text x="160" y="21">ZL</text>
<rect class="b" data-b="L" x="114" y="40" width="96" height="22" rx="8"/><text x="162" y="51">L</text>
<rect class="b" data-b="ZR" x="424" y="8" width="112" height="26" rx="9"/><text x="480" y="21">ZR</text>
<rect class="b" data-b="R" x="430" y="40" width="96" height="22" rx="8"/><text x="478" y="51">R</text>
<circle class="b" data-b="MINUS" cx="262" cy="110" r="15"/><text x="262" y="110">−</text>
<circle class="b" data-b="PLUS" cx="378" cy="110" r="15"/><text x="378" y="110">+</text>
<rect class="b" data-b="CAP" x="248" y="138" width="28" height="28" rx="6"/>
<circle class="b" data-b="HOME" cx="378" cy="152" r="15"/><text x="378" y="152" style="font-size:11px">⌂</text>
<circle class="b" cx="160" cy="140" r="40"/><circle class="knob" data-b="LS" cx="160" cy="140" r="26"/>
<g><rect class="b" data-b="DU" x="236" y="186" width="30" height="34" rx="5"/><rect class="b" data-b="DD" x="236" y="248" width="30" height="34" rx="5"/>
<rect class="b" data-b="DL" x="200" y="219" width="36" height="30" rx="5"/><rect class="b" data-b="DR" x="266" y="219" width="36" height="30" rx="5"/></g>
<circle class="b" data-b="X" cx="486" cy="104" r="19"/><text x="486" y="104">X</text>
<circle class="b" data-b="Y" cx="450" cy="140" r="19"/><text x="450" y="140">Y</text>
<circle class="b" data-b="A" cx="522" cy="140" r="19"/><text x="522" y="140">A</text>
<circle class="b" data-b="B" cx="486" cy="176" r="19"/><text x="486" y="176">B</text>
<circle class="b" cx="400" cy="234" r="40"/><circle class="knob" data-b="RS" cx="400" cy="234" r="26"/>
<rect class="b" data-b="SHAKE" x="266" y="292" width="108" height="30" rx="15"/><text x="320" y="307" style="font-size:13px">{shake}</text>
</svg>"""

T = {
 "en": dict(
  lang="en", root="", other="ko/", other_label="한국어", other_lang="ko",
  title="Switch 2 remote play in a browser or Moonlight | switch2-remote",
  desc="Open source remote play for the Switch 2. Play it from the browser on your phone, tablet, or PC, or from the Moonlight app. A small Linux box next to the dock streams the HDMI picture and acts as a Bluetooth controller. No console modification.",
  skip="Skip to content",
  nav=[("#install", "Install"), (WIKI + "/User-Guide", "How to use it"), (WIKI + "/Moonlight", "Moonlight"), (API, "API"), (GH, "GitHub")],
  h1="One Switch 2, played from anywhere",
  lead="Remote play for the Switch 2, on the phone, tablet, or PC you already have. A small Linux box next to the dock streams the picture to a browser or the Moonlight app and acts as a Bluetooth controller for the Switch. Friends without a Switch join from their own devices, and the page wakes the console from sleep.",
  cta1=("Install Guide", GUIDE), cta2=(f"Download v{VER}", REL),
  meta="Open source (MIT, rumble decoder GPL-2.0) · English and Korean UI · x86-64 or arm64 Linux host with Docker",
  demo_alt="A 34-second demo: the Switch 2 HOME menu played in a browser, the settings with the keyboard map and Moonlight pairing, then the same Switch in the Moonlight app. Game art is blurred. Opens the MP4.",
  demo_cap=("34-second demo, game art blurred.", "Watch it as a sharper MP4"),
  og_alt="switch2-remote: One Switch 2, played from anywhere. A docked Switch 2 connects over HDMI and Bluetooth to a small Linux host, streaming WebRTC video to a phone browser.",
  hero="", scene_alt="A Switch 2 in its dock sends HDMI to a small Linux box, which streams WebRTC video to a phone. Pressing A on the phone's on-screen controller goes back over Bluetooth to the Switch, and the game on the phone reacts.",
  why_h="Why switch2-remote",
  why_p="A Switch is a handheld, but there is only one of it. Docked at home, it can be played from any room, by a friend in another city, on the screen and controller each person already has.",
  why=[("Friends without a Switch play along", "Each person joins from their own phone, tablet, PC, or TV. Send a seat link or a watch link. Seats 1 to 4 need one Bluetooth adapter each (experimental)."),
       ("Wake it from the page", "When the Switch 2 sleeps, a Wake Switch button turns it on and reconnects the controller. Register one of your own Switch 2 controllers once."),
       ("The Switch stays in its dock", "Play from another room, or away from home over Tailscale. Nothing to carry and nothing to charge."),
       ("The console stays stock", "Video comes from the dock's HDMI output through a capture card, and input arrives as an ordinary Bluetooth controller. No custom firmware, nothing installed on the Switch."),
       ("A browser, or the Moonlight app", "The browser needs no install and opens fullscreen from the Home Screen. Moonlight is there when you prefer a native app and a physical gamepad."),
       ("Runs on your own box", "Docker containers on a Linux host next to the Switch. There is no account and no relay server of ours: video goes from your box to your device.")],
  ways_h="Two ways to play",
  ways=[("In a browser", "Open the address and press Start. Nothing to install, with the touch controller, a keyboard, or a gamepad, HD rumble, and links for friends. Always on."),
        ("In the Moonlight app", "Add one line to .env, add the server in Moonlight, and enter its PIN under Settings → Share links · Moonlight. Made for a physical gamepad on a PC, TV, phone, or handheld."),
        ("Both together", "They run next to each other and drive the same Switch 2. Use Moonlight on your LAN or Tailscale only, and set an access token: without one, anyone who opens the page can pair a device.")],
  rec=("Recommended setup: iPad + DualSense.", "Pair the controller with the iPad, open the page in Safari over HTTPS, and press any button. HOME is Create + Options.", "Button mapping and limits", GH + "/blob/main/docs/usage.md#ipad--dualsense"),
  ways_more=("Moonlight, step by step", WIKI + "/Moonlight"),
  shots_h="What you see on the phone",
  shots_intro="The game fills the screen, the controller sits on top, and everything else is one tap away.",
  shots=[("site/play-landscape.webp", 1600, 720, "Phone in landscape: the picture fills the screen, with the on-screen controller over it and the status line reading Switch: Connected, Video: Live, Input: UDP", "Landscape: the controller sits over the picture."),
         ("site/settings.webp", 1600, 720, "Settings first screen in two columns: quality, auto quality, and video off on the left, four groups on the right", "Settings: what you change most comes first."),
         ("controller-only.webp", 1600, 720, "Controller only mode: no video, only the on-screen controller and the status line reading Video: Off", "Controller only: a pad for when you watch the TV."),
         ("site/play-portrait.webp", 800, 1720, "Phone in portrait: the picture at the top, the status line and buttons below it, and the on-screen controller underneath", "Portrait: the controls move below the picture.")],
  keys_h="Your keyboard is a controller too",
  keys_intro="On a PC the keyboard plays without any setup. These are the default keys. Click the controller, then press W A S D, the arrow keys, or Enter. On a touch screen, tap a key.",
  pad_label="Controller buttons that light up for the key you press",
  shake="Shake",
  hint="Click the controller and press a key, or tap a key below.",
  keys_note="Shift+F or Alt+Enter toggles fullscreen, and [ ] switch seats. Settings → Controls → Button remapping changes any button key; the sticks, M, and the brackets stay fixed.",
  how_h="Three containers, two paths",
  how_alt="Video path: Switch 2 HDMI to a capture card, the encoder container, mediamtx, and WebRTC to the browser. Input path: the browser sends input over a UDP DataChannel or WebSocket to the nxbt container, which reaches the Switch as a Bluetooth controller. Rumble goes the other way.",
  how=[("Video", "The capture card reads the dock's HDMI at 1080p60. ffmpeg encodes H.264 with Opus audio on the GPU it finds (Intel or AMD VAAPI, NVIDIA NVENC) or on the CPU with x264, and mediamtx sends it to the browser over WebRTC."),
       ("Input", "The page sends buttons and sticks over a UDP DataChannel, or a WebSocket when UDP is blocked, to nxbt. nxbt is the Switch's Pro Controller over Bluetooth, and sends rumble back the same way.")],
  big="Network leg ≈&nbsp;10&nbsp;ms",
  big_p='Video delay from server to decoded frame on our wired LAN, as Settings → Diagnostics shows it: buffer 10 + decode under 1 + network under 1. Capture, encoding, and the display are left out, and end-to-end (glass-to-glass) delay has not been measured yet (<a href="' + GH + '/blob/main/docs/latency.md">how it is measured</a>). Input reaches the server in about 1 ms; Bluetooth to the Switch adds 8 to 16 ms.',
  inst_h="Running in four steps",
  inst_intro='Everything below is on one x86-64 or arm64 Linux host with Docker Compose. The <a href="' + GUIDE + '">Installation guide</a> has every detail.',
  steps=[("1. Connect the hardware", "Dock HDMI into a UVC capture card on a USB 3 port. Put a Bluetooth adapter on the host within a few meters of the Switch. An Intel or AMD GPU (VAAPI) or an NVIDIA GPU (NVENC) encodes in hardware; without one, the CPU does.", "", "fig-hardware"),
         ("2. Get two files", f"The compose file and the settings file. Prebuilt images come from the GitHub Container Registry, pinned to {VER}; the encoder image is built on your host, which needs git. Every line of .env is commented out and explained: change the capture device or set TOKEN if you need to, and uncomment COMPOSE_PROFILES=moonlight to also use Moonlight.",
          f"mkdir switch2-remote && cd switch2-remote\ncurl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v{VER}/compose.image.yml -o .env https://raw.githubusercontent.com/seungwook0417/switch2-remote/v{VER}/.env.example", "fig-install-steps"),
         ("3. Start and pair", "On the Switch 2, open System Settings → Controllers and Accessories → Change Grip/Order. The server shows up as a Pro Controller; press A to close the screen. Later restarts reconnect by themselves.", "docker compose up -d", "fig-pairing"),
         ("4. Open the page", "Open http://&lt;server-ip&gt;:8080 and press Start. Gamepads, screen wake lock, and tilt need HTTPS; with Tailscale that is one command.", "sudo tailscale serve --bg http://127.0.0.1:8080", "fig-remote-access")],
  feat_h=f"What's in v{VER}",
  feats=[("Play the way you like", ["On-screen controller with multi-touch, size and opacity settings", "Gamepads in Chrome, Edge, and Safari, including DualSense on iPad", "Keyboard with button remapping for keys and gamepads", "Rumble on gamepads and phones; shake and tilt control", "Move and hide on-screen buttons with Edit Button Layout", "A gamepad's own gyro in Chrome and Edge (WebHID)"],
          [("button-remap.webp", 1600, 720, "Button remapping screen: a grid of Switch buttons with their current keys")]),
         ("A picture that keeps up", ["1080p60 H.264 with Opus audio over WebRTC", "Five quality presets, and auto quality that steps down when packets drop", "Selectable receive buffer and low-latency encoding", "Stats overlay with delay, loss, and bitrate", "On a GPU encoder, quality changes without a pause and auto quality works per device", "Picks Intel or AMD VAAPI, NVIDIA NVENC, or x264 by itself", "Sharpen for a crisper picture at low quality"],
          [("FIG:fig-auto-quality", 0, 0, "")]),
         ("Play together", ["Up to four seats by default, one Bluetooth adapter each (experimental)", "With an access token: watch links, and seat links for one player", "Links never change settings, and deleting one disconnects everyone on it", "Seat links block the HOME and Capture Buttons, so a friend cannot close the game or open the console menu", "Links can expire after 1 hour, 24 hours, or 7 days"],
          [("share-links.webp", 1600, 720, "Share links · Moonlight screen listing a watch link and a 2P link with copy and delete buttons")]),
         ("Several gamepads", ["Gamepads take 1P, 2P, 3P in the order they connect and keep their seat", "Only the gamepad on a seat rumbles, so you feel your turn", "Two gamepads for 3 or 4 players: each moves to its seat when the turn comes", "Start with a gamepad button in Chrome and Edge, no tap on the screen"],
          [("FIG:fig-multipad", 0, 0, "")]),
         ("Looks after itself", ["Reconnects by itself after a dropped network or a restart", "Wake Switch button when the console sleeps", "Diagnostics: every part marked OK, Check, or Fail, with delay in ms", "Controller only mode that receives no video"],
          [("wake-button.webp", 1600, 720, "The page while the Switch 2 sleeps, with a Wake Switch button in the middle"), ("diagnostics.webp", 800, 1720, "Diagnostics screen on a phone with every line marked OK")]),
         ("Or the Moonlight app", ["One line in .env adds a Moonlight host next to the browser", "Pair each device with a 4-digit PIN in Settings → Share links · Moonlight", "Seats follow the controller number and survive a reconnect, with two-motor rumble", "For your LAN or Tailscale only: do not forward its ports", "Button remapping per controller number"],
          [("FIG:fig-moonlight-pair", 0, 0, "")])],
  faq_h="Questions",
  faq=[("Does it change anything on the Switch?", "No. It works with a stock Switch 2 on official firmware. The picture comes from the dock's HDMI output, and the server pairs like any other Bluetooth controller."),
       ("Could my account or console be banned?", "It does not modify the console firmware or games. However, the server emulates a Nintendo controller over Bluetooth and is not authorized by Nintendo. We cannot know how Nintendo may judge this and do not guarantee safety; use your own judgment, especially for online play."),
       ("What hardware do I need for remote play?", "A Switch 2 with its dock, a UVC HDMI capture card with 1080p60 on a USB 3 port, a Bluetooth adapter, and an always-on x86-64 or arm64 Linux host with Docker Compose. A GPU for hardware encoding is recommended: Intel or AMD (VAAPI) or NVIDIA (NVENC) is picked by itself, otherwise x264 on the CPU. The Moonlight profile needs x86-64."),
       ("How much does it cost?", "The software is free (open source). Apart from your Switch 2 and dock, what you may need to buy is a UVC HDMI capture card, a Bluetooth adapter (one per seat), and an always-on Linux PC if you do not already have one."),
       ("Does remote play work away from home?", "Yes. Tailscale serve gives you HTTPS anywhere in your tailnet. Without Tailscale, forward 8189/udp and set PUBLIC_HOST, or add a TURN relay in ICE_URL."),
       ("Can I use the Moonlight app?", "Yes, next to the browser. Uncomment COMPOSE_PROFILES=moonlight in .env, add the server in Moonlight, and enter its PIN under Settings → Share links · Moonlight. Rumble is two-motor instead of HD rumble, and Moonlight's own overlay replaces the touch controller."),
       ("Can a friend without a Switch play?", "Yes. With an access token set, send a seat link and they play from their own browser; a watch link only shows the game. More than one seat needs one Bluetooth adapter per seat, which is experimental."),
       ("Is it safe to put on the internet?", "There is no login by default: anyone who reaches port 8080 can watch and send input. Keep it on your LAN or a private tailnet. An optional access token limits it to devices that know the token."),
       ("Which gamepads work?", "Anything the browser sees as a standard gamepad, over HTTPS. On iPad, a DualSense works well; HOME is Create + Options, and rumble shows as a blue flash at the screen edge."),
       ("Is this an official Nintendo remote play feature?", "No. It is an independent open source project, not affiliated with, endorsed by, or sponsored by Nintendo.")],
  foot=[(WIKI, "Wiki"), (GUIDE, "Installation"), (WIKI + "/User-Guide", "How to use it"), (WIKI + "/Moonlight", "Moonlight"), (API, "API"), (GH, "GitHub"), (REL, f"Release v{VER}"), (GH + "/blob/main/CHANGELOG.md", "Changelog"), (GH + "/blob/main/LICENSE", "MIT License")],
  guide_title="Install switch2-remote: set up Switch 2 remote play on Linux",
  guide_desc="Step by step: the hardware you need, installing with Docker Compose, pairing with the Switch 2, HTTPS and playing away from home, updating, and fixing install problems.",
  api_title="API reference: control the Switch 2 from your own page or app | switch2-remote",
  api_desc="Every address and WebSocket message of switch2-remote, grouped by device, with examples and errors: picture, buttons, sticks, motion, rumble, wake and Moonlight. With an OpenAPI file to download.",
  api_h1="API reference",
  api_lead="Build your own page or app for the Switch 2. Here is every address and message the server takes, grouped by device.",
  api_links=("Download openapi.json", "See a working example"),
  api_note="This page has no server behind it, so it shows the API but does not send requests. The file has the WebSocket messages only as schemas; how to use them is on this page.",
  api_file=f"This file has the WebSocket messages only as schemas (`SEND /ws#pair` is `PairMessage`); how to use them is on the [API page]({SITE}api/).",
  api_nojs="This list needs JavaScript. Without it, open openapi.json.",
  ex_h="A working example",
  ex_p="This page signs in with the token in its own address, shows the picture, and presses A on 1P. Save it as <code>index.html</code>.",
  ex_serve='The page has to come from the same address as the server. The quickest way is <a href="https://caddyserver.com">Caddy</a> with a file named <code>Caddyfile</code> next to the page:',
  ex_run="Put the address of your server into the file, run <code>caddy run</code> in that folder and open <code>http://localhost:8081/?k=&lt;token&gt;</code>. If the server has no <code>TOKEN</code>, leave out everything after the slash.",
  tm="Nintendo Switch, Joy-Con, and Pro Controller are trademarks of Nintendo. This project is not affiliated with, endorsed by, or sponsored by Nintendo.",
 ),
}
T["ko"] = dict(
  lang="ko", root="../", other="../", other_label="English", other_lang="en",
  title="스위치2 리모트 플레이, 브라우저와 Moonlight로 | switch2-remote",
  desc="스위치2를 폰, 태블릿, PC에서 리모트 플레이(원격 플레이)하는 오픈 소스 프로젝트입니다. 브라우저나 Moonlight 앱으로 접속합니다. 독 옆의 작은 리눅스 박스가 HDMI 화면을 보내고 블루투스 컨트롤러 역할을 합니다. 본체는 건드리지 않습니다.",
  skip="본문으로 건너뛰기",
  nav=[("#install", "설치"), (WIKI + "/User-Guide-ko", "사용 방법"), (WIKI + "/Moonlight-ko", "Moonlight"), (API, "API"), (GH, "GitHub")],
  h1="Switch 2 한&nbsp;대를 어디서나",
  lead="가지고 있는 폰, 태블릿, PC로 하는 스위치2 리모트 플레이입니다. 독 옆에 둔 작은 리눅스 박스가 화면을 브라우저나 Moonlight 앱으로 보내고, Switch에는 블루투스 컨트롤러로 붙습니다. Switch가 없는 친구도 자기 기기로 함께하고, 절전 중인 본체는 페이지에서 깨웁니다.",
  cta1=("설치 안내", GUIDE), cta2=(f"v{VER} 받기", REL),
  meta="오픈 소스(MIT, 진동 디코더는 GPL-2.0) · 한국어·영어 화면 · Docker가 도는 x86-64 또는 arm64 리눅스 호스트",
  demo_alt="34초 데모: 브라우저에서 Switch 2 HOME 메뉴를 조작하고, 설정에서 키보드 배치와 Moonlight 페어링을 본 뒤, Moonlight 앱에서 같은 스위치를 엽니다. 게임 그림은 흐리게 가렸습니다. 누르면 MP4가 열립니다.",
  demo_cap=("34초 데모, 게임 그림은 흐리게 가렸습니다.", "더 선명한 MP4로 보기"),
  og_alt="switch2-remote: Switch 2 한 대를 어디서나. 독에 꽂힌 Switch 2와 리눅스 호스트가 HDMI·블루투스로 이어지고 폰 브라우저로 WebRTC 영상을 보내는 그림.",
  hero=".ko", scene_alt="독에 꽂힌 Switch 2가 HDMI를 작은 리눅스 박스로 보내고, 박스가 WebRTC 영상을 폰으로 보냅니다. 폰의 화면 컨트롤러에서 A를 누르면 블루투스로 Switch에 전해지고 폰 속 게임이 반응합니다.",
  why_h="왜 switch2-remote인가",
  why_p="Switch는 휴대용 기기지만 한 대뿐입니다. 집의 독에 두면 어느 방에서든, 다른 도시의 친구도, 각자 쓰던 화면과 컨트롤러로 플레이할 수 있습니다.",
  why=[("Switch가 없는 친구도 함께", "각자 자기 폰, 태블릿, PC, TV로 접속합니다. 자리 링크나 관전 링크를 보내면 됩니다. 자리 1~4는 자리마다 블루투스 어댑터가 하나씩 필요합니다(실험적)."),
       ("페이지에서 깨우기", "Switch 2가 절전 중이면 스위치 깨우기 버튼이 본체를 켜고 컨트롤러를 다시 붙입니다. 내 Switch 2 컨트롤러를 한 번 등록해 둡니다."),
       ("Switch는 독에 그대로", "다른 방에서, 또는 Tailscale로 집 밖에서 플레이합니다. 들고 다닐 것도, 충전할 것도 없습니다."),
       ("본체는 그대로", "영상은 독의 HDMI 출력을 캡처카드로 받고, 입력은 평범한 블루투스 컨트롤러로 들어갑니다. 커스텀 펌웨어도, Switch에 설치할 것도 없습니다."),
       ("브라우저로, 또는 Moonlight 앱으로", "브라우저는 설치가 없고 홈 화면에서 전체 화면으로 열립니다. 네이티브 앱과 실물 패드가 편하면 Moonlight를 씁니다."),
       ("내 서버에서", "Switch 옆 리눅스 호스트에서 Docker 컨테이너가 돕니다. 계정도, 우리가 운영하는 중계 서버도 없습니다. 영상은 내 서버에서 내 기기로 갑니다.")],
  ways_h="플레이하는 두 가지 방법",
  ways=[("브라우저로", "주소를 열고 시작을 누릅니다. 설치할 것이 없고, 터치 컨트롤러, 키보드, 패드를 쓰며, HD 진동과 친구용 링크가 됩니다. 항상 켜져 있습니다."),
        ("Moonlight 앱으로", ".env에 한 줄을 넣고, Moonlight에서 서버를 추가한 뒤, 설정 → 링크 공유 · Moonlight에 PIN을 넣습니다. PC, TV, 폰, 휴대용 게임기에서 실물 패드로 할 때 맞습니다."),
        ("둘 다 함께", "둘은 나란히 돌고 같은 Switch 2를 조작합니다. Moonlight는 집 LAN이나 Tailscale에서만 쓰고, 접근 토큰을 설정하세요. 토큰이 없으면 페이지를 여는 누구나 기기를 페어링할 수 있습니다.")],
  rec=("추천 구성: iPad + DualSense.", "컨트롤러를 iPad에 페어링하고, Safari에서 HTTPS 주소로 페이지를 연 뒤, 아무 버튼이나 누릅니다. HOME은 Create + Options입니다.", "버튼 대응과 한계", GH + "/blob/main/docs/usage.ko.md#ipad--dualsense"),
  ways_more=("Moonlight 단계별 안내", WIKI + "/Moonlight-ko"),
  shots_h="폰에서 보이는 화면",
  shots_intro="게임이 화면을 채우고 그 위에 컨트롤러가 있습니다. 나머지는 한 번 누르면 나옵니다.",
  shots=[("site/play-landscape.ko.webp", 1600, 720, "가로로 든 폰: 영상이 화면을 채우고 그 위에 화면 컨트롤러가 겹치며, 상태 줄에 Switch 연결됨, 영상 수신 중, 입력 UDP", "가로: 컨트롤러가 화면 위에 겹칩니다."),
         ("site/settings.ko.webp", 1600, 720, "설정 첫 화면 두 열: 왼쪽은 화질, 자동 화질, 영상 끄고 패드만, 오른쪽은 묶음 네 개", "설정: 자주 바꾸는 것이 맨 앞에 있습니다."),
         ("controller-only.webp", 1600, 720, "영상 끄고 패드만 모드: 영상 없이 화면 컨트롤러와 상태 줄만 보이는 화면", "영상 끄고 패드만: TV로 볼 때 쓰는 패드."),
         ("site/play-portrait.ko.webp", 800, 1720, "세로로 든 폰: 위에 영상, 그 아래 상태 줄과 버튼, 맨 아래 화면 컨트롤러", "세로: 조작부가 영상 아래로 갑니다.")],
  keys_h="키보드도 컨트롤러입니다",
  keys_intro="PC에서는 설정 없이 키보드로 바로 합니다. 아래는 기본 키입니다. 컨트롤러 그림을 누른 뒤 W A S D, 방향키, Enter를 눌러 보세요. 터치 화면에서는 키를 누르면 됩니다.",
  pad_label="누른 키에 해당하는 컨트롤러 버튼이 켜지는 그림",
  shake="흔들기",
  hint="컨트롤러 그림을 누르고 키를 치거나, 아래 키를 눌러 보세요.",
  keys_note="Shift+F나 Alt+Enter는 전체 화면, [ ]는 자리 바꾸기입니다. 설정 → 조작 → 버튼 재지정에서 버튼 키를 바꿀 수 있고, 스틱 키와 M, 대괄호는 고정입니다.",
  how_h="컨테이너 셋, 길은 둘",
  how_alt="영상 경로: Switch 2 HDMI → 캡처카드 → encoder 컨테이너 → mediamtx → WebRTC로 브라우저. 입력 경로: 브라우저가 UDP DataChannel이나 WebSocket으로 nxbt 컨테이너에 보내고, nxbt가 블루투스 컨트롤러로 Switch에 전합니다. 진동은 반대로 옵니다.",
  how=[("영상", "캡처카드가 독의 HDMI를 1080p60으로 받습니다. ffmpeg가 찾은 GPU(Intel·AMD VAAPI, NVIDIA NVENC)나 CPU(x264)로 H.264와 Opus 소리를 만들고, mediamtx가 WebRTC로 브라우저에 보냅니다."),
       ("입력", "페이지가 버튼과 스틱을 UDP DataChannel로, UDP가 막히면 WebSocket으로 nxbt에 보냅니다. nxbt는 블루투스로 붙은 Switch의 Pro 컨트롤러이고, 진동도 같은 길로 돌려보냅니다.")],
  big="네트워크 구간 ≈&nbsp;10&nbsp;ms",
  big_p='유선 LAN인 저희 환경에서 설정 → 진단이 보여 준 서버~디코드 구간 영상 지연입니다: 버퍼 10 + 디코드 1 미만 + 전송 1 미만. 캡처, 인코딩, 화면 표시는 빠져 있고, 화면 끝까지의 전체 지연은 아직 재지 않았습니다(<a href="' + GH + '/blob/main/docs/latency.ko.md">지연 재는 법</a>). 입력은 서버까지 약 1 ms, Switch까지 블루투스가 8–16 ms를 더합니다.',
  inst_h="네 단계면 됩니다",
  inst_intro='모두 Docker Compose가 있는 x86-64 또는 arm64 리눅스 호스트 한 대에서 합니다. 자세한 내용은 <a href="' + GUIDE + '">설치 안내</a>에 있습니다.',
  steps=[("1. 장비 연결", "독의 HDMI를 USB 3 포트에 꽂은 UVC 캡처카드에 잇습니다. 블루투스 어댑터는 Switch에서 몇 미터 안에 둡니다. Intel·AMD GPU(VAAPI)나 NVIDIA GPU(NVENC)가 있으면 하드웨어로, 없으면 CPU로 인코딩합니다.", "", "fig-hardware"),
         ("2. 파일 두 개 받기", f"compose 파일과 설정 파일입니다. 미리 빌드한 이미지를 GitHub Container Registry에서 받고, 태그는 {VER}로 고정돼 있습니다. encoder 이미지만 호스트에서 빌드하며 git이 필요합니다. .env는 모든 줄이 주석과 설명으로 들어 있습니다. 필요하면 캡처 장치를 바꾸거나 TOKEN을 넣고, Moonlight도 쓰려면 COMPOSE_PROFILES=moonlight의 주석을 풉니다.",
          f"mkdir switch2-remote && cd switch2-remote\ncurl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v{VER}/compose.image.yml -o .env https://raw.githubusercontent.com/seungwook0417/switch2-remote/v{VER}/.env.example", "fig-install-steps"),
         ("3. 실행하고 페어링", "Switch 2에서 설정 → 컨트롤러와 주변기기 → 컨트롤러 잡는 방법/순서 변경을 엽니다. 서버가 Pro 컨트롤러로 나타나면 A를 눌러 닫습니다. 다음부터는 다시 시작해도 알아서 붙습니다.", "docker compose up -d", "fig-pairing"),
         ("4. 페이지 열기", "http://&lt;server-ip&gt;:8080을 열고 시작을 누릅니다. 패드, 화면 꺼짐 방지, 기울이기는 HTTPS가 필요하고, Tailscale이면 명령 하나입니다.", "sudo tailscale serve --bg http://127.0.0.1:8080", "fig-remote-access")],
  feat_h=f"v{VER}에 들어 있는 것",
  feats=[("원하는 방식으로", ["멀티 터치 화면 컨트롤러, 크기·투명도 조절", "Chrome·Edge·Safari의 패드, iPad의 DualSense 포함", "키보드, 그리고 키·패드 버튼 재지정", "패드와 폰 진동, 흔들기와 기울여 조작", "버튼 배치 편집으로 화면 버튼을 옮기고 숨기기", "Chrome·Edge에서 패드 자체 자이로(WebHID)"],
          [("button-remap.ko.webp", 1600, 720, "버튼 재지정 화면: Switch 버튼마다 지금 쓰는 키가 적힌 격자")]),
         ("끊기지 않는 화면", ["WebRTC로 1080p60 H.264와 Opus 소리", "화질 프리셋 다섯, 패킷이 빠지면 한 단계 내리는 자동 화질", "수신 버퍼 선택과 저지연 인코딩", "지연·손실·비트레이트를 보여 주는 통계 오버레이", "GPU 인코더면 화질을 바꿔도 멈추지 않고, 자동 화질은 기기마다 따로", "Intel·AMD VAAPI, NVIDIA NVENC, x264 중 알아서 선택", "낮은 화질도 또렷하게 보이는 선명하게"],
          [("FIG:fig-auto-quality", 0, 0, "")]),
         ("같이 하기", ["어댑터 하나에 자리 하나, 기본은 최대 네 자리(실험적)", "접근 토큰이 있으면 관전 링크와 한 자리만 조작하는 링크", "링크로는 설정을 못 바꾸고, 링크를 지우면 그 링크로 들어온 모두가 끊깁니다", "자리 링크로는 HOME과 캡처 버튼을 누를 수 없어, 친구가 게임을 끄거나 본체 메뉴를 열 수 없습니다", "링크는 1시간·24시간·7일 뒤 만료되게 할 수 있음"],
          [("share-links.ko.webp", 1600, 720, "링크 공유 · Moonlight 화면: 관전 링크와 2P 링크, 복사와 지우기 버튼")]),
         ("패드 여러 개", ["패드는 붙는 순서대로 1P · 2P · 3P 를 받고 그 자리를 기억합니다", "진동은 그 자리의 패드만 울려 자기 차례를 손으로 압니다", "패드 2개로 3~4명: 차례가 오면 맡은 패드가 그 자리로 넘어갑니다", "Chrome · Edge 에서는 화면을 누르지 않고 패드 버튼으로 시작"],
          [("FIG:fig-multipad", 0, 0, "")]),
         ("알아서 챙기는 것", ["네트워크가 끊기거나 다시 시작해도 알아서 다시 연결", "본체가 절전 중이면 스위치 깨우기 버튼", "진단: 부분마다 정상·주의·문제, 지연은 ms로", "영상을 받지 않고 패드로만 쓰는 모드"],
          [("wake-button.ko.webp", 1600, 720, "Switch 2가 절전 중일 때 가운데에 스위치 깨우기 버튼이 있는 화면"), ("diagnostics.ko.webp", 800, 1720, "모든 줄이 정상인 폰의 진단 화면")]),
         ("또는 Moonlight 앱으로", [".env 한 줄이면 브라우저 옆에 Moonlight 호스트가 함께 뜹니다", "설정 → 링크 공유 · Moonlight에서 기기마다 PIN 4자리로 페어링", "자리는 컨트롤러 번호를 따르고 다시 연결해도 그대로, 진동은 모터 2개로", "집 LAN이나 Tailscale에서만: 포트를 포트포워딩하지 마세요", "컨트롤러 번호별 버튼 재지정"],
          [("FIG:fig-moonlight-pair", 0, 0, "")])],
  faq_h="자주 묻는 질문",
  faq=[("Switch에 뭔가 바뀌나요?", "아니요. 공식 펌웨어 그대로인 Switch 2에서 동작합니다. 화면은 독의 HDMI 출력에서 받고, 서버는 다른 블루투스 컨트롤러처럼 페어링됩니다."),
       ("계정이나 본체가 제재될 수 있나요?", "본체 펌웨어와 게임은 바꾸지 않지만, 서버가 블루투스로 닌텐도 컨트롤러를 흉내 내는 방식이고 닌텐도가 승인한 방법이 아닙니다. 닌텐도가 어떻게 판단할지 알 수 없으므로 안전을 보장하지 않으며, 특히 온라인 플레이는 스스로 판단해야 합니다."),
       ("스위치2 리모트 플레이에 어떤 장비가 필요한가요?", "독이 있는 Switch 2, USB 3 포트에 꽂는 1080p60 UVC HDMI 캡처카드, 블루투스 어댑터, 늘 켜 두는 Docker Compose가 있는 x86-64 또는 arm64 리눅스 호스트입니다. 하드웨어 인코딩용 GPU를 권합니다: Intel·AMD(VAAPI)나 NVIDIA(NVENC)를 알아서 고르고, 없으면 CPU의 x264를 씁니다. Moonlight 프로필은 x86-64에서만 됩니다."),
       ("비용은 얼마나 드나요?", "프로그램은 무료(오픈 소스)입니다. Switch 2와 독 외에 새로 사야 할 수 있는 것은 HDMI 캡처카드, 블루투스 어댑터(자리마다 하나), 그리고 이미 가지고 있지 않다면 늘 켜 둘 리눅스 PC입니다."),
       ("집 밖에서도 리모트 플레이가 되나요?", "됩니다. Tailscale serve를 쓰면 tailnet 어디서나 HTTPS로 열립니다. Tailscale 없이는 8189/udp를 포트포워딩하고 PUBLIC_HOST를 설정하거나, ICE_URL에 TURN 중계 서버를 넣습니다."),
       ("Moonlight 앱으로도 되나요?", "됩니다. 브라우저와 함께 쓸 수 있습니다. .env에서 COMPOSE_PROFILES=moonlight의 주석을 풀고, Moonlight에서 서버를 추가한 뒤, 설정 → 링크 공유 · Moonlight에 PIN을 넣습니다. HD 진동 대신 모터 2개 진동이고, 터치 컨트롤러 대신 Moonlight의 오버레이를 씁니다."),
       ("Switch가 없는 친구도 할 수 있나요?", "됩니다. 접근 토큰을 설정하고 자리 링크를 보내면 친구가 자기 브라우저로 플레이합니다. 관전 링크는 보기만 합니다. 자리를 둘 이상 쓰려면 자리마다 블루투스 어댑터가 필요하고, 이 부분은 실험적입니다."),
       ("인터넷에 열어 둬도 되나요?", "기본은 로그인이 없어서 8080 포트에 닿는 누구나 화면을 보고 입력을 보낼 수 있습니다. 집 LAN이나 개인 tailnet 안에 두세요. 접근 토큰을 설정하면 토큰을 아는 기기만 들어옵니다."),
       ("어떤 패드가 되나요?", "HTTPS에서 브라우저가 표준 게임패드로 인식하는 것이면 됩니다. iPad에서는 DualSense가 잘 맞습니다. HOME은 Create + Options이고, 진동은 화면 가장자리의 파란 깜빡임으로 대신합니다."),
       ("닌텐도의 공식 리모트 플레이 기능인가요?", "아닙니다. 닌텐도와 관계없는 독립 오픈 소스 프로젝트이며, 닌텐도의 승인이나 후원을 받지 않았습니다.")],
  foot=[(WIKI + "/Home-ko", "위키"), (GUIDE, "설치"), (WIKI + "/User-Guide-ko", "사용 방법"), (WIKI + "/Moonlight-ko", "Moonlight"), (API, "API"), (GH, "GitHub"), (REL, f"릴리즈 v{VER}"), (GH + "/blob/main/CHANGELOG.md", "변경 내역"), (GH + "/blob/main/LICENSE", "MIT 라이선스")],
  guide_title="switch2-remote 설치: 리눅스로 스위치2 리모트 플레이 하기",
  guide_desc="스위치2 리모트 플레이 서버를 꾸리는 순서입니다. 필요한 장비, Docker Compose로 설치, Switch 2와 페어링, HTTPS와 집 밖 접속, 업데이트, 설치 문제 해결을 다룹니다.",
  api_title="API 문서: 내가 만든 웹 화면이나 앱으로 스위치2 조작하기 | switch2-remote",
  api_desc="switch2-remote의 모든 주소와 WebSocket 메시지를 장비별로 정리했습니다. 영상, 버튼, 스틱, 움직임, 진동, 깨우기, Moonlight의 예시와 오류가 있고, OpenAPI 파일을 내려받을 수 있습니다.",
  api_h1="API 문서",
  api_lead="스위치2를 조작하는 웹 화면이나 앱을 직접 만들 수 있습니다. 서버가 받는 주소와 메시지를 장비별로 모두 정리했습니다.",
  api_links=("openapi.json 내려받기", "동작하는 예제 보기"),
  api_note="이 페이지에는 연결된 서버가 없어 API를 보여 주기만 하고 요청은 보내지 않습니다. 파일에는 WebSocket 메시지가 스키마로만 들어 있고, 사용 방법은 이 페이지에 있습니다.",
  api_file=f"이 파일에는 WebSocket 메시지가 스키마로만 들어 있고(`SEND /ws#pair`는 `PairMessage`), 사용 방법은 [API 문서 페이지]({SITE}ko/api/)에 있습니다.",
  api_nojs="이 목록은 JavaScript가 있어야 보입니다. 없으면 openapi.json을 여세요.",
  ex_h="동작하는 예제",
  ex_p="주소에 든 토큰으로 로그인하고, 영상을 보여 주고, 1P의 A 버튼을 누르는 페이지입니다. <code>index.html</code>로 저장하세요.",
  ex_serve='페이지는 서버와 같은 주소에서 열려야 합니다. 가장 빠른 방법은 <a href="https://caddyserver.com">Caddy</a>이고, 페이지 옆에 <code>Caddyfile</code>이라는 파일을 둡니다.',
  ex_run="파일에 서버 주소를 적고, 그 폴더에서 <code>caddy run</code>을 실행한 뒤 <code>http://localhost:8081/?k=&lt;토큰&gt;</code>을 엽니다. 서버에 <code>TOKEN</code>이 없으면 마지막 빗금 뒤는 뺍니다.",
  tm="Nintendo Switch, Joy-Con, Pro Controller는 닌텐도의 상표입니다. 이 프로젝트는 닌텐도와 제휴하거나 닌텐도의 보증·후원을 받지 않았습니다.",
)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fig_desc(name, ko):
    s = (REPO / f"docs/images/wiki/{name}{'.ko' if ko else ''}.svg").read_text(encoding="utf-8")
    return re.search(r"<desc[^>]*>(.*?)</desc>", s, re.S).group(1)


def head(L, sub=""):
    """<head> and the page header, shared by all pages. sub is the folder of the page, and r leads from the page back to docs/."""
    ko = L["lang"] == "ko"
    r = L["root"] + ("../" if sub else "")
    kind = {"": "", "install/": "guide_", "api/": "api_"}[sub]
    title, desc = L[kind + "title"], L[kind + "desc"]
    other = r + ("" if ko else "ko/") + sub
    o = []
    a = o.append
    a(f'''<!DOCTYPE html>
<html lang="{L["lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{"ko/" if ko else ""}{sub}">
<link rel="alternate" hreflang="en" href="{SITE}{sub}">
<link rel="alternate" hreflang="ko" href="{SITE}ko/{sub}">
<link rel="alternate" hreflang="x-default" href="{SITE}{sub}">
<meta property="og:title" content="{esc(title) if sub else "switch2-remote"}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE}{"ko/" if ko else ""}{sub}">
<meta property="og:image" content="{SITE}images/site/og{L["hero"]}.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(L["og_alt"])}">
<meta name="twitter:card" content="summary_large_image">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f6f7f9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0e1116" media="(prefers-color-scheme: dark)">
<link rel="stylesheet" href="{r}assets/{"api" if sub == "api/" else "site"}.css">''')
    for js in {"": ["keys"], "api/": [SWAGGER + "/swagger-ui-bundle", "api"]}.get(sub, []):
        a(f'<script src="{r}assets/{js}.js" defer></script>')
    a(f'''</head>
<body>
<a class="skip" href="#main">{L["skip"]}</a>
<header class="wrap top">
<a class="name" href="{"../" if sub else "./"}" translate="no">switch2-remote</a>
<nav aria-label="{"사이트" if ko else "Site"}">''')
    for href, t in L["nav"]:
        if sub and href == "#install":
            href = GUIDE
        a(f'<a href="{href}"{" aria-current=" + chr(34) + "page" + chr(34) if href[1:] + "/" == sub else ""}>{t}</a>')
    a(f'<a href="{other}" lang="{L["other_lang"]}" hreflang="{L["other_lang"]}">{L["other_label"]}</a>')
    a("</nav>\n</header>")
    return "\n".join(o)


def foot(L):
    o = ['<footer class="wrap">\n<nav aria-label="' + ("문서" if L["lang"] == "ko" else "Documentation") + '">']
    o += [f'<a href="{href}">{t}</a>' for href, t in L["foot"]]
    o.append(f'''</nav>
<p>{L["tm"]}</p>
</footer>
</body>
</html>
''')
    return "\n".join(o)


def guide(L):
    """The installation guide: install.html or install.ko.html, with {{VER}}, {{GH}}, {{WIKI}} and {{FIG:name}} filled in."""
    ko = L["lang"] == "ko"
    r = L["root"] + "../"
    def fig(m):
        src = f'{r}images/wiki/{m[1]}{".ko" if ko else ""}.svg'
        return f'<a class="figlink" href="{src}"><img src="{src}" width="1200" height="0" alt="{esc(fig_desc(m[1], ko))}" loading="lazy" decoding="async"></a>'
    body = (Path(__file__).parent / f'install{".ko" if ko else ""}.html').read_text(encoding="utf-8")
    body = re.sub(r"\{\{FIG:([\w-]+)\}\}", fig, body)
    for k, v in (("VER", VER), ("GH", GH), ("WIKI", WIKI)):
        body = body.replace("{{" + k + "}}", v)
    return head(L, "install/") + '\n<main id="main" class="wrap doc">\n' + body + "</main>\n" + foot(L)


def openapi(ko):
    """openapi.yaml in one language, as the page shows it: x-ko-<key> replaces <key> in Korean and is left out in English."""
    src = yaml.safe_load((Path(__file__).parent / "openapi.yaml").read_text(encoding="utf-8"))
    tags = {t["name"]: t["x-ko-name"] for t in src["tags"]}

    def pick(x):
        if isinstance(x, list):
            return [pick(v) for v in x]
        if not isinstance(x, dict):
            return x
        for k in ("summary", "description"):
            assert not isinstance(x.get(k), str) or "x-ko-" + k in x, f"no Korean text: {x[k]}"
        out = {k: pick(v) for k, v in x.items() if not k.startswith("x-ko-")}
        if ko:
            out |= {k[5:]: v for k, v in x.items() if k.startswith("x-ko-")}
            if "operationId" in x:
                out["tags"] = [tags[t] for t in x["tags"]]
        return out

    spec = pick(src)
    spec["info"]["version"] = VER
    return spec


def download(spec, L):
    """Changes openapi() into the file for other tools. They refuse OpenAPI 3.2 and a # in a path, so this is 3.1.1 with the HTTP
    addresses only, and each WebSocket message is a schema: SEND /ws#ping is PingMessage, and its answer is PingReply."""
    schemas = spec["components"]["schemas"]
    for path in [p for p in spec["paths"] if "#" in p]:
        for method, op in spec["paths"].pop(path)["additionalOperations"].items():
            body, answer = op.get("requestBody"), op["responses"]["default"]  # a message you receive has no body
            for kind, text, part in (("Message", op["summary"], body or answer), ("Reply", answer.get("description"), answer if body else {})):
                if "content" not in part:
                    continue
                media = part["content"]["application/json"]
                schema = media["schema"]
                if "$ref" in schema:
                    schema = schemas.pop(schema["$ref"].rpartition("/")[2])
                examples = [e["value"] for e in media["examples"].values()] if "examples" in media else [media["example"]]
                name = op["operationId"].title().replace("_", "") + kind
                schemas[name] = {"description": f"`{method} {path}`: {text}", **schema, "examples": examples}
    paths = json.dumps(spec["paths"])
    responses = spec["components"]["responses"]
    for name in [r for r in responses if f'/responses/{r}"' not in paths]:
        del responses[name]
    server = spec["servers"][0]
    server["url"] = server["url"].format(**{k: v["default"] for k, v in server.pop("variables").items()})
    spec["openapi"] = "3.1.1"
    spec["info"]["description"] = L["api_file"] + "\n\n" + spec["info"]["description"]
    return spec


def api(L):
    """The API reference: Swagger UI (assets/api.js) shows the page.json next to the page, then comes api-example.html as text."""
    code = lambda s: "<pre><code>" + esc(s.strip()).replace("'", "&#39;") + "</code></pre>"  # build() would curl the quotes
    example = (Path(__file__).parent / "api-example.html").read_text(encoding="utf-8")
    caddy = ":8081\n@server path /ws /whep /ice\nreverse_proxy @server <server-ip>:8080\nfile_server"
    return head(L, "api/") + f'''
<main id="main" class="wrap doc api">
<h1>{L["api_h1"]}</h1>
<p class="lead">{L["api_lead"]}</p>
<div class="cta"><a class="btn primary" href="openapi.json" download>{L["api_links"][0]}</a><a class="btn" href="#example">{L["api_links"][1]}</a></div>
<p class="meta">{L["api_note"]}</p>
<div id="swagger-ui"><noscript><p>{L["api_nojs"]}</p></noscript></div>
<h2 id="example">{L["ex_h"]}</h2>
<p>{L["ex_p"]}</p>
{code(example)}
<p>{L["ex_serve"]}</p>
{code(caddy)}
<p>{L["ex_run"]}</p>
</main>
''' + foot(L)


def page(L):
    r, ko = L["root"], L["lang"] == "ko"
    img = lambda p, w, h, alt, lazy=True, cls="": f'<img{f" class={chr(34)}{cls}{chr(34)}" if cls else ""} src="{r}images/{p}" width="{w}" height="{h}" alt="{esc(alt)}"{" loading=" + chr(34) + "lazy" + chr(34) + " decoding=" + chr(34) + "async" + chr(34) if lazy else ""}>'
    o = [head(L)]
    a = o.append
    a(f'''<main id="main">
<div class="wrap hero">
<div class="hero-grid">
<h1>{L["h1"]}</h1>
<div>
<p class="lead">{L["lead"]}</p>
<div class="cta"><a class="btn primary" href="{L["cta1"][1]}">{L["cta1"][0]}</a><a class="btn" href="{L["cta2"][1]}">{L["cta2"][0]}</a></div>
<p class="meta">{L["meta"]}</p>
</div>
</div>
<img class="scene" src="{r}images/wiki/hero{L["hero"]}.svg" width="1280" height="320" fetchpriority="high" alt="{esc(L["scene_alt"])}">
</div>
<div class="wrap demo">
<figure>
<a class="figlink" href="{r}media/demo.mp4"><img src="{r}images/demo.webp" width="854" height="480" fetchpriority="low" decoding="async" alt="{esc(L["demo_alt"])}"></a>
<figcaption>{L["demo_cap"][0]} <a href="{r}media/demo.mp4">{L["demo_cap"][1]}</a>.</figcaption>
</figure>
</div>
<section class="field why" aria-labelledby="why"><div class="wrap">
<h2 id="why">{L["why_h"]}</h2>
<p class="intro">{L["why_p"]}</p>
<a class="figlink wide" href="{r}images/wiki/fig-why{L["hero"]}.svg"><img src="{r}images/wiki/fig-why{L["hero"]}.svg" width="1200" height="520" loading="lazy" decoding="async" alt="{esc(fig_desc("fig-why", ko))}"></a>
<ul>''')
    for h, p in L["why"]:
        a(f"<li><h3>{h}</h3><p>{p}</p></li>")
    a(f'''</ul>
</div></section>
<section class="how" aria-labelledby="ways"><div class="wrap">
<h2 id="ways">{L["ways_h"]}</h2>
<a class="figlink wide" href="{r}images/wiki/fig-two-ways{L["hero"]}.svg"><img src="{r}images/wiki/fig-two-ways{L["hero"]}.svg" width="1200" height="540" loading="lazy" decoding="async" alt="{esc(fig_desc("fig-two-ways", ko))}"></a>
<div class="cols">''')
    for h, p in L["ways"]:
        a(f"<div><h3>{h}</h3><p>{p}</p></div>")
    a(f'''</div>
<p class="rec"><strong>{L["rec"][0]}</strong> {L["rec"][1]} <a href="{L["rec"][3]}">{L["rec"][2]}</a></p>
<p class="more"><a href="{L["ways_more"][1]}">{L["ways_more"][0]}</a></p>
</div></section>
<section aria-labelledby="screens"><div class="wrap">
<h2 id="screens">{L["shots_h"]}</h2>
<p class="intro">{L["shots_intro"]}</p>
<div class="shots"><div>''')
    s = L["shots"]
    a(f"<figure>{img(s[0][0], s[0][1], s[0][2], s[0][3])}<figcaption>{s[0][4]}</figcaption></figure>")
    a('<div class="pair">')
    for x in s[1:3]:
        a(f"<figure>{img(x[0], x[1], x[2], x[3])}<figcaption>{x[4]}</figcaption></figure>")
    a(f'</div></div><figure class="tall">{img(s[3][0], s[3][1], s[3][2], s[3][3])}<figcaption>{s[3][4]}</figcaption></figure></div>')
    a(f'''</div></section>
<section class="field" aria-labelledby="keys"><div class="wrap">
<h2 id="keys">{L["keys_h"]}</h2>
<p class="intro">{L["keys_intro"]}</p>
<div class="keys" data-keys>
<div><div class="stage" data-stage>{PAD.format(label=esc(L["pad_label"]), shake=L["shake"])}</div>
<p class="out" data-out data-hint="{esc(L["hint"])}" aria-live="polite" hidden></p>
<p class="note">{L["keys_note"]}</p></div>
<ul class="chips">''')
    for code, k, to, en, kor in KEYS:
        a(f'<li><button type="button" data-code="{code}" data-to="{to}"><kbd>{esc(k)}</kbd><span>{kor if ko else en}</span></button></li>')
    a(f'''</ul>
</div>
</div></section>
<section class="how" aria-labelledby="how"><div class="wrap">
<h2 id="how">{L["how_h"]}</h2>
<img class="art" src="{r}images/wiki/architecture{L["hero"]}.svg" width="1280" height="540" loading="lazy" decoding="async" alt="{esc(L["how_alt"])}">
<div class="cols">''')
    for h, p in L["how"]:
        a(f"<div><h3>{h}</h3><p>{p}</p></div>")
    a(f'<div><p class="big">{L["big"]}</p><p>{L["big_p"]}</p></div>')
    a(f'''</div>
</div></section>
<section class="field" id="install" aria-labelledby="inst"><div class="wrap">
<h2 id="inst">{L["inst_h"]}</h2>
<p class="intro">{L["inst_intro"]}</p>
<ol class="steps">''')
    for h, p, code, fig in L["steps"]:
        pre = f"<pre><code>{esc(code)}</code></pre>" if code else ""
        src = "wiki/" + fig + (".ko" if ko else "") + ".svg"
        a(f'<li><div class="txt"><h3>{h}</h3><p>{p}</p>{pre}</div><a class="figlink" href="{r}images/{src}">{img(src, 1200, 0, fig_desc(fig, ko))}</a></li>')
    a(f'''</ol>
</div></section>
<section aria-labelledby="feat"><div class="wrap">
<h2 id="feat">{L["feat_h"]}</h2>
<div class="feat">''')
    for h, items, pics in L["feats"]:
        lis = "".join(f"<li>{i}</li>" for i in items)
        if len(pics) == 1:
            p = pics[0]
            if p[0].startswith("FIG:"):
                fig = p[0][4:]
                pic = img("wiki/" + fig + (".ko" if ko else "") + ".svg", 1200, 0, fig_desc(fig, ko))
            else:
                pic = img("wiki/" + p[0], p[1], p[2], p[3])
        else:
            pic = '<div class="duo">' + "".join(img("wiki/" + p[0], p[1], p[2], p[3]) for p in pics) + "</div>"
        a(f"<article><div><h3>{h}</h3><ul>{lis}</ul></div>{pic}</article>")
    a(f'''</div>
</div></section>
<section class="field" aria-labelledby="faq"><div class="wrap">
<h2 id="faq">{L["faq_h"]}</h2>
<div class="faq">''')
    for q, ans in L["faq"]:
        a(f"<details><summary>{q}</summary><p>{ans}</p></details>")
    a('''</div>
</div></section>
</main>''')
    a(foot(L))
    return "\n".join(o)


def build(html, dest):
    # SVG figures: real height from their viewBox, so the img box is right before load
    def fix(m):
        vb = re.search(r'viewBox="0 0 (\d+) (\d+)"', (REPO / "docs/images" / m.group(2)).read_text(encoding="utf-8")).groups()
        return f'src="{m.group(1)}" width="{vb[0]}" height="{vb[1]}"'
    html = re.sub(r'src="((?:\.\./)*images/(wiki/fig-[^"]+\.svg))" width="1200" height="0"', fix, html)
    here = dest.removeprefix("ko/").rpartition("/")[0]  # "", "install" or "api"
    for link in (GUIDE, API):
        name = link[1:]
        html = html.replace(f'href="{link}"', f'href="{"./" if name == here else ("../" if here else "") + name + "/"}"')
    top, body = html.split("<body>")  # search engines read the title and description, so those keep plain spaces
    body = body.replace("Switch 2", "Switch&nbsp;2")
    html = top + "<body>" + body
    html = html.replace("'", "’")  # typographic apostrophes; the template uses double-quoted attributes only
    out = REPO / "docs" / dest
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(out, len(html))


def save(spec, dest):
    (REPO / "docs" / dest).write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


for L in T.values():
    d = "ko/" if L["lang"] == "ko" else ""
    build(page(L), d + "index.html")
    build(guide(L), d + "install/index.html")
    build(api(L), d + "api/index.html")
    spec = openapi(bool(d))
    save(spec, d + "api/page.json")
    save(download(spec, L), d + "api/openapi.json")

alts = lambda sub: "".join(f'<xhtml:link rel="alternate" hreflang="{h}" href="{SITE}{d}{sub}"/>' for h, d in (("en", ""), ("ko", "ko/"), ("x-default", "")))
urls = "".join(f"<url><loc>{SITE}{d}{sub}</loc>{alts(sub)}</url>\n" for sub in ("", "install/", "api/") for d in ("", "ko/"))
(REPO / "docs/sitemap.xml").write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
{urls}</urlset>
''', encoding="utf-8")
