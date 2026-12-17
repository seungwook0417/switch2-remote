# Moonlight 연동 0단계 서버 시험 기록 (Wolf)

2026-12-18 에 한 시험 기록입니다. 제품 코드는 바꾸지 않았고, 아래 설정은 시험용이라 `main` 에 넣지 않습니다.

## 결론: go

| 기준 | 결과 |
|---|---|
| 브라우저 대비 추가 지연 1프레임(약 17ms) 이하 | 통과. Moonlight 가 브라우저보다 40~58ms **빨랐음**(22회, 중앙값 55ms) |
| 10분 동안 끊김 없음 | 통과. 11분 41초 동안 60.00fps, 네트워크 드롭 0.00%, 지터 드롭 0.00% |
| 입력 왕복 | 통과. Moonlight 패드 → Wolf 가상 패드 → 시험 브리지 → nxbt → 스위치 HOME 메뉴 커서 이동 확인 |
| 진동 왕복 | 일부 통과. Wolf 가상 패드에 재생한 FF 가 클라이언트 패드까지 옴(약 17~50ms). 스위치가 낸 실제 진동은 못 봄(HOME 메뉴에서는 진동이 안 나옴) |

## 환경

- 서버: Ubuntu, Intel UHD 630(VAAPI), 데스크톱 세션 없음(SSH 세션만 있음).
- Wolf: `ghcr.io/games-on-whales/wolf:stable` (`sha256:1e90e85a0527…090aa8`), host 네트워크.
- 클라이언트: 개발 PC(Windows, 유선 LAN)의 moonlight-qt 6.2.0 포터블, H.264 1080p60 창 모드, V-sync·프레임 페이싱 끔.
- 영상 원본: 기존 인코더의 `rtsp://127.0.0.1:8554/switch` 를 읽기만 함. nxbt·encoder·mediamtx 는 건드리지 않음.

## 확인한 것

### 영상

- Wolf 앱의 `source` 에 RTSP 디코드 파이프라인을 넣으면 그대로 돕니다. Wolf 가 붙인 전체 파이프라인은 `rtspsrc → rtph264depay → h264parse → vah264dec → vapostproc(VAMemory, 1920x1080 NV12) → vah264enc(CBR) → rtpmoonlightpay_video` 입니다.
- 오디오는 영상과 다른 파이프라인이라 같은 RTSP 를 한 번 더 열어 Opus 를 디코드합니다. Moonlight 세션 하나가 RTSP 읽기 연결 2개를 씁니다.
- 가상 컴포지터(`start_virtual_compositor = false`)와 오디오 서버(`start_audio_server = false`)는 껐습니다.
- 시험 때 원본은 1280x720 이었고 Wolf 가 1920x1080 으로 키워 보냈습니다(자동 화질 조절이 낮춘 상태로 보임).
- 서버 CPU: Wolf 약 12%, encoder 약 16%, mediamtx 약 5%(1080p60 세션 1개).
- docker.sock 은 마운트하지 않았습니다. `process` 러너 앱만 쓰면 필요 없고, 기동 때 경고만 나옵니다. Wolf UI 같은 `docker` 러너 앱을 쓸 때만 필요합니다.

### 지연

- 방법: 개발 PC 화면에 브라우저 창과 Moonlight 창을 나란히 놓고 60fps 로 20초씩 찍은 뒤, 두 창에서 움직이는 화소의 밝기 신호를 교차상관해 시간차를 구했습니다(22회, 약 10분).
- 브라우저 쪽은 스위치에 입력이 가지 않게 `/whep` 만 쓰는 보기 전용 페이지였고, 웹 앱 기본값과 같은 `jitterBufferTarget` 20ms 를 줬습니다.
- 결과: Moonlight 가 40~58ms 빠름(중앙값 55ms, 평균 53.4ms, 상관 0.75~0.83).
- 한계: 스위치 화면이 어두워진 HOME 메뉴라 신호가 약했고, 화면 캡처가 60Hz 라 한 번의 측정은 1프레임 단위로만 구분됩니다. 절대 지연(스위치 → 화면)은 재지 않았습니다.

