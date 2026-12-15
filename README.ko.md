# switch2-remote

[English](README.md) · **한국어**

Nintendo Switch 2 를 브라우저(PWA)로 원격 플레이하는 셀프 호스팅 구성.
리눅스 PC 한 대가 Switch 의 HDMI 화면을 캡처해 WebRTC 로 보내고, 블루투스로 **Pro 컨트롤러를 흉내 내어** Switch 2 에 직접 입력을 넣는다. 별도의 컨트롤러 수신기는 필요 없다.

```
[Switch 2 독] ─HDMI→ [캡처보드] ─USB→ ┌──────────── 리눅스 PC (Docker) ─────────────┐
                                     │ encoder : ffmpeg VAAPI H.264 + Opus → RTSP    │
                                     │ mediamtx: RTSP → WebRTC (WHEP)                │
[Switch 2] ←─ Bluetooth (Pro 컨트롤러) ─│ nxbt    : 입력 브리지 + PWA + /whep 프록시     │
                                     └──────────────── :8080 ────────────────────────┘
                                                       │ http://서버:8080  (선택: HTTPS 프록시 · Tailscale)
                                                       ▼
                                  폰 · 태블릿 · PC 브라우저 (듀얼센스 또는 화면 컨트롤러)
```

## 준비물

**필수**

| 항목 | 설명 |
|---|---|
| Nintendo Switch 2 + 독 | 독 연결(TV) 모드로 HDMI 출력 |
| HDMI 캡처보드 | UVC(리눅스에서 드라이버 불필요), MJPEG 1080p60 출력. **USB 3 포트에 연결** (USB 2 에서는 화면이 안 나옴). 검증: Genki ShadowCast 3 Pro |
| 블루투스 어댑터 | 내장 또는 BlueZ 가 지원하는 USB 동글. 컨테이너가 **이 어댑터를 독점**하므로 같은 어댑터의 다른 블루투스 기기는 끊긴다. Switch 와 몇 m 이내. 검증: Intel AX201 (다른 칩셋은 미검증) |
| Docker 가 도는 리눅스 PC | 상시 켜 두고 Switch 옆에. 검증: Ubuntu, i7-10700 |

**권장**

