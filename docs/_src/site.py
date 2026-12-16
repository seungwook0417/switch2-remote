"""Builds docs/index.html and docs/ko/index.html (the Pages site) from one template. Run from the repo root: python docs/_src/site.py ."""
import sys
from pathlib import Path

REPO = Path(sys.argv[1])
GH = "https://github.com/seungwook0417/switch2-remote"
WIKI = GH + "/wiki"
REL = GH + "/releases/tag/v0.4.0"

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
  title="switch2-remote: play your Switch 2 in a browser",
  desc="Play a Switch 2 from the browser on your phone, tablet, or PC. A small Linux box next to the dock streams the HDMI picture over WebRTC and acts as a Bluetooth controller. No console modification.",
  skip="Skip to content",
  nav=[("#install", "Install"), (WIKI + "/User-Guide", "User Guide"), (GH, "GitHub")],
  h1="Play Switch 2 in a browser",
  lead="A small Linux box next to the dock streams the picture to your phone, tablet, or PC and acts as a Bluetooth controller for the Switch. Nothing is installed on the console or on the device you play from.",
  cta1=("Install Guide", WIKI + "/Installation"), cta2=("Download v0.4.0", REL),
  meta="Open source (MIT) · English and Korean UI · x86-64 Linux host with Docker",
  hero="", scene_alt="A Switch 2 in its dock sends HDMI to a small Linux box, which streams WebRTC video to a phone. Pressing A on the phone's on-screen controller goes back over Bluetooth to the Switch, and the game on the phone reacts.",
  why_h="No mods, no app, no cloud",
  why=[("The console stays stock", "Video comes from the dock's HDMI output through a capture card, and input arrives as an ordinary Bluetooth controller. No custom firmware, nothing installed on the Switch."),
       ("Made for the Switch 2", "Built and tested with a Switch 2 in its dock. The page can even wake the console from sleep, by replaying the signal of one of your own Switch 2 controllers, recorded once."),
       ("Runs on your own box", "Three Docker containers on a Linux host next to the Switch. There is no account, and the page stays on your LAN or tailnet unless you open it up yourself."),
       ("Just a browser", "Phone, tablet, or PC, with a gamepad, the touch screen, or a keyboard. Add the page to the Home Screen and it opens fullscreen like an app.")],
  shots_h="What you see on the phone",
  shots_intro="The game fills the screen, the controller sits on top, and everything else is one tap away.",
  shots=[("site/play-landscape.webp", 1600, 720, "Phone in landscape: the picture fills the screen, with the on-screen controller over it and the status line reading Switch: Connected, Video: Live, Input: UDP", "Landscape: the controller sits over the picture."),
         ("site/settings.webp", 1600, 720, "Settings home in two columns: quality preset, auto quality, and stats overlay on the left, sections with their current values on the right", "Settings: what you change most comes first."),
         ("controller-only.webp", 1600, 720, "Controller Only mode: no video, only the on-screen controller and the status line reading Video: Off", "Controller Only: a pad for when you watch the TV."),
         ("site/play-portrait.webp", 800, 1720, "Phone in portrait: the picture at the top, the status line and buttons below it, and the on-screen controller underneath", "Portrait: the controls move below the picture.")],
  keys_h="Your keyboard is a controller too",
  keys_intro="On a PC the keyboard plays without any setup. These are the default keys. Click the controller, then press W A S D, the arrow keys, or Enter. On a touch screen, tap a key.",
  pad_label="Controller buttons that light up for the key you press",
  shake="Shake",
  hint="Click the controller and press a key, or tap a key below.",
  keys_note="Shift+F or Alt+Enter toggles fullscreen, and [ ] switch seats. Settings → Button remapping changes any button key; the sticks, M, and the brackets stay fixed.",
  how_h="Three containers, two paths",
  how_alt="Video path: Switch 2 HDMI to a capture card, the encoder container, mediamtx, and WebRTC to the browser. Input path: the browser sends input over a UDP DataChannel or WebSocket to the nxbt container, which reaches the Switch as a Bluetooth controller. Rumble goes the other way.",
  how=[("Video", "The capture card reads the dock's HDMI at 1080p60. ffmpeg encodes H.264 on the Intel iGPU with Opus audio, and mediamtx sends it to the browser over WebRTC."),
       ("Input", "The page sends buttons and sticks over a UDP DataChannel, or a WebSocket when UDP is blocked, to nxbt. nxbt is the Switch's Pro Controller over Bluetooth, and sends rumble back the same way.")],
  big="≈ 10 ms",
  big_p="Video delay on our wired LAN, as Settings → Diagnostics shows it: buffer 10 + decode under 1 + network under 1. Capture, encoding, and the display are not counted. Input reaches the server in about 1 ms; Bluetooth to the Switch adds 8 to 16 ms.",
  inst_h="Running in four steps",
  inst_intro='Everything below is on one x86-64 Linux host with Docker Compose. The <a href="' + WIKI + '/Installation">Installation guide</a> has every detail.',
  steps=[("1. Connect the hardware", "Dock HDMI into a UVC capture card on a USB 3 port. Put a Bluetooth adapter on the host within a few meters of the Switch. An Intel iGPU encodes in hardware.", "", "fig-hardware"),
         ("2. Get the compose file", "Prebuilt images come from the GitHub Container Registry, pinned to 0.4.0. The check looks at Bluetooth, the capture card, and VAAPI.",
          "mkdir switch2-remote && cd switch2-remote\ncurl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.4.0/compose.image.yml\ndocker compose run --rm nxbt check", "fig-install-steps"),
         ("3. Start and pair", "On the Switch 2, open System Settings → Controllers and Accessories → Change Grip/Order. The server shows up as a Pro Controller; press A to close the screen. Later restarts reconnect by themselves.", "docker compose up -d", "fig-pairing"),
         ("4. Open the page", "Open http://&lt;server-ip&gt;:8080 and press Start. Gamepads, screen wake lock, and tilt need HTTPS; with Tailscale that is one command.", "sudo tailscale serve --bg http://127.0.0.1:8080", "fig-remote-access")],
  feat_h="What's in v0.4.0",
  feats=[("Play the way you like", ["On-screen controller with multi-touch, size and opacity settings", "Gamepads in Chrome, Edge, and Safari, including DualSense on iPad", "Keyboard with button remapping for keys and gamepads", "Rumble on gamepads and phones; shake and tilt control"],
          [("button-remap.webp", 1600, 720, "Button remapping screen: a grid of Switch buttons with their current keys")]),
         ("A picture that keeps up", ["1080p60 H.264 with Opus audio over WebRTC", "Four quality presets, and auto quality that steps down when packets drop", "Selectable receive buffer and low-latency encoding", "Stats overlay with delay, loss, and bitrate"],
          [("FIG:fig-auto-quality", 0, 0, "")]),
         ("Play together", ["Up to four seats, one Bluetooth adapter each (experimental)", "With an access token: watch links, and seat links for one player", "Links never change settings, and deleting one disconnects everyone on it"],
          [("share-links.webp", 1600, 720, "Share Links screen listing a watch link and a seat 2 link with copy and delete buttons")]),
         ("Looks after itself", ["Reconnects by itself after a dropped network or a restart", "Wake Switch button when the console sleeps", "Diagnostics: every part marked OK, Check, or Fail, with delay in ms", "Controller Only mode that receives no video"],
          [("wake-button.webp", 1600, 720, "The page while the Switch 2 sleeps, with a Wake Switch button in the middle"), ("diagnostics.webp", 800, 1720, "Diagnostics screen on a phone with every line marked OK")])],
  faq_h="Questions",
  faq=[("Does it change anything on the Switch?", "No. It works with a stock Switch 2 on official firmware. The picture comes from the dock's HDMI output, and the server pairs like any other Bluetooth controller."),
       ("What hardware do I need?", "A Switch 2 with its dock, a UVC HDMI capture card with 1080p60 on a USB 3 port, a Bluetooth adapter, and an always-on x86-64 Linux host with Docker Compose. An Intel iGPU is recommended for hardware encoding."),
       ("Can I play away from home?", "Yes. Tailscale serve gives you HTTPS anywhere in your tailnet. Without Tailscale, forward 8189/udp and set PUBLIC_HOST, or add a TURN relay in ICE_URL."),
       ("Is it safe to put on the internet?", "There is no login by default: anyone who reaches port 8080 can watch and send input. Keep it on your LAN or a private tailnet. An optional access token limits it to devices that know the token."),
       ("Which gamepads work?", "Anything the browser sees as a standard gamepad, over HTTPS. On iPad, a DualSense works well; HOME is Create + Options, and rumble shows as a blue flash at the screen edge."),
       ("Is this a Nintendo product?", "No. It is an independent open source project, not affiliated with, endorsed by, or sponsored by Nintendo.")],
  foot=[(WIKI, "Wiki"), (WIKI + "/Installation", "Installation"), (WIKI + "/User-Guide", "User Guide"), (GH, "GitHub"), (REL, "Release v0.4.0"), (GH + "/blob/main/CHANGELOG.md", "Changelog"), (GH + "/blob/main/LICENSE", "MIT License")],
  tm="Nintendo Switch, Joy-Con, and Pro Controller are trademarks of Nintendo. This project is not affiliated with, endorsed by, or sponsored by Nintendo.",
 ),
}
T["ko"] = dict(
  lang="ko", root="../", other="../", other_label="English", other_lang="en",
  title="switch2-remote: 브라우저로 하는 Switch 2",
  desc="폰·태블릿·PC 브라우저로 Switch 2 를 플레이합니다. 독 옆의 작은 리눅스 박스가 HDMI 화면을 WebRTC 로 보내고 블루투스 컨트롤러 역할을 합니다. 본체는 건드리지 않습니다.",
  skip="본문으로 건너뛰기",
  nav=[("#install", "설치"), (WIKI + "/User-Guide-ko", "사용 안내"), (GH, "GitHub")],
  h1="브라우저로 하는 Switch 2",
  lead="독 옆에 둔 작은 리눅스 박스가 화면을 폰·태블릿·PC 로 보내고, Switch 에는 블루투스 컨트롤러로 붙습니다. 본체에도, 플레이하는 기기에도 따로 설치할 것이 없습니다.",
  cta1=("설치 안내", WIKI + "/Installation-ko"), cta2=("v0.4.0 받기", REL),
  meta="오픈 소스(MIT) · 한국어·영어 화면 · Docker 가 도는 x86-64 리눅스 호스트",
  hero=".ko", scene_alt="독에 꽂힌 Switch 2 가 HDMI 를 작은 리눅스 박스로 보내고, 박스가 WebRTC 영상을 폰으로 보냅니다. 폰의 화면 컨트롤러에서 A 를 누르면 블루투스로 Switch 에 전해지고 폰 속 게임이 반응합니다.",
  why_h="개조도, 앱도, 클라우드도 없이",
  why=[("본체는 그대로", "영상은 독의 HDMI 출력을 캡처카드로 받고, 입력은 평범한 블루투스 컨트롤러로 들어갑니다. 커스텀 펌웨어도, Switch 에 설치할 것도 없습니다."),
       ("Switch 2 에 맞춰", "독에 꽂은 Switch 2 로 만들고 확인했습니다. 내 Switch 2 컨트롤러의 신호를 한 번 기록해 두면 페이지에서 절전 중인 본체를 깨울 수도 있습니다."),
       ("내 서버에서", "Switch 옆 리눅스 호스트에서 Docker 컨테이너 세 개가 돕니다. 계정이 없고, 직접 열어 두지 않는 한 집 LAN 이나 tailnet 안에만 있습니다."),
       ("브라우저만 있으면", "폰·태블릿·PC 에서 패드, 터치 화면, 키보드로 합니다. 홈 화면에 추가하면 앱처럼 전체 화면으로 열립니다.")],
  shots_h="폰에서 보이는 화면",
  shots_intro="게임이 화면을 채우고 그 위에 컨트롤러가 있습니다. 나머지는 한 번 누르면 나옵니다.",
  shots=[("site/play-landscape.ko.webp", 1600, 720, "가로로 든 폰: 영상이 화면을 채우고 그 위에 화면 컨트롤러가 겹치며, 상태 줄에 Switch 연결됨, 영상 수신 중, 입력 UDP", "가로: 컨트롤러가 화면 위에 겹칩니다."),
         ("site/settings.ko.webp", 1600, 720, "설정 첫 화면 두 열: 왼쪽은 화질 프리셋, 자동 화질 조절, 통계 오버레이, 오른쪽은 항목과 현재 값", "설정: 자주 바꾸는 것이 맨 앞에 있습니다."),
         ("controller-only.webp", 1600, 720, "컨트롤러 전용 모드: 영상 없이 화면 컨트롤러와 상태 줄만 보이는 화면", "컨트롤러 전용: TV 로 볼 때 쓰는 패드."),
         ("site/play-portrait.ko.webp", 800, 1720, "세로로 든 폰: 위에 영상, 그 아래 상태 줄과 버튼, 맨 아래 화면 컨트롤러", "세로: 조작부가 영상 아래로 갑니다.")],
  keys_h="키보드도 컨트롤러입니다",
  keys_intro="PC 에서는 설정 없이 키보드로 바로 합니다. 아래는 기본 키입니다. 컨트롤러 그림을 누른 뒤 W A S D, 방향키, Enter 를 눌러 보세요. 터치 화면에서는 키를 누르면 됩니다.",
  pad_label="누른 키에 해당하는 컨트롤러 버튼이 켜지는 그림",
  shake="흔들기",
  hint="컨트롤러 그림을 누르고 키를 치거나, 아래 키를 눌러 보세요.",
  keys_note="Shift+F 나 Alt+Enter 는 전체 화면, [ ] 는 자리 바꾸기입니다. 설정 → 버튼 재지정에서 버튼 키를 바꿀 수 있고, 스틱 키와 M, 대괄호는 고정입니다.",
  how_h="컨테이너 셋, 길은 둘",
  how_alt="영상 경로: Switch 2 HDMI → 캡처카드 → encoder 컨테이너 → mediamtx → WebRTC 로 브라우저. 입력 경로: 브라우저가 UDP DataChannel 이나 WebSocket 으로 nxbt 컨테이너에 보내고, nxbt 가 블루투스 컨트롤러로 Switch 에 전합니다. 진동은 반대로 옵니다.",
  how=[("영상", "캡처카드가 독의 HDMI 를 1080p60 으로 받습니다. ffmpeg 가 Intel 내장 GPU 로 H.264 와 Opus 소리를 만들고, mediamtx 가 WebRTC 로 브라우저에 보냅니다."),
       ("입력", "페이지가 버튼과 스틱을 UDP DataChannel 로, UDP 가 막히면 WebSocket 으로 nxbt 에 보냅니다. nxbt 는 블루투스로 붙은 Switch 의 Pro 컨트롤러이고, 진동도 같은 길로 돌려보냅니다.")],
  big="≈ 10 ms",
  big_p="유선 LAN 인 저희 환경에서 설정 → 진단이 보여 준 영상 지연입니다: 버퍼 10 + 디코드 1 미만 + 전송 1 미만. 캡처·인코딩·화면 표시는 들어가지 않습니다. 입력은 서버까지 약 1 ms, Switch 까지 블루투스가 8–16 ms 를 더합니다.",
  inst_h="네 단계면 됩니다",
  inst_intro='모두 Docker Compose 가 있는 x86-64 리눅스 호스트 한 대에서 합니다. 자세한 내용은 <a href="' + WIKI + '/Installation-ko">설치 안내</a>에 있습니다.',
  steps=[("1. 장비 연결", "독의 HDMI 를 USB 3 포트에 꽂은 UVC 캡처카드에 잇습니다. 블루투스 어댑터는 Switch 에서 몇 미터 안에 둡니다. Intel 내장 GPU 가 있으면 하드웨어로 인코딩합니다.", "", "fig-hardware"),
         ("2. compose 파일 받기", "미리 빌드한 이미지를 GitHub Container Registry 에서 받고, 태그는 0.4.0 으로 고정돼 있습니다. 점검은 블루투스, 캡처카드, VAAPI 를 봅니다.",
          "mkdir switch2-remote && cd switch2-remote\ncurl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.4.0/compose.image.yml\ndocker compose run --rm nxbt check", "fig-install-steps"),
         ("3. 실행하고 페어링", "Switch 2 에서 설정 → 컨트롤러와 주변기기 → 컨트롤러 잡는 방법/순서 변경을 엽니다. 서버가 Pro 컨트롤러로 나타나면 A 를 눌러 닫습니다. 다음부터는 다시 시작해도 알아서 붙습니다.", "docker compose up -d", "fig-pairing"),
         ("4. 페이지 열기", "http://&lt;server-ip&gt;:8080 을 열고 시작을 누릅니다. 패드, 화면 꺼짐 방지, 기울이기는 HTTPS 가 필요하고, Tailscale 이면 명령 하나입니다.", "sudo tailscale serve --bg http://127.0.0.1:8080", "fig-remote-access")],
  feat_h="v0.4.0 에 들어 있는 것",
  feats=[("원하는 방식으로", ["멀티 터치 화면 컨트롤러, 크기·투명도 조절", "Chrome·Edge·Safari 의 패드, iPad 의 DualSense 포함", "키보드, 그리고 키·패드 버튼 재지정", "패드와 폰 진동, 흔들기와 기울여 조작"],
          [("button-remap.ko.webp", 1600, 720, "버튼 재지정 화면: Switch 버튼마다 지금 쓰는 키가 적힌 격자")]),
         ("끊기지 않는 화면", ["WebRTC 로 1080p60 H.264 와 Opus 소리", "화질 프리셋 넷, 패킷이 빠지면 한 단계 내리는 자동 화질", "수신 버퍼 선택과 저지연 인코딩", "지연·손실·비트레이트를 보여 주는 통계 오버레이"],
          [("FIG:fig-auto-quality", 0, 0, "")]),
         ("같이 하기", ["어댑터 하나에 자리 하나, 최대 네 자리(실험적)", "접근 토큰이 있으면 관전 링크와 한 자리만 조작하는 링크", "링크로는 설정을 못 바꾸고, 링크를 지우면 그 링크로 들어온 모두가 끊깁니다"],
          [("share-links.ko.webp", 1600, 720, "링크 공유 화면: 관전 링크와 자리 2 링크, 복사와 삭제 버튼")]),
         ("알아서 챙기는 것", ["네트워크가 끊기거나 다시 시작해도 알아서 다시 연결", "본체가 절전 중이면 스위치 깨우기 버튼", "진단: 부분마다 정상·주의·문제, 지연은 ms 로", "영상을 받지 않는 컨트롤러 전용 모드"],
          [("wake-button.ko.webp", 1600, 720, "Switch 2 가 절전 중일 때 가운데에 스위치 깨우기 버튼이 있는 화면"), ("diagnostics.ko.webp", 800, 1720, "모든 줄이 정상인 폰의 진단 화면")])],
  faq_h="자주 묻는 질문",
  faq=[("Switch 에 뭔가 바뀌나요?", "아니요. 공식 펌웨어 그대로인 Switch 2 에서 동작합니다. 화면은 독의 HDMI 출력에서 받고, 서버는 다른 블루투스 컨트롤러처럼 페어링됩니다."),
       ("어떤 장비가 필요한가요?", "독이 있는 Switch 2, USB 3 포트에 꽂는 1080p60 UVC HDMI 캡처카드, 블루투스 어댑터, 늘 켜 두는 Docker Compose 가 있는 x86-64 리눅스 호스트입니다. 하드웨어 인코딩용 Intel 내장 GPU 를 권합니다."),
       ("집 밖에서도 되나요?", "됩니다. Tailscale serve 를 쓰면 tailnet 어디서나 HTTPS 로 열립니다. Tailscale 없이는 8189/udp 를 포트포워딩하고 PUBLIC_HOST 를 설정하거나, ICE_URL 에 TURN 중계 서버를 넣습니다."),
       ("인터넷에 열어 둬도 되나요?", "기본은 로그인이 없어서 8080 포트에 닿는 누구나 화면을 보고 입력을 보낼 수 있습니다. 집 LAN 이나 개인 tailnet 안에 두세요. 접근 토큰을 설정하면 토큰을 아는 기기만 들어옵니다."),
       ("어떤 패드가 되나요?", "HTTPS 에서 브라우저가 표준 게임패드로 인식하는 것이면 됩니다. iPad 에서는 DualSense 가 잘 맞습니다. HOME 은 Create + Options 이고, 진동은 화면 가장자리의 파란 깜빡임으로 대신합니다."),
       ("닌텐도 제품인가요?", "아닙니다. 닌텐도와 관계없는 독립 오픈 소스 프로젝트이며, 닌텐도의 승인이나 후원을 받지 않았습니다.")],
  foot=[(WIKI + "/Home-ko", "위키"), (WIKI + "/Installation-ko", "설치"), (WIKI + "/User-Guide-ko", "사용 안내"), (GH, "GitHub"), (REL, "릴리즈 v0.4.0"), (GH + "/blob/main/CHANGELOG.md", "변경 내역"), (GH + "/blob/main/LICENSE", "MIT 라이선스")],
  tm="Nintendo Switch, Joy-Con, Pro Controller 는 닌텐도의 상표입니다. 이 프로젝트는 닌텐도와 제휴하거나 닌텐도의 보증·후원을 받지 않았습니다.",
)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fig_desc(name, ko):
    import re
    s = (REPO / f"docs/images/wiki/{name}{'.ko' if ko else ''}.svg").read_text(encoding="utf-8")
    return re.search(r"<desc[^>]*>(.*?)</desc>", s, re.S).group(1)


