"""회선 시험: 떠 있는 서버에 크롬으로 붙어 여러 네트워크를 흉내 내며 영상 · 소리 · 입력 왕복 · 자동 화질 · 복구를 재고 표로 냄.
손으로 돌리는 시험이라 이름이 test_ 로 시작하지 않음(CI 의 pytest tests 에 들어가지 않음). 크롬과 playwright 가 있어야 함.

  python tests/net_profiles.py http://<서버 LAN 주소>:8080/ https://<서버 테일넷 이름>/ [--only busy,slow] [--web nxbt/web] [--json 결과.json]

- 주소마다 모든 회선을 재고, 화면은 동시에 3개까지만 붙임. 토큰 · 링크는 주소에 ?k= 로
- 보기만 함: 페이지가 서버로 보내는 것 가운데 ping · dc_offer · net 만 나가고 버튼 · 스틱 · 자리 · 설정은 막음
- 인코더가 화질 하나만 내보내는 서버(x264 · LADDER=off)에서는 나쁜 회선이 다른 사람의 화질도 낮춤 (자동 화질이 켜져 있을 때)
- 영상과 입력은 연 주소로만 오감: 집 안에서 테일넷 주소로 열면 크롬이 더 가까운 LAN 길을 골라 테일넷 시험이 안 됨
- --web: 서버에 배포하지 않은 웹 파일로 시험 (고치기 전후 비교)

크롬 DevTools 의 네트워크 조작(크롬 159 에서 잼): 지연 · 손실 · 끊김은 영상과 DataChannel(UDP)의 양방향에 걸림. 걸리지 않는 것:
- 지터: 항목이 없어 지연을 0.1초마다 바꿔 만듦
- 받는 쪽 대기열 길이: 속도를 제한하면 넘친 만큼 버리지 않고 지연이 끝없이 쌓임 → 속도 제한이 있는 회선의 UDP 는 Relay 로
- WebSocket 의 지연 · 손실, TCP 연결 맺기, 조작을 켜기 전에 만든 연결"""
import argparse
import asyncio
import ctypes
import ipaddress
import json
from pathlib import Path
import random
import socket
import statistics
import sys
from urllib.parse import urlsplit

from playwright.async_api import Error, async_playwright

LTE = dict(rtt=70, jitter=20, loss=0.5, type="cellular4g")
# 이름: (한국어, 영어, [(초, 조건), …]). rtt(왕복) · jitter(한 방향에 더해지는 지연의 최댓값) ms, loss 는 방향마다 %, down · up 은 Mbps
LINES = {
    "wired": ("유선", "Wired", [(60, {})]),
    "wifi": ("나쁜 와이파이", "Poor Wi-Fi", [(75, dict(rtt=10, jitter=40, loss=2, type="wifi")), (75, dict(type="wifi"))]),
    "5g": ("집 밖 5G", "5G away from home", [(60, dict(rtt=40, jitter=10, loss=0.2, type="cellular4g"))]),
    "lte": ("LTE", "LTE", [(60, LTE)]),
    "narrow": ("좁은 회선(8Mbps)", "Narrow line (8 Mbps)", [(90, dict(rtt=40, jitter=10, loss=0.2, down=8, up=4))]),
    "busy": ("붐비는 LTE", "Crowded LTE", [(90, dict(rtt=100, jitter=30, loss=3, down=3, up=1, type="cellular4g")), (75, LTE)]),
    "far": ("먼 곳 · 테일넷 중계", "Far away or relayed", [(60, dict(rtt=200, jitter=10, loss=0.2))]),
    "slow": ("아주 느림", "Very slow", [(90, dict(rtt=100, jitter=10, down=1, up=0.5))]),
    "drop": ("10초 끊김", "10 s outage", [(20, LTE), (10, dict(offline=True)), (35, LTE)]),
    "switch": ("회선 바뀜", "Network change", [(20, dict(rtt=10, type="wifi")), (3, dict(offline=True)), (35, LTE)]),
}
FREEZE_MS = 200  # 새 화면이 이만큼 안 나오면 멈춤으로 셈
QUEUE_SEC = 0.5  # Relay 의 대기열: 이만큼 밀리면 새로 온 패킷을 버림