### 입력

- Moonlight 가 패드 입력을 처음 보내면 Wolf 가 호스트 커널에 가상 패드를 만듭니다.
  - 기본: `Wolf X-Box One (virtual) pad` (uinput, `045e:02ea`), `/dev/input/eventN` + `jsN`.
  - `controllers_override = ["PS"]`: `Wolf DualSense (virtual) pad` (uhid + 커널 `hid-playstation`), `… Motion Sensors`, `… Touchpad`, `/dev/hidrawN`.
- 가상 패드는 호스트 `/dev/input` 에 생기므로 Wolf 앱 컨테이너 안이 아니라 **별도 컨테이너**에서 읽을 수 있습니다. 시험에서는 `/dev` 를 바인드한 privileged 컨테이너에서 `evtest` 로 버튼·방향키·스틱 이벤트를 읽었습니다.
- udev 규칙 없이 만들어진 노드 권한: `eventN` 은 `root:input 0660`, `hidrawN` 은 `root:root 0600`. root 가 아닌 브리지는 `input` 그룹이면 evdev 를 읽을 수 있습니다.
- 시험 브리지(`bridge.py`)로 방향키를 보내 스위치 HOME 메뉴 커서가 움직이는 것을 RTSP 화면으로 확인했습니다. nxbt 코드는 바꾸지 않았고 `ws://127.0.0.1:8080/ws` 에 `{b,l,r,s,seq}` 를 보냈습니다.
- 버튼은 위치 기준으로 옮겼습니다(아래쪽 버튼 `BTN_SOUTH` → 스위치 `B`). evdev 스틱 Y 는 아래가 + 라서 부호를 뒤집습니다.
- 세션을 다시 붙이면(resume) 가상 패드가 그대로 남습니다. 패드 종류를 바꾸려면 Moonlight 에서 앱을 종료(quit)한 뒤 다시 시작해야 합니다.

### 진동

- Wolf 가상 패드에 `FF_RUMBLE`(strong 49152 / weak 16384)을 올려 재생하면 같은 값이 Moonlight 클라이언트 패드까지 옵니다. 재생 후 클라이언트 도착까지 17ms, 51ms 였습니다(2회).
- Wolf 는 효과의 재생 길이를 스스로 지키지 않았습니다. 300ms 효과가 지워질 때(500ms)까지 이어졌으므로 브리지가 멈춤을 직접 보내야 합니다.

### 모션 (DualSense)

- `Wolf DualSense (virtual) pad Motion Sensors` 장치가 생깁니다(`INPUT_PROP_ACCELEROMETER`).
  - 가속도: `ABS_X/Y/Z`, 범위 ±32768, 해상도 8192 = 1G 당 8192 (±4G).
  - 자이로: `ABS_RX/RY/RZ`, 범위 ±2097152, 해상도 1024 = 1deg/s 당 1024.
  - `MSC_TIMESTAMP` 가 함께 나옵니다.
- nxbt 의 `m`(G 3개 + deg/s 3개)으로 옮길 때는 가속도 `값/8192`, 자이로 `값/1024` 입니다. 축 방향(부호·순서)은 실제 모션 데이터로 못 봤습니다.

## 막힌 점과 알아 둘 것

