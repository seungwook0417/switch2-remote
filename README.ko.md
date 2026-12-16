# switch2-remote

WebRTC 영상 스트리밍과 블루투스 컨트롤러 에뮬레이션으로 Nintendo Switch 2를 브라우저(PWA)에서 원격 플레이하는 셀프 호스팅 구성입니다.

[English](README.md) · **한국어**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) ![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white) ![WebRTC](https://img.shields.io/badge/WebRTC-WHEP-333333?logo=webrtc&logoColor=white) ![PWA](https://img.shields.io/badge/PWA-ready-5A0FC8?logo=pwa&logoColor=white)

<p align="center"><img src="docs/images/tablet.png" alt="태블릿 브라우저에서 화면 컨트롤러로 Switch 2 게임을 하는 모습" width="820"></p>

> **커스텀 펌웨어 설치나 본체 개조가 필요 없습니다.** 정식 펌웨어 그대로의 Switch 2에서 동작합니다. 영상은 HDMI 출력을 캡처보드로 받고, 입력은 일반 블루투스 컨트롤러로 연결되므로 Switch에는 아무것도 설치하지 않습니다.

- NXBT로 Pro 컨트롤러 또는 옆으로 잡은 조이콘 L·R을 블루투스로 직접 에뮬레이션 (별도 수신기 불필요), 어댑터 최대 4개까지 자리 전환 지원
- 캡처보드의 1080p60 HDMI 영상(`nv12`·`yuyv422`·`mjpeg` 자동 감지)과 10 ms Opus USB 오디오를 Intel VAAPI H.264 + Opus로 인코딩해 mediamtx WHEP(WebRTC)로 전송, 저지연 인코딩과 소리 동기화 끄기 옵션 제공
- 물리 게임패드(250 Hz 폴링), 크기·불투명도 조절 가능한 화면 컨트롤러, 키보드 입력을 WebRTC DataChannel(UDP) 우선·WebSocket 폴백으로 전송
- 웹 설정 패널에서 컨트롤러 종류 전환, 다시 페어링, 화질 프리셋 4단계, 저지연 옵션, A/B 바꾸기, 데드존, 모션 조작, 한국어/영어 UI 설정 가능
- Switch HD 진동을 저주파·고주파 대역으로 디코딩해 UDP로 지원하는 게임패드·폰에 전달하며, 하드웨어 진동이 없는 기기(iPad 등)에는 화면 가장자리 시각 효과를 자동 적용
- 흔들기 트리거(게임패드·화면 버튼·키보드)와 폰·태블릿 기울여 조작(HTTPS) 모션 지원
- 해상도·FPS·비트레이트·디코더·WebRTC RTT·지터·버퍼/디코드/처리/표시 지연·패킷 손실·입력 경로와 RTT·A/V 동기화 상태를 실시간으로 표시하는 통계 오버레이 제공

**목차**

- [스크린샷](#스크린샷)
- [소개](#소개)
- [동작 구조](#동작-구조)
- [준비물](#준비물)
- [빠른 시작](#빠른-시작)
- [사용법](#사용법)
- [지연](#지연)
- [설정](#설정)
- [HTTPS (선택)](#https-선택)
- [문제 해결](#문제-해결)
- [보안 주의](#보안-주의)
- [파일 구조](#파일-구조)
- [상표 고지](#상표-고지)
- [라이선스](#라이선스)

## 스크린샷

| 휴대폰 (가로) | 설정 패널과 통계 오버레이 |
|---|---|
| <img src="docs/images/phone.png" alt="가로로 놓은 휴대폰과 화면 컨트롤러" width="400"> | <img src="docs/images/settings.png" alt="왼쪽 위 통계 오버레이와 설정 패널" width="400"> |

## 소개

`switch2-remote`는 독에 꽂힌 Nintendo Switch 2 옆의 리눅스 PC 한 대에서 Docker로 동작합니다. 리눅스 PC가 HDMI 영상과 USB 오디오를 캡처해 폰·태블릿·PC 브라우저로 스트리밍하고, 입력은 블루투스 컨트롤러로 Switch 2에 직접 전달합니다.

웹 클라이언트는 전체 화면 PWA로 홈 화면에 설치할 수 있습니다. Pro 컨트롤러뿐 아니라 옆으로 잡은 조이콘 L·R 에뮬레이션도 지원하므로, 한 사람당 조이콘 하나를 옆으로 잡는 게임(예: *세계 게임전집 51*의 1대 2인 플레이)에서도 사용할 수 있습니다.

블루투스 어댑터 하나당 컨트롤러 하나를 에뮬레이션합니다. 원격 여러 명 플레이는 자리마다 어댑터 하나씩(최대 4) 사용합니다. [여러 명 플레이 (실험적)](#여러-명-플레이-실험적)를 참고하세요.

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

### 서비스 구성

| 서비스 | 역할 | 포트 / 볼륨 |
|---|---|---|
| `encoder` | 캡처보드의 1080p60 영상(`CAPTURE_FORMAT=auto`: `nv12` → `yuyv422` → `mjpeg`)과 48 kHz 스테레오 USB 오디오를 Intel VAAPI H.264(B프레임 없음, 저지연 CBR 선택) + Opus(`128k`, 저지연, 10 ms 프레임)로 인코딩해 RTSP로 전송. `/config/quality` 또는 `/config/lowlat`이 바뀌면 `ffmpeg` 재시작 | 루프백 RTSP (`127.0.0.1:8554`), `config` 볼륨 |
| `mediamtx` | RTSP를 받아 UDP 최대 페이로드 `1200`바이트(Tailscale MTU 1280 대응)로 WebRTC(WHEP) 재전송. 시그널링은 `127.0.0.1:8889`에서만 받고 `nxbt`가 `/whep`로 프록시 | `127.0.0.1:8889`, `8189/udp` (WebRTC 미디어) |
| `nxbt` | [NXBT](https://github.com/Brikwerk/nxbt)와 자체 `dbus`·`bluetoothd`로 컨트롤러를 에뮬레이션하고, `aiohttp`로 PWA·`/ws` 시그널링/폴백 브리지·`/whep` 프록시를 제공하며, `aiortc`로 WebRTC DataChannel(UDP) 입력·진동 전달 수행 | `8080/tcp` (기본값), 호스트 임시 UDP 포트 (`aiortc` DataChannel), `bt`·`config` 볼륨 |

> [!NOTE]
> `mediamtx`는 영상·오디오에 고정 포트 `8189/udp`를 사용하며, `nxbt`(`network_mode: host`, 외부 STUN 없이 호스트 ICE 후보만 사용하는 `aiortc`)는 입력·진동 DataChannel에 OS가 할당하는 임시 UDP 포트를 바인딩합니다. 호스트 방화벽이 이 인바운드 UDP 포트를 막으면 입력은 자동으로 WebSocket(`/ws`)으로 폴백합니다.

### NXBT 컨테이너 패치

`nxbt/Dockerfile`은 Python 3.11 기반으로 빌드하며 NXBT에 다음 패치를 적용합니다.

- Python 3.11에서 깨지는 고정 의존성을 피하기 위해 `--no-deps`로 설치하고 필요한 런타임 패키지(`aiohttp`, `aiortc` 포함)만 추가
- 180초로 고정된 검색 가능 시간을 무제한(`0`)으로 변경
- Switch가 진동 리포트를 안정적으로 보내도록 무입력 시 입력 리포트 주기를 132틱(약 0.5초)에서 4틱(약 16 ms, 60 Hz)으로 줄이고 진동 켜기(`0x48`) ACK 바이트를 `0x82`에서 `0x80`으로 수정
- Switch가 보내는 8바이트 진동 리포트를 공유 상태 폴링 대신 논블로킹 단방향 파이프(`rumble_pipe`)로 즉시 전달
- 논블로킹 단방향 파이프(`imu_pipe`)로 36바이트 IMU 데이터를 `0x30` 입력 리포트에 주입하고, `replace_subarray` 길이 오기(`49` → `36`) 수정, `0x41` IMU 감도 설정 ACK 추가, SPI IMU 캘리브레이션 원점 오프셋 정규화
- systemd가 없는 컨테이너에서 `bluetoothd`를 재시작하기 위한 `systemctl` shim 포함

## 준비물

| 구분 | 항목 | 설명 |
|---|---|---|
| 필수 | Nintendo Switch 2 + 독 | HDMI 출력을 위해 독 연결(TV) 모드 사용 |
| 필수 | HDMI 캡처보드 | 리눅스 드라이버 불필요(UVC), 1080p60 출력(`nv12`·`yuyv422`·`mjpeg` 자동 감지) 지원. **USB 3 포트에 연결**해야 함(USB 2에서는 화면 미출력). 검증: Genki ShadowCast 3 Pro |
| 필수 | 블루투스 어댑터 | 내장 또는 BlueZ 지원 USB 동글(Switch와 몇 m 이내). `nxbt` 컨테이너가 **어댑터를 독점**하므로 같은 어댑터의 다른 블루투스 기기는 끊김. 검증: Intel AX201. 추가 동글 권장: ASUS USB-BT400 |
| 필수 | Docker가 도는 리눅스 PC | Switch 옆에 상시 가동, Docker Compose 필요. 검증: Ubuntu, Intel i7-10700 |
| 권장 | Intel 내장 GPU (VAAPI) | 기본 하드웨어 H.264 인코딩에 사용. 없을 때는 [Intel GPU가 없을 때](#intel-gpu가-없을-때) 참고 |
| 권장 | 물리 게임패드 | 브라우저가 인식하는 패드 (듀얼센스 검증). 키보드나 화면 컨트롤러만 쓸 경우 생략 가능 |
| 권장 | HTTPS | 브라우저에서 Gamepad API, 화면 꺼짐 방지, 기기 모션(`DeviceMotionEvent`)을 쓰려면 필요. [HTTPS (선택)](#https-선택) 참고 |
| 불필요 | 별도 수신기 · 스트리밍 앱 | 서드파티 컨트롤러 어댑터(8BitDo 등), HDMI 더미 플러그, Moonlight · Sunshine 불필요 |

## 빠른 시작

1. 캡처보드 장치 경로가 기본값(`/dev/video0`, `hw:CARD=S3,DEV=0`)과 다르면 먼저 확인합니다.

   ```sh
   v4l2-ctl --list-devices
   arecord -l
   ```

   다른 경로는 `VIDEO_DEVICE`, `AUDIO_DEVICE`, `VAAPI_DEVICE` 환경변수로 지정합니다([환경변수](#환경변수) 참고). 비디오 장치가 `/dev/video0`이 아니면 `compose.yml`의 `encoder` `devices` 항목도 함께 수정합니다.

2. 호스트 환경(블루투스·캡처보드·VAAPI·Tailscale 선택)을 점검합니다.

   ```sh
   docker compose run --rm nxbt check
   ```

   서비스가 이미 실행 중일 때는 `check`를 돌리지 마세요(블루투스와 캡처 장치를 독점).

3. 컨테이너를 빌드하고 실행합니다.

   ```sh
   docker compose up -d --build --remove-orphans
   ```

4. Switch 2와 페어링합니다.

   - `bt` 볼륨에 저장된 Switch 주소가 없는 최초 실행에서는 자동으로 Pro 컨트롤러 페어링 대기 상태로 시작합니다.
   - Switch 2에서 **설정 → 컨트롤러와 주변기기 → 컨트롤러 잡는 방법/순서 변경** 화면을 열고 Pro 컨트롤러가 등록되면 **A**로 화면을 닫습니다.
   - 이후 다시 페어링하려면 웹 UI의 **설정 → 컨트롤러 → 다시 페어링** 버튼을 누르거나 서버에서 다음을 실행합니다.

     ```sh
     PAIR=1 docker compose up -d
     ```

     `PAIR=1`로 등록을 마친 뒤에는 일반 모드로 되돌립니다.

     ```sh
     docker compose up -d
     ```

   Switch 직결은 블루투스 본딩이 남지 않으므로 이후 재시작할 때는 `bt` 볼륨의 BlueZ 캐시(`Nintendo Switch`) 주소로 자동 재접속합니다. 45초 넘게 끊겨 있으면 브리지가 종료되고 Docker가 재시작해 다시 연결을 시도합니다.

5. 브라우저에서 `http://<server-ip>:8080`(물리 게임패드 사용 시 HTTPS 주소)으로 접속해 **시작**을 누르면 소리가 켜지고 전체 화면으로 전환됩니다. 홈 화면에 추가하면 앱처럼 전체 화면으로 열립니다(iPad: 사파리 공유 → 홈 화면에 추가).

## 사용법

### 조작

- **물리 게임패드 (HTTPS 필요)**: 기본값은 Gamepad API 표준 매핑을 위치 기준으로 연결하며(`아래 = B`, `오른쪽 = A`, `왼쪽 = Y`, `위 = X`), 250 Hz(4 ms 간격)로 폴링합니다. 안드로이드가 PS 버튼을 가로채므로 **`−`(Create) + `+`(Options) 동시 입력**을 **HOME**으로 매핑합니다. 흔들기 모션은 DualSense 터치패드 클릭(브라우저가 인식할 때) 또는 **`−` + `R3`**를 누르고 있으면 입력됩니다.
- **화면 컨트롤러**: 터치 기기에서 게임패드가 없으면 자동 표시되고 패드가 연결되면 자동 숨김됩니다. 오른쪽 위 컨트롤러 버튼으로 수동 전환할 수 있으며, 새 패드를 연결하면 자동 모드로 돌아갑니다. 정사각형에 가까운 화면(화면비 4:3 이하, 예: 갤럭시 폴드 안쪽 화면)에서는 영상 아래 여백에 배치되고, 가로로 긴 화면에서는 영상 위에 반투명하게 겹칩니다. 멀티터치 버튼, 8방향 슬라이드 방향키, 아날로그 스틱, 위쪽 가운데 **흔들기** 버튼을 지원하며 터치 이벤트 시점에 즉시 전송합니다.
- **키보드**: 기본 켜짐이며 HTTP·HTTPS 모두에서 동작하고 키 이벤트 시점에 즉시 전송합니다. 대화상자나 입력창에 포커스가 있거나 `Ctrl`·`Alt`·`Meta` 조합 키를 누른 상태에서는 무시됩니다.
- **입력 처리 방식**: 클라이언트는 순서 보장·재전송 없는 WebRTC DataChannel(UDP, `aiortc`)을 우선 사용하고 불가·끊김 시 WebSocket(`/ws`)으로 자동 폴백합니다. 중립 복귀 패킷과 100 ms 유지 신호는 WebSocket으로도 함께 보내(순번으로 중복 무시) UDP 유실로 버튼이 눌린 채 고정되지 않게 합니다. 브리지는 입력이 도착하면 즉시 NXBT에 반영하며, 별도 120 Hz 루프가 유지 패킷을 보내고 0.3초 동안 입력이 없으면 중립으로 되돌립니다. 창 포커스 이탈이나 탭 전환 시에도 터치·키보드 입력이 즉시 해제됩니다. 스틱은 0이 아닌 입력에 대해 터치 → 키보드 → 게임패드 순으로 우선 적용합니다.

### 설정 패널

오른쪽 위 톱니바퀴 버튼으로 설정 대화상자를 엽니다.

| 분류 | 항목 | 동작 및 기본값 |
|---|---|---|
| 자리 | 이 기기 기본 자리 / 초기화 / 입력 소스별 자리 / 자리별 상태 | 블루투스 어댑터가 2개 이상일 때만 표시. 기기 기본 자리 지정, 첫 접속 자리 선택 다시 묻기(초기화), 입력 소스별 자리 배정, 자리별 컨트롤러 종류 변경·다시 페어링, 자리 바꾸는 방법 안내 제공 |
| 컨트롤러 | 컨트롤러 종류 | Pro 컨트롤러 / 조이콘 L(옆으로) / 조이콘 R(옆으로) 전환. `bt` 볼륨에 저장되며 해당 자리를 페어링 대기로 재시작 (어댑터 2개 이상이면 자리 섹션으로 이동) |
| 컨트롤러 | 다시 페어링 | 현재 컨트롤러 종류를 유지한 채 해당 자리를 페어링 대기로 재시작 (`PAIR=1`의 웹 대안) |
| 컨트롤러 | A/B 위치 바꾸기 (X/Y 포함) | 물리 게임패드 페이스 버튼을 위치 기준(`B/A/Y/X`, 기본 꺼짐)과 라벨 기준(`A/B/X/Y`) 사이에서 전환. 브라우저별 저장 |
| 컨트롤러 | 스틱 데드존 | 게임패드 아날로그 스틱 데드존 `0%`–`25%` 조절 (기본 `8%`). 브라우저별 저장 |
| 모션 | 기기 기울여 조작 (모션) | 폰·태블릿의 가속도·자이로 센서 값을 Pro 컨트롤러 모션으로 전송 (기본 꺼짐, HTTPS 필요) |
| 모션 | 영점 맞추기 | 현재 기기를 들고 있는 각도를 수평 영점으로 맞추고 자이로 바이어스를 보정 (기기 기울여 조작이 켜졌을 때 표시) |
| 모션 | 흔들기 · 모션 방법 | 게임패드·화면 컨트롤러·키보드 흔들기와 기울여 조작 방법 안내 창 열기 |
| 화면 컨트롤러 | 버튼 크기 | 터치 버튼·스틱 크기 `70%`–`140%` 조절 (기본 `100%`). 브라우저별 저장 |
| 화면 컨트롤러 | 불투명도 | 오버레이 불투명도 `20%`–`100%` 조절 (기본 `60%`). 브라우저별 저장 |
| 키보드 | 키보드 입력 | 키보드 입력 켜기/끄기 (기본 켜짐) 및 접이식 기본 키 매핑 표 표시 |
| 자주 쓰는 설정 | 화질 프리셋 | `1080p 60fps · 10Mbps`(기본), `1080p 60fps · 6Mbps`, `720p 60fps · 5Mbps`, `720p 30fps · 2.5Mbps` 중 선택. `/config/quality`에 저장되며 `ffmpeg` 재시작으로 1~3초 영상 끊김 발생 |
| 지연 · 끊김 | 저지연 인코딩 | VAAPI CBR(`-async_depth 1`, 작은 VBV 버퍼)로 인코딩 지연 단축 (기본 켜짐). `/config/lowlat`에 저장되며 `ffmpeg` 재시작, GPU 드라이버 미지원 시 자동 폴백 |
| 지연 · 끊김 | 소리 동기화 끄기 (지연 우선) | 오디오 스트림의 SDP `msid`를 분리해 별도 `<audio>` 요소로 재생함으로써 브라우저 립싱크 버퍼링을 생략 (기본 켜짐, 소리가 약간 어긋날 수 있음). 브라우저별 저장 |
| 자주 쓰는 설정 | 통계 오버레이 | 해상도·FPS·비트레이트·디코더·WebRTC RTT·지터·버퍼 지연·패킷 손실·디코드/처리/표시 지연·입력 경로(`UDP`/`WS`)와 RTT·A/V 동기화 상태를 1초마다 표시 (기본 꺼짐) |
| 화면 · 언어 | 진동 시각 피드백 | 진동 세기에 비례해 화면 가장자리 파란 테두리를 표시. 하드웨어 진동이 없는 기기(iPad 사파리 등)에서는 기본 자동 켜짐, 수동 전환 가능 |
| 화면 · 언어 | 언어 | 한국어 / English 전환. 기본값은 브라우저 언어(`ko*`는 한국어, 그 외 영어) |

### 키보드 매핑

| Switch 입력 | 키 |
|---|---|
| 왼쪽 스틱 | `W` `A` `S` `D` |
| 오른쪽 스틱 | `↑` `←` `↓` `→` |
| 방향키 | `T` (↑), `F` (←), `G` (↓), `H` (→) |
| A | `Enter`, `L` |
| B | `Backspace`, `K` |
| X | `I` |
| Y | `J` |
| L / R | `Q` / `E` |
| ZL / ZR | `1` / `3` |
| 왼/오른스틱 누름 (LS / RS) | `C` / `V` |
| `+` / `−` | `=` / `-` |
| HOME / 캡처 | `Home` / `End` |
| 흔들기 (모션) | `M` (누르고 있는 동안) |
| 자리 전환 (이전 / 다음) | `[` / `]` |

### 컨트롤러 종류

**설정 → 컨트롤러**에서 **Pro 컨트롤러**, **조이콘 L (옆으로)**, **조이콘 R (옆으로)** 중 선택할 수 있습니다. 옆으로 잡기 모드는 한 사람당 조이콘 하나를 옆으로 잡게 하는 게임(예: *세계 게임전집 51*의 1대 2인 플레이)용입니다.

- 종류를 바꾸면 그 자리 컨트롤러만 다시 만들어 새 등록을 기다립니다. Switch에서 **컨트롤러 잡는 방법/순서 변경**이나 게임의 컨트롤러 연결 화면을 연 뒤 **L+R**(조이콘 모드에서는 **SL+SR**로 동작)을 누릅니다.
- 클라이언트 입력은 화면 기준(`오른쪽 = A`, 위로 밀기 = 위) 그대로 유지됩니다. 옆으로 잡은 조이콘에 맞춘 스틱·버튼 회전은 브리지가 처리하며, 방향키(대각선 포함)는 스틱으로, `L`/`ZL`은 `SL`로, `R`/`ZR`은 `SR`로 매핑됩니다. 해당 조이콘에 없는 버튼(조이콘 L의 `HOME`, 조이콘 R의 `캡처` 등)은 무시됩니다.
- Pro 컨트롤러로 돌아갈 때도 같은 방법으로 등록 화면에서 연결합니다.

### 여러 명 플레이 (실험적)

블루투스 어댑터 하나가 컨트롤러 하나를 흉내 내므로 자리 수 = 어댑터 수입니다(최대 4). USB 블루투스 동글을 꽂고 `nxbt` 컨테이너를 다시 시작하세요. 새 자리는 페어링 대기로 시작하므로 Switch에서 **컨트롤러 잡는 방법/순서 변경** 화면을 여세요.

- 자리 목록·상태와 자리별 종류 변경·다시 페어링은 어댑터가 2개 이상일 때만 설정 패널에 나타납니다.
- 입력 소스(화면 컨트롤러+키보드, 게임패드 각각)마다 보낼 자리를 고를 수 있습니다. 한 브라우저에 패드 2개로 1P·2P를 하거나, 여러 사람이 각자 브라우저로 들어와도 됩니다.
- **기기 1대로 번갈아 하기**: 상단 중앙의 **1P–4P** 전환 바(플레이 중 4초 무입력 시 옅어짐)를 탭하거나 게임패드 단축키를 사용합니다. 패드 종류에 따라 버튼 이름이 자동 표시됩니다(Xbox `View + LS + LB/RB`, DualSense `Create + L3 + L1/R1`, Pro `− + L스틱 + L/R`, 키보드 `[` / `]`). 바 옆 **!** 버튼을 누르면 Xbox·DualSense·Pro 그림 도움말이 열립니다.
- **기기 여러 대**: 처음 접속하면 자리 선택 창이 떠서 기기별 기본 자리를 `localStorage`에 기억합니다(**설정 → 자리**에서 변경·초기화 가능). 다른 기기가 사용 중인 자리는 전환 바·선택 창·설정에 표시됩니다.
- 같은 자리에 여러 사람이 입력하면 합쳐지므로, 손을 놓은 사람이 다른 사람 입력을 덮지 않습니다. 진동은 그 자리를 조작 중인 패드에만 갑니다.
- **UI 미리보기 (개발용)**: URL에 `?demoSlots=3`(`2`–`4`)을 붙이면 추가 블루투스 어댑터 없이 가짜 자리 상태로 멀티 자리 UI를 확인할 수 있습니다(실제 입력 전송은 그대로 유지).
- 권장 동글: **ASUS USB-BT400** (Broadcom BCM20702). 저가 CSR8510 클론은 블루투스 주소가 같은 경우가 많아 여러 개 꽂으면 충돌합니다.
- BCM20702는 **호스트**에 펌웨어 패치가 있어야 안정적입니다. `dmesg`에 `BCM: firmware Patch file not found`가 보이면 [winterheart/broadcom-bt-firmware](https://github.com/winterheart/broadcom-bt-firmware)의 `BCM20702A1-0b05-17cb.hcd`를 `/lib/firmware/brcm/`에 넣고 동글을 다시 꽂으세요.

> [!NOTE]
> 어댑터 1개로만 시험했습니다. 여러 어댑터 동작은 구현돼 있지만 실기기 검증 전입니다.

### 진동

| 클라이언트 | 게임패드 진동 | 화면 컨트롤러 / 대체 표시 |
|---|---|---|
| 안드로이드 크롬 (폴드 · DeX) | 지원 | 폰 진동 (세기 조절 불가; `>= 0.5`는 100 ms, `0.15–0.5`는 20 ms, 미만 무시) |
| PC 크롬 · 엣지, macOS 사파리 | 지원 | — |
| iPad 사파리 | 미지원 (WebKit이 iOS/iPadOS에서 `vibrationActuator` 미구현) | 진동 시각 피드백 자동 활성화 |

NXBT의 무입력 보고 주기를 60 Hz로 유지하고 `0x48` ACK를 수정해 Switch가 8바이트 HD 진동 리포트를 지속적으로 보내게 합니다. 브리지는 이를 논블로킹 파이프로 즉시 받아 MissionControl에서 포팅한 상태 유지 HD 진동 디코더(`nxbt/hd_rumble.py`)로 디코딩한 뒤, 저주파 대역을 강한 모터·고주파 대역을 약한 모터에 매핑해 UDP DataChannel로 전송합니다(WebSocket 폴백, 0 정지는 WS 동시 전송). 클라이언트는 Xbox 패드에 저진폭 ERM 보정 곡선(`(a + a^0.35) / 2`)을 적용하고 `dual-rumble`을 100 ms 단위로 재생(60 ms마다 갱신)합니다.

한계:
- 브라우저 Gamepad API(`dual-rumble`)는 진동 주파수를 제어할 수 없어 조이콘 HD 진동의 질감은 재현할 수 없습니다(저주파·고주파 세기로만 근사).
- 폰 진동(`navigator.vibrate`)은 세기 조절이 불가능합니다(켜짐/꺼짐 시간만 지정 가능).

### 모션

브리지는 논블로킹 파이프를 통해 NXBT `0x30` 입력 리포트에 36바이트 IMU 데이터를 주입합니다.

- **흔들기** (누르고 있는 동안 서버가 6 Hz 흔들기 파형을 합성):
  - **게임패드**: DualSense 터치패드 클릭(안드로이드 등 브라우저가 터치패드 클릭을 인식할 때), 또는 모든 패드에서 **`−` (Create / View) + `R3`**(오른쪽 스틱 누르기, Switch로 미전송)
  - **화면 컨트롤러**: 위쪽 가운데 **흔들기** 버튼 길게 누르기
  - **키보드**: `M` 길게 누르기
- **기기 기울여 조작 (모션)**: **설정 → 모션 → 기기 기울여 조작 (모션)**을 켜면(기본 꺼짐, HTTPS 필요) 폰·태블릿의 가속도·자이로 센서(`DeviceMotionEvent`)로 Pro 컨트롤러 모션을 전송합니다(UDP DataChannel 약 60 Hz, WebSocket 약 30 Hz). 편한 각도로 잡은 뒤 **영점 맞추기**를 누르세요. 안드로이드는 켜져 있는 동안 가로 화면으로 고정되며, iOS는 제어 센터에서 화면 회전 잠금을 켜고 사용해야 합니다.

한계:
- 브라우저가 Gamepad API로 물리 게임패드의 내장 IMU를 읽을 수 없으므로 패드 자체 자이로 조작은 지원하지 않습니다.
- 축 방향과 세기는 실기에서 튜닝 중입니다.

## 지연

### 경로별 최적화와 대략 수치

| 구간 | 주요 설정 및 동작 | 비고 |
|---|---|---|
| 캡처 · 인코딩 | `CAPTURE_FORMAT=auto` (`nv12` → `yuyv422` → `mjpeg`), **저지연 인코딩** (기본 켜짐: VAAPI CBR, `-async_depth 1`, 작은 VBV 버퍼), Opus 10 ms 프레임 | 캡처보드가 1080p60 비압축을 지원하면 우선 사용, B프레임 및 인코더 큐 버퍼링 축소 |
| 영상 전송 | `mediamtx` WHEP (`8189/udp`), `MTX_UDPMAXPAYLOADSIZE=1200` | Tailscale MTU 1280 안에서 UDP 단편화 방지 |
| 클라이언트 재생 | **소리 동기화 끄기 (지연 우선)** (기본 켜짐), `jitterBufferTarget = 0`, `playoutDelayHint = 0` | 오디오 SDP `msid`를 분리해 별도 `<audio>` 요소로 재생, 립싱크 버퍼링 생략. 태블릿 Wi-Fi 실측: 표시 지연 약 62 ms → 34 ms, 지터 버퍼 약 39 ms → 10 ms |
| 입력 경로 | 키보드·터치 이벤트 즉시 전송, 패드 250 Hz 폴링, WebRTC DataChannel(UDP, `aiortc`, WS 폴백), 브리지 수신 즉시 NXBT 반영 | TCP HOL 블로킹과 브리지 틱 대기 제거. LAN/Tailscale Wi-Fi 입력 RTT는 보통 수 ms~15 ms 수준이며 블루투스 HID 구간이 약 8–16 ms 추가됨 |

### 지연 측정 방법

**설정 → 통계 오버레이**를 켜면 브라우저 측 지표를 1초마다 확인할 수 있습니다.
- 1줄: 해상도, FPS, 비트레이트, 사용 디코더(`decoderImplementation`)
- 2줄: WebRTC RTT, 지터, 지터 버퍼 지연, 패킷 손실
- 3줄: 디코드 시간, 처리 지연, 표시 지연(`requestVideoFrameCallback`의 `expectedDisplayTime - receiveTime`)
- 4줄: 입력 경로(`UDP` 또는 `WS`), 입력 RTT(활성 입력 채널 ping/pong), A/V 동기화(`끔` / `켬`)

통계 오버레이는 네트워크·브라우저 디코드/표시·입력 RTT를 측정하며, 캡처보드 HDMI 처리 지연과 블루투스 HID 구간은 포함되지 않습니다.

## 설정

### 환경변수

| 환경변수 | 서비스 | 기본값 | 설명 |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 영상 캡처 장치. `/dev/video0`이 아니면 `compose.yml`의 `devices`도 수정 필요 |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA 오디오 캡처 장치 (`arecord -l`로 확인) |
| `VAAPI_DEVICE` | `encoder` | `/dev/dri/renderD128` | Intel VAAPI 하드웨어 H.264 인코딩용 DRM 렌더 노드 |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 캡처 픽셀 포맷: `auto`(1080p60 기준 `nv12` → `yuyv422` → `mjpeg` 자동 감지 후 캐시) 또는 `nv12`·`yuyv422`·`mjpeg` 강제 지정 |
| `HOST` | `nxbt` | `0.0.0.0` | 브리지 바인드 주소. 로컬 리버스 프록시나 Tailscale만 쓰려면 `127.0.0.1` |
| `PORT` | `nxbt` | `8080` | PWA, WebSocket(`/ws`), WHEP 프록시(`/whep`) 포트 |
| `TOKEN` | `nxbt` | (없음) | 접속 토큰. 정하면 `?k=<토큰>`이 맞는 기기만 영상을 보고 조작할 수 있음. [보안 주의](#보안-주의) 참고 |
| `PAIR` | `nxbt` | (없음) | `1`로 설정하면 저장된 Switch 주소를 무시하고 페어링 대기 |
| `SLOTS` | `nxbt` | `4` | 최대 자리 수 (블루투스 어댑터당 1자리) |

### 볼륨 및 포트

- **`bt` 볼륨** (`nxbt`의 `/var/lib/bluetooth`): 자동 재접속용 BlueZ Switch 주소 캐시와 컨트롤러 종류·페어링 상태(`switch2-remote.json`)를 저장합니다.
- **`config` 볼륨** (`nxbt`와 `encoder`가 공유하는 `/config`): 화질 프리셋(`/config/quality`: `1080p60`·`1080p60-low`·`720p60`·`720p30`), 저지연 인코딩(`/config/lowlat`: `on`·`off`), 자동 감지된 캡처 포맷 캐시(`/config/capture_format_detected`)를 저장합니다. `/config/quality`나 `/config/lowlat`이 바뀌면 `encoder/run.sh`가 감지해 `ffmpeg`를 재시작합니다.
- **네트워크 포트**: `8080/tcp`(웹 UI·`/ws` 시그널링/폴백·`/whep` 프록시), `8189/udp`(`mediamtx` WebRTC 미디어), 호스트 임시 UDP 포트(`nxbt` `aiortc` 입력·진동 DataChannel, 호스트 ICE 후보만 사용). RTSP(`127.0.0.1:8554`)와 mediamtx WHEP(`127.0.0.1:8889`)는 루프백에만 열립니다. 입력이 `WS`로 폴백하지 않고 `UDP`로 동작하려면 LAN 또는 Tailscale 방화벽에서 클라이언트–호스트 간 UDP를 허용해야 합니다.

### Intel GPU가 없을 때

Intel VAAPI 대신 CPU로 인코딩하려면(미검증, CPU 사용량과 지연 증가) `encoder/run.sh`의 VAAPI 옵션을 교체합니다.

```sh
# 기존 VAAPI 인코딩:
-vaapi_device "$VAAPI_DEVICE" -vf "$vf" -c:v h264_vaapi -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"

# 소프트웨어 x264로 대체 (720p 프리셋은 scale_vaapi 대신 scale=1280:720 사용):
-c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -bf 0 -g "$gop" -b:v "$rate" -maxrate "$rate"
```

## HTTPS (선택)

브라우저는 **HTTPS(보안 컨텍스트)에서만 Gamepad API, 화면 꺼짐 방지, 기기 모션(`DeviceMotionEvent`)**을 허용합니다. 일반 `http://<server-ip>:8080`에서는 영상, 키보드 입력, 화면 컨트롤러만 동작하며 물리 게임패드, 화면 꺼짐 방지, 기울여 조작은 작동하지 않습니다.

다음 두 가지 방법 중 하나로 HTTPS를 붙일 수 있습니다.

- **Tailscale**: 리눅스 호스트에서 아래 명령을 실행한 뒤 `https://<host>.example.ts.net`(본인의 tailnet 도메인)으로 접속합니다. 인증서가 자동 발급되며 tailnet 기기만 접근할 수 있습니다. 이 경로만 쓴다면 `HOST=127.0.0.1`로 설정해 LAN 노출을 막을 수 있습니다.

  ```sh
  sudo tailscale serve --bg http://127.0.0.1:8080
  ```

- **리버스 프록시** (Caddy, nginx 등): HTTPS(`/ws` WebSocket 업그레이드 포함)를 `http://127.0.0.1:8080`으로 프록시하고 WebRTC 미디어용 `8189/udp`와 `aiortc` 입력 DataChannel용 호스트 UDP를 허용합니다(UDP가 막히면 입력이 `/ws`로 폴백). LAN 외부에서 접근 가능하다면 프록시에 인증을 반드시 적용하세요. 브리지는 다른 사이트의 페이지가 보낸 `/ws`·`/whep` 요청을 거절하므로(요청의 `Origin`이 `Host`와 다르면 403), 프록시가 원래 `Host`를 그대로 넘기거나 `X-Forwarded-Host`를 붙여야 합니다(nginx: `proxy_set_header Host $host;`).

## 문제 해결

| 증상 | 원인 | 해결 |
|---|---|---|
| 캡처보드 영상이 나오지 않음 | USB 2 포트 연결 또는 장치 경로 불일치 | **USB 3 포트**에 연결. `v4l2-ctl --list-devices`와 `arecord -l`로 확인 후 `VIDEO_DEVICE`·`AUDIO_DEVICE`(필요 시 `compose.yml` `devices`) 수정 |
| 게임패드 미인식 또는 화면이 꺼짐 | 일반 `http://` 접속 또는 패드 절전 상태 | HTTPS로 접속([HTTPS (선택)](#https-선택) 참고) 후 패드 버튼을 눌러 깨움. 왼쪽 위 상태 줄의 `보안`·`API`·`이벤트` 진단 값 확인 |
| 입력이 `UDP` 대신 `WS`로 표시됨 | 호스트 방화벽/NAT가 인바운드 임시 UDP 포트를 차단했거나 `aiortc` 초기화 실패 | LAN/Tailscale에서 클라이언트–호스트 간 UDP를 허용하고 `nxbt` 컨테이너 로그의 `aiortc` 메시지를 확인. 입력 자체는 WebSocket(`WS`) 폴백으로 계속 동작 |
| 화면과 소리가 약간 어긋남 | **소리 동기화 끄기 (지연 우선)**가 기본 켜짐 | 지연보다 립싱크를 우선하려면 **설정 → 지연 · 끊김 → 소리 동기화 끄기 (지연 우선)**를 끔 |
| 기기 기울여 조작 토글이 비활성화되거나 동작하지 않음 | 일반 `http://` 접속, 브라우저 `DeviceMotionEvent` 미지원, 또는 iOS 모션 권한 거부 | HTTPS로 접속하고 권한 요청 시 허용. iOS에서는 제어 센터의 화면 회전 잠금을 켜고 사용 |
| Switch가 컨트롤러를 못 찾거나 등록이 풀림 | 최초 연결, 종류 변경, `−`/`+` 길게 누름(컨트롤러 찾기), 거리 초과 | 블루투스 어댑터를 Switch 몇 m 이내에 유지. Switch에서 **컨트롤러 잡는 방법/순서 변경**을 열고 **설정 → 컨트롤러 → 다시 페어링**(또는 `PAIR=1 docker compose up -d`) 후 **L+R**(조이콘은 **SL+SR**) 입력 |
| "컨트롤러 업데이트"가 0%에서 멈춤 | 에뮬레이션 컨트롤러는 Nintendo 펌웨어를 받을 수 없음 | Switch에서 **"컨트롤러 업데이트"를 실행하지 말 것**. 실행했다면 `docker compose stop nxbt`로 브리지를 멈춰 중단 |
| 화질이나 저지연 인코딩 변경 후 영상이 1~3초 끊김 | 인코더 설정 변경 시 `ffmpeg`가 재시작되고 WebRTC가 재연결됨 | 정상 동작. 평소에도 3초 넘게 프레임이 멈추면 플레이어가 WebRTC를 자동 재연결 |
| iPad에서 진동이 오지 않음 | WebKit이 iOS/iPadOS에서 `vibrationActuator` 미구현 | 하드웨어 진동 불가 기기에서는 **진동 시각 피드백**이 자동 켜짐. 꺼져 있다면 설정 → 화면 · 언어에서 확인 |
| 서비스 실행 중 `nxbt check` 실패 | 블루투스 어댑터와 캡처 장치를 독점 사용함 | `docker compose down`으로 중지한 뒤 `docker compose run --rm nxbt check` 실행 |
| 리눅스 PC의 다른 블루투스 기기가 끊김 | `nxbt`가 자체 `bluetoothd`를 띄워 `hci0`을 독점함 | 정상 동작. 전용 호스트나 별도 블루투스 어댑터 사용 권장 |

주의 사항:

- Switch에서 **"컨트롤러 업데이트"**를 실행하지 마세요.
- **`−` 또는 `+` 길게 누르기(컨트롤러 찾기)**를 누르면 Switch가 컨트롤러 등록을 지울 수 있습니다(**설정 → 컨트롤러 → 다시 페어링** 또는 `PAIR=1`로 복구).
- 게임 중 HDCP가 걸리는 화면은 검증하지 않았으며, 모션 축 방향과 세기는 실기에서 튜닝 중입니다.

## 보안 주의

> [!WARNING]
> **기본 설정에는 인증이 없습니다.** `switch2-remote`에는 로그인이나 비밀번호가 없고, 접속 토큰은 켜야만 동작합니다(아래). `8080` 포트(또는 프록시 주소)에 접근할 수 있는 누구나 Switch 화면을 보고 컨트롤러 입력, 화질 변경, 다시 페어링을 실행할 수 있습니다.
>
> 신뢰할 수 있는 **LAN**이나 개인 **Tailscale** 안에서만 사용하세요. `8080` 포트를 공용 인터넷에 직접 노출하지 마세요. 리버스 프록시로 외부에 노출해야 한다면 프록시에 인증을 반드시 걸고 브리지는 `HOST=127.0.0.1`로 바인딩하세요.

### 접속 토큰 (선택)

토큰을 정하면 그 토큰을 아는 기기만 영상을 보고 조작할 수 있습니다. 기본은 꺼져 있습니다.

1. 추측하기 어려운 값을 정해 배포합니다(예: `openssl rand -hex 16`). `.env`에 `TOKEN=<토큰>`을 적어 두면 매번 붙이지 않아도 됩니다.

   ```bash
   TOKEN=<토큰> docker --context home compose up -d --build --remove-orphans
   ```

2. 각 기기에서 주소 끝에 토큰을 붙여 한 번 엽니다: `http://<server-ip>:8080/?k=<토큰>`. 브라우저가 토큰을 저장하고 주소 표시줄에서는 지우므로, 그 뒤에는 원래 주소나 홈 화면에 추가한 앱으로 열어도 됩니다(홈 화면에 추가하기 전에 같은 브라우저에서 한 번 열어 두세요).
3. 토큰이 없거나 틀리면 왼쪽 위 상태 줄에 `접속 토큰이 필요합니다`가 나옵니다. 토큰을 바꾸면 기기마다 새 주소로 다시 한 번 엽니다.

토큰은 주소에 실려 가므로 일반 `http://`에서는 같은 망의 다른 기기가 엿볼 수 있습니다. 망 밖에서 쓴다면 HTTPS와 함께 쓰세요. 토큰은 `/ws`·`/whep`만 막고 정적 페이지는 그대로 열립니다.

참고로 `nxbt` 컨테이너는 호스트 블루투스 HCI 소켓에 직접 접근하기 위해 `network_mode: host`와 `privileged: true`로 실행됩니다.

## 파일 구조

```text
compose.yml               Docker Compose 구성 (nxbt, mediamtx, encoder)
encoder/
  Dockerfile              화질 프리셋 감시 스크립트를 포함한 ffmpeg 이미지
  run.sh                  /config/quality·/config/lowlat 감시, 캡처 포맷 자동 감지, VAAPI H.264 + Opus ffmpeg 실행
nxbt/
  Dockerfile              Python 3.11 + NXBT 설치 및 패치 (aiortc, 60 Hz 리포트, 진동·IMU 파이프)
  entrypoint.sh           dbus·bluetoothd 기동 후 check | pair | serve 실행
  systemctl               bluetoothd 재시작 shim (컨테이너에 systemd 없음)
  check.sh                호스트 환경 점검 (블루투스·캡처·VAAPI·Tailscale)
  pair_test.py            Pro 컨트롤러 단독 페어링 테스트
  hd_rumble.py            상태 유지 Switch HD 진동 디코더(MissionControl 포팅) 및 dual-rumble 매핑
  server.py               입력·IMU 브리지(aiortc UDP DataChannel + WS) · 옆으로 조이콘 변환 · 진동 전달 · WHEP 프록시
  web/
    index.html            PWA 화면 · 자리 전환 바 · 설정 및 도움말 대화상자 · 화면 컨트롤러 레이아웃
    app.js                WebRTC(WHEP·입력 DC) · WebSocket · 게임패드 · 진동 · 모션 · 자리 UX · 통계 오버레이
    i18n.js               한국어/영어 UI 번역
    keyboard.js           키보드 입력 · 흔들기 및 자리 순환 단축키 · 기본 키 매핑
    touch.js              화면 컨트롤러(흔들기 버튼 포함) 및 크기·불투명도 조절
    manifest.webmanifest  PWA 매니페스트
    icon*.png, icon.svg   앱 아이콘
```

## 상표 고지

Nintendo Switch, Joy-Con, Pro Controller는 Nintendo의 상표입니다. 이 프로젝트는 Nintendo와 관련이 없으며 공식 지원을 받지 않습니다.

## 라이선스

[MIT](LICENSE)