PAGE = """(() => {
  const OK = ['ping', 'dc_offer', 'net'];
  window.__m = { frames: 0, first: null, last: null, gaps: [], pongs: [], toasts: [], nets: [], samples: [], blocked: {} };
  const M = window.__m;
  for (const proto of [WebSocket.prototype, RTCDataChannel.prototype]) {
    const send = proto.send;
    proto.send = function (d) {
      let keys = ['?'], net;
      try { net = JSON.parse(d).net; keys = Object.keys(JSON.parse(d)); } catch {}
      if (net) M.nets.push([performance.now(), net.loss, net.rtt]);
      if (keys.every((k) => OK.includes(k))) return send.call(this, d);
      M.blocked[keys[0]] = (M.blocked[keys[0]] ?? 0) + 1;
    };
  }
  navigator.getGamepads = () => [];
  const set = RTCPeerConnection.prototype.setRemoteDescription;
  RTCPeerConnection.prototype.setRemoteDescription = async function (d) { return set.call(this, { type: d.type, sdp: await window.__route(d.sdp) }); };
  try { localStorage.setItem('autoFullscreen', '0'); localStorage.setItem('stats', '1'); } catch {}
  async function sample() {
    const s = { t: performance.now(), frames: M.frames, pc: pc?.connectionState ?? 'none', q: qualityNow, net: netInfo?.type, buf: jbufMs(), warn: !netWarnEl.hidden, you: youId, role,
      input: isDcOpen() ? 'DataChannel' : ws?.readyState === 1 ? 'WebSocket' : '-' };
    M.samples.push(s);
    const rep = pc?.getStats ? await pc.getStats().catch(() => null) : null;
    let pair = null;
    rep?.forEach((r) => {
      if (r.type === 'transport') pair = rep.get(r.selectedCandidatePairId);
      if (r.type !== 'inbound-rtp') return;
      if (r.kind === 'video') Object.assign(s, { ssrc: r.ssrc, h: r.frameHeight, bytes: r.bytesReceived, got: r.packetsReceived, lost: r.packetsLost, nack: r.nackCount, jitter: r.jitter * 1000, frozen: r.totalFreezesDuration });
      else Object.assign(s, { heard: r.totalSamplesReceived, hole: r.concealedSamples });
    });
    if (pair) Object.assign(s, { rtt: pair.currentRoundTripTime * 1000, to: rep.get(pair.remoteCandidateId)?.address });
  }
  document.addEventListener('DOMContentLoaded', () => {
    const v = document.getElementById('video'), toast = document.getElementById('slotToast');
    let shown = 0; // 콜백은 한 번에 한 장만 알려 주므로 그사이 보인 장수까지 셈 (다시 연결하면 0부터)
    const onFrame = (now, meta) => {
      v.requestVideoFrameCallback(onFrame);
      if (meta.rtpTimestamp === undefined) return; // 연결을 끊는 순간 크롬이 내보내는 빈 화면
      if (M.first === null) M.first = now; else if (now - M.last > %d) M.gaps.push([M.last, now]);
      M.last = now; M.frames += meta.presentedFrames > shown ? meta.presentedFrames - shown : 1; shown = meta.presentedFrames;
    };
    v.requestVideoFrameCallback(onFrame);
    new MutationObserver(() => { if (toast.textContent) M.toasts.push([performance.now(), toast.textContent]); }).observe(toast, { childList: true });
    const pong = handlePong;
    window.handlePong = (m) => { if (typeof m?.pong === 'number') M.pongs.push([performance.now(), performance.now() - m.pong]); return pong(m); };
    setInterval(sample, 1000);
  });
})();""" % FREEZE_MS


