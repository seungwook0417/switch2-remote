"""입력 브리지: PWA(WebSocket) → nxbt Pro 컨트롤러 또는 조이콘(옆으로 잡기) → Switch 2 (블루투스 직결).
PWA 정적 파일과 mediamtx WHEP 시그널링 프록시도 같은 출처(127.0.0.1:8080)에서 제공한다."""
import asyncio
import json
import math
import os
import subprocess
import time
from pathlib import Path

import aiohttp
from aiohttp import web
import nxbt

WEB = Path(__file__).parent / "web"
FILES = {"": "index.html", "index.html": "index.html", "i18n.js": "i18n.js",
         "keyboard.js": "keyboard.js", "app.js": "app.js", "touch.js": "touch.js",
         "manifest.webmanifest": "manifest.webmanifest", "icon.svg": "icon.svg",
         "icon-180.png": "icon-180.png", "icon-192.png": "icon-192.png", "icon-512.png": "icon-512.png",
         "apple-touch-icon.png": "icon-180.png"}  # iOS 가 메타 태그 없이도 루트에서 찾는 경로
WHEP = "http://127.0.0.1:8889/switch/whep"
BUTTONS = {"A", "B", "X", "Y", "L", "R", "ZL", "ZR", "PLUS", "MINUS", "HOME", "CAPTURE",
           "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"}
HZ = 120            # nxbt 패킷은 1사이클만 유효: Pro 컨트롤러 주기로 계속 다시 넣어야 버튼이 유지됨
STALE_SEC = 0.3     # 이 시간 동안 입력이 없으면 중립으로 (네트워크 끊김 시 버튼 눌린 채 고정 방지)
RETRY_SEC = 45      # 재접속 모드에서 이만큼 끊겨 있으면 재시작해서 다시 시도


def bt_devices(kind):
    out = subprocess.run(["bluetoothctl", "devices", kind],
                         capture_output=True, text=True).stdout
    return [line.split()[1] for line in out.splitlines() if line.startswith("Device ")]


def known_addresses():
    addrs = bt_devices("Paired")
    # Switch 직결은 본딩이 남지 않아 Paired 에 없음: BlueZ 캐시의 이름으로 찾음 (볼륨에 보존됨)
    for f in Path("/var/lib/bluetooth").glob("*/cache/*"):
        if "Name=Nintendo Switch" in f.read_text(errors="ignore") and f.name not in addrs:
            addrs.append(f.name)
    return addrs


# 컨트롤러 종류는 볼륨에 저장. 종류를 바꾸면 Switch 에 새로 등록해야 하므로 다음 시작은 페어링 대기
MODES = {"pro": nxbt.PRO_CONTROLLER, "joycon_l": nxbt.JOYCON_L, "joycon_r": nxbt.JOYCON_R}
CFG = Path("/var/lib/bluetooth/switch2-remote.json")


def load_cfg():
    try:
        cfg = json.loads(CFG.read_text())
        if cfg.get("mode") in MODES:
            return cfg
    except (OSError, ValueError):
        pass
    return {"mode": "pro", "pair": False}


# 화질 프리셋: 공유 볼륨(/config/quality)에 쓰면 encoder/run.sh 가 감지해 ffmpeg 를 재시작
QUALITIES = ("1080p60", "1080p60-low", "720p60", "720p30")
DEFAULT_QUALITY = "1080p60"
QUALITY_FILE = Path("/config/quality")


def read_quality():
    try:
        q = QUALITY_FILE.read_text().strip()
        if q in QUALITIES:
            return q
    except OSError:
        pass
    return DEFAULT_QUALITY


def set_quality(new):
    if not isinstance(new, str) or new not in QUALITIES:
        raise ValueError(new)
    try:
        QUALITY_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = QUALITY_FILE.with_suffix(".tmp")
        tmp.write_text(new + "\n")
        os.replace(tmp, QUALITY_FILE)
        print(f"화질 변경: {new}", flush=True)
    except OSError as e:
        print(f"화질 저장 실패: {e}", flush=True)


