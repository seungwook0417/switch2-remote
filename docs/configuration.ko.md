# 설정과 원격 접속

[← README](../README.ko.md) · [English](configuration.md) · **한국어**

## 환경변수

| 환경변수 | 서비스 | 기본값 | 설명 |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 영상 캡처 장치 (컨테이너에도 이 장치가 들어감) |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA 오디오 캡처 장치 (`arecord -l`로 확인) |
| `VAAPI_DEVICE` | `encoder`, `wolf` | `/dev/dri/renderD128` | Intel VAAPI 하드웨어 H.264 인코딩용 DRM 렌더 노드 |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 캡처 픽셀 포맷: `auto`(1080p60 기준 `nv12` → `yuyv422` → `mjpeg` 자동 감지 후 캐시) 또는 `nv12`·`yuyv422`·`mjpeg` 강제 지정 |
| `HOST` | `nxbt` | `0.0.0.0` | 브리지 바인드 주소. 로컬 리버스 프록시나 Tailscale만 쓰려면 `127.0.0.1` |
| `PORT` | `nxbt` | `8080` | PWA, WebSocket(`/ws`), WHEP 프록시(`/whep`) 포트 |
| `TOKEN` | `nxbt` | (없음) | 접속 토큰. 정하면 `?k=<토큰>`이 맞는 기기만 영상을 보고 조작할 수 있고, [관전 · 자리 링크](#친구에게-줄-링크-관전--자리)를 만들 수 있음. [보안 주의](#보안-주의) 참고 |
| `ICE_URL` | `nxbt`, `mediamtx` | (없음) | 집 밖에서 접속할 때 쓸 STUN 또는 TURN 서버 하나(`stun:`·`turn:`·`turns:` 주소). 없으면 지금처럼 직접 연결만 함. [집 밖에서 접속](#집-밖에서-접속) 참고 |
| `ICE_USERNAME`, `ICE_PASSWORD` | `nxbt`, `mediamtx` | (없음) | `ICE_URL`이 TURN 서버일 때의 사용자 이름과 비밀번호 |
| `PUBLIC_HOST` | `mediamtx` | (없음) | `8189/udp`를 호스트로 포트포워딩할 때 공유기의 공인 IP 주소나 DNS 이름 |
| `PAIR` | `nxbt` | (없음) | `1`로 설정하면 저장된 Switch 주소를 무시하고 페어링 대기 |
| `SLOTS` | `nxbt` | `4` | 최대 자리 수 (블루투스 어댑터당 1자리) |
| `COMPOSE_PROFILES` | Docker Compose | (없음) | `moonlight` 로 두면 `wolf` 와 `moonlight-bridge` 도 함께 시작. [Moonlight 로 연결](#moonlight-로-연결-선택) 참고 |

## 볼륨 및 포트

- **`bt` 볼륨** (`nxbt`의 `/var/lib/bluetooth`): 자동 재접속용 BlueZ Switch 주소 캐시와 컨트롤러 종류·페어링 상태(`switch2-remote.json`)를 저장합니다.
- **`config` 볼륨** (`nxbt`와 `encoder`가 공유하는 `/config`): 인코더가 지금 쓰는 화질 프리셋(`/config/quality`: `1080p60`·`1080p60-low`·`720p60`·`720p30`), 설정에서 고른 프리셋(`/config/quality-user`, 자동 화질 조절이 올릴 수 있는 한계), 자동 화질 조절(`/config/autoq`: `on`·`off`), 저지연 인코딩(`/config/lowlat`: `on`·`off`), 자동 감지된 캡처 포맷 캐시(`/config/capture_format_detected`), [친구에게 줄 링크](#친구에게-줄-링크-관전--자리)(`/config/links`, 링크의 토큰이 들어 있음)를 저장합니다. `/config/quality`나 `/config/lowlat`이 바뀌면 `encoder/run.sh`가 감지해 `ffmpeg`를 재시작합니다.
- **네트워크 포트**: `8080/tcp`(웹 UI·`/ws` 시그널링/폴백·`/whep` 프록시), `8189/udp`(`mediamtx` WebRTC 미디어), 호스트 임시 UDP 포트(`nxbt` `aiortc` 입력·진동 DataChannel, `ICE_URL`을 정하지 않으면 호스트 ICE 후보만 사용). RTSP(`127.0.0.1:8554`), mediamtx WHEP(`127.0.0.1:8889`), mediamtx API(`127.0.0.1:9997`), 인코더 진행 정보(`127.0.0.1:8990/udp`)는 루프백에만 열립니다. 뒤의 둘은 **설정 → 진단**이 읽습니다. 입력이 `WS`로 폴백하지 않고 `UDP`로 동작하려면 LAN 또는 Tailscale 방화벽에서 클라이언트–호스트 간 UDP를 허용해야 합니다.

## Intel GPU가 없을 때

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

- **리버스 프록시** (Caddy, nginx 등): HTTPS(`/ws` WebSocket 업그레이드 포함)를 `http://127.0.0.1:8080`으로 프록시하고 WebRTC 미디어용 `8189/udp`와 `aiortc` 입력 DataChannel용 호스트 UDP를 허용합니다(UDP가 막히면 입력이 `/ws`로 폴백). LAN 외부에서 접근 가능하다면 프록시에 인증을 반드시 적용하세요. 브리지는 다른 사이트의 페이지가 보낸 `/ws`·`/whep`·`/ice` 요청을 거절하므로(요청의 `Origin`이 `Host`와 다르면 403), 프록시가 원래 `Host`를 그대로 넘기거나 `X-Forwarded-Host`를 붙여야 합니다(nginx: `proxy_set_header Host $host;`).

## 집 밖에서 접속

기본 설정에서는 브라우저가 호스트의 주소로 직접 연결하므로, 영상과 UDP 입력은 LAN이나 VPN 안에서만 됩니다. 밖에서 쓰는 방법은 세 가지입니다.

1. **Tailscale (권장)**: 호스트와 각 기기에 Tailscale을 설치하고 [HTTPS](#https-선택)대로 설정합니다. 포트포워딩도, 아래 설정도 필요 없습니다.
2. **포트포워딩**: 공유기가 공인 IP 주소를 받는 경우(통신사 공유 NAT가 아닌 경우)에 됩니다.
   - 페이지는 리버스 프록시로 HTTPS를 붙여 열고([HTTPS](#https-선택)) [접속 토큰](#접속-토큰-선택)을 켭니다.
   - 공유기에서 `8189/udp`를 호스트로 포워딩하고 `PUBLIC_HOST`에 공유기의 공인 IP 주소나 DNS 이름을 적습니다. 영상과 소리가 이 길로 갑니다.
   - 입력도 UDP로 보내려면 `ICE_URL`에 STUN 서버를 적습니다(예: `ICE_URL=stun:stun.l.google.com:19302`). 적지 않거나 폰 쪽 망이 막으면 입력은 WebSocket으로 넘어가 그대로 동작합니다.
3. **TURN 중계**: 위 방법이 안 되는 망(통신사 공유 NAT, 엄격한 방화벽)에서 씁니다. 모든 트래픽이 중계 서버를 거치므로 집에서 가까운 곳에 두세요. 공인 주소가 있는 장비에서 [coturn](https://github.com/coturn/coturn)을 쓰는 예(`3478` UDP·TCP와 `49160-49200/udp`를 열어 둠):

   ```sh
   docker run -d --network host coturn/coturn -n --lt-cred-mech --fingerprint \
     --realm=<turn-host> --user=<user>:<password> --external-ip=<public-ip> \
     --min-port=49160 --max-port=49200
   ```

   그다음 `.env`에 아래를 적고 다시 배포합니다. 페이지에는 2번처럼 HTTPS와 접속 토큰이 필요합니다.

   ```sh
   ICE_URL=turn:<turn-host>:3478
   ICE_USERNAME=<user>
   ICE_PASSWORD=<password>
   ```

같은 `ICE_URL`을 브라우저, `mediamtx`(영상), 브리지(입력)가 함께 씁니다. 브라우저는 TURN 비밀번호를 포함한 이 값을 `/ice`에서 받고, `/ice`는 접속 토큰과 Origin 검사를 통과한 요청에만 답합니다. TURN 비밀번호를 정했다면 `TOKEN`도 반드시 정하세요. 토큰이 없으면 페이지를 열 수 있는 누구나 비밀번호를 읽을 수 있습니다.

Cloudflare Realtime TURN은 지원하지 않습니다. 자격 증명이 만료되어 API로 다시 발급받아야 하는데, `ICE_URL`은 고정된 자격 증명 하나이고 `mediamtx`는 시작할 때만 읽기 때문입니다.

## Moonlight 로 연결 (선택)

브라우저 대신 [Moonlight](https://moonlight-stream.org) 앱(Windows, macOS, Linux, Android, iOS, Apple TV, Steam Deck)으로도 플레이할 수 있습니다. 기본은 꺼져 있고, 켜도 브라우저 접속은 그대로 함께 됩니다.

<img src="images/wiki/fig-moonlight.ko.svg" alt="Moonlight 로 연결하는 네 단계와, Moonlight 앱에서 wolf, moonlight-bridge, nxbt 를 거쳐 Switch 2 로 가는 경로" width="100%">

compose 프로필 `moonlight` 를 켜면 서비스 두 개가 더 뜹니다.

| 서비스 | 역할 |
|---|---|
| `wolf` | Moonlight 호스트인 [Wolf](https://github.com/games-on-whales/wolf). 인코더의 RTSP 영상을 받아 Moonlight 세션마다 다시 인코딩하고, Moonlight 컨트롤러마다 호스트에 가상 패드를 만듭니다 |
| `moonlight-bridge` | 그 가상 패드를 읽어 브라우저와 같은 방식으로 `nxbt` 에 보냅니다. 스위치의 진동은 패드로 돌려보냅니다 |

### 켜는 법

1. 호스트에 `/dev/uinput` 과 `/dev/uhid` 가 있는지 확인합니다(없으면 `sudo modprobe uinput uhid`). `wolf` 도 인코더처럼 Intel GPU(`VAAPI_DEVICE`)를 씁니다.
2. compose 파일 옆 `.env` 에 `COMPOSE_PROFILES=moonlight` 를 넣고 평소대로 시작합니다: `docker compose up -d` (소스에서 빌드하면 `--build` 추가). 이 줄이 없으면 아무것도 달라지지 않습니다.
3. Moonlight 에서 호스트를 추가합니다. 같은 LAN 이면 **Switch 2** 가 저절로 보이고, 아니면 호스트의 LAN 주소나 Tailscale 주소를 넣습니다. Moonlight 에 PIN 4자리가 나옵니다.
4. 웹 앱에서 **설정 → Moonlight 페어링**을 엽니다. 몇 초 안에 요청이 뜹니다. PIN 을 넣고 **페어링**을 누릅니다.
5. Moonlight 에서 앱 **Switch 2** 를 시작합니다.

**설정 → Moonlight 페어링**에는 페어링된 기기 목록도 있고, 거기서 해제할 수 있습니다. 관리자에게만 보입니다(`TOKEN` 이 없으면 모두).

### 포트

| 포트 | 용도 |
|---|---|
| `47984/tcp`, `47989/tcp` | 페어링과 앱 목록(HTTPS, HTTP) |
| `48010/tcp` | 세션 설정(RTSP) |
| `47999/udp` | 제어와 입력 |
| `48100/udp`, `48200/udp` | 영상, 소리 |

> [!WARNING]
> Moonlight 는 집 안 네트워크(LAN)나 Tailscale 에서만 쓰세요. 공유기에서 이 포트들을 포트포워딩하지 마세요. `wolf` 는 호스트의 모든 인터페이스에서 받습니다. `TOKEN` 과 관전 · 자리 링크는 Moonlight 에 적용되지 않습니다. 페어링된 기기는 해제할 때까지 보고 조작할 수 있습니다.

### 브라우저와 달라지는 점

| | 브라우저 | Moonlight |
|---|---|---|
| 접속 | 주소, 선택 `TOKEN`, 관전 · 자리 링크 | 기기마다 PIN 페어링. 관전만 하는 방식은 없음 |
| 입력 | 패드, 화면 컨트롤러, 키보드 | 패드만. Moonlight 의 화면 컨트롤러는 패드로 동작하고, 키보드와 마우스는 스위치로 가지 않음 |
| 버튼 | 위치 기준, 버튼 바꾸기 가능 | 위치 기준(아래쪽 버튼 → B), 버튼 바꾸기 없음. 캡처는 패드가 Nintendo 종류로 잡힐 때만 |
| 진동 | 지원하는 폰 · 패드에서 HD 진동 | 모터 2개 진동(저 · 고주파 세기)으로 근사 |
| 모션 | 폰 · 태블릿 기울이기 | Moonlight 가 모션 센서를 알려 주는 패드(DualSense 등)의 자이로. 실험적: 축 방향은 아직 실제 패드로 확인하지 못함 |
| 자리 | 직접 고름 | 컨트롤러마다 빈 자리부터 차례로, 블루투스 어댑터 수까지. 다 차 있으면 한 자리를 같이 씀 |
| 영상 | 설정의 화질 프리셋 | Moonlight 설정의 해상도 · 프레임 · 비트레이트. H.264 는 확인했고, HEVC · AV1 은 GPU 에 따라 다르며 확인하지 않음. `wolf` 가 한 번 더 인코딩하므로 설정의 프리셋이 여전히 상한 |
| 깨우기, 스위치 페어링, 설정 | 페이지에서 | 그대로 페이지에서 |

`wolf` 는 인증서와 페어링된 기기를 `wolf` 볼륨에 두고, 페어링 화면이 쓰는 API 소켓을 `/config/wolf.sock` 에 엽니다. 처음부터 다시 하려면 볼륨을 지웁니다: `docker compose down` 뒤 `docker volume rm <프로젝트>_wolf`.

## 보안 주의

> [!WARNING]
> **기본 설정에는 인증이 없습니다.** `switch2-remote`에는 로그인이나 비밀번호가 없고, 접속 토큰은 켜야만 동작합니다(아래). `8080` 포트(또는 프록시 주소)에 접근할 수 있는 누구나 Switch 화면을 보고 컨트롤러 입력, 화질 변경, 다시 페어링을 실행할 수 있습니다.
>
> 신뢰할 수 있는 **LAN**이나 개인 **Tailscale** 안에서만 사용하세요. `8080` 포트를 공용 인터넷에 직접 노출하지 마세요. 리버스 프록시로 외부에 노출해야 한다면 프록시에 인증을 반드시 걸고 브리지는 `HOST=127.0.0.1`로 바인딩하세요.

### 접속 토큰 (선택)

토큰을 정하면 그 토큰을 아는 기기만 영상을 보고 조작할 수 있습니다. 기본은 꺼져 있습니다.

1. 추측하기 어려운 값을 정해 배포합니다(예: `openssl rand -hex 16`). `.env`에 `TOKEN=<토큰>`을 적어 두면 매번 붙이지 않아도 됩니다.

   ```bash
   TOKEN=<토큰> docker compose up -d --build --remove-orphans
   ```

2. 각 기기에서 주소 끝에 토큰을 붙여 한 번 엽니다: `http://<server-ip>:8080/?k=<토큰>`. 브라우저가 토큰을 저장하고 주소 표시줄에서는 지우므로, 그 뒤에는 원래 주소나 홈 화면에 추가한 앱으로 열어도 됩니다(홈 화면에 추가하기 전에 같은 브라우저에서 한 번 열어 두세요).
3. 토큰이 없거나 틀리면 왼쪽 위 상태 줄에 `접속 토큰이 필요합니다`가 나옵니다. 토큰을 바꾸면 기기마다 새 주소로 다시 한 번 엽니다.

토큰은 주소에 실려 가므로 일반 `http://`에서는 같은 망의 다른 기기가 엿볼 수 있습니다. 망 밖에서 쓴다면 HTTPS와 함께 쓰세요. 토큰은 `/ws`·`/whep`·`/ice`·`/diag`만 막고 정적 페이지는 그대로 열립니다.

### 친구에게 줄 링크 (관전 · 자리)

위의 토큰은 전권입니다(모든 자리 입력, 설정, 페어링). 친구에게는 권한을 줄인 링크를 **설정 → 링크 공유**에서 만들어 줍니다. `TOKEN`을 정한 설치에서만 쓸 수 있습니다. `TOKEN`이 없으면 지금까지처럼 페이지에 들어올 수 있는 모두가 관리자이고 링크 기능은 없습니다.

| 링크 | 할 수 있는 것 | 할 수 없는 것 |
|---|---|---|
| **관전** | 영상과 소리 보기 | 입력 전부, 자리 차지, 설정 변경 |
| **자리 N 조작** | 영상과 소리, 자리 N 입력 | 다른 자리 입력, 설정 변경 |

- `TOKEN`으로 들어온 사람(관리자)만 링크를 만들고 복사하고 지울 수 있습니다. 링크마다 무작위 토큰이 따로 붙습니다: `http://<server-ip>:8080/?k=<링크 토큰>`.
- 화면에서 숨기는 것으로 끝나지 않고 서버가 역할을 검사합니다. 링크로 들어온 사람의 WebSocket · DataChannel 입력, 화질, 저지연 인코딩, 자동 화질, 컨트롤러 종류, 다시 페어링, 다시 연결, 깨우기, `/diag` 요청은 거절됩니다. 그 화면에는 쓸 수 없는 항목이 보이지 않습니다.
- 링크를 지우면 그 링크로 들어와 있던 접속(입력과 영상)이 끊기고 링크는 더 통하지 않습니다. 링크는 `/config/links`에 저장되어 재시작해도 남습니다. 최대 32개.
- 링크도 관리자 토큰처럼 친구의 브라우저에 저장됩니다. 관리자로 쓰는 브라우저에서 링크를 열지 마세요. 저장된 관리자 토큰이 링크 토큰으로 바뀌어 관리자 주소를 다시 열어야 합니다.
- 자리 링크로 조작하는 기기는 다른 시청 기기처럼 [자동 화질 조절](usage.ko.md#설정-패널)에 반영됩니다. 관전 링크는 반영되지 않습니다. 관전하는 사람의 연결이 나빠도 조작하는 사람의 화질은 내려가지 않습니다.
- 링크 하나로 동시에 볼 수 있는 영상은 16개까지이고, 더 열면 가장 오래된 것부터 끊깁니다.

참고로 `nxbt` 컨테이너는 호스트 블루투스 HCI 소켓에 직접 접근하기 위해 `network_mode: host`와 `privileged: true`로 실행됩니다.