class Relay:
    """브라우저와 서버 사이의 UDP 를 이 PC 안에서 받아 넘기며 방향마다 속도 · 유한한 대기열 · 지연 · 지터 · 손실을 걸음."""

    def __init__(self, ip):
        self.ip, self.cond, self.loop = ip, {}, asyncio.get_running_loop()
        self.ports, self.socks, self.state = {}, [], {"down": [0, 0, 0, 0], "up": [0, 0, 0, 0]}  # 방향마다 [회선이 비는 때, 마지막 도착, 지금 지터, 지터를 바꿀 때]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((ip, 9))
            self.local = s.getsockname()[0]

    def carry(self, way, data, send):
        c, st, now = self.cond, self.state[way], self.loop.time()
        if random.random() * 100 < c.get("loss", 0):
            return
        if c.get(way):
            start = max(now, st[0])
            if start - now > QUEUE_SEC:
                return
            st[0] = start + (len(data) + 28) * 8 / (c[way] * 1e6)  # 28: IP · UDP 머리
        else:
            st[0] = now
        if now >= st[3]:
            st[2], st[3] = random.uniform(0, c.get("jitter", 0)), now + 0.1
        st[1] = max(st[1], st[0] + (c.get("rtt", 0) / 2 + st[2]) / 1000)  # 순서는 지킴
        self.loop.call_at(st[1], lambda: self.socks and send(data))  # 닫은 뒤에 남은 것은 버림

    async def open(self, port):
        """서버의 port 로 가는 이 PC 의 주소. 브라우저 쪽 소켓마다 서버 쪽 소켓을 하나씩 둠(서버가 어디로 답할지 알게)."""
        if port in self.ports:
            return self.ports[port]
        relay, ups = self, {}

        class Up(asyncio.DatagramProtocol):
            def __init__(self, addr):
                self.addr = addr

            def datagram_received(self, data, _):
                relay.carry("down", data, lambda d: down.sendto(d, self.addr))

        class Down(asyncio.DatagramProtocol):
            def datagram_received(self, data, addr):
                if addr[0] != relay.local:  # 이 PC 에서 온 것만
                    return
                if addr not in ups:
                    ups[addr] = None  # 준비되기 전의 패킷은 버림: ICE 가 다시 보냄
                    asyncio.ensure_future(relay.up(ups, addr, port, Up))
                elif ups[addr]:
                    relay.carry("up", data, ups[addr].sendto)

        down, _ = await self.loop.create_datagram_endpoint(Down, local_addr=(self.local, 0))
        self.socks.append(down)
        self.ports[port] = down.get_extra_info("sockname")[:2]
        return self.ports[port]

    async def up(self, ups, addr, port, proto):
        ups[addr], _ = await self.loop.create_datagram_endpoint(lambda: proto(addr), remote_addr=(self.ip, port))
        self.socks.append(ups[addr])

    def close(self):
        for s in self.socks:
            s.close()
        self.socks.clear()