- 서버에서 `sudo` 가 비밀번호를 요구해 Wolf udev 규칙(`85-wolf.rules`)을 넣지 못했고, 규칙 없이 시험했습니다. Wolf 컨테이너는 root 라서 `/dev/uinput`·`/dev/uhid` 를 그대로 씁니다. 규칙이 막는 문제(가상 패드가 호스트 데스크톱을 움직임)는 데스크톱 세션이 없는 서버라 해당이 없습니다.
- 개발 PC 에 실물 패드가 없어 패드 입력은 서버에서 돌린 시험용 클라이언트(moonlight-embedded + uinput 가상 패드, 영상은 버림)로 보냈습니다.
- moonlight-embedded 가 기본으로 만드는 4096비트 클라이언트 인증서는 Wolf 페어링이 실패했습니다(`Failed pairing`). 2048비트 인증서로 바꾸니 됐습니다. moonlight-qt 는 문제없습니다.
- Wolf 문서의 `PATCH /api/v1/clients/<id>/settings` 는 이 이미지에 없습니다. `POST /api/v1/clients/settings` 에 `{"client_id": …, "settings": {…}}` 를 보내야 합니다.
- DualSense 가상 패드는 `Touchpad` 장치 때문에 호스트에 `mouse0` 도 만듭니다.
- 원본 H.264 를 세션 중간부터 받으면 첫 키프레임까지 디코더 경고(`No short term reference picture`)가 나고 화면이 잠깐 깨집니다.
- 대안인 v4l2loopback(원본 프레임 나누기)은 지연·안정성 기준을 통과해서 쓰지 않았습니다.

## 못 본 것

- 스위치가 낸 실제 진동(nxbt `rumble`/`lh`)이 Moonlight 패드까지 가는지. 브리지 코드는 넣었지만 HOME 메뉴에서 진동이 나오지 않았습니다.
- 클라이언트가 보낸 실제 모션 데이터와 축 방향. moonlight-embedded 는 모션을 보내지 않습니다.
- Android·iOS Moonlight, Tailscale 경유, HEVC·AV1, 동시 세션 여러 개.
- Wolf 재인코딩 화질(원본이 720p 였음).

## 시험 설정

`SPIKE_DIR` 은 서버의 시험 폴더(`~/wolf-spike` 의 절대 경로)입니다.

### Wolf `compose.yml`

```yaml
# Moonlight 0단계 시험용 (switch2-remote). 지우려면: docker compose -p wolf-spike down
name: wolf-spike
services:
  wolf:
    image: ghcr.io/games-on-whales/wolf:stable
    environment:
      - WOLF_LOG_LEVEL=DEBUG
    volumes:
      - ${SPIKE_DIR}/etc:/etc/wolf
      - /dev/:/dev/:rw
      - /run/udev:/run/udev:rw
    device_cgroup_rules:
      - "c 13:* rmw"
    devices:
      - /dev/dri
      - /dev/uinput
      - /dev/uhid
    network_mode: host
    restart: "no"
```

### 앱 정의 (`cfg/config.toml` 의 `[[profiles]]` 자리에 넣음)

Wolf 가 처음 만든 `config.toml` 에서 기본 프로필들을 지우고 아래만 남겼습니다. `[gstreamer]` 아래는 기본값 그대로입니다.

```toml
[[profiles]]
id = "moonlight-profile-id"

[[profiles.apps]]
title = "Switch 2"
start_virtual_compositor = false
start_audio_server = false

[profiles.apps.runner]
type = "process"
run_cmd = "sh -c \"while :; do sleep 10; done\""

[profiles.apps.video]
source = "rtspsrc location=rtsp://127.0.0.1:8554/switch latency=0 protocols=tcp ! rtph264depay ! h264parse ! vah264dec"

[profiles.apps.audio]
source = "rtspsrc location=rtsp://127.0.0.1:8554/switch latency=0 protocols=tcp ! rtpopusdepay ! opusdec"
```

### RTSP 한 장 캡처 (Wolf 컨테이너 안에서 실행)

```sh
# RTSP 한 장 캡처(읽기 전용): snap.sh <이름>. 키프레임 전 화면이 깨지므로 몇 초 받아 마지막 장을 남긴다.
timeout ${2:-5} gst-launch-1.0 -q rtspsrc location=rtsp://127.0.0.1:8554/switch latency=0 protocols=tcp ! rtph264depay ! h264parse ! vah264dec ! vapostproc ! video/x-raw,width=960,height=540 ! videorate ! video/x-raw,framerate=5/1 ! videoconvert ! jpegenc ! multifilesink location=/etc/wolf/$1.jpg 2>/dev/null
true
```

