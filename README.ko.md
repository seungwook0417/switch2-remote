# switch2-remote

폰·태블릿·PC 브라우저에서 Nintendo Switch 2를 원격으로 플레이합니다. 독 옆에 둔 리눅스 PC 한 대가 HDMI 화면을 WebRTC로 보내고, 블루투스 컨트롤러 역할을 합니다. 직접 운영하는 방식이라 Switch에도, 플레이하는 기기에도 설치할 것이 없습니다.

<p align="center"><img src="docs/images/wiki/hero.ko.svg" alt="switch2-remote: 브라우저로 스트리밍되는 Switch 2" width="820"></p>

[English](README.md) · **한국어**

[![release](https://img.shields.io/github/v/release/seungwook0417/switch2-remote)](https://github.com/seungwook0417/switch2-remote/releases/latest) [![test](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml/badge.svg)](https://github.com/seungwook0417/switch2-remote/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[위키](https://github.com/seungwook0417/switch2-remote/wiki/Home-ko)** · [프로젝트 사이트](https://seungwook0417.github.io/switch2-remote/) · [설치](https://github.com/seungwook0417/switch2-remote/wiki/Installation-ko) · [사용 가이드](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko) · [문서](#문서)

<p align="center"><img src="docs/images/play-phone-landscape.webp" alt="가로로 놓은 휴대폰 브라우저에 Switch 2 HOME 메뉴가 나오고 그 위에 화면 컨트롤러가 겹쳐 보이는 모습" width="820"></p>

**추천 구성: iPad + DualSense.** 화면 컨트롤러보다 실물 패드가 편합니다.

1. DualSense의 **PS + Create**를 라이트 바가 깜빡일 때까지 길게 누른 뒤, iPad **설정 → Bluetooth**에서 선택합니다(iPadOS 14.5 이상).
2. Safari에서 **HTTPS** 주소로 페이지를 열고(브라우저가 물리 게임패드에 요구, [원격 접속](#원격-접속) 참고) 홈 화면에 추가합니다.
3. DualSense의 아무 버튼이나 누르면 자동으로 인식되고 화면 컨트롤러는 숨겨집니다.

HOME은 **Create + Options** 동시 입력이고, iPad Safari에서는 패드 진동이 동작하지 않습니다. 버튼 매핑과 알려진 제한은 [사용법](docs/usage.ko.md#ipad--dualsense)에 있습니다.

> **커스텀 펌웨어 설치나 본체 개조가 필요 없습니다.** 정식 펌웨어 그대로의 Switch 2에서 동작합니다. 영상은 HDMI 출력을 캡처보드로 받고, 입력은 일반 블루투스 컨트롤러로 연결되므로 Switch에는 아무것도 설치하지 않습니다.

## 주요 기능

- **수신기 없이 블루투스 컨트롤러로**: [NXBT](https://github.com/Brikwerk/nxbt)로 Pro 컨트롤러 또는 옆으로 잡은 조이콘 L·R을 에뮬레이션합니다. 블루투스 어댑터 하나당 한 자리, 최대 4자리(실험적).
- **1080p60 영상과 소리를 WebRTC로**: Intel VAAPI H.264와 Opus, 화질 프리셋 4단계, 저지연 인코딩, 수신 버퍼 선택.
- **입력 방법은 자유롭게**: 물리 게임패드, 화면 터치 컨트롤러, 키보드, 버튼 재지정. 폰에서는 진동과 기울여 조작.
- **설치형 웹 앱**: 전체 화면 PWA, 한국어·영어 UI. 설정은 브라우저에 저장됩니다.
- **불안한 네트워크 대비**: 끊기면 스스로 다시 연결하고, 손실이 이어지면 화질을 스스로 낮추며, 영상을 받지 않는 컨트롤러 전용 모드가 있습니다.
- **웹에서 Switch 2 깨우기**: 절전이면 스위치 깨우기 버튼이 나옵니다. 한 번 [등록](#switch-2-깨우기)해야 합니다.
- **친구에게 줄 링크**: 접속 토큰을 켜면 관전 링크나 한 자리만 조작하는 링크를 만들어 줄 수 있고, 설정은 바꿀 수 없습니다. [친구에게 줄 링크](docs/configuration.ko.md#친구에게-줄-링크-관전--자리) 참고.
- **집 밖에서도**: Tailscale로, 또는 포트포워딩이나 STUN/TURN 서버(`ICE_URL`, `PUBLIC_HOST`)로 Tailscale 없이 접속합니다. [원격 접속](#원격-접속) 참고.
- **앱이 편하면 Moonlight 로**: 선택 compose 프로필이 Moonlight 호스트를 추가해, [Moonlight](https://moonlight-stream.org) 앱이 PIN 페어링으로 접속합니다. [Moonlight 로 연결](docs/configuration.ko.md#moonlight-로-연결-선택) 참고.
- **통계와 진단**: 통계 오버레이, 그리고 구성 요소를 모두 점검하고 지연을 ms로 보여 주는 진단 화면.

## 스크린샷

| 통계 오버레이 | 설정 | 휴대폰 (세로) |
|---|---|---|
| <img src="docs/images/stats-overlay.webp" alt="왼쪽 위 통계 오버레이: 해상도, 프레임 수, 비트레이트, 구간별 지연, 패킷 손실, 입력 왕복 시간" width="320"> | <img src="docs/images/settings-home.webp" alt="두 단으로 나온 설정 홈: 왼쪽에 화질 프리셋, 통계 오버레이, 컨트롤러 전용, 지금 다시 연결, 오른쪽에 현재 값이 보이는 항목 목록" width="320"> | <img src="docs/images/play-phone-portrait.webp" alt="세로로 든 휴대폰: 위에 영상, 그 아래 상태 줄과 버튼, 맨 아래 화면 컨트롤러" width="150"> |

폴드 펼침, 컨트롤러 전용, 항목 화면 같은 더 많은 화면은 [위키](https://github.com/seungwook0417/switch2-remote/wiki/Home-ko)에 있습니다. 화면은 영어 UI로 찍었고, 설정에서 한국어로 바꿀 수 있습니다.

## 준비물

| | 항목 | 설명 |
|---|---|---|
| 필수 | Nintendo Switch 2 + 독 | HDMI 출력을 위해 독 연결(TV) 모드 |
| 필수 | HDMI 캡처보드 | 1080p60 출력을 지원하는 UVC 장치. **USB 3 포트**에 연결. 검증: Genki ShadowCast 3 Pro |
| 필수 | 블루투스 어댑터 | 내장 또는 BlueZ 지원 USB 동글(Switch와 몇 m 이내). `nxbt` 컨테이너가 어댑터를 독점합니다. 검증: Intel AX201 |
| 필수 | Docker Compose가 도는 리눅스 PC | Switch 옆에 상시 가동하는 x86-64 PC(arm64 이미지는 없음: 인코딩에 Intel VAAPI 사용). 검증: Ubuntu, Intel i7-10700 |
| 권장 | Intel 내장 GPU (VAAPI) | 하드웨어 H.264 인코딩. [Intel GPU가 없을 때](docs/configuration.ko.md#intel-gpu가-없을-때) |
| 권장 | HTTPS | 브라우저에서 물리 게임패드, 화면 꺼짐 방지, 기울여 조작을 쓰려면 필요. [원격 접속](#원격-접속) 참고 |

서드파티 컨트롤러 어댑터, HDMI 더미 플러그, Moonlight · Sunshine은 필요 없습니다.

## 빠른 시작

미리 빌드한 이미지를 GitHub Container Registry에 올려 두었으므로(x86-64) 저장소를 받거나 빌드할 필요가 없습니다.

1. 빈 폴더에 compose 파일을 받습니다.

   ```sh
   curl -fsSL -o compose.yml https://raw.githubusercontent.com/seungwook0417/switch2-remote/v0.4.0/compose.image.yml
   ```

2. 환경(블루투스·캡처보드·VAAPI)을 점검합니다. 같은 장치를 쓰므로 서비스가 멈춘 상태에서 실행합니다.

   ```sh
   docker compose run --rm nxbt check
   ```

   캡처보드가 `/dev/video0`, `hw:CARD=S3,DEV=0`이 아니면 `v4l2-ctl --list-devices`와 `arecord -l`로 찾아 `VIDEO_DEVICE`, `AUDIO_DEVICE`로 지정합니다([환경변수](docs/configuration.ko.md#환경변수)).

3. 실행합니다.

   ```sh
   docker compose up -d
   ```

4. 페어링합니다. Switch 2에서 **설정 → 컨트롤러와 주변기기 → 컨트롤러 잡는 방법/순서 변경** 화면을 엽니다. 처음 실행하면 Pro 컨트롤러로 페어링을 기다리며, 등록되면 **A**로 화면을 닫습니다. 이후 재시작할 때는 스스로 다시 접속합니다.

5. 브라우저에서 `http://<server-ip>:8080`을 열고 **시작**을 누릅니다. 홈 화면에 추가하면 앱처럼 전체 화면으로 열립니다.

나중에 다시 페어링하려면 웹 UI의 **설정 → 컨트롤러 → 다시 페어링**을 누르거나 `PAIR=1 docker compose up -d`를 한 번 실행합니다.

업데이트할 때는 새 버전의 compose 파일을 받아 `docker compose up -d`를 다시 실행합니다. 이미지 태그는 릴리즈 버전(`0.4.0`)으로 고정되어 있습니다.


### 소스에서 빌드

코드를 고치거나 이미지를 직접 빌드하려면 저장소를 받아 그 안의 `compose.yml`을 씁니다. 이 파일은 로컬에서 빌드합니다.

```sh
git clone https://github.com/seungwook0417/switch2-remote.git
cd switch2-remote
docker compose up -d --build --remove-orphans
```

## 문서

단계별 안내는 [위키](https://github.com/seungwook0417/switch2-remote/wiki/Home-ko)([설치](https://github.com/seungwook0417/switch2-remote/wiki/Installation-ko), [사용 가이드](https://github.com/seungwook0417/switch2-remote/wiki/User-Guide-ko))에 있습니다. 참고 문서는 이 저장소에 있습니다.

- [사용법](docs/usage.ko.md): 조작, 설정 항목 전체, 키보드 매핑, 버튼 재지정, 컨트롤러 종류, 여러 명 플레이, 진동, 모션
- [설정](docs/configuration.ko.md): 환경변수, 볼륨, 포트, HTTPS, 집 밖에서 접속, Moonlight 로 연결, 접속 토큰, 친구에게 줄 링크, Intel GPU 없이 인코딩
- [문제 해결](docs/troubleshooting.ko.md), [지연 재는 법](docs/latency.ko.md)
- [구조](docs/architecture.ko.md): 서비스 구성, NXBT 패치, 파일 구조

톱니바퀴 버튼으로 설정을 엽니다. 첫 화면에는 자주 바꾸는 것(화질 프리셋, 자동 화질 조절, 통계 오버레이, 컨트롤러 전용, 지금 다시 연결)이 있습니다. **진단**은 캡처 장치, 블루투스 어댑터, Switch 연결, 인코더, 영상 송출, 입력 경로, 접속 방식을 한 화면에 정상 · 주의 · 문제로 보여 줍니다.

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
2. 웹 화면에서 **설정 → 컨트롤러**를 열고 **스위치 깨우기 등록**을 누릅니다. 옆의 **!** 버튼을 누르면 이 순서를 그림과 함께 볼 수 있습니다.
3. 30초 안에 그 컨트롤러의 HOME 버튼을 누릅니다. 본체가 켜지고, 줄의 표시가 **안 됨**에서 **등록됨**으로 바뀝니다.

신호는 `/config` 볼륨에 저장되어 재시작 뒤에도 남고, 이 화면을 여는 모든 기기에서 그대로 쓸 수 있습니다. 다른 컨트롤러로 바꾸려면 다시 등록하면 됩니다.

**사용**

저장된 Switch 주소가 있는데 연결이 안 된 자리가 있으면 **스위치 깨우기** 버튼이 보입니다. 누르면 본체가 켜지고 서버가 컨트롤러를 다시 연결하며, 연결되면 버튼이 사라집니다. 아직 연결되지 않았다고 나오면 한 번 더 누르세요.

**한계**

- 등록한 진짜 컨트롤러가 같은 순간에 켜져 연결돼 있으면 서로 충돌할 수 있습니다. 그 컨트롤러를 쓰지 않을 때 깨우세요.
- 서버는 절전과 그 밖의 연결 끊김(본체 전원 꺼짐, 거리 초과, 본체에서 등록이 지워짐)을 구분하지 못합니다. 이때도 버튼은 보이지만, 깨우기는 절전일 때만 됩니다.
- 본체가 깨어난 뒤 컨트롤러는 보통 10초 안에 연결됩니다. 깨운 뒤 60초 동안은 재연결 시도가 실패하는 대로 서버가 곧바로 다시 시도합니다.
- 컨트롤러 주소는 화면 · 로그 · 진단에 표시하지 않습니다.

등록에서 신호를 못 받거나 버튼을 눌러도 반응이 없으면 [문제 해결](docs/troubleshooting.ko.md)을 보세요.

<br clear="right">

## 원격 접속

LAN의 일반 `http://`에서는 영상, 화면 컨트롤러, 키보드가 동작합니다. 물리 게임패드, 화면 꺼짐 방지, 기울여 조작은 HTTPS가 필요합니다. 호스트에 [Tailscale](https://tailscale.com)이 있으면 명령 하나로 tailnet 어디서나 `https://<host>.<tailnet>.ts.net`으로 접속할 수 있습니다.

```sh
sudo tailscale serve --bg http://127.0.0.1:8080
```

> [!WARNING]
> 기본 설정에는 로그인이 없습니다. `8080` 포트에 접근할 수 있는 누구나 화면을 보고 입력을 보낼 수 있습니다. 신뢰할 수 있는 LAN이나 개인 tailnet 안에서만 쓰고, 포트를 인터넷에 노출하지 마세요. [접속 토큰](docs/configuration.ko.md#접속-토큰-선택)을 켜면 토큰을 아는 기기만 접속할 수 있습니다.

리버스 프록시 구성과 보안 주의 전문은 [설정](docs/configuration.ko.md#https-선택)에 있습니다. Tailscale 없이 쓰려면 [집 밖에서 접속](docs/configuration.ko.md#집-밖에서-접속)에 따라 `ICE_URL`(STUN 또는 TURN 서버)과 `PUBLIC_HOST`를 설정하세요.

### Moonlight 로 연결

[Moonlight](https://moonlight-stream.org) 앱으로도 접속할 수 있습니다. 선택 기능이고, 켜도 브라우저 접속은 그대로 함께 됩니다.

1. `.env` 에 `COMPOSE_PROFILES=moonlight` 를 넣고 `docker compose up -d` 를 실행합니다. Moonlight 호스트([Wolf](https://github.com/games-on-whales/wolf))와 입력 브리지가 뜹니다.
2. Moonlight 에서 호스트를 추가합니다. PIN 4자리가 나옵니다.
3. 웹 앱의 **설정 → Moonlight 페어링**에 PIN 을 넣고, 앱 **Switch 2** 를 시작합니다.

집 안 네트워크(LAN)나 Tailscale 에서만 쓰고, 공유기에서 이 포트들(`47984`, `47989`, `48010/tcp`, `47999`, `48100`, `48200/udp`)을 포트포워딩하지 마세요. 브라우저와 비교하면 HD 진동이 모터 2개 진동으로 근사되고, 우리 터치 컨트롤러가 없고, 링크 대신 기기마다 PIN 으로 페어링합니다. 자세한 내용은 [Moonlight 로 연결](docs/configuration.ko.md#moonlight-로-연결-선택)에 있습니다.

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
- **Switch가 컨트롤러를 못 찾음**: Switch에서 **컨트롤러 잡는 방법/순서 변경**을 열고 **설정 → 컨트롤러 → 다시 페어링**을 누릅니다.
- 이 컨트롤러가 연결된 동안 Switch에서 **"컨트롤러 업데이트"를 실행하지 마세요.** 0%에서 멈춥니다.

그 밖의 경우는 [문제 해결](docs/troubleshooting.ko.md)에 있습니다.

## 동작 구조

```mermaid
flowchart LR
    SW["Switch 2 (독)"] -->|HDMI| CAP["캡처보드"]
    CAP -->|USB| ENC["encoder (ffmpeg VAAPI)"]
    ENC -->|RTSP| MTX["mediamtx (WHEP)"]
    MTX -->|WebRTC| BROWSER["브라우저 (PWA)"]

    BROWSER -->|WebRTC DC (UDP) / WS| NXBT["nxbt 브리지"]
    NXBT -->|Bluetooth| SW
```

`compose.yml` 하나로 컨테이너 셋이 돕니다: `encoder`(ffmpeg 캡처·인코딩), `mediamtx`(WebRTC 영상), `nxbt`(웹 앱, 입력 브리지, 블루투스 컨트롤러). 자세한 내용은 [구조](docs/architecture.ko.md)에 있습니다.

## 라이선스와 감사

[MIT](LICENSE). 단 `nxbt/hd_rumble.py`는 [GPL-2.0-only](nxbt/LICENSE-GPL-2.0.txt)이며, 이 파일이 들어간 배포물(`nxbt` 도커 이미지 포함)은 GPL-2.0 조건을 따릅니다. 릴리즈 내용은 [CHANGELOG.md](CHANGELOG.md)에 있습니다.

이 프로젝트가 쓰는 것:

- [NXBT](https://github.com/Brikwerk/nxbt) (MIT): 블루투스 컨트롤러 에뮬레이션. `nxbt/Dockerfile`에서 설치하고 패치합니다
- [MediaMTX](https://github.com/bluenviron/mediamtx) (MIT): WebRTC(WHEP) 서버
- [FFmpeg](https://ffmpeg.org) (LGPL/GPL), [linuxserver/ffmpeg](https://github.com/linuxserver/docker-ffmpeg) 이미지 사용: 캡처와 인코딩
- [aiortc](https://github.com/aiortc/aiortc) (BSD-3-Clause), [aiohttp](https://github.com/aio-libs/aiohttp) (Apache-2.0): 입력 DataChannel과 웹 서버
- [MissionControl](https://github.com/ndeadly/MissionControl) (GPL-2.0-only): `nxbt/hd_rumble.py`는 이 프로젝트의 HD 진동 디코더를 Python으로 옮긴 것입니다
- yuzu (GPL-2.0-or-later): `nxbt/hd_rumble.py`의 진동 주파수 감쇠는 yuzu의 SDL 드라이버를 따릅니다

Nintendo Switch, Joy-Con, Pro Controller는 Nintendo의 상표입니다. 이 프로젝트는 Nintendo와 제휴·승인·후원 관계가 없습니다.
