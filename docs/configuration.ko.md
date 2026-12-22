# 설정과 원격 접속

[← README](../README.ko.md) · [English](configuration.md) · **한국어**

## 환경변수

compose 파일 옆 `.env` 파일에 넣습니다. [`.env.example`](../.env.example)에 모든 값이 기본값 · 예시와 함께 주석으로 들어 있으니, `.env`로 복사해 필요한 줄만 주석을 풉니다.

| 환경변수 | 서비스 | 기본값 | 설명 |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 영상 캡처 장치 (컨테이너에도 이 장치가 들어감) |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA 오디오 캡처 장치 (`arecord -l`로 확인) |
| `ENCODER` | `encoder` | `auto` | H.264 인코더: `auto`(VAAPI → NVENC → x264 중 처음 동작하는 것) 또는 `vaapi`, `nvenc`, `x264`로 고정. [영상 인코더](#영상-인코더) 참고 |
| `LADDER` | `encoder` | `auto` | 모든 화질 프리셋을 함께 인코딩해, 화질을 바꿔도 영상이 끊기지 않고 자동 화질이 기기마다 따로 움직이게 함: `auto`(VAAPI · NVENC일 때), `on`(x264에서도), `off`. [끊김 없는 화질 전환](#끊김-없는-화질-전환) 참고 |
| `VAAPI_DEVICE` | `encoder`, `wolf` | `/dev/dri/renderD128` | VAAPI 인코딩용 DRM 렌더 노드(Intel, AMD) |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 캡처 픽셀 포맷: `auto`(1080p60 기준 `nv12` → `yuyv422` → `mjpeg` 자동 감지 후 캐시) 또는 `nv12`·`yuyv422`·`mjpeg` 강제 지정 |
| `HOST` | `nxbt`, `moonlight-bridge` | `0.0.0.0` | 브리지 바인드 주소. 로컬 리버스 프록시나 Tailscale만 쓰려면 `127.0.0.1` |
| `PORT` | `nxbt`, `moonlight-bridge` | `8080` | PWA, WebSocket(`/ws`), WHEP 프록시(`/whep`) 포트 |
| `TOKEN` | `nxbt`, `moonlight-bridge` | (없음) | 접속 토큰. 정하면 `?k=<토큰>`이 맞는 기기만 영상을 보고 조작할 수 있고, [관전 · 자리 링크](#친구에게-줄-링크-관전--자리)를 만들 수 있음. [보안 주의](#보안-주의) 참고 |
| `ICE_URL` | `nxbt`, `mediamtx` | (없음) | 집 밖에서 접속할 때 쓸 STUN 또는 TURN 서버 하나(`stun:`·`turn:`·`turns:` 주소). 없으면 지금처럼 직접 연결만 함. [집 밖에서 접속](#집-밖에서-접속) 참고 |
| `ICE_USERNAME`, `ICE_PASSWORD` | `nxbt`, `mediamtx` | (없음) | `ICE_URL`이 TURN 서버일 때의 사용자 이름과 비밀번호 |
| `PUBLIC_HOST` | `mediamtx` | (없음) | `8189/udp`를 호스트로 포트포워딩할 때 공유기의 공인 IP 주소나 DNS 이름 |
| `PAIR` | `nxbt` | (없음) | `1`로 설정하면 저장된 Switch 주소를 무시하고 페어링 대기 |
| `SLOTS` | `nxbt` | `4` | 최대 자리 수 (블루투스 어댑터당 1자리) |
| `TURN_FOLLOW` | `moonlight-bridge` | (없음) | `1`로 두면 쉬고 있는 Moonlight 패드 하나가 울리는 자리로 넘어감. [자리](#4-자리) 참고 |
| `COMPOSE_PROFILES` | Docker Compose | (없음) | `moonlight`로 두면 `wolf`와 `moonlight-bridge`도 함께 시작. [Moonlight로 연결](#moonlight로-연결-선택) 참고 |

## 볼륨 및 포트

- **`bt` 볼륨** (`nxbt`의 `/var/lib/bluetooth`): 자동 재접속용 BlueZ Switch 주소 캐시와 컨트롤러 종류·페어링 상태·[스위치 깨우기](../README.ko.md#switch-2-깨우기) 신호(`switch2-remote.json`)를 저장합니다.
- **`config` 볼륨** (`nxbt`와 `encoder`가 공유하는 `/config`): 인코더가 지금 쓰는 화질 프리셋(`/config/quality`: `1080p60`·`1080p60-low`·`720p60`·`720p30`·`540p30`, 모든 프리셋을 함께 내보낼 때는 늘 고른 프리셋), 설정에서 고른 프리셋(`/config/quality-user`, 자동 화질 조절이 올릴 수 있는 한계), 자동 화질 조절(`/config/autoq`: `on`·`off`), 저지연 인코딩(`/config/lowlat`: `on`·`off`), 자동 감지된 캡처 포맷 캐시(`/config/capture_format_detected`), [친구에게 줄 링크](#친구에게-줄-링크-관전--자리)(`/config/links`, 링크의 토큰이 들어 있음)를 저장합니다. `/config/quality`나 `/config/lowlat`이 바뀌면 `encoder/run.sh`가 감지해 `ffmpeg`를 재시작합니다(모든 프리셋을 함께 내보낼 때는 화질이 바뀌어도 재시작하지 않음).
- **네트워크 포트**: `8080/tcp`(웹 UI·`/ws` 시그널링/폴백·`/whep` 프록시), `8189/udp`(`mediamtx` WebRTC 미디어), 호스트 임시 UDP 포트(`nxbt` `aiortc` 입력·진동 DataChannel, `ICE_URL`을 정하지 않으면 호스트 ICE 후보만 사용). RTSP(`127.0.0.1:8554`), mediamtx WHEP(`127.0.0.1:8889`), mediamtx API(`127.0.0.1:9997`), 인코더 진행 정보(`127.0.0.1:8990/udp`)는 루프백에만 열립니다. 뒤의 둘은 **설정 → 진단**이 읽습니다. 입력이 `WS`로 폴백하지 않고 `UDP`로 동작하려면 LAN 또는 Tailscale 방화벽에서 클라이언트–호스트 간 UDP를 허용해야 합니다.

## 영상 인코더

`encoder` 서비스는 시작할 때 H.264 인코더를 스스로 고릅니다. 아래 순서로 후보마다 짧은 시험 영상을 인코딩해 보고, 처음 성공한 것을 씁니다.

1. **VAAPI**: Intel GPU(`iHD` 드라이버), 다음으로 AMD GPU(`radeonsi` 드라이버)
2. **NVENC**: NVIDIA GPU
3. **x264**: CPU로 인코딩, 어느 기기에서나 동작

지금 쓰는 인코더는 인코더 로그(`docker compose logs encoder`)와 **설정 → 진단**에 나옵니다(예: `vaapi(iHD)`, `x264`). 그 뒤 `ffmpeg`가 시작하자마자 세 번 연달아 실패하면 후보를 다시 시험합니다.

하나로 고정하려면 `.env`의 `ENCODER`를 `vaapi`, `nvenc`, `x264` 중 하나로 정합니다(기본 `auto`). 고정한 인코더는 시험에 실패해도 그대로 쓰므로 로그에 실제 오류가 남습니다.

화질 프리셋은 모든 인코더에서 뜻이 같습니다(같은 해상도 · 프레임 수 · 비트레이트). 자동 화질의 규칙도 같지만, 기기마다 다른 화질을 볼 수 있는 것은 GPU 인코더뿐입니다([아래](#끊김-없는-화질-전환)). 저지연 인코딩은 어느 인코더에서나 고정 비트레이트와 0.25초 버퍼를 씁니다. x264는 늘 `-preset veryfast -tune zerolatency`로 동작합니다.

| 기기 | 할 일 |
|---|---|
| Intel GPU | 없음. 검증한 구성입니다(UHD 630) |
| AMD GPU | 없음: `radeonsi` 드라이버로 VAAPI 사용. **실제 기기에서는 검증하지 않았습니다** |
| NVIDIA GPU | 호스트에 [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)을 설치한 뒤, compose 파일의 `encoder` 아래 `deploy:` 블록 주석을 풉니다(아래 참고). **실제 기기에서는 검증하지 않았습니다** |
| GPU 없음 | 없음: CPU로 x264 인코딩. 1080p60에는 빠른 코어 몇 개가 필요하므로, 진단 화면의 fps가 60보다 낮으면 720p 프리셋을 고릅니다. 호스트에 `/dev/dri`가 없으면 `encoder` 아래 `- /dev/dri` 줄을 지워야 컨테이너가 시작됩니다 |
| arm64 (Raspberry Pi 5 등) | 없음: 이미지를 arm64용으로도 빌드하며 x264로 인코딩합니다. 720p30이나 720p60을 고릅니다. Moonlight 프로필은 x86-64 전용입니다. **실제 기기에서는 검증하지 않았습니다** |

compose 파일의 NVIDIA 블록:

```yaml
  encoder:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              capabilities: [gpu, video]
```

### 끊김 없는 화질 전환

GPU 인코더(VAAPI · NVENC)에서는 `encoder` 서비스가 화질 프리셋 다섯 개를 함께 인코딩해 `mediamtx`의 주소 다섯 곳으로 보냅니다. 화질이 바뀌어도(직접 바꾸든 자동 화질이든) `ffmpeg`는 계속 돕니다. 브라우저가 새 화질을 먼저 연결하고, 첫 화면이 나온 뒤에 바꾸므로 화면이 멈추거나 검게 되지 않습니다. 새 화질은 바꾼 뒤 1초쯤 지나 보입니다.

- **기기마다 따로:** [자동 화질 조절](usage.ko.md#자동-화질-조절)이 연결이 나쁜 기기의 화질만 낮춥니다. 다른 기기의 화면은 그대로이고, 인코더가 할 일도 늘지 않습니다.
- **비용:** GPU가 인코딩하는 픽셀이 1080p60 하나일 때의 약 2.8배입니다(1080p60 둘, 720p60, 720p30, 540p30). 검증한 Intel UHD 630에서는 운영 중인 서비스 옆에서 540p30을 뺀 나머지를 60초 인코딩해도 속도가 유지됐습니다(60 fps, 1.01x). 540p30은 픽셀을 약 5% 더하며, 그 기기에서 아직 재지 않았습니다.
- **x264(CPU, arm64):** CPU로 다섯 화질은 무리라서 지금 화질 하나만 인코딩합니다. 모든 기기가 같은 화질을 보고, 화질을 바꾸면 이전처럼 `ffmpeg`가 다시 시작합니다(1~3초 끊김). CPU가 빠르면 `LADDER=on`으로 켤 수 있습니다.
- **끄기:** `LADDER=off`. 시작할 때 다섯 화질 시험 인코딩이 실패하면(예: 동시 인코딩 수를 제한하는 NVIDIA 드라이버) 인코더가 스스로 화질 하나만 내보냅니다.
- **Moonlight**는 1080p60 스트림을 읽으며, 이 스트림은 이제 화질 설정에 따라 바뀌지 않습니다.
- **저지연 인코딩**을 바꾸면 여전히 `ffmpeg`가 다시 시작합니다.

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

## Moonlight로 연결 (선택)

플레이하는 방법은 두 가지이고, 둘을 함께 켜 둘 수 있습니다.

<img src="images/wiki/fig-two-ways.ko.svg" alt="플레이하는 두 가지 방법: 브라우저는 설치할 것이 없고 터치 컨트롤러 · 키보드 · 게임패드를 쓰며 HD 진동과 친구용 링크가 됩니다. Moonlight 앱은 실물 게임패드에 맞는 네이티브 앱이고 PIN으로 페어링합니다. 둘 다 같은 리눅스 호스트로 들어가 Switch 2와 이어집니다." width="100%">

- **브라우저** (항상 켜짐): 설치할 것이 없고, 터치 컨트롤러와 키보드를 쓰고, HD 진동과 친구용 관전 · 자리 링크가 됩니다.
- **[Moonlight](https://moonlight-stream.org) 앱** (켜야 동작): Windows, macOS, Linux, Android, iOS, Apple TV, Steam Deck용 네이티브 앱입니다. 실물 게임패드로 하고, 브라우저 탭보다 앱이 편할 때 좋습니다.

Moonlight를 켜도 브라우저 쪽은 달라지지 않습니다. 설정, 스위치와의 페어링, 스위치 깨우기는 그대로 웹 앱에서 합니다.

<img src="images/wiki/fig-moonlight.ko.svg" alt="Moonlight로 연결하는 네 단계와, Moonlight 앱에서 wolf, moonlight-bridge, nxbt를 거쳐 Switch 2로 가는 경로" width="100%">

### 1. 켜기

1. compose 파일 옆 `.env`에 한 줄을 넣습니다([`.env.example`](../.env.example)에 주석으로 들어 있습니다).

   ```sh
   COMPOSE_PROFILES=moonlight
   ```

2. 같은 파일에 `TOKEN`을 아직 안 넣었다면 넣습니다. **`TOKEN`이 없으면 웹 앱을 열 수 있는 누구나 Moonlight 기기를 페어링할 수 있습니다.**
3. 평소대로 시작합니다: `docker compose up -d` (소스에서 빌드하면 `--build` 추가).

서비스 두 개가 더 뜹니다. `wolf`(Moonlight 호스트인 [Wolf](https://github.com/games-on-whales/wolf))와 `moonlight-bridge`(패드 입력을 `nxbt`로 넘김)입니다. `.env`에 그 줄이 없으면 아무것도 달라지지 않습니다.

호스트에 `/dev/uinput`과 `/dev/uhid`가 있어야 하고(없으면 `sudo modprobe uinput uhid`), VAAPI GPU(`VAAPI_DEVICE`)가 필요합니다. `encoder` 서비스가 어떤 인코더를 골랐든 Moonlight 호스트는 이 GPU로 디코딩 · 인코딩합니다. 이 이미지는 x86-64용만 있어서 arm64에서는 이 프로필이 동작하지 않습니다.

### 2. PIN으로 페어링

<img src="images/wiki/fig-moonlight-pair.ko.svg" alt="Moonlight 앱에서 서버를 추가하면 PIN 4자리가 나옵니다. 웹 앱의 설정 → Moonlight 페어링에서 기다리는 요청에 그 PIN을 넣고 페어링을 누른 뒤, 앱 Switch 2를 시작합니다." width="100%">

1. **Moonlight에서 서버를 추가합니다.** 같은 LAN이면 **Switch 2**가 저절로 보입니다. 안 보이면 호스트를 직접 추가해(**+** 버튼) 서버의 LAN 주소나 Tailscale 주소를 넣습니다. Moonlight에 PIN 4자리가 나옵니다.
2. **웹 앱에서 설정 → Moonlight 페어링을 엽니다.** 몇 초 안에 요청이 뜹니다. PIN을 넣고 **페어링**을 누릅니다.
3. **Moonlight로 돌아가 앱 Switch 2를 시작**하고 패드의 버튼을 누릅니다.

**페어링**을 누를 때까지 Moonlight의 PIN 창을 닫지 마세요. Moonlight가 기다리기를 그만둔 뒤에도(PIN 창을 닫았거나 앱을 오래 뒤로 보냈을 때) 요청은 목록에 남습니다. 이렇게 남은 요청에 PIN을 넣으면 아무 일도 일어나지 않고, Moonlight의 다음 시도는 한 번 **오류 400**으로 실패합니다. 웹 앱은 다른 기기에서 여는 것이 쉽습니다. 폰 한 대로 한다면 브라우저로 넘어가 PIN을 넣고 바로 Moonlight로 돌아옵니다.

같은 화면에 페어링된 기기 목록이 있고, 거기서 해제할 수 있습니다. 이 화면은 관리자에게만 보입니다. `TOKEN`이 있으면 토큰으로 접속한 사람이고, `TOKEN`이 없으면 모두입니다.

### 3. 포트와 네트워크

Moonlight는 **집 안 네트워크(LAN)나 Tailscale에서만** 씁니다. 공유기에서 열 것은 없습니다.

> [!WARNING]
> 공유기에서 Moonlight 포트를 포트포워딩하지 마세요. `wolf`는 호스트의 모든 인터페이스에서 받고, `TOKEN`과 관전 · 자리 링크는 Moonlight에 적용되지 않습니다. 페어링된 기기는 해제할 때까지 보고 조작할 수 있습니다.

호스트 방화벽을 쓰면 LAN이나 tailnet에서 다음을 허용합니다: `47984/tcp`와 `47989/tcp`(페어링, 앱 목록), `48010/tcp`(세션 준비), `47999/udp`(제어, 입력), `48100/udp`와 `48200/udp`(영상, 소리).

### 4. 자리

자리는 Moonlight 컨트롤러 번호를 따릅니다. 1번 컨트롤러가 첫 빈 자리, 2번이 그다음이고 블루투스 어댑터 수까지입니다. 패드가 끊겼다 다시 붙으면 같은 번호를 받으므로 같은 자리로 돌아옵니다. 빈 자리가 남아 있으면 브라우저가 맡은 자리는 건너뜁니다. 진동은 그 자리의 패드만 울립니다.

패드 하나로 여러 자리를 할 수 있습니다. − + 왼쪽 스틱 누르기를 누른 채 L / R 로 자리를 바꾸거나(브라우저와 같은 단축키), `TURN_FOLLOW=1`을 넣어 쉬고 있는 패드가 울리는 자리로 넘어가게 합니다([판단 기준](usage.ko.md#여러-명-플레이-실험적)). Wolf 가 컨트롤러 번호를 알려 주지 않아서 브리지는 Moonlight 와 같은 방식(가장 낮은 빈 번호)으로 셉니다. 번호는 적어 두므로(볼륨 `bridge`) 플레이 중에 `moonlight-bridge`가 다시 시작돼도 패드는 같은 자리를 지킵니다. 가로 Joy-Con 자리도 됩니다. 서버가 브라우저 입력과 같은 방식으로 돌려 보냅니다.

### 브라우저와 달라지는 점

- **진동:** HD 진동 대신 모터 2개 진동(저역 · 고역 세기)으로 근사합니다.
- **터치:** 우리 화면 컨트롤러가 없습니다. Moonlight의 화면 컨트롤러는 패드로 동작하고, 키보드와 마우스는 스위치로 가지 않습니다.
- **버튼:** 바꾸기 전에는 위치 기준(아래 버튼이 B)입니다. 관리자가 **설정 → Moonlight 페어링 → 버튼 재지정**에서 Moonlight 컨트롤러 번호별로 바꿉니다. Switch 버튼마다 보낼 패드 버튼을 고르거나, **Xbox 글자대로**를 한 번 눌러 A/B와 X/Y를 맞바꿉니다. 표는 서버(`bt` 볼륨의 `switch2-remote.json`)에 저장되고 `moonlight-bridge`가 재시작 없이 1초 안에 적용합니다. 자리 바꾸기 조합(− + L스틱 누른 채 L / R)은 패드의 원래 버튼을 그대로 씁니다. 캡처는 패드가 Nintendo 타입으로 잡힐 때만 됩니다.
- **접속:** 주소나 링크 대신 기기마다 PIN으로 페어링합니다. 관전 전용은 없습니다.
- **모션:** Moonlight가 모션 센서를 알려 주는 패드(DualSense 등)의 자이로를 씁니다. 실험적: 축 방향은 아직 실제 패드로 확인하지 못했습니다.
- **영상:** Moonlight 앱에서 고른 **비디오 코덱**에 따라 다릅니다. **H.264**면 `wolf`가 인코더의 H.264를 다시 인코딩하지 않고 그대로 보냅니다. 지연과 GPU 부하가 줄고 두 번째 화질 손실이 없습니다. 대신 해상도 · 프레임 · 비트레이트는 `wolf`가 읽는 스트림 그대로이고(Moonlight에서 고른 값은 무시됨. 인코더가 모든 화질을 함께 내보낼 때, 곧 GPU 인코더에서는 늘 1080p60 · 10Mbps이고([끊김 없는 화질 전환](#끊김-없는-화질-전환) 참고), 아니면 설정의 화질 프리셋이라 프리셋을 바꾸거나 자동 화질이 내려가면 Moonlight 화면도 바뀜), 오류 정정으로 못 메운 패킷 손실 뒤에는 다음 키프레임까지 최대 2초 화면이 멈출 수 있습니다. **HEVC**나 **AV1**이면 지금까지처럼 `wolf`가 디코드한 뒤 다시 인코딩합니다. Moonlight의 해상도와 비트레이트가 적용되고 손실은 바로 복구되며, `wolf`가 읽는 스트림이 상한입니다. Moonlight의 자동 설정은 대개 HEVC를 고르므로, 다시 인코딩을 건너뛰려면 H.264를 직접 고르고, 패킷이 자주 빠지는 망에서는 HEVC로 돌아가세요. HEVC · AV1은 GPU에 따라 다르며 확인하지 않았습니다. LAN에서 한 번 잰 결과(다시 인코딩하던 때)로는 Moonlight가 브라우저보다 화면이 40~58ms 먼저 나왔습니다(22회 중앙값 55ms, PC 한 대에서 화면 캡처로 비교). 스위치에서 화면까지의 전체 지연은 재지 않았습니다.

### 안 될 때

- **서버가 안 보임:** `docker compose ps`에 `wolf`가 있는지 보고, 주소로 호스트를 추가합니다. 기기와 서버가 같은 LAN이나 tailnet에 있어야 합니다.
- **Moonlight 페어링에 요청이 안 뜸:** 이 줄은 프로필로 시작한 서버에서 관리자에게만 보입니다. Moonlight에서 페어링을 다시 시작합니다.
- **페어링이 끝나지 않거나 Moonlight에 오류 400이 나옴:** PIN이 틀렸거나, Moonlight가 이미 기다리지 않는 요청에 PIN을 넣었습니다. Moonlight에서 페어링을 다시 시작합니다. 바로 오류 400이 나오면 한 번 더 시작합니다. 호스트는 끝나지 않은 시도 뒤의 한 번을 거절합니다. 그다음 Moonlight에 PIN이 떠 있는 동안 새 PIN을 넣습니다. moonlight-embedded는 4096비트 클라이언트 인증서를 써서 페어링이 끝나지 않으므로, 2048비트 인증서를 먼저 만듭니다.
- **해제한 기기에서 서버가 오프라인으로 보임:** Moonlight 앱에서 서버를 지우고 다시 추가한 뒤 페어링합니다.
- **Moonlight가 연결은 되는데 화면이 검음**(브라우저에서는 게임이 보임): HEVC(H.265) 인코더가 실패한 것입니다. 0.5.0에서는 호스트의 기본 HEVC 설정이 UHD 630 같은 일부 Intel GPU에서 동작하지 않습니다. 새 버전의 compose 파일을 받아 `docker compose up -d`를 실행하면 다음 시작 때 설정이 고쳐집니다. 그 전에는 Moonlight 앱 설정에서 **비디오 코덱**을 **H.264**로 바꿉니다. 이 경우 `docker compose logs wolf`에 `Failed to encode the frame`이 보입니다.
- **화면은 나오는데 입력이 안 됨:** 버튼을 한 번 더 누른 뒤 `docker compose logs moonlight-bridge`를 봅니다. `nxbt 연결됨`과, 버튼을 누른 뒤 패드 줄이 나와야 합니다. `TOKEN` · `HOST` · `PORT`는 `nxbt`와 `moonlight-bridge`가 같아야 합니다(같은 `.env`).

더 많은 경우는 [문제 해결](troubleshooting.ko.md)에 있습니다. `wolf`는 인증서와 페어링된 기기를 `wolf` 볼륨에 두고, 페어링 화면이 쓰는 API 소켓을 `wolf-api` 볼륨의 `/run/wolf/wolf.sock`에 엽니다. 이 볼륨은 `nxbt`(페어링 화면)만 함께 씁니다. 처음부터 다시 하려면 볼륨을 지웁니다: `docker compose down` 뒤 `docker volume rm <프로젝트>_wolf`.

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
| **자리 N 조작** | 영상과 소리, 자리 N 입력 | 다른 자리 입력, HOME · 캡처 버튼, 설정 변경 |

- `TOKEN`으로 들어온 사람(관리자)만 링크를 만들고 복사하고 지울 수 있습니다. 링크마다 무작위 토큰이 따로 붙습니다: `http://<server-ip>:8080/?k=<링크 토큰>`.
- 화면에서 숨기는 것으로 끝나지 않고 서버가 역할을 검사합니다. 링크로 들어온 사람의 WebSocket · DataChannel 입력, 화질, 저지연 인코딩, 자동 화질, 컨트롤러 종류, 다시 페어링, 다시 연결, 깨우기, `/diag` 요청은 거절됩니다. 그 화면에는 쓸 수 없는 항목이 보이지 않습니다.
- HOME과 캡처 버튼은 관리자만 누를 수 있습니다. 자리 링크의 입력에서는 서버가 이 두 버튼만 빼고 나머지를 그대로 보냅니다(터치 · 키보드 · 게임패드 모두). 친구가 게임을 나가거나 본체 메뉴를 열거나 화면을 캡처할 수 없습니다. 화면 컨트롤러에도 두 버튼이 보이지 않습니다.
- 링크에 만료를 둘 수 있습니다. 만들 때 **1시간** · **24시간** · **7일** · **만료 없음**(기본) 중에서 고릅니다. 목록에 남은 시간이 보입니다. 만료 시각이 되면 서버가 링크를 지우고 그 링크로 들어와 있던 접속을 끊습니다(**지우기**와 같음). 시간은 서버 시계로 세므로 호스트의 시계가 맞아야 합니다. 이 기능 이전에 만든 링크는 만료가 없습니다.
- 링크를 지우면 그 링크로 들어와 있던 접속(입력과 영상)이 끊기고 링크는 더 통하지 않습니다. 링크는 `/config/links`에 저장되어 재시작해도 남습니다. 최대 32개.
- 링크도 관리자 토큰처럼 친구의 브라우저에 저장됩니다. 관리자로 쓰는 브라우저에서 링크를 열지 마세요. 저장된 관리자 토큰이 링크 토큰으로 바뀌어 관리자 주소를 다시 열어야 합니다.
- 관전하는 사람의 연결이 나빠도 조작하는 사람의 화질은 내려가지 않습니다. GPU 인코더에서는 [자동 화질 조절](usage.ko.md#자동-화질-조절)이 기기마다 따로라 관전하는 기기의 화면만 내려갑니다. x264나 `LADDER=off`에서는 모든 기기가 한 화질을 함께 보므로, 자리 링크로 조작하는 기기는 다른 시청 기기처럼 반영되고 관전 링크는 반영되지 않습니다.
- 링크 하나로 동시에 볼 수 있는 영상은 16개까지이고, 더 열면 가장 오래된 것부터 끊깁니다.

참고로 `nxbt` 컨테이너는 호스트 블루투스 HCI 소켓에 직접 접근하기 위해 `network_mode: host`와 `privileged: true`로 실행됩니다.