### 시험용 클라이언트 컨테이너

`Dockerfile`:

```dockerfile
# 시험용 Moonlight 클라이언트(영상은 버림) + uinput 가상 패드. 개발 PC 에 실물 패드가 없어서 쓴다.
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git cmake make gcc g++ pkg-config \
    libssl-dev libopus-dev libasound2-dev libudev-dev libavahi-client-dev libcurl4-openssl-dev libevdev-dev libexpat1-dev \
    libpulse-dev uuid-dev libenet-dev libsdl2-dev libavcodec-dev libavutil-dev python3 python3-evdev python3-websockets evtest joystick && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --recursive --shallow-submodules https://github.com/moonlight-stream/moonlight-embedded /src \
    && cmake -S /src -B /build -DCMAKE_BUILD_TYPE=Release && make -C /build -j2 && make -C /build install && ldconfig
WORKDIR /spike
CMD ["sleep", "infinity"]
```

`compose.yml`:

```yaml
# 시험용. 지우려면: docker compose -p wolf-spike-client down --rmi local
name: wolf-spike-client
services:
  client:
    build: .
    privileged: true   # udev 규칙 없이 /dev/uinput·/dev/input 을 root 로 쓴다(오너 승인 2026-12-18)
    network_mode: host
    volumes:
      - /dev:/dev
      - ./:/spike
      - ./cache:/root/.cache
    restart: "no"
```

클라이언트 쪽 가상 패드 `clientpad.py`:

```python
# 클라이언트 쪽 가상 Xbox 360 패드(uinput). /tmp/padcmd 로 받은 명령을 누르고, 받은 진동(FF)을 기록한다.
# 명령: "tap BTN_SOUTH 0.2" | "hat ABS_HAT0X -1 0.2" | "abs ABS_X 20000 0.5"
import os, select, time
from evdev import UInput, AbsInfo, ecodes as e, ff
caps = {
    e.EV_KEY: [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR, e.BTN_SELECT, e.BTN_START, e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR],
    e.EV_ABS: [(a, AbsInfo(0, -32768, 32767, 16, 128, 0)) for a in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY)]
            + [(a, AbsInfo(0, 0, 255, 0, 0, 0)) for a in (e.ABS_Z, e.ABS_RZ)]
            + [(a, AbsInfo(0, -1, 1, 0, 0, 0)) for a in (e.ABS_HAT0X, e.ABS_HAT0Y)],
    e.EV_FF: [e.FF_RUMBLE],
}
ui = UInput(caps, name="Spike Client Pad", vendor=0x045E, product=0x028E, version=0x0110, bustype=e.BUS_USB)
print("pad", ui.device.path, flush=True)
if not os.path.exists("/tmp/padcmd"): os.mkfifo("/tmp/padcmd")
fifo = os.open("/tmp/padcmd", os.O_RDWR | os.O_NONBLOCK)
effects = {}
def log(*a): print(f"{time.time():.3f}", *a, flush=True)
while True:
    r, _, _ = select.select([ui.fd, fifo], [], [])
    if ui.fd in r:
        for ev in ui.read():
            if ev.type == e.EV_UINPUT and ev.code == e.UI_FF_UPLOAD:
                up = ui.begin_upload(ev.value); up.retval = 0
                rb = up.effect.u.ff_rumble_effect
                effects[up.effect.id] = (rb.strong_magnitude, rb.weak_magnitude)
                log("FF upload id", up.effect.id, "strong", rb.strong_magnitude, "weak", rb.weak_magnitude)
                ui.end_upload(up)
            elif ev.type == e.EV_UINPUT and ev.code == e.UI_FF_ERASE:
                er = ui.begin_erase(ev.value); er.retval = 0; ui.end_erase(er)
            elif ev.type == e.EV_FF:
                log("FF play id", ev.code, "value", ev.value, "effect", effects.get(ev.code))
    if fifo in r:
        for line in os.read(fifo, 4096).decode().splitlines():
            p = line.split()
            if not p: continue
            if p[0] == "tap":
                ui.write(e.EV_KEY, e.ecodes[p[1]], 1); ui.syn(); time.sleep(float(p[2])); ui.write(e.EV_KEY, e.ecodes[p[1]], 0); ui.syn()
            else:
                ui.write(e.EV_ABS, e.ecodes[p[1]], int(p[2])); ui.syn(); time.sleep(float(p[3])); ui.write(e.EV_ABS, e.ecodes[p[1]], 0); ui.syn()
            log("sent", line)
```