cfg = load_cfg()
mode = cfg["mode"]
# PAIR=1 또는 종류를 막 바꾼 경우: 저장된 주소를 무시하고 페어링 대기
# (그립/순서 변경 화면이나 게임의 "컨트롤러 연결" 화면에서 등록됨)
addrs = [] if os.environ.get("PAIR") == "1" or cfg.get("pair") else known_addresses()
nx = nxbt.Nxbt(debug=os.environ.get("NXBT_DEBUG") == "1")  # Switch 와 주고받는 서브커맨드 로그
idx = nx.create_controller(MODES[mode], reconnect_address=addrs or None)
print(f"controller {idx} ({mode}): {'reconnect ' + ','.join(addrs) if addrs else '페어링 대기'}", flush=True)

current = nx.create_input_packet()
last_input = 0.0


def state():
    return nx.state[idx]["state"]


def rumble_amp(hexstr):
    """Switch HD 진동 8바이트(왼4·오른4) → 각 쪽 세기 0..1.
    한 쪽 4바이트: [1] 비트1-7 = 고주파 세기(최대 0xC8), [3] = 0x40 + 저주파 세기(최대 0x72)."""
    b = bytes.fromhex(hexstr)
    side = lambda x: min(1.0, max((x[1] & 0xFE) / 200, (x[3] - 0x40) / 50, 0))
    return [round(side(b[:4]), 2), round(side(b[4:8]), 2)]


assert rumble_amp("0001404000014040") == [0, 0]  # 중립
assert rumble_amp("00c9407200014040") == [1.0, 0]

clients = set()


async def rumble_watch():
    # Switch 는 진동을 수십 Hz 로 보냄: 50Hz 로 읽어 바뀔 때만 모든 클라이언트에 전달
    last = [0, 0]
    while True:
        if state() != "connected":
            amp = [0, 0]  # 끊긴 뒤 마지막 진동이 남지 않게 한 번 멈춤 전송
        else:
            raw = nx.state[idx].get("rumble")
            amp = rumble_amp(raw) if raw else None
        if amp is not None and amp != last:
            last = amp
            msg = json.dumps({"rumble": amp})
            for s in list(clients):
                try:
                    await s.send_str(msg)
                except (ConnectionError, RuntimeError):
                    pass  # 끊기는 중인 소켓: ws_handler 가 정리함
        await asyncio.sleep(0.02)


def clamp(v):
    return max(-100, min(100, int(v)))


# 조이콘 옆으로 잡기: 클라이언트는 화면 기준(오른쪽=A, 위로 밀기=위)으로 보내고, 여기서 실제 조이콘 버튼으로 바꿈.
# Switch 가 옆으로 잡은 조이콘의 버튼·스틱을 회전해서 해석하므로 그 역방향으로 돌려서 보냄.
#   조이콘(R): 레일이 위로 가게 시계 방향 90° → 물리 X 가 오른쪽(A 자리)
#   조이콘(L): 반시계 방향 90° → 물리 ↓ 가 오른쪽(A 자리)
SIDEWAYS = {
    "joycon_r": {"stick": "R_STICK", "rot": lambda x, y: (-y, x), "SL": "JCR_SL", "SR": "JCR_SR",
                 "A": "X", "B": "A", "Y": "B", "X": "Y", "PLUS": "PLUS", "MINUS": "PLUS", "HOME": "HOME"},
    "joycon_l": {"stick": "L_STICK", "rot": lambda x, y: (y, -x), "SL": "JCL_SL", "SR": "JCL_SR",
                 "A": "DPAD_DOWN", "B": "DPAD_LEFT", "Y": "DPAD_UP", "X": "DPAD_RIGHT",
                 "PLUS": "MINUS", "MINUS": "MINUS", "CAPTURE": "CAPTURE"},
}
SHOULDER = {"L": "SL", "ZL": "SL", "R": "SR", "ZR": "SR"}
DPAD_VEC = {"DPAD_UP": (0, 100), "DPAD_DOWN": (0, -100), "DPAD_LEFT": (-100, 0), "DPAD_RIGHT": (100, 0)}