async def measure(browser, url, key, web, warm=False):
    """회선 하나를 재서 원자료를 돌려줌. warm: 첫 화면만 보고 끝냄."""
    phases = [(0, {})] if warm else LINES[key][2]
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    ip = await asyncio.to_thread(socket.gethostbyname, urlsplit(url).hostname)  # 여기서 멈추면 다른 회선의 Relay 도 멈춤
    relay = Relay(ip) if any("down" in c for _, c in phases) else None
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = await ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    cdp = await ctx.new_cdp_session(page)
    cond = {}

    async def route(sdp):
        lines = []
        for line in sdp.splitlines():
            if line.startswith("a=candidate:"):
                f = line.split()
                if f[4] != ip:
                    continue
                if relay:
                    f[4:6] = map(str, await relay.open(int(f[5])))
                line = " ".join(f)
            lines.append(line)
        return "\r\n".join(lines) + "\r\n"

    async def apply(c):
        cond.clear()
        cond.update(c)
        if relay:
            relay.cond = c
        await cdp.send("Network.overrideNetworkState", {"offline": bool(c.get("offline")), "latency": 0, "downloadThroughput": 125e6, "uploadThroughput": 125e6,
                                                        "connectionType": c.get("type", "ethernet")})  # 속도가 -1 이면 회선 종류가 페이지에 전해지지 않음(크롬 159)
        await shape()

    async def shape():
        c = cond
        rate = {"downloadThroughput": c.get("down", 1000) * 125000, "uploadThroughput": c.get("up", 1000) * 125000, "offline": bool(c.get("offline"))}
        rules = [{"urlPattern": origin + "/*", "latency": c.get("rtt", 0), **rate}]  # HTTP 의 지연은 요청마다 한 번
        if not relay:  # 주소 없는 규칙이 UDP 에도 걸림. 지연은 방향마다. 연결을 만들 때 규칙이 있어야 하므로 좋은 회선에서도 켜 둠
            rules.append({"urlPattern": "", "latency": c.get("rtt", 0) / 2 + random.uniform(0, c.get("jitter", 0)), "packetLoss": c.get("loss", 0), **rate})
        await cdp.send("Network.emulateNetworkConditionsByRule", {"matchedNetworkConditions": rules})

    async def jitter():
        while True:
            await asyncio.sleep(0.1)
            if cond.get("jitter") and not relay:
                await shape()

    await page.expose_function("__route", route)
    await ctx.add_init_script(PAGE)
    if web:
        local, wire = lambda u: Path(web) / (urlsplit(u).path.strip("/") or "index.html"), asyncio.Lock()

        async def serve(r):  # 서버에서 받을 때만큼 걸리게 함
            f = local(r.request.url)
            await asyncio.sleep(cond.get("rtt", 0) / 1000)
            async with wire:
                await asyncio.sleep(f.stat().st_size * 8 / (cond.get("down", 1000) * 1e6))
            await r.fulfill(path=f)
        await page.route(lambda u: u.startswith(origin) and local(u).is_file(), serve)
    if key != "wired":
        await apply(phases[0][1])
    wobble = asyncio.create_task(jitter())
    try:
        await page.goto(url, wait_until="commit")
        await page.click("#start", timeout=60000)
        close = "document.querySelectorAll('dialog[open]').forEach((d) => d.close())"  # 자리 고르기 창이 열려 있으면 화질 안내가 뜨지 않음
        try:
            await page.wait_for_function("window.__m.first !== null", timeout=8000)
        except Exception:
            print(f"{key}: 8초 안에 첫 화면이 나오지 않아 그대로 잼", file=sys.stderr)
        marks = []
        for i, (sec, c) in enumerate(phases):
            if i:
                await apply(c)
            marks.append(await page.evaluate(f"{close}; performance.now()"))
            await asyncio.sleep(sec)
        data = await page.evaluate("({ ...window.__m, end: performance.now() })")
    except Error as e:  # 오류 글에 토큰(?k=)이 붙은 주소가 들어 있음. 출력은 이슈에 붙여 넣기도 하므로 주소부터 잘라 냄
        raise RuntimeError(f"{key}: {str(e).split('http')[0]}") from None
    finally:
        wobble.cancel()
        await ctx.close()
        if relay:
            relay.close()
    to = {s["to"] for s in data["samples"] if s.get("to")}
    assert to <= {ip, relay and relay.local}, "영상이 다른 주소로 흐름"
    for s in data["samples"]:
        s.pop("to", None)  # 주소는 결과에 남기지 않음
    return {**data, "line": key, "marks": [*marks, data["end"]], "errors": errors}