Wolf 가상 패드에 진동 재생 `ffplay.py`:

```python
# Wolf 가상 패드에 진동(FF_RUMBLE)을 재생한다: ffplay.py <장치> <strong> <weak> <초>
import sys, time
from evdev import InputDevice, ecodes as e, ff
d = InputDevice(sys.argv[1]); strong, weak, secs = int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
eff = ff.Effect(e.FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(int(secs * 1000), 0), ff.EffectType(ff_rumble_effect=ff.Rumble(strong_magnitude=strong, weak_magnitude=weak)))
i = d.upload_effect(eff); print(f"{time.time():.3f} play id {i} strong {strong} weak {weak}", flush=True)
d.write(e.EV_FF, i, 1); time.sleep(secs + 0.2); d.erase_effect(i)
```

시험 브리지 `bridge.py`:

```python
# 시험용 브리지(main 에 넣지 않음): Wolf 가상 패드(evdev) -> nxbt 로컬 WS 좌석 JSON, nxbt 진동 -> 패드 FF.
# shortcut: 자리 0·패드 1개·모션 없음, 2단계에서 정식 moonlight-bridge 로 다시 쓴다.
import asyncio, json, time
import evdev, websockets
from evdev import ecodes as e, ff
KEYS = {e.BTN_SOUTH: "B", e.BTN_EAST: "A", e.BTN_NORTH: "X", e.BTN_WEST: "Y", e.BTN_TL: "L", e.BTN_TR: "R",
        e.BTN_TL2: "ZL", e.BTN_TR2: "ZR", e.BTN_SELECT: "MINUS", e.BTN_START: "PLUS", e.BTN_MODE: "HOME",
        e.BTN_THUMBL: "LS", e.BTN_THUMBR: "RS"}
def log(*a): print(f"{time.time():.3f}", *a, flush=True)
def find_pad():
    for p in evdev.list_devices():
        d = evdev.InputDevice(p)
        if d.name.startswith("Wolf ") and d.name.endswith("(virtual) pad"): return d
        d.close()
async def main():
    pad = find_pad(); log("pad", pad.path, pad.name)
    rng = {c: (i.min, i.max) for c, i in pad.capabilities()[e.EV_ABS]}
    def norm(c, v):  # -100..100
        lo, hi = rng[c]; return round((v - (lo + hi) / 2) / ((hi - lo) / 2) * 100)
    held, absv, seq, fx = set(), {}, 0, None
    def snapshot():
        b = set(held)
        hx, hy = absv.get(e.ABS_HAT0X, 0), absv.get(e.ABS_HAT0Y, 0)
        if hx: b.add("DPAD_RIGHT" if hx > 0 else "DPAD_LEFT")
        if hy: b.add("DPAD_DOWN" if hy > 0 else "DPAD_UP")
        st = lambda cx, cy: [norm(cx, absv[cx]) if cx in absv else 0, -norm(cy, absv[cy]) if cy in absv else 0]  # evdev Y 는 아래가 +
        return {"b": sorted(b), "l": st(e.ABS_X, e.ABS_Y), "r": st(e.ABS_RX, e.ABS_RY)}
    async with websockets.connect("ws://127.0.0.1:8080/ws") as ws:
        async def reader():
            nonlocal fx
            async for m in ws:
                d = json.loads(m)
                if "slots" in d and not getattr(reader, "seen", False): reader.seen = True; log("nxbt state", d.get("state"), d.get("mode"))
                if "lh" in d or "rumble" in d:
                    log("nxbt rumble", {k: d.get(k) for k in ("rumble", "lh")})
                    lo, hi = d.get("lh") or [0, 0]
                    if fx is not None: pad.erase_effect(fx); fx = None
                    if lo or hi:
                        fx = pad.upload_effect(ff.Effect(e.FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(1000, 0), ff.EffectType(ff_rumble_effect=ff.Rumble(strong_magnitude=min(65535, int(lo * 65535)), weak_magnitude=min(65535, int(hi * 65535))))))
                        pad.write(e.EV_FF, fx, 1)
        async def pump():  # 눌린 동안 0.3초 안에 다시 보내야 유지됨
            nonlocal seq
            last = None
            while True:
                s = snapshot(); active = s["b"] or any(abs(v) > 15 for v in s["l"] + s["r"])
                if s != last or active:
                    seq += 1; await ws.send(json.dumps({**s, "s": 0, "seq": seq}))
                    if s != last: log("send", s)
                    last = s
                await asyncio.sleep(0.05)
        async def events():
            async for ev in pad.async_read_loop():
                if ev.type == e.EV_KEY and ev.code in KEYS:
                    (held.add if ev.value else held.discard)(KEYS[ev.code])
                elif ev.type == e.EV_ABS: absv[ev.code] = ev.value
        await asyncio.gather(reader(), pump(), events())
asyncio.run(main())
```