def to_packet(msg, mode="pro"):
    """신뢰 경계: 알 수 없는 키·타입은 ValueError/TypeError 로 버림."""
    p = nx.create_input_packet()
    if not isinstance(msg["b"], (list, tuple)) or len(msg["b"]) > 32:
        raise ValueError("b")
    for b in msg["b"]:
        if b not in BUTTONS | {"LS", "RS"}:
            raise ValueError(b)
    lx, ly = (clamp(v) for v in msg["l"])
    rx, ry = (clamp(v) for v in msg["r"])
    if mode == "pro":
        for b in msg["b"]:
            if b in ("LS", "RS"):
                p[b[0] + "_STICK"]["PRESSED"] = True
            else:
                p[b] = True
        p["L_STICK"]["X_VALUE"], p["L_STICK"]["Y_VALUE"] = lx, ly
        p["R_STICK"]["X_VALUE"], p["R_STICK"]["Y_VALUE"] = rx, ry
        return p
    m = SIDEWAYS[mode]
    dx = dy = 0
    for b in msg["b"]:
        if b in DPAD_VEC:  # 조이콘 하나에는 방향키가 없음: 스틱으로 (대각선 합산)
            vx, vy = DPAD_VEC[b]
            dx += vx
            dy += vy
        elif b in ("LS", "RS"):
            p[m["stick"]]["PRESSED"] = True
        elif b in SHOULDER:
            p[m[SHOULDER[b]]] = True
        elif b in m:  # 없는 버튼(조이콘 L 의 HOME 등)은 버림
            p[m[b]] = True
    if (lx, ly) == (0, 0) and (dx or dy):
        lx, ly = clamp(dx), clamp(dy)
    x, y = m["rot"](lx, ly)
    p[m["stick"]]["X_VALUE"], p[m["stick"]]["Y_VALUE"] = x, y
    return p


def _check():
    t = lambda b, l=(0, 0), mode="joycon_r": to_packet({"b": b, "l": list(l), "r": [0, 0]}, mode)
    assert t(["A"])["X"] and not t(["A"])["A"]
    assert t(["L"])["JCR_SL"] and t(["ZR"])["JCR_SR"]
    r = t(["DPAD_RIGHT"])["R_STICK"]  # 화면 오른쪽 = 시계 방향으로 돌린 조이콘(R)의 물리 위쪽
    assert (r["X_VALUE"], r["Y_VALUE"]) == (0, 100)
    d = t(["DPAD_UP", "DPAD_RIGHT"])["R_STICK"]  # 방향키 대각선: 벡터 합산 후 회전
    assert (d["X_VALUE"], d["Y_VALUE"]) == (-100, 100)
    l = t([], (0, 100), "joycon_l")["L_STICK"]  # 화면 위 = 반시계로 돌린 조이콘(L)의 물리 오른쪽
    assert (l["X_VALUE"], l["Y_VALUE"]) == (100, 0)
    assert t(["A"], mode="joycon_l")["DPAD_DOWN"] and not t(["HOME"], mode="joycon_l")["HOME"]
    assert t(["A"], mode="pro")["A"]


_check()


async def pump():
    global addrs
    neutral = nx.create_input_packet()
    seen = time.monotonic()
    probed = float("-inf")
    while True:
        s = state()
        if s == "crashed":
            print("controller crashed:", nx.state[idx].get("errors"), flush=True)
            os._exit(1)  # Docker restart 로 깨끗하게 다시 시작
        # nxbt 재접속은 시작할 때 한 번뿐: 오래 끊겨 있으면 재시작해서 다시 시도 (페어링 대기 중엔 제외)
        if s == "connected":
            if cfg.get("pair"):
                cfg["pair"] = False  # 새 종류로 등록 끝: 다음 시작부터는 재접속
                CFG.write_text(json.dumps(cfg))
            if not addrs and time.monotonic() - probed > 1:  # 페어링 대기에서 연결되면 이후 끊김 재시작이 돌게 주소 확보
                probed = time.monotonic()
                addrs = await asyncio.to_thread(lambda: known_addresses() or bt_devices("Connected"))
        if s == "connected" or not addrs:
            seen = time.monotonic()
        elif time.monotonic() - seen > RETRY_SEC:
            print(f"{RETRY_SEC}s 동안 연결 안 됨: 재시작해서 재접속 재시도", flush=True)
            os._exit(1)
        if s == "connected":
            fresh = time.monotonic() - last_input < STALE_SEC
            nx.set_controller_input(idx, current if fresh else neutral)
        await asyncio.sleep(1 / HZ)


