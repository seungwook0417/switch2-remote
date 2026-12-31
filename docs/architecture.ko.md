# 구조와 지연

[← README](../README.ko.md) · [English](architecture.md) · **한국어**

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

`encoder` · `mediamtx` · `nxbt` 컨테이너 셋은 항상 돕니다. `COMPOSE_PROFILES=moonlight`를 켜면 둘이 더 뜹니다(점선): `wolf`와 `moonlight-bridge`.

### 서비스 구성

| 서비스 | 역할 | 포트 / 볼륨 |
|---|---|---|
| `encoder` | 캡처보드의 1080p60 영상(`CAPTURE_FORMAT=auto`: `nv12` → `yuyv422` → `mjpeg`)과 48 kHz 스테레오 USB 오디오를 H.264(VAAPI · NVENC · x264 중 처음 동작하는 것, B프레임 없음, 저지연 CBR 선택) + Opus(`128k`, 저지연, 10 ms 프레임)로 인코딩해 RTSP로 전송. GPU 인코더에서는 화질 프리셋 다섯 개를 함께 보내(`switch`, `switch-1080p60-low`, `switch-720p60`, `switch-720p30`, `switch-540p30`) 화질이 바뀌어도 다시 시작하지 않고 자동 화질이 기기마다 따로 움직임. 아니면 `/config/quality`가 바뀔 때 `ffmpeg` 재시작. `/config/lowlat`이 바뀌거나 새 영상 프레임이 20초 동안 안 나오면 늘 재시작 | 루프백 RTSP (`127.0.0.1:8554`), `config` 볼륨 |
| `mediamtx` | RTSP를 받아 UDP 최대 페이로드 `1200`바이트(Tailscale MTU 1280 대응)로 WebRTC(WHEP) 재전송. 시그널링은 `127.0.0.1:8889`에서만 받고 `nxbt`가 `/whep`로 프록시 | `127.0.0.1:8889`, `8189/udp` (WebRTC 미디어) |
| `nxbt` | [NXBT](https://github.com/Brikwerk/nxbt)와 자체 `dbus`·`bluetoothd`로 컨트롤러를 에뮬레이션하고, `aiohttp`로 PWA·`/ws` 시그널링/폴백 브리지·`/whep` 프록시(기기마다 요청한 화질을 고른 화질까지만 열어 줌)를 제공하며, `aiortc`로 WebRTC DataChannel(UDP) 입력·진동 전달 수행 | `8080/tcp` (기본값), 호스트 임시 UDP 포트 (`aiortc` DataChannel), `bt`·`config`·`wolf-api` 볼륨 (`wolf-api`는 Wolf 페어링 API 소켓, Moonlight를 안 켜면 비어 있음) |
| `wolf` (프로필 `moonlight`) | Moonlight 호스트인 [Wolf](https://github.com/games-on-whales/wolf): 인코더의 RTSP를 받아 Moonlight가 H.264를 요청하면 그 H.264를 그대로 보내고(HEVC · AV1은 디코드해 세션마다 다시 인코딩), Moonlight 컨트롤러마다 가상 패드(uinput/uhid)를 만듦. 설정은 첫 시작 때 Wolf 기본값에서 앱 "Switch 2" 하나로 만들어짐 | `47984`·`47989`·`48010/tcp`, `47999`·`48100`·`48200/udp`, `wolf`·`wolf-api` 볼륨 |
| `moonlight-bridge` (프로필 `moonlight`) | `/dev/input`에서 Wolf 가상 패드를 찾아 컨트롤러 번호대로 자리를 맡고, 그 상태를 로컬 `/ws` 클라이언트로 `nxbt`에 보냄(`{b,l,r,m,held,s,seq}`). `nxbt`의 진동은 포스 피드백으로 재생 | 포트 없음 (호스트 네트워크, `127.0.0.1:8080`에 접속), `bridge` 볼륨 (컨트롤러 번호), 호스트의 `/dev/input` |

> [!NOTE]
> `mediamtx`는 영상·오디오에 고정 포트 `8189/udp`를 사용하며, `nxbt`(`network_mode: host`, `ICE_URL`을 정하지 않으면 외부 STUN 없이 호스트 ICE 후보만 사용하는 `aiortc`)는 입력·진동 DataChannel에 OS가 할당하는 임시 UDP 포트를 바인딩합니다. 호스트 방화벽이 이 인바운드 UDP 포트를 막으면 입력은 자동으로 WebSocket(`/ws`)으로 폴백합니다.

### NXBT 컨테이너 패치

`nxbt/Dockerfile`은 Python 3.11 기반으로 빌드하며 NXBT에 다음 패치를 적용합니다.

- Python 3.11에서 깨지는 고정 의존성을 피하기 위해 `--no-deps`로 설치하고 필요한 런타임 패키지(`aiohttp`, `aiortc` 포함)만 추가
- 180초로 고정된 검색 가능 시간을 무제한(`0`)으로 변경
- Switch가 진동 리포트를 안정적으로 보내도록 무입력 시 입력 리포트 주기를 132틱(약 0.5초)에서 4틱(약 16 ms, 60 Hz)으로 줄이고 진동 켜기(`0x48`) ACK 바이트를 `0x82`에서 `0x80`으로 수정
- Switch가 보내는 8바이트 진동 리포트를 공유 상태 폴링 대신 논블로킹 단방향 파이프(`rumble_pipe`)로 즉시 전달
- 논블로킹 단방향 파이프(`imu_pipe`)로 36바이트 IMU 데이터를 `0x30` 입력 리포트에 주입하고, `replace_subarray` 길이 오기(`49` → `36`) 수정, `0x41` IMU 감도 설정 ACK 추가, SPI IMU 캘리브레이션 원점 오프셋 정규화
- 재접속에 실패한 오류 이름을 컨트롤러 상태(`reconnect_errors`, 주소는 빼고)에 남겨, 스위치가 응답하지 않는지 거절하는지 서버가 구분
- 플레이어 등의 모양으로 번호를 읽어(1P~8P, 거꾸로 오는 옆으로 잡은 조이콘 R의 등 포함) 컨트롤러 상태(`player`)에 남기고, 자리 번호와 다르면 화면에 보임
- 옆으로 잡은 조이콘의 `SL`/`SR`을 그 조이콘의 버튼으로 보냄 (NXBT에는 두 조이콘이 서로 바뀌어 있음)
- systemd가 없는 컨테이너에서 `bluetoothd`를 재시작하기 위한 `systemctl` shim 포함

## 지연

### 경로별 최적화와 대략 수치

| 구간 | 주요 설정 및 동작 | 비고 |
|---|---|---|
| 캡처 · 인코딩 | `CAPTURE_FORMAT=auto` (`nv12` → `yuyv422` → `mjpeg`), **저지연 인코딩** (기본 켜짐: CBR과 작은 VBV 버퍼, VAAPI는 `-async_depth 1`도), Opus 10 ms 프레임 | 캡처보드가 1080p60 비압축을 지원하면 우선 사용, B프레임 및 인코더 큐 버퍼링 축소 |
| 영상 전송 | `mediamtx` WHEP (`8189/udp`), `MTX_UDPMAXPAYLOADSIZE=1200` | Tailscale MTU 1280 안에서 UDP 단편화 방지 |
| 클라이언트 재생 | **소리와 화면 맞추기** (기본 꺼짐), **수신 버퍼**(`jitterBufferTarget`: 자동은 와이파이 20 ms · 이동통신 40 ms, 잃은 패킷이 늦게 다시 오는 동안은 왕복 시간을 더해 120 ms까지) | 꺼져 있으면 오디오 SDP `msid`를 분리해 별도 `<audio>` 요소로 재생, 립싱크 버퍼링 생략. 태블릿 Wi-Fi 실측: 표시 지연 약 62 ms → 34 ms, 지터 버퍼 약 39 ms → 10 ms |
| 입력 경로 | 키보드·터치 이벤트 즉시 전송, 패드 250 Hz 폴링, WebRTC DataChannel(UDP, `aiortc`, WS 폴백), 브리지 수신 즉시 NXBT 반영 | TCP HOL 블로킹과 브리지 틱 대기 제거. LAN/Tailscale Wi-Fi 입력 RTT는 보통 수 ms~15 ms 수준이며 블루투스 HID 구간이 약 8–16 ms 추가됨 |

### 지연 측정 방법

**설정 → 영상 · 소리 → 통계 오버레이**를 켜면 브라우저 측 지표를 1초마다 확인할 수 있습니다.
- 1줄: 해상도, FPS, 비트레이트, 사용 디코더(`decoderImplementation`)
- 2줄: WebRTC RTT, 지터, 지터 버퍼 지연, 패킷 손실
- 3줄: 디코드 시간, 처리 지연, 표시 지연(`requestVideoFrameCallback`의 `expectedDisplayTime - receiveTime`)
- 4줄: 멈춤, 드롭, NACK·PLI 횟수, 수신 버퍼 목표와 망 종류(와이파이 / 이동통신)
- 5줄: 입력 경로(`UDP` 또는 `WS`), 입력 RTT(활성 입력 채널 ping/pong), A/V 동기화(`끔` / `켬`)
- 6~7줄: 구간별(왕복, 지터, 버퍼, 디코드, 입력 왕복) 최근 60초 p50/p95와 그동안 버린 프레임 수. 캡처 · 인코딩 구간은 포함 안 됨. [지연 재는 법](latency.ko.md#어디서-늦어지는지-구간별-p50--p95) 참고

**설정 → 진단**은 주요 구간을 더해 영상 지연 한 줄과 입력 지연 한 줄로 보여 줍니다. 값의 뜻과 빠진 구간, 슬로모션 카메라로 화면 끝까지의 지연을 재는 방법은 [지연 재는 법](latency.ko.md)에 있습니다.

통계 오버레이는 네트워크·브라우저 디코드/표시·입력 RTT를 측정하며, 캡처보드 HDMI 처리 지연과 블루투스 HID 구간은 포함되지 않습니다.

## 파일 구조

```text
compose.image.yml         같은 스택을 배포 이미지로 실행, encoder 만 호스트에서 빌드 (tests/test_compose.py가 compose.yml과 일치 검사)
compose.yml               Docker Compose 구성 (nxbt, mediamtx, encoder. moonlight 프로필이면 wolf, moonlight-bridge 추가)
encoder/
  Dockerfile              화질 프리셋 감시 스크립트를 포함한 ffmpeg 이미지
  run.sh                  /config/quality·/config/lowlat 감시, 인코더 · 캡처 포맷 자동 선택, H.264 + Opus ffmpeg 실행
moonlight-bridge/
  Dockerfile              python3-evdev · python3-aiohttp를 넣은 Debian
  bridge.py               Wolf 가상 패드(evdev) → nxbt 자리 입력, 진동은 포스 피드백으로 되돌림
nxbt/
  Dockerfile              Python 3.11 + NXBT 설치 및 패치 (aiortc, 60 Hz 리포트, 진동·IMU 파이프)
  entrypoint.sh           dbus·bluetoothd 기동 후 check | pair | serve 실행
  systemctl               bluetoothd 재시작 shim (컨테이너에 systemd 없음)
  check.sh                호스트 환경 점검 (블루투스·캡처·GPU·Tailscale)
  pair_test.py            Pro 컨트롤러 단독 페어링 테스트
  THIRD_PARTY_NOTICES.md  nxbt/ 안의 남의 코드와 배포 이미지에 든 프로그램의 라이선스 (영어)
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