def summary(r):
    """원자료 → 표에 쓸 값. 첫 조건(끊김이 있는 회선은 전체)에서 잰 값과 화질이 바뀐 때."""
    phases, marks, ss = LINES[r["line"]][2], r["marks"], r["samples"]
    outage = next((i for i, (_, c) in enumerate(phases) if c.get("offline")), None)
    a, b = marks[0], marks[1] if outage is None else marks[-1]
    med = lambda xs, n=0: round(statistics.median(xs), n) if xs else None  # noqa: E731
    gaps = [[0, r["first"] or r["end"]], *r["gaps"]] + ([[r["last"], r["end"]]] if r["last"] and r["end"] - r["last"] > FREEZE_MS else [])

    def span(x, y):
        """x ~ y 사이의 초당 프레임 · Mbps · 손실(다시 받은 것 포함) · 소리 끊김. 연결이 바뀐 사이는 건너뜀."""
        w = [s for s in ss if x <= s["t"] <= y]
        pairs = [(p, q) for p, q in zip(w, w[1:]) if p.get("ssrc") and p.get("ssrc") == q.get("ssrc") and q["bytes"] >= p["bytes"]]
        d = lambda k: sum((q.get(k) or 0) - (p.get(k) or 0) for p, q in pairs)  # noqa: E731
        sec, bad = (w[-1]["t"] - w[0]["t"]) / 1000 if len(w) > 1 else 0, max(0, d("lost")) + d("nack")
        return {"fps": round((w[-1]["frames"] - w[0]["frames"]) / sec) if sec else 0, "mbps": round(d("bytes") * 8e-6 / sec, 1) if sec else 0,
                "loss": round(100 * bad / max(1, bad + d("got")), 1), "lost": round(100 * max(0, d("lost")) / max(1, d("lost") + d("got")), 1),
                "hole": round(100 * d("hole") / max(1, d("heard")), 1)}

    whole, froze = span(a, b), [(max(x, a), min(y, b)) for x, y in gaps if y > a and x < b]
    seen, moves = next((s["q"] for s in ss if s["q"]), None), []
    for s in ss:
        if s["q"] and s["q"] != seen:
            i = max(i for i, m in enumerate(marks[:-1]) if s["t"] >= m) if s["t"] >= marks[0] else 0
            moves.append((i, round((s["t"] - marks[i]) / 1000), seen, s["q"]))
            seen = s["q"]
    at = lambda t: next((s["q"] for s in reversed(ss) if s["t"] <= t and s["q"]), None)  # noqa: E731
    out = {"line": r["line"], "first": round(r["first"] / 1000, 1) if r["first"] else None, "q": [at(a) or seen, at(b)],
           "head": span(a, a + 15000), "tail": span(b - 15000, b), "whole": whole,
           "freezes": len(froze), "frozen": round(sum(y - x for x, y in froze) / 1000, 1),
           "rtt": med([s["rtt"] for s in ss if a <= s["t"] < b and s.get("rtt")]), "jitter": med([s["jitter"] for s in ss if a <= s["t"] < b and s.get("jitter") is not None]),
           "input": med([v for t, v in r["pongs"] if a <= t < b]), "path": statistics.mode([s["input"] for s in ss if a <= s["t"] < b] or ["-"]),
           "warn": round(100 * statistics.mean([s["warn"] for s in ss if a <= s["t"] < b] or [0])), "moves": moves, "toasts": [t for _, t in r["toasts"]],
           "restarted": any(q["you"] and p["you"] and q["you"] < p["you"] for p, q in zip(ss, ss[1:])), "errors": r["errors"], "blocked": r["blocked"]}
    if outage is not None:
        back = marks[outage + 1]
        out["video_back"] = next((round((y - back) / 1000, 1) for x, y in r["gaps"] if x < back < y), 0) if (r["last"] or 0) > back else "-"
        out["input_back"] = next((round((t - back) / 1000, 1) for t, _ in r["pongs"] if t > back), "-")
    return out