실행 순서:

```sh
# 페어링(4096비트 인증서는 Wolf 가 거부하므로 2048비트로 먼저 만든다)
openssl req -x509 -newkey rsa:2048 -nodes -keyout ~/.cache/moonlight/key.pem -out ~/.cache/moonlight/client.pem -days 3650 -subj "/CN=NVIDIA GameStream Client" -sha256
moonlight pair 127.0.0.1        # 나온 PIN 을 Wolf 로그의 /pin/#<secret> 주소에 넣는다
python3 clientpad.py &          # 첫 줄에 패드 경로가 나온다
moonlight stream -app "Switch 2" -720 -fps 30 -bitrate 2000 -platform fake -input /dev/input/eventN 127.0.0.1 &
python3 bridge.py &
echo "hat ABS_HAT0X 1 0.12" > /tmp/padcmd   # 방향키 오른쪽
```

### 지연 측정 (개발 PC)

`uv run --with mss --with numpy python capture.py 20 out.npz` 로 찍고 `lag.py out.npz` 로 계산합니다. 두 창은 화면 왼쪽 위(브라우저)와 그 아래(Moonlight)에 730x520 으로 놓습니다.

```python
# 화면 왼쪽 730x1040 을 최대 속도로 찍어 두 창 영역(위: 브라우저, 아래: Moonlight)의 회색 프레임과 시각을 저장한다.
import sys, time, ctypes
import numpy as np, mss
ctypes.windll.shcore.SetProcessDpiAwareness(2)
secs, out = float(sys.argv[1]), sys.argv[2]
frames, ts = [], []
with mss.MSS() as s:
    t0 = time.perf_counter()
    while (t := time.perf_counter()) - t0 < secs:
        a = np.frombuffer(s.grab({"left": 0, "top": 0, "width": 730, "height": 1040}).raw, np.uint8).reshape(1040, 730, 4)
        frames.append(a[::2, ::2, :3].max(axis=2)); ts.append((t + time.perf_counter()) / 2)
f = np.stack(frames); ts = np.array(ts)
np.savez_compressed(out, f=f, ts=ts)
d = np.diff(ts) * 1000
print(f"{len(ts)} frames, {len(ts)/secs:.0f} fps, interval median {np.median(d):.1f} ms max {d.max():.1f} ms")
sd = f.astype(np.float32).std(axis=0)
ys, xs = np.nonzero(sd > 3)
print("animated px:", len(ys), "bbox(y,x half-res):", (ys.min(), ys.max(), xs.min(), xs.max()) if len(ys) else None)
```