| 항목 | 설명 |
|---|---|
| Intel 내장 GPU (VAAPI) | 하드웨어 H.264 인코딩 (기본 설정). 없으면 [Intel GPU 가 없을 때](#intel-gpu-가-없을-때) |
| 클라이언트용 게임패드 | 브라우저가 인식하는 패드 (듀얼센스 검증). 없으면 화면 컨트롤러 |
| HTTPS | 브라우저에서 게임패드를 쓰려면 필요. Tailscale 또는 리버스 프록시, [HTTPS](#https-게임패드에-필요) 참고 |

**필요 없음:** 서드파티 컨트롤러 어댑터(8BitDo 등), HDMI 더미 플러그, Moonlight · Sunshine.

## 구성 요소

| 서비스 | 역할 |
|---|---|
| `nxbt` | [NXBT](https://github.com/Brikwerk/nxbt) 로 Pro 컨트롤러 에뮬레이션. aiohttp 로 PWA, 입력 WebSocket(`/ws`), WHEP 프록시(`/whep`) 제공. 자체 dbus · bluetoothd 실행 |
| `mediamtx` | RTSP 를 받아 WebRTC 로 재전송. 시그널링은 127.0.0.1 에만, 미디어는 UDP `:8189` |
| `encoder` | 캡처보드 MJPEG 1080p60 + USB 오디오 → Intel VAAPI H.264(10Mbps, B프레임 없음) + Opus |

### NXBT 패치 (Dockerfile)
- Python 3.11 에서 깨지는 고정 의존성을 피해 `--no-deps` 로 설치하고 필요한 것만 추가
- 검색 가능 시간 180초 고정 → 무제한(0)
- Switch 가 보내는 진동(rumble) 8바이트를 버리지 않고 공유 상태에 기록
- 컨테이너에 systemd 가 없으므로 `systemctl restart bluetooth` 를 흉내 내는 shim 포함

## 설치 · 배포

```sh
# 1) 환경 점검 (블루투스 · 캡처 · VAAPI · Tailscale 선택)
docker compose run --rm nxbt check

# 2) 배포
docker compose up -d --build --remove-orphans
```

브라우저에서 `http://<서버 IP>:8080` 접속 → **시작** 버튼(소리 켜기 · 전체 화면).
홈 화면에 추가하면 앱처럼 전체 화면으로 열린다 (iPad: 사파리 공유 → 홈 화면에 추가).

> `encoder` 의 ALSA 장치 이름(`hw:CARD=S3`)과 `/dev/video0` 은 캡처보드에 맞게 바꾼다 (`arecord -l`, `v4l2-ctl --list-devices`).

| 환경변수 | 기본값 | 설명 |
|---|---|---|
| `HOST` | `0.0.0.0` | 브리지 바인드 주소. 앞단 프록시만 쓰려면 `127.0.0.1` |
| `PORT` | `8080` | 브리지 포트 |
| `PAIR` | (없음) | `1` 이면 저장된 Switch 를 무시하고 페어링 대기 |

포트: `8080/tcp`(페이지 · 입력 · 시그널링), `8189/udp`(WebRTC 미디어).

### HTTPS (게임패드에 필요)

브라우저는 **HTTPS(보안 컨텍스트)에서만 Gamepad API 와 화면 꺼짐 방지**를 허용한다. 일반 `http://IP:8080` 에서는 영상과 **화면 컨트롤러**만 동작한다. 게임패드를 쓰려면 둘 중 하나로 HTTPS 를 붙인다.

- **리버스 프록시** (Caddy · nginx 등) → `http://127.0.0.1:8080` 으로 프록시. 인터넷에 공개할 경우 `8189/udp` 포트포워딩과 함께 **프록시에서 인증을 반드시 걸 것** (브리지 자체에는 인증이 없어 주소만 알면 누구나 조작 가능)
- **Tailscale (선택)**: 서버에서 `sudo tailscale serve --bg http://127.0.0.1:8080` → `https://<서버>.<tailnet>.ts.net`. tailnet 기기만 접속 가능하고 인증서도 자동. 이 방식만 쓸 경우 `HOST=127.0.0.1` 로 LAN 노출을 막을 수 있다

### Intel GPU 가 없을 때

`encoder` 의 영상 인코더를 CPU 인코딩으로 바꾼다 (미검증, CPU 사용량과 지연이 늘어남):

```
-vaapi_device /dev/dri/renderD128 -vf format=nv12,hwupload -c:v h264_vaapi ...
→ -c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -bf 0 -g 120 -b:v 8M -maxrate 8M
```

## 페어링

처음 한 번, 또는 Switch 가 컨트롤러 등록을 지웠을 때:

1. Switch: 설정 → 컨트롤러와 주변기기 → **컨트롤러 잡는 방법/순서 변경** 화면을 연다
2. 서버: `PAIR=1 docker compose up -d` → Pro 컨트롤러로 등록됨
3. A 로 화면을 닫고 `docker compose up -d` (일반 모드로 복귀)

이후에는 재시작해도 자동 재접속한다. 블루투스 본딩이 남지 않으므로 BlueZ 캐시(`bt` 볼륨)의 "Nintendo Switch" 주소로 재접속하고, 45초 넘게 끊겨 있으면 브리지가 스스로 재시작해 다시 시도한다.

## 조작

- **게임패드**: Gamepad API 표준 매핑을 위치 기준으로 연결 (아래=B, 오른쪽=A, 왼쪽=Y, 위=X).
  **−(Create) + +(Options) 동시** = HOME (안드로이드가 PS 버튼을 가로채므로)
- **화면 컨트롤러**: 터치 기기에서 패드가 없으면 자동 표시, 패드 연결 시 자동 숨김. 오른쪽 위 버튼으로 수동 전환.
  화면이 정사각형에 가까우면(폴드 안쪽 화면) 영상 아래 여백에 배치, 길쭉하면 영상 위에 반투명하게 겹침
- 입력은 120Hz 로 Switch 에 다시 보내고, 0.3초 동안 입력이 끊기면 중립으로 돌린다 (버튼 눌린 채 고정 방지)

## 컨트롤러 종류

오른쪽 위 선택 메뉴로 **Pro 컨트롤러 / 조이콘 L(옆으로) / 조이콘 R(옆으로)** 를 바꾼다. 한 사람당 조이콘 하나를 옆으로 잡게 하는 게임(예: 세계 게임전집 51 의 1대로 2인 플레이)용.

- 바꾸면 브리지가 재시작해 새로 등록되기를 기다린다: **컨트롤러 잡는 방법/순서 변경** 이나 게임의 컨트롤러 연결 화면을 열어 두고 **SL+SR**(앱의 L+R 버튼)을 누른다.
- 입력은 화면 기준 그대로 (오른쪽 버튼 = A, 위로 밀기 = 위). 옆으로 잡은 조이콘에 맞춘 회전은 브리지가 한다. 방향키는 스틱으로, L/ZL = SL, R/ZR = SR.
- 블루투스 어댑터 하나에 컨트롤러 하나. 원격 2명은 어댑터가 하나 더 필요하다 (아직 미지원).
- Pro 로 돌아갈 때도 같은 방법으로 등록 화면에서.

## 진동

| 클라이언트 | 듀얼센스 진동 | 화면 컨트롤러 |
|---|---|---|
| 안드로이드 크롬 (폴드 · DeX) | 지원 | 폰 진동 (세기 조절 없음) |
| PC 크롬 · 엣지, Mac 사파리 | 지원 | — |
| iPad 사파리 | **미지원** (WebKit 이 iOS 에서 `vibrationActuator` 미구현) | — |

HD 진동 파형은 세기(왼쪽=강한 모터, 오른쪽=약한 모터)로만 근사한다.

## 주의

- Switch 의 **"컨트롤러 업데이트"** 를 실행하지 말 것. 에뮬레이션 컨트롤러는 펌웨어를 받을 수 없어 0% 에서 멈춘다 (브리지를 멈추면 중단됨)
- **−/+ 길게(컨트롤러 찾기)** 를 누르면 Switch 가 이 컨트롤러 등록을 지울 수 있다 → 위 페어링 절차로 복구
- 게임 중 HDCP 가 걸리는 화면, 실제 지연 시간은 검증하지 않았다
- 서비스가 실행 중일 때 `check` 를 돌리지 말 것 (블루투스 · 캡처 장치를 독점)

## 파일

```
compose.yml               서비스 3개
nxbt/Dockerfile           NXBT 설치 + 패치
nxbt/entrypoint.sh        dbus · bluetoothd 기동 후 check | pair | serve
nxbt/systemctl            bluetoothd 재시작 shim
nxbt/check.sh             환경 점검
nxbt/pair_test.py         단독 페어링 테스트
nxbt/server.py            입력 브리지 · 진동 전달 · 정적 파일 · WHEP 프록시
nxbt/web/                 PWA (index.html, app.js, touch.js, manifest, 아이콘)
```

Nintendo Switch 는 Nintendo 의 상표이며, 이 프로젝트는 Nintendo 와 관련이 없다.
