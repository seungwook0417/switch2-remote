"""입력 브리지: PWA(WebSocket) → nxbt Pro 컨트롤러 → Switch 2 (블루투스 직결).
PWA 정적 파일과 mediamtx WHEP 시그널링 프록시도 같은 출처(127.0.0.1:8080)에서 제공한다."""
import asyncio
import json
import os
import subprocess
import time
from pathlib import Path

import aiohttp
from aiohttp import web
import nxbt

WEB = Path(__file__).parent / "web"
FILES = {"": "index.html", "index.html": "index.html", "app.js": "app.js", "touch.js": "touch.js",
         "manifest.webmanifest": "manifest.webmanifest", "icon.svg": "icon.svg",
         "icon-180.png": "icon-180.png", "icon-192.png": "icon-192.png", "icon-512.png": "icon-512.png",
         "apple-touch-icon.png": "icon-180.png"}  # iOS 가 메타 태그 없이도 루트에서 찾는 경로
WHEP = "http://127.0.0.1:8889/switch/whep"
BUTTONS = {"A", "B", "X", "Y", "L", "R", "ZL", "ZR", "PLUS", "MINUS", "HOME", "CAPTURE",
           "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"}
HZ = 120            # nxbt 패킷은 1사이클만 유효: Pro 컨트롤러 주기로 계속 다시 넣어야 버튼이 유지됨
STALE_SEC = 0.3     # 이 시간 동안 입력이 없으면 중립으로 (네트워크 끊김 시 버튼 눌린 채 고정 방지)
RETRY_SEC = 45      # 재접속 모드에서 이만큼 끊겨 있으면 재시작해서 다시 시도


def known_addresses():
    out = subprocess.run(["bluetoothctl", "devices", "Paired"],
                         capture_output=True, text=True).stdout
    addrs = [line.split()[1] for line in out.splitlines() if line.startswith("Device ")]
    # Switch 직결은 본딩이 남지 않아 Paired 에 없음: BlueZ 캐시의 이름으로 찾음 (볼륨에 보존됨)
    for f in Path("/var/lib/bluetooth").glob("*/cache/*"):
        if "Name=Nintendo Switch" in f.read_text(errors="ignore") and f.name not in addrs:
            addrs.append(f.name)
    return addrs


# PAIR=1: 저장된 주소를 무시하고 페어링 대기 (Switch 가 등록을 지웠을 때, 그립 화면과 함께)
addrs = [] if os.environ.get("PAIR") == "1" else known_addresses()
nx = nxbt.Nxbt(debug=os.environ.get("NXBT_DEBUG") == "1")  # Switch 와 주고받는 서브커맨드 로그
# 알려진 Switch 가 있으면 재접속, 없으면 그립/순서 변경 화면에서의 페어링을 기다림
idx = nx.create_controller(nxbt.PRO_CONTROLLER, reconnect_address=addrs or None)
print(f"controller {idx}: {'reconnect ' + ','.join(addrs) if addrs else '페어링 대기'}", flush=True)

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
    last = None
    while True:
        raw = nx.state[idx].get("rumble")
        amp = rumble_amp(raw) if raw else None
        if amp and amp != last:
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


def to_packet(msg):
    """신뢰 경계: 알 수 없는 키·타입은 ValueError/TypeError 로 버림."""
    p = nx.create_input_packet()
    for b in msg["b"]:
        if b == "LS":
            p["L_STICK"]["PRESSED"] = True
        elif b == "RS":
            p["R_STICK"]["PRESSED"] = True
        elif b in BUTTONS:
            p[b] = True
        else:
            raise ValueError(b)
    for key, stick in (("l", "L_STICK"), ("r", "R_STICK")):
        x, y = msg[key]
        p[stick]["X_VALUE"], p[stick]["Y_VALUE"] = clamp(x), clamp(y)
    return p


async def pump():
    neutral = nx.create_input_packet()
    seen = time.monotonic()
    while True:
        s = state()
        if s == "crashed":
            print("controller crashed:", nx.state[idx].get("errors"), flush=True)
            os._exit(1)  # Docker restart 로 깨끗하게 다시 시작
        # nxbt 재접속은 시작할 때 한 번뿐: 오래 끊겨 있으면 재시작해서 다시 시도 (페어링 대기 중엔 제외)
        if s == "connected" or not addrs:
            seen = time.monotonic()
        elif time.monotonic() - seen > RETRY_SEC:
            print(f"{RETRY_SEC}s 동안 연결 안 됨: 재시작해서 재접속 재시도", flush=True)
            os._exit(1)
        if s == "connected":
            fresh = time.monotonic() - last_input < STALE_SEC
            nx.set_controller_input(idx, current if fresh else neutral)
        await asyncio.sleep(1 / HZ)


async def ws_handler(req):
    global current, last_input
    sock = web.WebSocketResponse(heartbeat=5)
    await sock.prepare(req)

    async def report():
        while not sock.closed:
            await sock.send_str(json.dumps({"state": state()}))
            await asyncio.sleep(1)

    reporter = asyncio.create_task(report())
    clients.add(sock)
    try:
        async for m in sock:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            try:
                current = to_packet(json.loads(m.data))
            except (ValueError, TypeError, KeyError):
                continue
            last_input = time.monotonic()
    finally:
        clients.discard(sock)
        reporter.cancel()
        current = nx.create_input_packet()
    return sock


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


app = web.Application()
app.router.add_get("/ws", ws_handler)
app.router.add_post("/whep", whep)
app.router.add_get("/{name:.*}", static)
app.on_startup.append(start_pump)

if __name__ == "__main__":
    # 기본은 LAN 전체에 공개. tailscale serve 등 앞단 프록시만 쓰려면 HOST=127.0.0.1
    web.run_app(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8080")), print=None)