```python
# capture.py 결과에서 위(브라우저)·아래(Moonlight) 창의 움직이는 화소 밝기 신호를 뽑아 시간차를 잰다.
# 양수 = Moonlight 가 브라우저보다 늦다.
import sys
import numpy as np
def lag_ms(path, verbose=False):
    z = np.load(path); f = z["f"].astype(np.float32); ts = z["ts"]
    sd = f.std(axis=0); half = f.shape[1] // 2
    sig = []
    for sl in (slice(0, half), slice(half, None)):
        m = sd[sl] > 3
        if m.sum() < 20: return None
        s = f[:, sl][:, m].mean(axis=1); sig.append((s - s.mean()) / (s.std() + 1e-9))
    g = np.arange(ts[0], ts[-1], 0.001)  # 1ms 격자
    a, b = (np.interp(g, ts, s) for s in sig)
    lags = np.arange(-200, 201)
    n = len(g) - 400
    c = np.array([np.dot(a[200:200 + n], b[200 + L:200 + L + n]) / n for L in lags])
    i = int(c.argmax())
    if verbose: print("peak corr", round(float(c[i]), 3), "sig range", [round(float(np.ptp(s)), 2) for s in sig])
    return float(lags[i]), float(c[i])
if __name__ == "__main__":
    print(lag_ms(sys.argv[1], True))
```

## 서버에 바꾼 것과 되돌리기

| 바꾼 것 | 되돌리기 |
|---|---|
| `~/wolf-spike/` 폴더(설정, 캡처, 규칙 파일 사본) | `docker run --rm -v ~/wolf-spike:/w alpine rm -rf /w/etc /w/client/cache` 뒤 `rm -rf ~/wolf-spike` (컨테이너가 root 로 만든 파일이 있음) |
| 컨테이너 `wolf-spike-wolf-1` (멈춤) | `docker compose -p wolf-spike down` |
| 컨테이너 `wolf-spike-client-client-1` (멈춤)과 이미지 | `docker compose -p wolf-spike-client down --rmi local` |
| 이미지 `ghcr.io/games-on-whales/wolf:stable`, `debian:bookworm-slim` | `docker rmi ghcr.io/games-on-whales/wolf:stable` |
| udev 규칙 | 넣지 않음. `/etc` 는 바꾸지 않았습니다 |

넣고 싶을 때(오너가 실행):

```sh
sudo install -m 644 ~/wolf-spike/85-wolf.rules /etc/udev/rules.d/85-wolf.rules && sudo udevadm control --reload-rules && sudo udevadm trigger --sysname-match=uinput --sysname-match=uhid
# 되돌리기
sudo rm /etc/udev/rules.d/85-wolf.rules && sudo udevadm control --reload-rules && sudo udevadm trigger --sysname-match=uinput --sysname-match=uhid
```

규칙 파일 sha256: `52567af7cce1feb6a6625938b804e0def2c1fee6f70db69f36c366f7cdf8151c`

## 다음 단계에 반영할 것

- 브리지는 Wolf 앱 컨테이너가 아니라 별도 컨테이너로 두고 `/dev/input` 을 읽습니다. 장치는 이름 `Wolf … (virtual) pad` 로 찾습니다.
- 정식 배포에서는 Wolf 를 호스트 `/dev` 전체 바인드 없이 돌릴 수 있는지, 브리지를 privileged 없이 `input` 그룹만으로 돌릴 수 있는지 확인합니다.
- 진동은 nxbt `lh`(저/고)를 FF strong/weak 로 옮기고, 멈춤을 직접 보냅니다.
- 모션을 쓰려면 Wolf 가 DualSense 패드를 만들게 해야 합니다(`controllers_override` 또는 `motion_controller_override`).