def page(L):
    r, ko = L["root"], L["lang"] == "ko"
    img = lambda p, w, h, alt, lazy=True, cls="": f'<img{f" class={chr(34)}{cls}{chr(34)}" if cls else ""} src="{r}images/{p}" width="{w}" height="{h}" alt="{esc(alt)}"{" loading=" + chr(34) + "lazy" + chr(34) + " decoding=" + chr(34) + "async" + chr(34) if lazy else ""}>'
    o = []
    a = o.append
    a(f'''<!DOCTYPE html>
<html lang="{L["lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(L["title"])}</title>
<meta name="description" content="{esc(L["desc"])}">
<meta property="og:title" content="switch2-remote">
<meta property="og:description" content="{esc(L["desc"])}">
<meta property="og:type" content="website">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f6f7f9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0e1116" media="(prefers-color-scheme: dark)">
<link rel="alternate" hreflang="{L["other_lang"]}" href="{L["other"]}">
<link rel="stylesheet" href="{r}assets/site.css">
<script src="{r}assets/keys.js" defer></script>
</head>
<body>
<a class="skip" href="#main">{L["skip"]}</a>
<header class="wrap top">
<a class="name" href="./" translate="no">switch2-remote</a>
<nav aria-label="{"사이트" if ko else "Site"}">''')
    for href, t in L["nav"]:
        a(f'<a href="{href}">{t}</a>')
    a(f'<a href="{L["other"]}" lang="{L["other_lang"]}" hreflang="{L["other_lang"]}">{L["other_label"]}</a>')
    a(f'''</nav>
</header>
<main id="main">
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
<section class="field why" aria-labelledby="why"><div class="wrap">
<h2 id="why">{L["why_h"]}</h2>
<ul>''')
    for h, p in L["why"]:
        a(f"<li><h3>{h}</h3><p>{p}</p></li>")
    a(f'''</ul>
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
</main>
<footer class="wrap">
<nav aria-label="''' + ("문서" if ko else "Documentation") + '">')
    for href, t in L["foot"]:
        a(f'<a href="{href}">{t}</a>')
    a(f'''</nav>
<p>{L["tm"]}</p>
</footer>
</body>
</html>
''')
    return "\n".join(o)


import re as _re
for k, L in T.items():
    html = page(L)
    # SVG figures: real height from their viewBox, so the img box is right before load
    def fix(m):
        vb = _re.search(r'viewBox="0 0 (\d+) (\d+)"', (REPO / "docs/images" / m.group(2)).read_text(encoding="utf-8")).groups()
        return f'src="{m.group(1)}" width="{vb[0]}" height="{vb[1]}"'
    html = _re.sub(r'src="((?:\.\./)?images/(wiki/fig-[^"]+\.svg))" width="1200" height="0"', fix, html)
    html = html.replace("Switch 2", "Switch&nbsp;2")
    html = html.replace("'", "’")  # typographic apostrophes; the template uses double-quoted attributes only
    out = REPO / ("docs/index.html" if k == "en" else "docs/ko/index.html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(out, len(html))
