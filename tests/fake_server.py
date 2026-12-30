"""실제 server.py 를 가짜 nxbt(어댑터 여러 개)로 띄움: 여러 브라우저가 한 서버에 붙는 시험(test_web_multi.py)용.
사용: python fake_server.py <포트> <설정 폴더>   (자리 수는 SLOTS, 토큰은 TOKEN)
시험용 주소: /__t/rumble?s=1&v=0.5 (그 자리의 진동을 보냄), /__t/sent (자리별 마지막으로 스위치에 보낸 입력),
/__t/log (켜진 뒤로 스위치에서 눌린 버튼: [자리, 버튼] 을 누른 순서대로), /__t/state?s=1&v=connecting (그 자리의 스위치 연결 상태),
/__t/down?sec=1 (자동 화질을 지금 인코더 상태로 새로 시작하고, 나쁨을 이만큼만 기다리고 내림), /__t/example (API 문서의 예제 페이지)"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import test_slots  # noqa: E402 (가짜 nxbt 를 끼우고 server.py 를 읽음)

server, web = test_slots.server, test_slots.server.web


async def static(req, orig=server.static):
    name = req.match_info["name"]
    if name == "__t/rumble":
        v = float(req.query.get("v", "0.5"))
        server.dispatch_rumble(server.slots[int(req.query["s"])], [v, v, v, v], force=True)
        return web.Response(text="ok")
    if name == "__t/state":
        server.nx.state[server.slots[int(req.query["s"])].idx]["state"] = req.query["v"]
        return web.Response(text="ok")
    if name == "__t/sent":
        last = {}
        for idx, pkt in server.nx.sent:
            last[idx] = pkt
        return web.Response(text=json.dumps([last.get(s.idx) for s in server.slots]))
    if name == "__t/log":
        seat, held, out = {s.idx: i for i, s in enumerate(server.slots)}, {}, []
        for idx, pkt in list(server.nx.sent):
            down = {b for b, v in pkt.items() if v is True} | {k[0] + "S" for k in ("L_STICK", "R_STICK") if pkt[k]["PRESSED"]}
            out += [[seat.get(idx), b] for b in sorted(down - held.get(idx, set()))]
            held[idx] = down
        return web.Response(text=json.dumps(out))
    if name == "__t/down":
        server.AUTOQ_DOWN_SEC = float(req.query["sec"])
        server.autoq_reset()
        return web.Response(text="ok")
    if name == "__t/example":
        return web.FileResponse(Path(__file__).parent.parent / "docs/_src/api-example.html")
    return await orig(req)


if __name__ == "__main__":
    port, cfg = int(sys.argv[1]), Path(sys.argv[2])
    for name in dir(server):  # /config 아래 파일은 시험 폴더로
        v = getattr(server, name)
        if isinstance(v, Path) and v.parts[1:2] == ("config",):
            setattr(server, name, cfg / v.name)
    server.CFG = cfg / server.CFG.name  # 자리별 종류도: 이 PC 에 남아 있는 파일을 읽지 않게
    server.static = static
    n = int(os.environ.get("SLOTS", "3"))
    server.init(nx_inst=test_slots.FakeNxbt(adapters=[f"/org/bluez/hci{i}" for i in range(n)]))
    web.run_app(server.make_app(), host="127.0.0.1", port=port, print=None)
