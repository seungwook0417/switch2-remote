# switch2-remote

폰·태블릿·PC 브라우저에서, 또는 Moonlight 앱에서 Nintendo Switch 2를 원격으로 플레이합니다. 독 옆에 둔 리눅스 PC 한 대가 HDMI 화면을 보내고, 블루투스 컨트롤러 역할을 합니다. 직접 운영하는 방식이라 Switch에는 설치할 것이 없고, 브라우저로 하면 플레이하는 기기에도 설치할 것이 없습니다.

<p align="center"><img src="docs/images/wiki/hero.ko.svg" alt="switch2-remote: 브라우저로 스트리밍되는 Switch 2" width="820"></p>

[English](README.md) · **한국어**

[![release](https://img.shields.io/github/v/release/seungwook0417/switch2-remote)](https://github.com/seungwook0417/switch2-remote/releases/latest) [![test](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml/badge.svg)](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[사용 방법: 위키의 단계별 안내](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko)** · [설치](https://seungwook0417.github.io/switch2-remote/ko/install/) · [Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight-ko) · [API](https://seungwook0417.github.io/switch2-remote/ko/api/) · [위키 홈](https://github.com/seungwook0417/switch2-remote/wiki/Home-ko) · [프로젝트 사이트](https://seungwook0417.github.io/switch2-remote/ko/) · [문서](#문서)

<p align="center"><a href="docs/media/demo.mp4"><img src="docs/images/demo.webp" alt="34초 데모: 브라우저에서 Switch 2 HOME 메뉴를 조작하고, 설정에서 키보드 배치와 Moonlight 페어링을 본 뒤, Moonlight 앱에서 같은 스위치를 엽니다. 게임 그림과 사용자 아이콘은 흐리게 가렸습니다." width="820"></a><br><sub>34초 데모, 게임 그림은 흐리게 가렸습니다. <a href="docs/media/demo.mp4">더 선명한 MP4로 보기</a>.</sub></p>

## 왜 switch2-remote인가

<p align="center"><img src="docs/images/wiki/fig-why.ko.svg" alt="Switch 2 한 대는 독에 그대로 있고, 여러 사람이 각자 자기 기기로 플레이합니다. 폰 브라우저, PC의 Moonlight 앱, 태블릿과 게임패드, 그리고 링크로 구경하는 친구. 스위치 깨우기 버튼으로 절전 중인 본체를 켭니다." width="820"></p>

- **Switch가 없는 친구도 함께 플레이합니다.** 각자 자기 폰·태블릿·PC·TV에서 브라우저나 Moonlight로 접속합니다. [자리 링크나 관전 링크](docs/configuration.ko.md#친구에게-줄-링크-관전--자리)를 보내 초대합니다. 자리 1~4는 자리마다 블루투스 어댑터가 하나씩 필요합니다([여러 명 플레이](docs/usage.ko.md#여러-명-플레이-실험적), 실험적).
- **절전 중인 Switch 2를 페이지에서 깨웁니다.** [스위치 깨우기](#switch-2-깨우기)를 누르면 본체까지 가지 않고 바로 플레이합니다.
- **Switch는 독에 그대로 둡니다.** 다른 방에서, 또는 [Tailscale](#원격-접속)로 집 밖에서 플레이합니다. 들고 다니거나 충전할 것이 없습니다.
- **개조가 없습니다.** 정식 펌웨어 그대로의 Switch 2에서 동작하고, 본체에 아무것도 설치하지 않습니다.
- **브라우저만으로, 또는 Moonlight 앱으로.** 브라우저는 설치가 없고 홈 화면에 추가할 수 있습니다. LAN에서 한 번 잰 결과로는 Moonlight가 브라우저보다 화면이 약 55ms 먼저 나왔습니다(22회 중앙값, PC 한 대에서 잰 상대 비교이며 `wolf`가 다시 인코딩하던 때의 값).
- **쓰던 컨트롤러와 화면 그대로.** DualSense, Xbox 패드, 키보드, 터치를 쓰고, 폰·태블릿·모니터·TV에서 봅니다. HD 진동과 폰 기울여 조작은 브라우저에서 됩니다.
- **직접 운영합니다.** 클라우드 계정도, 우리가 운영하는 중계 서버도 없습니다. 영상은 내 서버에서 내 기기로 갑니다.

Switch는 휴대용 기기지만 한 대뿐입니다. 집의 독에 두면 어느 방에서든, 다른 도시의 친구도, 각자 쓰던 화면과 컨트롤러로 플레이할 수 있습니다.

## 플레이하는 두 가지 방법

<p align="center"><img src="docs/images/wiki/fig-two-ways.ko.svg" alt="플레이하는 두 가지 방법: 브라우저는 설치할 것이 없고 터치 컨트롤러 · 키보드 · 게임패드를 쓰며 HD 진동과 친구용 링크가 됩니다. Moonlight 앱은 실물 게임패드에 맞는 네이티브 앱이고 PIN으로 페어링합니다. 둘 다 같은 리눅스 호스트로 들어가 Switch 2와 이어집니다." width="820"></p>

| 브라우저로 플레이 | Moonlight 앱으로 플레이 |
|---|---|
| `http://<server-ip>:8080`을 열고 **시작**을 누릅니다. | [Moonlight](https://moonlight-stream.org)에서 서버를 추가하고, **설정 → 링크 공유 · Moonlight**에 PIN을 넣고, **Switch 2**를 시작합니다. |
| 이럴 때 좋습니다: 설치 없이, 폰(터치 컨트롤러), 키보드, HD 진동, 친구용 관전 · 자리 링크. | 이럴 때 좋습니다: PC · TV · 폰 · 휴대용 게임기의 네이티브 앱에서 실물 게임패드로. |
| 항상 켜져 있습니다. | `.env`에 한 줄을 넣어야 켜집니다([Moonlight로 플레이](#moonlight로-플레이)). |

둘을 함께 켜 둘 수 있고, 둘 다 같은 Switch 2를 조작합니다. 단계별 안내: [브라우저](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko#브라우저로-플레이) · [Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight-ko).

**추천 구성: iPad + DualSense.** 화면 컨트롤러보다 실물 패드가 편합니다.

1. DualSense의 **PS + Create**를 라이트 바가 깜빡일 때까지 길게 누른 뒤, iPad **설정 → Bluetooth**에서 선택합니다(iPadOS 14.5 이상).
2. Safari에서 **HTTPS** 주소로 페이지를 열고(브라우저가 물리 게임패드에 요구, [원격 접속](#원격-접속) 참고) 홈 화면에 추가합니다.
3. DualSense의 아무 버튼이나 누르면 자동으로 인식되고 화면 컨트롤러는 숨겨집니다.

HOME은 **Create + Options** 동시 입력이고, iPad Safari에서는 패드 진동이 동작하지 않습니다. 버튼 매핑과 알려진 제한은 [사용법](docs/usage.ko.md#ipad--dualsense)에 있습니다.

> **커스텀 펌웨어 설치나 본체 개조가 필요 없습니다.** 정식 펌웨어 그대로의 Switch 2에서 동작합니다. 영상은 HDMI 출력을 캡처보드로 받고, 입력은 일반 블루투스 컨트롤러로 연결되므로 Switch에는 아무것도 설치하지 않습니다.

## 주요 기능

- **수신기 없이 블루투스 컨트롤러로**: [NXBT](https://github.com/Brikwerk/nxbt)로 Pro 컨트롤러 또는 옆으로 잡은 조이콘 L·R을 에뮬레이션합니다. 블루투스 어댑터 하나당 한 자리, 기본은 최대 4자리(실험적).
- **1080p60 영상과 소리를 WebRTC로**: H.264(Intel/AMD VAAPI, NVIDIA NVENC, CPU x264 중 자동 선택)와 Opus, 화질 프리셋 5단계, 저지연 인코딩, 수신 버퍼 선택.
- **입력 방법은 자유롭게**: 물리 게임패드, 화면 터치 컨트롤러, 키보드, 버튼 재지정. 폰에서는 진동과 기울여 조작.
- **패드 여러 개**: 패드는 붙는 순서대로 1P · 2P · 3P 를 받고 그 자리를 기억합니다. 진동은 그 자리의 패드만 울려 자기 차례를 손으로 알 수 있고, 패드 2개로 3~4명이 번갈아 할 때는 패드가 차례를 따라 맡은 자리로 옮겨 갑니다. Chrome · Edge 에서는 시작 화면에서 패드 버튼으로도 시작합니다. [여러 명 플레이](docs/usage.ko.md#여러-명-플레이-실험적) 참고.
- **설치형 웹 앱**: 전체 화면 PWA, 한국어·영어 UI. 설정은 브라우저에 저장됩니다.
- **불안한 네트워크 대비**: 끊기면 스스로 다시 연결하고, 손실이 이어지면 화질을 스스로 낮추며(GPU 인코더에서는 손실이 난 기기만), 영상을 받지 않고 패드로만 쓰는 모드가 있습니다.
- **웹에서 Switch 2 깨우기**: 절전이면 스위치 깨우기 버튼이 나옵니다. 한 번 [등록](#switch-2-깨우기)해야 합니다.
- **친구에게 줄 링크**: 접속 토큰을 켜면 관전 링크나 한 자리만 조작하는 링크를 만들어 줄 수 있고, 링크로는 설정을 바꾸거나 HOME · 캡처 버튼을 누를 수 없습니다. [친구에게 줄 링크](docs/configuration.ko.md#친구에게-줄-링크-관전--자리) 참고.
- **집 밖에서도**: Tailscale로, 또는 포트포워딩이나 STUN/TURN 서버(`ICE_URL`, `PUBLIC_HOST`)로 Tailscale 없이 접속합니다. [원격 접속](#원격-접속) 참고.
- **앱이 편하면 Moonlight로**: `.env`에 한 줄을 넣으면 브라우저 옆에 Moonlight 호스트가 함께 뜨고, [Moonlight](https://moonlight-stream.org) 앱이 PIN 페어링으로 접속합니다. [Moonlight로 플레이](#moonlight로-플레이) 참고.
- **통계와 진단**: 통계 오버레이, 그리고 구성 요소를 모두 점검하고 지연을 ms로 보여 주는 진단 화면.

## 스크린샷

| 통계 오버레이 | 설정 | 휴대폰 (세로) |
|---|---|---|
| <img src="docs/images/stats-overlay.webp" alt="왼쪽 위 통계 오버레이: 해상도, 프레임 수, 비트레이트, 구간별 지연, 패킷 손실, 입력 왕복 시간" width="320"> | <img src="docs/images/settings-home.webp" alt="두 열로 나온 설정 첫 화면: 왼쪽에 화질, 자동 화질, 영상 끄고 패드만, 다시 연결, 오른쪽에 묶음 네 개" width="320"> | <img src="docs/images/play-phone-portrait.webp" alt="세로로 든 휴대폰: 위에 영상, 그 아래 상태 줄과 버튼, 맨 아래 화면 컨트롤러" width="150"> |

폴드 펼침, 영상 끄고 패드만, 설정 묶음 화면 같은 더 많은 화면은 [위키](https://github.com/seungwook0417/switch2-remote/wiki/Home-ko)에 있습니다. 화면은 영어 UI로 찍었고, 설정에서 한국어로 바꿀 수 있습니다.

## 준비물

| | 항목 | 설명 |
|---|---|---|
| 필수 | Nintendo Switch 2 + 독 | HDMI 출력을 위해 독 연결(TV) 모드 |
| 필수 | HDMI 캡처보드 | 1080p60 출력을 지원하는 UVC 장치. **USB 3 포트**에 연결. 검증: Genki ShadowCast 3 Pro |
| 필수 | 블루투스 어댑터 | 내장 또는 BlueZ 지원 USB 동글(Switch와 몇 m 이내). `nxbt` 컨테이너가 어댑터를 독점합니다. 검증: Intel AX201 |
| 필수 | Docker Compose와 `git`이 있는 리눅스 PC | Switch 옆에 상시 가동하는 x86-64 또는 arm64 기기(arm64는 실제 기기에서 검증하지 않았고 Moonlight를 쓸 수 없음). 검증: Ubuntu, Intel i7-10700 |
| 권장 | H.264 인코딩이 되는 GPU | Intel 내장 GPU(검증), AMD, NVIDIA. 없으면 CPU로 인코딩(x264). [영상 인코더](docs/configuration.ko.md#영상-인코더) |
| 권장 | HTTPS | 브라우저에서 물리 게임패드, 화면 꺼짐 방지, 기울여 조작을 쓰려면 필요. [원격 접속](#원격-접속) 참고 |

서드파티 컨트롤러 어댑터, HDMI 더미 플러그, Sunshine을 돌리는 게임용 PC는 필요 없습니다. Moonlight는 선택이고, 그 호스트는 같은 compose 스택 안에서 돕니다.

## 빠른 시작

미리 빌드한 이미지를 GitHub Container Registry에 올려 두었으므로(x86-64 · arm64) 저장소를 받을 필요가 없습니다. `encoder` 이미지만 처음 실행할 때 같은 명령이 호스트에서 빌드합니다. 안에 든 ffmpeg를 다른 사람이 다시 배포할 수 없어 Docker가 [LinuxServer](https://github.com/linuxserver/docker-ffmpeg)에서 직접 받습니다. 그래서 호스트에 `git`이 있어야 합니다(`git --version`).

1. 빈 폴더에 **파일 두 개를 받습니다.** compose 파일과 설정 파일입니다.

   ```sh
   curl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.8.1/compose.image.yml -o .env https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.8.1/.env.example
   ```

2. 필요하면 **`.env`를 고칩니다.** 모든 줄이 주석과 설명으로 들어 있어 그대로 두어도 기본값으로 동작합니다. 보통 바꾸는 것:
   - 캡처보드가 `/dev/video0`, `hw:CARD=S3,DEV=0`이 아닐 때(`v4l2-ctl --list-devices`와 `arecord -l`로 찾음)
   - 다른 사람이 서버에 닿을 수 있으면 `TOKEN`
   - [Moonlight로도 플레이](#moonlight로-플레이)하려면 `COMPOSE_PROFILES=moonlight`

3. **실행합니다.**

   ```sh
   docker compose up -d
   ```

처음 한 번만 더 합니다.

- **페어링.** Switch 2에서 **설정 → 컨트롤러와 주변기기 → 컨트롤러 잡는 방법/순서 변경** 화면을 엽니다. 처음 실행하면 Pro 컨트롤러로 페어링을 기다리며, 등록되면 **A**로 화면을 닫습니다. 이후 재시작할 때는 스스로 다시 접속합니다.
- **접속.** 브라우저에서 `http://<server-ip>:8080`을 열고 **시작**을 누릅니다. 홈 화면에 추가하면 앱처럼 전체 화면으로 열립니다.

무언가 시작되지 않으면 서비스를 멈추고 블루투스·캡처보드·GPU를 점검합니다: `docker compose down && docker compose run --rm nxbt check`.

나중에 다시 페어링하려면 웹 UI의 **설정 → 스위치 연결 → 다시 페어링**을 누르거나 `PAIR=1 docker compose up -d`를 한 번 실행합니다. 이미지 태그는 릴리즈 버전(`0.8.1`)로 고정되어 있고 `latest`는 쓰지 않습니다. 업데이트할 때는 새 버전의 compose 파일만 받아(`curl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/<새 태그>/compose.image.yml`) `docker compose up -d`를 다시 실행합니다. `.env`는 다시 받지 않습니다. 받으면 설정이 덮어써집니다. compose 파일은 Docker Compose 2.23.1 이상이 필요합니다(`docker compose version`).

그림과 함께 보는 단계별 안내: [설치 안내](https://seungwook0417.github.io/switch2-remote/ko/install/).

### 소스에서 빌드

코드를 고치거나 이미지를 직접 빌드하려면 저장소를 받아 그 안의 `compose.yml`을 씁니다. 이 파일은 로컬에서 빌드합니다.

```sh
git clone https://github.com/seungwook0417/switch2-remote.git
cd switch2-remote
docker compose up -d --build --remove-orphans
```

## 문서

단계별 [설치 안내](https://seungwook0417.github.io/switch2-remote/ko/install/)와 웹 화면이나 앱을 직접 만들 때 보는 [API 문서](https://seungwook0417.github.io/switch2-remote/ko/api/)는 프로젝트 사이트에, [사용 설명서](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko)와 [Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight-ko)는 [위키](https://github.com/seungwook0417/switch2-remote/wiki/Home-ko)에 있습니다. 참고 문서는 이 저장소에 있습니다.

- [사용법](docs/usage.ko.md): 조작, 설정 항목 전체, 키보드 매핑, 버튼 재지정, 컨트롤러 종류, 여러 명 플레이, 진동, 모션
- [설정](docs/configuration.ko.md)과 [`.env.example`](.env.example): 환경변수, 볼륨, 포트, HTTPS, 집 밖에서 접속, Moonlight로 연결, 접속 토큰, 친구에게 줄 링크, 영상 인코더(Intel · AMD · NVIDIA · CPU)
- [문제 해결](docs/troubleshooting.ko.md), [지연 재는 법](docs/latency.ko.md)
- [구조](docs/architecture.ko.md): 서비스 구성, NXBT 패치, 파일 구조

톱니바퀴 버튼으로 설정을 엽니다. 첫 화면에는 자주 바꾸는 것(화질, 자동 화질, 영상 끄고 패드만)과 언어가 있고, 끊긴 자리가 있으면 한 번에 다시 연결하는 버튼이 보입니다. 나머지는 자리 · 스위치 연결, 조작, 영상 · 소리, 링크 공유 · Moonlight 네 묶음에 있습니다. **진단**은 캡처 장치, 블루투스 어댑터, Switch 연결, 인코더, 영상 송출, 입력 경로, 접속 방식을 한 화면에 정상 · 주의 · 문제로 보여 줍니다.

화면마다 단계별로: [위키의 사용 설명서](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko).

## Switch 2 깨우기

Switch 2가 절전이면 화면 가운데에 **스위치 깨우기** 버튼이 나옵니다. 누르면 서버가 본체를 켜고 컨트롤러를 다시 연결하므로, 본체까지 가지 않아도 됩니다.

**원리.** Switch 2는 본체에 등록된 컨트롤러가 보내는 블루투스 LE 신호로 깨어납니다. 이 프로젝트가 에뮬레이션하는 것은 Switch 1 컨트롤러라서 그 신호를 낼 수 없습니다. 그래서 가지고 있는 Switch 2 컨트롤러의 깨우기 신호를 서버가 한 번 받아 저장해 두고, **스위치 깨우기**를 누를 때마다 2초 동안 대신 보냅니다.

**필요한 것**

- 깨울 본체에 등록된 Switch 2 컨트롤러 하나 (Joy-Con 2 또는 Switch 2 Pro 컨트롤러)
- 서버의 블루투스 어댑터가 확장 광고 지원 (Bluetooth 5.0 이상)
- Switch 2. 초대 Nintendo Switch는 이 방식으로 깨어나지 않습니다

**등록 (한 번)**

<img src="docs/images/wake-help.ko.webp" alt="스위치 깨우기 등록의 화면 내 도움말: 준비물, 세 단계 그림(절전 중인 본체, 스위치 깨우기 등록 누르기, 30초 안에 HOME 버튼 누르기), 안 될 때 확인할 것" width="300" align="right">

1. Switch 2를 절전으로 둡니다.
2. 웹 화면에서 **설정 → 스위치 연결**을 열고 **스위치 깨우기 등록**을 누릅니다. 옆의 **!** 버튼을 누르면 이 순서를 그림과 함께 볼 수 있습니다.
3. 30초 안에 그 컨트롤러의 HOME 버튼을 누릅니다. 본체가 켜지고, 줄의 표시가 **안 됨**에서 **등록됨**으로 바뀝니다.

신호는 `bt` 볼륨에 저장되어 재시작 뒤에도 남고, 이 화면을 여는 모든 기기에서 그대로 쓸 수 있습니다. 다른 컨트롤러로 바꾸려면 다시 등록하면 됩니다.

**사용**

저장된 Switch 주소가 있는데 연결이 안 된 자리가 있으면 **스위치 깨우기** 버튼이 보입니다(스위치가 연결을 거절하거나 붙자마자 끊는 경우는 제외). 누르면 본체가 켜지고 서버가 컨트롤러를 다시 연결하며, 연결되면 버튼이 사라집니다. 아직 연결되지 않았다고 나오면 한 번 더 누르세요.

**한계**

- 등록한 진짜 컨트롤러가 같은 순간에 켜져 연결돼 있으면 서로 충돌할 수 있습니다. 그 컨트롤러를 쓰지 않을 때 깨우세요.
- 서버는 절전과 본체 전원 꺼짐, 거리 초과를 구분하지 못합니다. 셋 다 스위치가 응답하지 않는 것으로 보입니다. 버튼은 나오지만 깨우기는 절전일 때만 됩니다. 스위치가 답하고 거절하면(본체에서 등록이 지워진 경우 등) 버튼 대신 다시 페어링하라고 안내합니다.
- 본체가 깨어난 뒤 컨트롤러는 보통 10초 안에 연결됩니다. 깨운 뒤 60초 동안은 재연결 시도가 실패하는 대로 서버가 곧바로 다시 시도합니다.
- 컨트롤러 주소는 화면 · 로그 · 진단에 표시하지 않습니다.

등록에서 신호를 못 받거나 버튼을 눌러도 반응이 없으면 [문제 해결](docs/troubleshooting.ko.md)을 보세요. 그림과 함께: [위키의 Switch 2 깨우기](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko#switch-2-깨우기).

<br clear="right">

## 원격 접속

LAN의 일반 `http://`에서는 영상, 화면 컨트롤러, 키보드가 동작합니다. 물리 게임패드, 화면 꺼짐 방지, 기울여 조작은 HTTPS가 필요합니다. 호스트에 [Tailscale](https://tailscale.com)이 있으면 명령 하나로 tailnet 어디서나 `https://<host>.<tailnet>.ts.net`으로 접속할 수 있습니다.

```sh
sudo tailscale serve --bg http://127.0.0.1:8080
```

> [!WARNING]
> 기본 설정에는 로그인이 없습니다. `8080` 포트에 접근할 수 있는 누구나 화면을 보고 입력을 보낼 수 있습니다. 신뢰할 수 있는 LAN이나 개인 tailnet 안에서만 쓰고, 포트를 인터넷에 노출하지 마세요. [접속 토큰](docs/configuration.ko.md#접속-토큰-선택)을 켜면 토큰을 아는 기기만 접속할 수 있습니다.

리버스 프록시 구성과 보안 주의 전문은 [설정](docs/configuration.ko.md#https-선택)에 있습니다. Tailscale 없이 쓰려면 [집 밖에서 접속](docs/configuration.ko.md#집-밖에서-접속)에 따라 `ICE_URL`(STUN 또는 TURN 서버)과 `PUBLIC_HOST`를 설정하세요.

HTTPS와 집 밖 접속을 더 자세히: [설치 안내](https://seungwook0417.github.io/switch2-remote/ko/install/#https).

## Moonlight로 플레이

[Moonlight](https://moonlight-stream.org) 앱으로도 접속할 수 있습니다. 선택 기능이고, 켜도 브라우저 접속은 그대로 함께 됩니다.

<p align="center"><img src="docs/images/wiki/fig-moonlight-pair.ko.svg" alt="Moonlight 앱에서 서버를 추가하면 PIN 4자리가 나옵니다. 웹 앱의 설정 → 링크 공유 · Moonlight에서 기다리는 요청에 그 PIN을 넣고 페어링을 누른 뒤, 앱 Switch 2를 시작합니다." width="820"></p>

1. **켭니다.** `.env`에서 `COMPOSE_PROFILES=moonlight`의 주석을 풀고 `docker compose up -d`를 실행합니다. `TOKEN`도 넣으세요. 없으면 웹 앱을 열 수 있는 누구나 기기를 페어링할 수 있습니다.
2. **Moonlight에서 서버를 추가합니다.** 같은 LAN이면 **Switch 2**로 보이고, 아니면 서버 주소를 넣습니다. PIN 4자리가 나옵니다.
3. 웹 앱의 **설정 → 링크 공유 · Moonlight**에 **PIN을 넣고** **페어링**을 누릅니다.
4. Moonlight에서 **앱 Switch 2를 시작**하고 패드의 버튼을 누릅니다. 1번 컨트롤러가 첫 빈 자리, 2번이 그다음 자리를 맡고, 다시 연결해도 같은 자리로 돌아옵니다.

집 안 네트워크(LAN)나 Tailscale에서만 쓰고, 공유기에서 포트를 열지 마세요. 브라우저와 비교하면 HD 진동 대신 모터 2개 진동이고, 우리 터치 컨트롤러 대신 Moonlight의 오버레이를 쓰고, 링크 대신 기기마다 PIN으로 페어링합니다.

화면마다 무엇이 보이는지까지 단계별로: [위키의 Moonlight](https://github.com/seungwook0417/switch2-remote/wiki/Moonlight-ko). 포트, 자리, 제한: [Moonlight로 연결](docs/configuration.ko.md#moonlight로-연결-선택).

## 지연

우리 환경에서 잰 값입니다(1080p60, 저지연 인코딩 켬, 수신 버퍼 20 ms, 서버는 유선 연결). **설정 → 진단** 화면에 나오는 값이라 서버에서 디코드까지만 재고, 캡처 · 인코딩 · 화면 표시는 빠져 있습니다. 화면 끝까지의 지연(glass-to-glass)은 아직 재지 못했습니다.

| 기기 | 네트워크 | 영상 지연 | 입력 지연 | glass-to-glass |
|---|---|---|---|---|
| 데스크톱 Chrome, Windows PC, 유선 | LAN | 약 10 ms (버퍼 10 + 디코드 1 미만 + 전송 1 미만) | 약 1 ms | 재지 않음 |
| 데스크톱 Chrome, Windows PC, 유선 | Tailscale, 같은 LAN 안의 직접 연결 | 약 11 ms (버퍼 10 + 디코드 1 미만 + 전송 1) | 약 1 ms | 재지 않음 |

영상은 영상만 받으면서 잰 20초 평균입니다. 입력은 WebSocket 경로로 ping을 20번 보낸 가운데 값의 절반이고 서버까지만 잰 값입니다(Switch까지의 블루투스가 약 8~16 ms 더해짐). 값은 네트워크와 기기에 따라 달라집니다. 내 값은 **설정 → 진단**에서 보고, 값의 뜻과 폰 슬로모션으로 glass-to-glass를 재는 방법은 [지연 재는 법](docs/latency.ko.md)을 보세요.

## 문제 해결

- **무엇이 문제인지 모르겠음**: **설정 → 진단**을 엽니다. 문제인 줄마다 한 줄 해결 방법이 나오고, **진단 내용 복사**로 버그 신고에 붙일 글을 얻습니다.
- **영상이 안 나옴**: 캡처보드를 USB 3 포트에 연결하고 `VIDEO_DEVICE` · `AUDIO_DEVICE`를 확인합니다.
- **게임패드 미인식**: HTTPS로 접속한 뒤 패드 버튼을 눌러 깨웁니다.
- **Switch가 컨트롤러를 못 찾음**: Switch에서 **컨트롤러 잡는 방법/순서 변경**을 열고 **설정 → 스위치 연결 → 다시 페어링**을 누릅니다.
- 이 컨트롤러가 연결된 동안 Switch에서 **"컨트롤러 업데이트"를 실행하지 마세요.** 0%에서 멈춥니다.

- **Moonlight가 서버를 못 찾거나 페어링이 끝나지 않음**: [안 될 때](docs/configuration.ko.md#안-될-때)를 봅니다.

그 밖의 경우는 [문제 해결](docs/troubleshooting.ko.md)과 [위키의 자주 묻는 질문](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko#자주-묻는-질문)에 있습니다.

## 동작 구조

```mermaid
flowchart LR
    SW["Switch 2 (독)"] -->|HDMI| CAP["캡처보드"]
    CAP -->|USB| ENC["encoder (ffmpeg)"]
    ENC -->|RTSP| MTX["mediamtx (WHEP)"]
    MTX -->|WebRTC| BROWSER["브라우저 (PWA)"]

    BROWSER -->|WebRTC DC (UDP) / WS| NXBT["nxbt 브리지"]
    NXBT -->|Bluetooth| SW

    MTX -.->|RTSP| WOLF["wolf (선택)"]
    WOLF -.->|Moonlight| ML["Moonlight 앱"]
    ML -.->|패드| WOLF
    WOLF -.->|가상 패드| MLB["moonlight-bridge"]
    MLB -.->|WS| NXBT
```

`compose.yml` 하나로 컨테이너 셋이 돕니다: `encoder`(ffmpeg 캡처·인코딩), `mediamtx`(WebRTC 영상), `nxbt`(웹 앱, 입력 브리지, 블루투스 컨트롤러). `COMPOSE_PROFILES=moonlight`를 켜면 둘이 더 뜹니다(점선): `wolf`(Moonlight 호스트)와 `moonlight-bridge`(패드 입력을 `nxbt`로). 자세한 내용은 [구조](docs/architecture.ko.md)에 있습니다.

## 라이선스와 감사

[MIT](LICENSE). 단 `nxbt/hd_rumble.py`는 [GPL-2.0-only](nxbt/LICENSE-GPL-2.0.txt)이며, 이 파일이 들어간 배포물(`nxbt` 도커 이미지 포함)은 GPL-2.0 조건을 따릅니다. 릴리즈 내용은 [CHANGELOG.md](CHANGELOG.md)에 있습니다. 버그 제보와 풀 리퀘스트 방법은 [CONTRIBUTING.md](CONTRIBUTING.md)(영어)에 있습니다.

이 프로젝트가 쓰는 것:

- [NXBT](https://github.com/Brikwerk/nxbt) (MIT): 블루투스 컨트롤러 에뮬레이션. `nxbt/Dockerfile`에서 설치하고 패치합니다
- [MediaMTX](https://github.com/bluenviron/mediamtx) (MIT): WebRTC(WHEP) 서버
- [FFmpeg](https://ffmpeg.org), [linuxserver/ffmpeg](https://github.com/linuxserver/docker-ffmpeg) 이미지 사용: 캡처와 인코딩. 이 빌드에는 GPL 부분과 FDK-AAC가 함께 들어 있어(`--enable-nonfree`) 실행 파일을 재배포할 수 없습니다. 그래서 이 프로젝트는 이 이미지를 배포하지 않고, 호스트가 LinuxServer에서 받습니다
- [Wolf](https://github.com/games-on-whales/wolf) (MIT): 선택 기능인 Moonlight 호스트. 그쪽 이미지를 그대로 씁니다
- [aiortc](https://github.com/aiortc/aiortc) (BSD-3-Clause), [aiohttp](https://github.com/aio-libs/aiohttp) (Apache-2.0): 입력 DataChannel과 웹 서버
- [MissionControl](https://github.com/ndeadly/MissionControl) (GPL-2.0-only): `nxbt/hd_rumble.py`는 이 프로젝트의 HD 진동 디코더를 Python으로 옮긴 것입니다
- yuzu (GPL-2.0-or-later): `nxbt/hd_rumble.py`의 진동 주파수 감쇠는 yuzu의 SDL 드라이버를 따릅니다
- [AMD FidelityFX CAS](https://github.com/GPUOpen-Effects/FidelityFX-CAS) (MIT): `nxbt/web/sharpen.js`의 선명하게 필터

배포하는 이미지에 든 모든 것의 라이선스와 소스 코드를 받는 곳: [`nxbt`](nxbt/THIRD_PARTY_NOTICES.md), [`moonlight-bridge`](moonlight-bridge/THIRD_PARTY_NOTICES.md)(영어).

Nintendo Switch, Joy-Con, Pro Controller는 Nintendo의 상표입니다. 이 프로젝트는 Nintendo와 제휴·승인·후원 관계가 없습니다.
