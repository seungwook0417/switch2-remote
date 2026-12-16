# 설정과 원격 접속

[← README](../README.ko.md) · [English](configuration.md) · **한국어**

## 환경변수

| 환경변수 | 서비스 | 기본값 | 설명 |
|---|---|---|---|
| `VIDEO_DEVICE` | `encoder` | `/dev/video0` | V4L2 영상 캡처 장치 (컨테이너에도 이 장치가 들어감) |
| `AUDIO_DEVICE` | `encoder` | `hw:CARD=S3,DEV=0` | ALSA 오디오 캡처 장치 (`arecord -l`로 확인) |
| `VAAPI_DEVICE` | `encoder` | `/dev/dri/renderD128` | Intel VAAPI 하드웨어 H.264 인코딩용 DRM 렌더 노드 |
| `CAPTURE_FORMAT` | `encoder` | `auto` | V4L2 캡처 픽셀 포맷: `auto`(1080p60 기준 `nv12` → `yuyv422` → `mjpeg` 자동 감지 후 캐시) 또는 `nv12`·`yuyv422`·`mjpeg` 강제 지정 |
| `HOST` | `nxbt` | `0.0.0.0` | 브리지 바인드 주소. 로컬 리버스 프록시나 Tailscale만 쓰려면 `127.0.0.1` |
| `PORT` | `nxbt` | `8080` | PWA, WebSocket(`/ws`), WHEP 프록시(`/whep`) 포트 |
| `TOKEN` | `nxbt` | (없음) | 접속 토큰. 정하면 `?k=<토큰>`이 맞는 기기만 영상을 보고 조작할 수 있음. [보안 주의](#보안-주의) 참고 |
| `PAIR` | `nxbt` | (없음) | `1`로 설정하면 저장된 Switch 주소를 무시하고 페어링 대기 |
| `SLOTS` | `nxbt` | `4` | 최대 자리 수 (블루투스 어댑터당 1자리) |

## 볼륨 및 포트

- **`bt` 볼륨** (`nxbt`의 `/var/lib/bluetooth`): 자동 재접속용 BlueZ Switch 주소 캐시와 컨트롤러 종류·페어링 상태(`switch2-remote.json`)를 저장합니다.
- **`config` 볼륨** (`nxbt`와 `encoder`가 공유하는 `/config`): 화질 프리셋(`/config/quality`: `1080p60`·`1080p60-low`·`720p60`·`720p30`), 저지연 인코딩(`/config/lowlat`: `on`·`off`), 자동 감지된 캡처 포맷 캐시(`/config/capture_format_detected`)를 저장합니다. `/config/quality`나 `/config/lowlat`이 바뀌면 `encoder/run.sh`가 감지해 `ffmpeg`를 재시작합니다.
- **네트워크 포트**: `8080/tcp`(웹 UI·`/ws` 시그널링/폴백·`/whep` 프록시), `8189/udp`(`mediamtx` WebRTC 미디어), 호스트 임시 UDP 포트(`nxbt` `aiortc` 입력·진동 DataChannel, 호스트 ICE 후보만 사용). RTSP(`127.0.0.1:8554`)와 mediamtx WHEP(`127.0.0.1:8889`)는 루프백에만 열립니다. 입력이 `WS`로 폴백하지 않고 `UDP`로 동작하려면 LAN 또는 Tailscale 방화벽에서 클라이언트–호스트 간 UDP를 허용해야 합니다.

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

- **리버스 프록시** (Caddy, nginx 등): HTTPS(`/ws` WebSocket 업그레이드 포함)를 `http://127.0.0.1:8080`으로 프록시하고 WebRTC 미디어용 `8189/udp`와 `aiortc` 입력 DataChannel용 호스트 UDP를 허용합니다(UDP가 막히면 입력이 `/ws`로 폴백). LAN 외부에서 접근 가능하다면 프록시에 인증을 반드시 적용하세요. 브리지는 다른 사이트의 페이지가 보낸 `/ws`·`/whep` 요청을 거절하므로(요청의 `Origin`이 `Host`와 다르면 403), 프록시가 원래 `Host`를 그대로 넘기거나 `X-Forwarded-Host`를 붙여야 합니다(nginx: `proxy_set_header Host $host;`).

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

토큰은 주소에 실려 가므로 일반 `http://`에서는 같은 망의 다른 기기가 엿볼 수 있습니다. 망 밖에서 쓴다면 HTTPS와 함께 쓰세요. 토큰은 `/ws`·`/whep`만 막고 정적 페이지는 그대로 열립니다.

참고로 `nxbt` 컨테이너는 호스트 블루투스 HCI 소켓에 직접 접근하기 위해 `network_mode: host`와 `privileged: true`로 실행됩니다.