def table(rows, lang):
    ko = lang == "ko"
    head = ("회선 | 주소 | 첫 화면 | 화질 | 초당 프레임 | 멈춤 | 비트레이트 | 왕복 · 지터 | 손실 | 소리 끊김 | 입력 왕복 | 자동 화질 · 복구" if ko else
            "Line | Address | First picture | Quality | Frames per second | Freezes | Bitrate | RTT · jitter | Loss | Audio gaps | Input round trip | Auto quality and recovery").split(" | ")
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    pair = lambda x, y: f"{x}" if x == y else f"{x} → {y}"  # noqa: E731
    s_ = "초" if ko else " s"
    for r in rows:
        ev = [f"{'회복 ' if ko else 'recovery '}+{t}{s_} {new}" if i else f"+{t}{s_} {new}" for i, t, _, new in r["moves"]]
        if "video_back" in r:
            ev += [f"영상 {r['video_back']}초 · 입력 {r['input_back']}초 뒤 돌아옴" if ko else f"video back after {r['video_back']} s, input after {r['input_back']} s"]
        h, t = r["head"], r["tail"]
        out.append("| " + " | ".join([LINES[r["line"]][0 if ko else 1], "테일넷" if ko and r["via"] == "tailnet" else r["via"], f"{r['first']}{s_}" if r["first"] else "-", pair(*r["q"]), pair(h["fps"], t["fps"]), f"{r['freezes']}{'번' if ko else '×'} · {r['frozen']}{s_}",
                                      f"{pair(h['mbps'], t['mbps'])} Mbps", f"{r['rtt']:.0f} · {r['jitter']:.0f} ms" if None not in (r["rtt"], r["jitter"]) else "-", f"{r['whole']['loss']}%", f"{r['whole']['hole']}%",
                                      f"{r['input']:.0f} ms ({r['path']})" if r["input"] is not None else "-", ", ".join(ev) or "-"]) + " |")
    return "\n".join(out)


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="+", metavar="주소")
    ap.add_argument("--only", help="잴 회선: " + ",".join(LINES))
    ap.add_argument("--web", help="이 폴더의 웹 파일로 바꿔 시험")
    ap.add_argument("--json", help="원자료와 요약을 이 파일에 씀 (주소는 넣지 않음)")
    args = ap.parse_args()
    keys = args.only.split(",") if args.only else list(LINES)
    if sys.platform == "win32":
        ctypes.windll.winmm.timeBeginPeriod(1)  # Relay 의 타이머를 1ms 단위로 (기본은 약 16ms)
    gate = asyncio.Semaphore(3)

    async with async_playwright() as p:
        # NetInfoDownlinkMax: 안드로이드처럼 navigator.connection.type 을 알려 줌 (페이지가 이동통신이면 수신 버퍼를 40ms 로 둠)
        flags = ["--enable-blink-features=NetInfoDownlinkMax"]
        if args.web:  # 바꿔 끼운 페이지에는 서버 주소가 없어 크롬이 사설 주소로 가는 요청을 막음
            flags.append("--disable-features=LocalNetworkAccessChecks")

        async def one(url, key):
            via = "tailnet" if ipaddress.ip_address(socket.gethostbyname(urlsplit(url).hostname)) in ipaddress.ip_network("100.64.0.0/10") else "LAN"
            async with gate:
                browser = await p.chromium.launch(channel="chrome", args=flags)  # 회선마다 따로: 끊김 조작은 같은 브라우저의 다른 화면에도 번짐
                await measure(browser, url, key, args.web, warm=True)  # 막 띄운 크롬은 회선과 무관하게 첫 화면이 늦음
                for _ in range(3):
                    r = await measure(browser, url, key, args.web)
                    s = {**summary(r), "via": via}
                    if not s["restarted"]:
                        break
                    print(f"{key}: 재는 동안 서버가 다시 시작됨, 다시 잼", file=sys.stderr)
                await browser.close()
            print(json.dumps(s, ensure_ascii=False), file=sys.stderr, flush=True)
            return s, {**r, "via": via}

        got = await asyncio.gather(*(one(u, k) for u in args.urls for k in keys))
    rows = [s for s, _ in got]
    if args.json:
        Path(args.json).write_text(json.dumps({"rows": rows, "raw": [r for _, r in got]}, ensure_ascii=False), encoding="utf-8")
    print(table(rows, "ko"), table(rows, "en"), sep="\n\n")


if __name__ == "__main__":
    asyncio.run(main())