async def class_guard():
    """페어링 대기 중 어댑터 Class 를 게임패드(0x002508)로 유지.
    nxbt 가 설정한 직후 bluetoothd 가 0 으로 되돌리는 경우가 있어 (nxbt 주석의 경쟁 조건) Switch 가 못 찾음."""
    while not addrs and state() != "connected":
        p = await asyncio.create_subprocess_exec("hciconfig", "hci0", "class", stdout=asyncio.subprocess.PIPE)
        out = (await p.communicate())[0].decode()
        if "0x002508" not in out:
            await (await asyncio.create_subprocess_exec("hciconfig", "hci0", "class", "0x002508")).wait()
            print("페어링 대기: 어댑터 Class 를 게임패드로 다시 설정", flush=True)
        await asyncio.sleep(2)


def _reject_const(s):
    raise ValueError(s)


def status_msg():
    return json.dumps({"state": state(), "mode": mode, "quality": read_quality()})


async def ws_handler(req):
    global current, last_input
    sock = web.WebSocketResponse(heartbeat=5, max_msg_size=4096)
    await sock.prepare(req)

    async def report():
        while not sock.closed:
            await sock.send_str(status_msg())
            await asyncio.sleep(1)

    reporter = asyncio.create_task(report())
    clients.add(sock)
    try:
        async for m in sock:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            try:
                data = json.loads(m.data, parse_constant=_reject_const)
                if not isinstance(data, dict):
                    continue
                if "ping" in data:
                    v = data["ping"]
                    # 입력 RTT 측정: 유한 숫자만 회신 (bool 은 int 하위 타입이라 제외)
                    if not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and not sock.closed:
                        await sock.send_str(json.dumps({"pong": v}))
                    continue
                if "pair" in data:
                    if data["pair"] is True:
                        request_pair()
                    continue
                if "mode" in data:
                    switch_mode(data["mode"])
                    continue
                if "quality" in data:
                    set_quality(data["quality"])
                    if not sock.closed:
                        await sock.send_str(status_msg())
                    continue
                current = to_packet(data, mode)
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
            last_input = time.monotonic()
    finally:
        clients.discard(sock)
        reporter.cancel()
        current = nx.create_input_packet()
    return sock


def switch_mode(new):
    if new not in MODES:
        raise ValueError(new)
    if new == mode:
        return
    CFG.write_text(json.dumps({"mode": new, "pair": True}))
    print(f"컨트롤러 종류 변경: {mode} → {new}, 페어링 대기로 재시작", flush=True)
    os._exit(0)  # restart: unless-stopped 가 다시 띄움


def request_pair():
    # 현재 컨트롤러 종류를 유지한 채 페어링 대기로 재시작
    CFG.write_text(json.dumps({"mode": mode, "pair": True}))
    print(f"다시 페어링({mode}): 페어링 대기로 재시작", flush=True)
    os._exit(0)  # restart: unless-stopped 가 다시 띄움


async def whep(req):
    async with aiohttp.ClientSession() as s:
        async with s.post(WHEP, data=await req.read(),
                          headers={"Content-Type": "application/sdp"}) as r:
            return web.Response(status=r.status, body=await r.read(),
                                content_type=r.content_type)


async def static(req):
    name = FILES.get(req.match_info["name"])
    if not name:
        raise web.HTTPNotFound()
    return web.FileResponse(WEB / name, headers={"Cache-Control": "no-cache"})


async def start_pump(app):
    app["pump"] = asyncio.create_task(pump())
    app["rumble"] = asyncio.create_task(rumble_watch())
    if not addrs:
        app["class"] = asyncio.create_task(class_guard())


app = web.Application()
app.router.add_get("/ws", ws_handler)
app.router.add_post("/whep", whep)
app.router.add_get("/{name:.*}", static)
app.on_startup.append(start_pump)

if __name__ == "__main__":
    # 기본은 LAN 전체에 공개. tailscale serve 등 앞단 프록시만 쓰려면 HOST=127.0.0.1
    web.run_app(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8080")), print=None)
