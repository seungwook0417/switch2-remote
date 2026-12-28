"""웹 UI 브라우저 검사 (Playwright Chromium). playwright 가 없으면 건너뜀.
서버 없이 nxbt/web 정적 파일만 띄우고, 필요한 검사는 WebSocket·RTCPeerConnection 을 가짜로 바꿔 전송 경로를 본다."""
import functools
import http.server
import json
from pathlib import Path
import re
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parent.parent / "nxbt" / "web"

INIT = """
try { localStorage.setItem('autoFullscreen', '0'); } catch {}
window.__wl = 0;
try { Object.defineProperty(navigator, 'wakeLock', { configurable: true,
  value: { request: async () => { window.__wl++; return { release() {} }; } } }); } catch {}
"""
# 열리자마자 OPEN 이 되고 보낸 것만 기록하는 가짜 전송로
FAKE_NET = """
window.__sent = []; window.__wsCount = 0;
class FakeWS { constructor() { window.__wsCount++; this.readyState = 1; setTimeout(() => this.onopen && this.onopen(), 0); }
  send(d) { window.__sent.push(['ws', d]); } close() { this.readyState = 3; } }
FakeWS.OPEN = 1; window.WebSocket = FakeWS;
class FakePC { constructor() { this.iceGatheringState = 'complete'; this.connectionState = 'new';
    this.signalingState = 'have-local-offer'; this.localDescription = { type: 'offer', sdp: 'v=0' }; }
  addTransceiver() {} async createOffer() { return {}; } async setLocalDescription() {} async setRemoteDescription() {}
  createDataChannel() { return { readyState: 'open', send(d) { window.__sent.push(['dc', d]); }, close() {} }; }
  close() {} async getStats() { return new Map(); } }
window.RTCPeerConnection = FakePC;
"""


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):  # /whep: 영상 서버 없음
        self.send_response(502)
        self.end_headers()


@pytest.fixture(scope="module")
def base():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Handler, directory=str(WEB)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _open(browser, url, init=INIT, **ctx_kw):
    ctx = browser.new_context(**ctx_kw)
    ctx.add_init_script(init)
    page = ctx.new_page()
    page.goto(url)
    page.click("#start")
    return ctx, page


def test_button_press_also_goes_over_ws(browser, base):
    """짧은 탭: 누름 패킷이 DC(UDP, 재전송 없음)뿐 아니라 WS 로도 같은 seq 로 나가야 함."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 1280, "height": 720})
    page.wait_for_timeout(300)
    page.evaluate("window.__sent.length = 0")
    page.keyboard.down("Enter")
    page.wait_for_timeout(40)
    page.keyboard.up("Enter")
    page.wait_for_timeout(60)
    sent = [(via, json.loads(d)) for via, d in page.evaluate("window.__sent")]
    press = {via: m["seq"] for via, m in sent if m.get("b") == ["A"]}
    release = {via for via, m in sent if m.get("b") == []}
    ctx.close()
    assert set(press) == {"dc", "ws"} and press["dc"] == press["ws"]
    assert release == {"dc", "ws"}


SET_HIDDEN = """(h) => {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => h });
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => (h ? 'hidden' : 'visible') });
  document.dispatchEvent(new Event('visibilitychange'));
}"""


def test_wake_lock_requested_again_after_return(browser, base):
    """앱 전환 뒤 돌아오면 화면 꺼짐 방지를 다시 요청해야 함 (숨겨질 때 브라우저가 해제)."""
    ctx, page = _open(browser, base, viewport={"width": 844, "height": 390}, has_touch=True, is_mobile=True)
    page.wait_for_timeout(200)
    assert page.evaluate("window.__wl") == 1
    page.evaluate(SET_HIDDEN, True)
    page.evaluate(SET_HIDDEN, False)
    page.wait_for_timeout(100)
    count = page.evaluate("window.__wl")
    ctx.close()
    assert count == 2


def test_silent_websocket_is_replaced(browser, base):
    """서버가 4초 넘게 아무것도 보내지 않는 WebSocket 은 버리고 새로 연결해야 함."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 1280, "height": 720})
    page.wait_for_timeout(2500)
    early = page.evaluate("window.__wsCount")
    page.wait_for_timeout(4500)
    late = page.evaluate("window.__wsCount")
    ctx.close()
    assert early == 1 and late == 2


SEAT_BAR = """() => {
  const v = document.getElementById('video').getBoundingClientRect();
  let w = v.width, h = v.width * 9 / 16; if (h > v.height) { h = v.height; w = h * 16 / 9; }
  const c = { l: v.left + (v.width - w) / 2, t: v.top + (v.height - h) / 2 }; c.r = c.l + w; c.b = c.t + h;
  const e = document.getElementById('seatBar'), b = e.getBoundingClientRect(), cs = getComputedStyle(e);
  return { overlap: Math.max(0, Math.min(b.right, c.r) - Math.max(b.left, c.l)) * Math.max(0, Math.min(b.bottom, c.b) - Math.max(b.top, c.t)),
           opacity: Number(cs.opacity), pointerEvents: cs.pointerEvents };
}"""


def _seat_bar(browser, base, width, height, touch, wait_ms):
    ctx, page = _open(browser, base + "?demoSlots=3", viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch)
    page.wait_for_timeout(200)
    page.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
    page.wait_for_timeout(wait_ms)
    out = page.evaluate(SEAT_BAR)
    ctx.close()
    return out


def test_seat_bar_below_video_in_portrait(browser, base):
    """세로 + 화면 컨트롤러: 자리 전환 바는 영상과 겹치지 않고 계속 누를 수 있어야 함."""
    bar = _seat_bar(browser, base, 390, 844, True, 3600)
    assert bar["overlap"] == 0 and bar["opacity"] > 0 and bar["pointerEvents"] != "none"


def test_seat_bar_hides_over_video_when_idle(browser, base):
    """영상이 화면을 채우는 모양: 플레이 중 3초 뒤 사라지고 탭도 받지 않아야 함."""
    for width, height, touch in ((844, 390, True), (1280, 720, False), (800, 721, True)):
        bar = _seat_bar(browser, base, width, height, touch, 3600)
        assert bar["opacity"] == 0 and bar["pointerEvents"] == "none", (width, height, bar)


def test_token_from_address_is_stored_and_sent(browser, base):
    """주소의 ?k= 를 저장하고 주소 표시줄에서 지운 뒤 /ws·/whep 에 붙여야 함. 저장한 값은 ?k= 없이 열어도 쓰임.
    /ws 에는 이 브라우저가 만든 임의의 값(d)도 붙음: 다시 열어도 같아야 서버가 낮춘 화질을 이어 감."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 720})
    ctx.add_init_script(INIT)
    page = ctx.new_page()
    devices = []
    for url in (base + "?k=a%20b&demoSlots=0", base):
        wss, posts = [], []
        page.on("websocket", lambda ws: wss.append(ws.url))
        page.on("request", lambda rq: posts.append(rq.url) if rq.method == "POST" else None)
        page.goto(url)
        page.wait_for_timeout(1500)
        assert "k=" not in page.url
        assert posts and posts[0].endswith("/whep?k=a%20b")
        devices.append(re.search(r"/ws\?k=a%20b&d=([0-9a-f]{16})$", wss[0])[1])
    ctx.close()
    assert devices[0] == devices[1]


def test_ice_servers_come_from_checked_endpoint(browser, base):
    """영상·입력 연결 둘 다 /ice(토큰을 붙여 요청)에서 받은 목록을 씀. 목록이 없으면(기본) 빈 목록 = 호스트 후보만."""
    turn = [{"urls": "turn:turn.example.org:3478", "username": "u", "credential": "p"}]
    record = FAKE_NET + """window.__cfgs = [];
window.RTCPeerConnection = class extends FakePC { constructor(cfg) { super(); window.__cfgs.push(cfg); } };"""
    for served, url in ((turn, base + "?k=tok"), (None, base)):
        ctx = browser.new_context(viewport={"width": 1280, "height": 720})
        ctx.add_init_script(INIT + record)
        page = ctx.new_page()
        asked = []
        page.on("request", lambda rq: asked.append(rq.url) if "/ice" in rq.url else None)
        if served:
            page.route("**/ice*", lambda route: route.fulfill(json=served))
        page.goto(url)
        page.wait_for_timeout(1500)
        cfgs = page.evaluate("window.__cfgs")
        ctx.close()
        assert asked and asked[0].endswith("/ice?k=tok" if served else "/ice")
        assert len(cfgs) >= 2 and all(c == {"iceServers": served or []} for c in cfgs)


def test_controller_only_mode_never_opens_video(browser, base):
    """컨트롤러 전용: 시작·앱 복귀·재연결 감시(restartVideo)가 불려도 /whep 요청이 없어야 함. 끄면 다시 연결."""
    ctx = browser.new_context(viewport={"width": 844, "height": 390}, has_touch=True, is_mobile=True)
    ctx.add_init_script(INIT + "try { localStorage.setItem('videoOff', '1'); } catch {}")
    page = ctx.new_page()
    posts = []
    page.on("request", lambda rq: posts.append(rq.url) if rq.method == "POST" else None)
    page.goto(base)
    page.click("#start")
    page.evaluate(SET_HIDDEN, True)
    page.evaluate(SET_HIDDEN, False)
    page.evaluate("restartVideo(0)")
    page.wait_for_timeout(2500)
    assert posts == [] and page.evaluate("pc") is None
    page.evaluate("document.getElementById('videoOffOpt').click()")
    page.wait_for_timeout(1500)
    ctx.close()
    assert posts


def test_network_warning_hidden_until_bad(browser, base):
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 1280, "height": 720})
    assert page.evaluate("document.getElementById('netWarn').hidden")
    page.evaluate("inputRtt = 300; checkNet()")
    page.wait_for_timeout(100)
    shown = not page.evaluate("document.getElementById('netWarn').hidden")
    page.evaluate("inputRtt = 12; checkNet()")
    page.wait_for_timeout(100)
    hidden_again = page.evaluate("document.getElementById('netWarn').hidden")
    ctx.close()
    assert shown and hidden_again


# 가짜 영상 연결: 통계(window.__stats)를 돌려주고 다시 붙기 요청(retry) 횟수를 셈
FAKE_VIDEO = """() => { clearTimeout(videoRetryTimer); window.__retried = 0; window.__stats = (lost, received, nacks = 0) => new Map([
    ['v', { type: 'inbound-rtp', kind: 'video', packetsLost: lost, packetsReceived: received, nackCount: nacks }],
    ['c', { type: 'candidate-pair', state: 'succeeded', nominated: true, currentRoundTripTime: 0.04 }]]);
  window.__cur = window.__stats(0, 0);
  pc = { connectionState: 'connected', getStats: async () => window.__cur, retry() { window.__retried++; }, close() {} }; }"""
# 5초 검사를 이어서 함: 구간마다 1000개 가운데 잃은 수를 받아, 검사마다 [서버로 보고한 손실, "네트워크 불안정" 표시] 를 돌려줌
CHECKS = """async (losts) => { const out = []; let { packetsReceived: got, nackCount: nacks } = window.__cur.get('v');
  for (const lost of losts) { window.__sent.length = 0; window.__cur = window.__stats(0, got += 1000 - lost, nacks += lost); await checkNet();
    out.push([window.__sent.map(([, d]) => JSON.parse(d).net?.loss).find(Number.isFinite) ?? null, !netWarnEl.hidden]); } return out; }"""
STATUS = "(m) => ws.onmessage({ data: JSON.stringify({ slots: [{ state: 'connected', mode: 'pro', users: 0, pairing: false, claimed: { claimers: 0, you: false } }], ...m }) })"


def test_auto_quality_report_notice_and_switch(browser, base):
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 1280, "height": 720}, locale="en-US")
    page.wait_for_timeout(300)
    page.evaluate(FAKE_VIDEO)
    toast = "document.getElementById('slotToast').textContent"
    hint = "document.getElementById('autoqHint').textContent"

    # 손실·왕복 시간을 서버로 보고: 기준이 되는 첫 검사에서는 보내지 않음
    page.evaluate("async () => { window.__sent.length = 0; await checkNet(); window.__cur = window.__stats(50, 950); await checkNet(); }")
    nets = [json.loads(d)["net"] for _, d in page.evaluate("window.__sent") if "net" in json.loads(d)]
    assert nets == [{"loss": 0.05, "rtt": 40}]
    # 다시 받아 메운 손실은 packetsLost 에 남지 않으므로 다시 보내 달라고 한 횟수로 셈.
    # 최근 두 구간(10초)을 % 단위로 봄: 1.7% 는 기준(2%) 언저리에서 오르내리지 않게 나쁨, 한 구간만 튄 2.4% 는 화질 올림이 미뤄지지 않게 좋음
    page.evaluate(FAKE_VIDEO)
    assert page.evaluate(CHECKS, [17, 17, 3, 24, 0]) == [[None, False], [0.02, True], [0.01, False], [0.01, False], [0.01, False]]
    # 예전에 3% 를 잃은 연결도 지금 잃지 않으면 좋음. 탭을 숨겼다 돌아오면 그때부터 다시 세고, 화질 전환이 실패해 예전 연결로 돌아오면 이어서 셈
    page.evaluate("window.__cur = window.__stats(0, 97000, 3000)")
    page.evaluate(SET_HIDDEN, True)
    page.evaluate("checkNet()")
    page.evaluate(SET_HIDDEN, False)
    assert page.evaluate(CHECKS, [0, 0, 0]) == [[None, False], [0, False], [0, False]]
    page.evaluate("async () => { const old = pc; pc = { connectionState: 'connecting' }; await checkNet(); pc = old; }")
    assert page.evaluate(CHECKS, [0, 0, 0]) == [[0, False], [0, False], [0, False]]

    # 처음 받은 상태는 알리지 않음. 자동으로 내려가면 새 스트림에 다시 붙고 짧게 알리며, 설정에 지금 화질을 보임
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "1080p60", "autoq": "on"})
    assert page.evaluate(toast) == "" and page.evaluate("window.__retried") == 0
    assert page.evaluate("autoqOpt.checked") and page.evaluate(hint) == ""  # 안내는 화질이 내려가 있는 동안만
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "1080p60-low", "autoq": "on"})
    assert page.evaluate(toast) == "Auto quality: 1080p 60fps · 6Mbps" and page.evaluate("window.__retried") == 1
    assert "1080p 60fps · 6Mbps" in page.evaluate(hint) and page.evaluate("qualitySel.value") == "1080p60"

    # 누군가 프리셋을 직접 고른 변경은 다시 붙기만 하고 알리지 않음
    page.evaluate("hideSlotToast()")
    page.evaluate(STATUS, {"quality": "720p60", "qualityNow": "720p60", "autoq": "on"})
    assert page.evaluate(toast) == "" and page.evaluate("window.__retried") == 2
    assert page.evaluate("qualitySel.value") == "720p60" and page.evaluate(hint) == ""

    # 스위치를 끄면 서버로 보내고, 서버 값이 다른 기기에서 바뀌면 스위치에 반영
    page.click("#settingsBtn")
    page.evaluate("window.__sent.length = 0")
    page.click("label[for=autoqOpt]")
    assert [json.loads(d) for _, d in page.evaluate("window.__sent")] == [{"autoq": "off"}]
    page.evaluate(STATUS, {"quality": "720p60", "qualityNow": "720p60", "autoq": "on"})
    assert page.evaluate("autoqOpt.checked")
    ctx.close()


# 손실과 수신 버퍼 시험: 5초 검사를 직접 이어서 함. 단계마다 [다시 보내 달라고 한 횟수, 왕복 ms, 나머지] 만큼 통계와 시계를 늘림 (영상은 초당 패킷 1000개, 60장)
# 나머지: twice = 두 번 받은 수(순서만 바뀌었는데 다시 보내 달라고 함), spike = 이번 검사에서만 전송 카운터가 앞선 수, rough = 화면 간격의 편차 ms, sec = 앞 검사 뒤로 지난 초
NEW_VIDEO = """() => { clearTimeout(videoRetryTimer); const n = window.__n = { got: 0, asked: 0, twice: 0, spike: 0, rtt: 0, frames: 0, gaps: 0, gaps2: 0 };
  pc = { connectionState: 'connected', retry() {}, close() {}, getStats: async () => new Map([
    ['v', { type: 'inbound-rtp', kind: 'video', packetsLost: 0, packetsReceived: n.got, nackCount: n.asked, framesDecoded: n.frames, totalInterFrameDelay: n.gaps, totalSquaredInterFrameDelay: n.gaps2 }],
    ['a', { type: 'inbound-rtp', kind: 'audio', packetsReceived: n.got / 10 }], ['s', { type: 'remote-outbound-rtp', kind: 'video', reportsSent: n.got / 100 }],
    ['c', { type: 'candidate-pair', state: 'succeeded', nominated: true, currentRoundTripTime: n.rtt / 1000 }],
    ['t', { type: 'transport', packetsReceived: 2 + n.got + n.got / 10 + n.got / 100 + n.twice + n.spike }]]) };
  videoReceiver = { jitterBufferTarget: null }; applyJbuf(); }"""
LINE = """async (steps) => { const out = [];
  for (const [asked, rtt, { twice = 0, spike = 0, rough = 20, sec = 5 } = {}] of steps) { const n = window.__n; window.__later += 1000 * sec; window.__sent.length = 0;
    n.got += 1000 * sec; n.asked += asked; n.twice += twice; n.spike = spike; n.rtt = rtt; n.frames += 60 * sec; n.gaps += sec; n.gaps2 += 60 * sec * ((1 / 60) ** 2 + (rough / 1000) ** 2);
    await checkNet();
    const net = window.__sent.map((x) => JSON.parse(x[1]).net).find(Boolean); out.push([videoReceiver.jitterBufferTarget, net?.loss, netWarnEl.hidden]); }
  return out; }"""
# 5초 검사는 직접 부르고, 1초마다 도는 멈춤 감시는 끔 (그림이 없는 가짜 영상이라 3초 뒤 검사를 한 번 더 부름)
BY_HAND = """window.setInterval = ((real) => (f, ms) => [1000, 5000].includes(ms) ? 0 : real(f, ms))(window.setInterval);
window.__later = 0; performance.now = ((real) => () => real.call(performance) + window.__later)(performance.now);"""


def test_real_loss_is_reported_when_other_packets_arrive_twice(browser, base):
    ctx, page = _open(browser, base, INIT + FAKE_NET + BY_HAND, viewport={"width": 1280, "height": 720})
    page.wait_for_timeout(300)
    page.evaluate(NEW_VIDEO)
    # 요청 한 번으로 패킷 8개를 다시 보내 달라고 할 수 있음: 5초에 요청 160번 가운데 20번이 순서만 바뀐 8개씩이라 160개가 두 번 와도, 손실(3%)과 불안정 표시는 그대로
    assert page.evaluate(LINE, [[160, 60, {"twice": 160}]] * 3) == [[20, None, True], [20, 0.03, False], [20, 0.03, False]]
    ctx.close()


def test_receive_buffer_follows_the_round_trip_only_while_packets_are_lost(browser, base):
    ctx, page = _open(browser, base, INIT + FAKE_NET + BY_HAND, viewport={"width": 1280, "height": 720})
    page.wait_for_timeout(300)

    def targets(*steps):
        return [x[0] for x in page.evaluate(LINE, list(steps))]

    page.evaluate(NEW_VIDEO)
    lossy, quiet, smooth, reordered = [50, 60], [0, 60], {"rough": 5}, {"twice": 400}
    # 화면이 고르지 않아도 그대로인 회선: 유선, 손실이 있어도 가까운 회선(다시 와도 버퍼 안), 손실 없이 먼 회선, 손실이 드문 회선(먼 곳에서는 잃은 패킷 하나를 두 번 요청), 순서만 바뀌는 회선 둘(요청마다 하나씩, 열 개씩)
    for line in ([0, 5], [100, 18], [0, 210], [10, 50], [8, 210], [400, 60, reordered], [15, 60, {"twice": 150}]):
        assert targets(*[line] * 4) == [20] * 4, line
    # 와이파이가 잠깐 튄 때
    assert targets([100, 15], [100, 150], [100, 15], [100, 15]) == [20] * 4
    # 전송 카운터가 한 번 앞서 읽힌 때: 손실 없는 먼 회선, 순서만 바뀌는 회선(화면은 고름)
    for line in ([0, 210, {}], [400, 60, {**reordered, **smooth}]):
        assert targets(line, [*line[:2], {**line[2], "spike": 60}], *[line] * 4) == [20] * 6, line
    # 잃어도 화면이 고르면 그대로. 검사가 한동안 멈췄다 이어진 때(탭을 잠깐 가림 등)는 잰 시간으로 나눔
    assert targets(*[[50, 60, smooth]] * 4, *[[0, 60, smooth]] * 2) == [20] * 6
    assert targets([5, 60], [5, 60], [40, 60, {"sec": 40}], [5, 60], [0, 5]) == [20] * 5
    # 잃은 패킷이 버퍼보다 늦게 다시 오면 왕복 시간만큼 늘림. 멀어도 120ms 까지
    assert targets([50, 60], [50, 60], [50, 45], [50, 90], [50, 90], [50, 400], [50, 400]) == [20, 80, 80, 80, 110, 110, 120]
    # 화질이 바뀌어 새로 연결해도 이어짐
    page.evaluate(NEW_VIDEO)
    assert page.evaluate("videoReceiver.jitterBufferTarget") == 120 and targets(quiet) == [120]
    # 25초마다 잃는 회선에서 늘렸다 줄였다 하지 않음. 잃지 않은 검사가 6번 이어지면 되돌림 (최근 10초를 보므로 첫 번에는 앞의 손실이 아직 보임)
    assert targets(*([quiet] * 4 + [lossy]) * 3) == [120] * 5 + [80] * 10
    assert targets(*[quiet] * 8) == [80] * 6 + [20] * 2
    # 늘린 뒤에는 화면이 고르고 손실이 절반으로 줄어도 그대로(오르내리지 않게), 순서만 바뀌면 되돌림
    assert targets(lossy, lossy, *[[8, 60, smooth]] * 9) == [80] * 11
    assert targets(*[[400, 60, reordered]] * 8) == [80] * 5 + [20] * 3
    # 통계를 한 번 못 얻으면 그 검사는 건너뜀
    targets(quiet, quiet)
    page.evaluate("() => { const stats = pc.getStats; pc.getStats = async () => { pc.getStats = stats; throw 0; }; }")
    assert page.evaluate(LINE, [[10, 60]] * 3) == [[20, None, True], [20, 0, True], [20, 0, True]]
    # 두 번 받은 수를 셀 수 없는 브라우저(파이어폭스는 보고 수를 모름): 요청을 모두 손실로
    page.evaluate("() => { const stats = pc.getStats; pc.getStats = async () => { const m = await stats(); delete m.get('s').reportsSent; return m; }; }")
    assert targets(*[[25, 60]] * 3)[-1] == 80
    # 직접 고른 값은 늘리지 않음
    page.evaluate(NEW_VIDEO)
    page.evaluate("jbufPref = '40'; applyJbuf()")
    assert targets(*[lossy] * 3) == [40] * 3
    page.evaluate("jbufPref = 'auto'; applyJbuf()")
    assert page.evaluate("videoReceiver.jitterBufferTarget") == 80
    page.evaluate("Object.defineProperty(netInfo, 'type', { value: 'cellular' })")
    assert page.evaluate("jbufMs()") == 100  # 이동통신은 40ms 에서 시작
    # 처음부터 다시 연결하면(망이 바뀜 등) 새로 잼. 그 순간 재고 있던 예전 연결의 값도 쓰지 않음
    assert page.evaluate("async () => { window.__n.asked += 100; const last = checkNet(); restartVideo(5000); await last; return jbufMs(); }") == 40
    page.evaluate(NEW_VIDEO)
    assert targets(lossy, lossy) == [40, 100]  # 첫 검사는 재기만 하고 둘째부터 늘림
    ctx.close()


# 설정: 홈에는 자주 쓰는 것과 묶음 목록만, 나머지는 묶음별 화면. 화면 밖으로 넘치거나 가로 스크롤이 생기면 안 됨
SETTINGS_FIT = """() => { const d = document.getElementById('settingsDlg'), r = d.getBoundingClientRect();
  return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && d.scrollWidth <= d.clientWidth; }"""
VISIBLE = "(id) => document.getElementById(id).checkVisibility()"


@pytest.mark.parametrize("size", [(844, 390), (390, 844), (882, 344), (829, 690)])  # 폰 가로·세로, 폴드 접힘 가로·펼침
def test_settings_home_and_pages(browser, base, size):
    ctx, page = _open(browser, base + "?demoSlots=3", viewport={"width": size[0], "height": size[1]}, has_touch=True, is_mobile=True, locale="ko-KR")
    page.wait_for_timeout(200)
    page.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
    page.click("#settingsBtn")
    title = page.locator("#settingsTitle")
    assert title.inner_text() == "설정" and page.evaluate(SETTINGS_FIT)
    for cid in ("qualitySel", "autoqOpt", "videoOffOpt", "langSel"):  # 홈에서 바로
        assert page.evaluate(VISIBLE, cid)
    assert not page.evaluate(VISIBLE, "settingsBack") and not page.evaluate(VISIBLE, "jbufSel")
    rows = page.locator("#settingsHome [data-page]:not([hidden])")  # 링크 공유 줄은 서버가 목록을 줄 때만 보임
    for i in range(rows.count()):  # 묶음마다: 들어가면 그 묶음만 보이고 제목이 바뀌며, 뒤로 누르면 홈
        name = rows.nth(i).locator("span").first.inner_text()
        rows.nth(i).click()
        assert title.inner_text() == name and page.locator("#settingsDlg .page.on").count() == 1
        assert page.evaluate(SETTINGS_FIT) and not page.evaluate(VISIBLE, "qualitySel")
        page.click("#settingsBack")
        assert title.inner_text() == "설정"
    page.click('[data-page="pageVideo"]')
    assert page.evaluate(VISIBLE, "jbufSel")
    page.keyboard.press("Escape")  # 뒤로 한 단계 = 홈, 한 번 더 = 닫힘
    assert page.evaluate("settingsDlg.open") and page.evaluate(VISIBLE, "qualitySel")
    page.keyboard.press("Escape")
    assert not page.evaluate("settingsDlg.open")
    page.click("#settingsBtn")  # 묶음 화면에서 닫아도 다음엔 홈부터, 슬라이더 하위 화면도 그대로
    page.click('[data-page="pageControls"]')
    page.click("#deadzoneBtn")
    assert page.evaluate("deadzoneDlg.open")
    page.click("#deadzoneBack")
    page.click("#settingsClose")
    page.click("#settingsBtn")
    assert page.evaluate(VISIBLE, "qualitySel")
    page.click('[data-page="pageControls"]')
    page.click("#tpLayoutBtn")
    assert page.evaluate("document.getElementById('tpLayoutDlg').open")
    ctx.close()


def test_settings_title_follows_language(browser, base):
    ctx, page = _open(browser, base, viewport={"width": 844, "height": 390}, has_touch=True, is_mobile=True, locale="ko-KR")
    page.click("#settingsBtn")
    page.select_option("#langSel", "en")
    title = page.locator("#settingsTitle").inner_text()
    page.click('[data-page="pageVideo"]')
    sub = page.locator("#settingsTitle").inner_text()
    ctx.close()
    assert title == "Settings" and sub == "Video & sound"


def test_every_i18n_key_in_page_exists(browser, base):
    ctx, page = _open(browser, base, viewport={"width": 844, "height": 390})
    missing = page.evaluate("""(() => { const keys = [...document.querySelectorAll('[data-i18n], [data-i18n-aria]')]
      .flatMap((e) => [e.dataset.i18n, e.dataset.i18nAria]).filter(Boolean);
      return ['ko', 'en'].flatMap((l) => { i18n.setLang(l); return keys.filter((k) => !i18n.has(k) || t(k) === k).map((k) => l + ':' + k); }); })()""")
    ctx.close()
    assert missing == []


SUMS = "Object.fromEntries([...document.querySelectorAll('#pageControls [data-sum]')].map((e) => [e.dataset.sum, e.textContent]))"


def test_settings_rows_show_current_values(browser, base):
    """항목 줄 오른쪽 값: 처음 값, 바꾸면 바로, 언어를 바꿔도 따라감. 좁은 화면에서는 줄 밖으로 넘치지 않음."""
    ctx, page = _open(browser, base + "?demoSlots=3", viewport={"width": 882, "height": 344}, has_touch=True, is_mobile=True, locale="ko-KR")
    page.wait_for_timeout(200)
    page.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
    page.click("#settingsBtn")
    page.click('[data-page="pageControls"]')
    first = page.evaluate(SUMS)
    page.click('[data-page="pageKeyboard"]')
    page.click("label[for=kbdOpt]")
    page.click("#settingsBack")
    changed = page.evaluate(SUMS)
    page.click("#settingsBack")
    page.select_option("#langSel", "en")
    page.click('[data-page="pageControls"]')
    en = page.evaluate(SUMS)
    page.evaluate("document.querySelector('[data-sum=kbdOpt]').textContent = 'x'.repeat(200)")
    fits = page.evaluate("""[...document.querySelectorAll('#pageControls .nav-row')].every((r) => r.scrollWidth <= r.clientWidth
      && r.getBoundingClientRect().height < 60)""") and page.evaluate(SETTINGS_FIT)
    ctx.close()
    assert first == {"motionOpt": "꺼짐", "kbdOpt": "켜짐"}
    assert changed["kbdOpt"] == "꺼짐"
    assert en["kbdOpt"] == "Off" and en["motionOpt"] == "Off"
    assert fits


def test_every_toggle_is_a_switch(browser, base):
    """켜기/끄기 칸은 모두 스위치(체크박스 의미 유지 + role=switch), 키보드로 바꾸면 저장까지."""
    ctx, page = _open(browser, base, viewport={"width": 844, "height": 390})
    roles = page.evaluate("[...document.querySelectorAll('#settingsDlg input[type=checkbox]')].map((e) => e.hasAttribute('switch') && e.role === 'switch')")
    page.click("#settingsBtn")
    page.keyboard.press("Tab")  # 닫기 → 화질 → 자동 화질 → 영상 끄고 패드만
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    ring = page.evaluate("document.activeElement === videoOffOpt && videoOffOpt.matches(':focus-visible') && getComputedStyle(videoOffOpt).outlineStyle !== 'none' && videoOffOpt.offsetWidth >= 40")
    page.keyboard.press("Space")
    on = page.evaluate("videoOffOpt.checked")
    ctx.close()
    assert len(roles) == 12 and all(roles) and ring and on


DIAG_OK = {
    "version": "9.9.9", "token": False, "ice": "turn", "autoq": {"on": True, "quality": "1080p60", "picked": "1080p60"},
    "capture": {"devices": ["ShadowCast 3 Pro"], "format": "nv12"},
    "bluetooth": {"adapters": 2, "blocked": False},
    "slots": [{"state": "connected", "mode": "pro", "pairing": False}, {"state": "connecting", "mode": "joycon_l", "pairing": True}],
    "encoder": {"running": True, "fps": 59.9, "preset": "1080p60", "lowlat": "on", "backend": "x264"},
    "stream": {"api": True, "ready": True, "codecs": ["H264", "Opus"], "kbps": 9800, "viewers": 1},
    "input": {"udp": True, "dc": 1, "clients": 1},
}
DIAG_ROWS = "[...document.querySelectorAll('#diagList .diag-row')].map((li) => [li.dataset.key, li.dataset.level, li.children[2].textContent])"


def _open_diag(browser, url, data, init=INIT + FAKE_NET):
    ctx = browser.new_context(viewport={"width": 844, "height": 390}, locale="ko-KR")
    ctx.add_init_script(init)
    page = ctx.new_page()
    asked = []
    page.route("**/diag*", lambda route: (asked.append(route.request.url), route.fulfill(json=data) if data else route.fulfill(status=502)))
    page.goto(url)
    page.click("#start")
    page.click("#settingsBtn")
    page.wait_for_function("diagSum.textContent !== ''")  # 홈의 진단 줄에 요약이 먼저 보임
    return ctx, page, asked


def test_diagnostics_screen_rows_and_hints(browser, base):
    """진단 화면: 줄마다 정상/주의/문제와 값, 문제·주의 줄에만 해결 힌트와 문서 링크. 서버가 없으면 그 사실을 한 줄로."""
    ctx, page, asked = _open_diag(browser, base + "?k=tok3n", DIAG_OK)
    home_sum = page.inner_text("#diagSum"), page.evaluate("diagSum.classList.contains('bad')")
    page.click('[data-page="pageDiag"]')
    rows = {k: (level, val) for k, level, val in page.evaluate(DIAG_ROWS)}
    marks = page.evaluate("[...document.querySelectorAll('#diagList .diag-mark')].map((e) => e.textContent)")
    hints = page.evaluate("Object.fromEntries([...document.querySelectorAll('#diagList .diag-hint')].map((p) => [p.parentElement.dataset.key, p.querySelector('a').href]))")
    fits = page.evaluate(SETTINGS_FIT)
    ctx.close()
    assert asked and all(u.endswith("/diag?k=tok3n") for u in asked)
    assert home_sum == ("주의 2", False)  # 가장 심한 것 하나만. 노란색은 문제일 때만
    assert rows["capture"] == ("ok", "ShadowCast 3 Pro · nv12 · 59.9 fps")
    assert rows["bluetooth"] == ("ok", "2개")
    assert rows["slot0"] == ("ok", "연결됨 · Pro") and rows["slot1"] == ("warn", "페어링 대기 · 조이콘 L")
    assert rows["encoder"] == ("ok", "H264 + Opus · 1080p60 · x264 · 59.9 fps · 9.8 Mbps")
    assert rows["stream"] == ("ok", "송출 중 · 시청자 1")
    assert rows["input"] == ("ok", "UDP DataChannel")
    assert rows["access"] == ("warn", "HTTP · 토큰 없음") and rows["version"] == ("ok", "9.9.9")
    assert rows["ice"] == ("ok", "TURN") and rows["autoq"] == ("ok", "켜짐")
    assert set(marks) == {"정상", "주의"} and fits
    assert set(hints) == {"slot1", "access"} and all(h.endswith("/docs/troubleshooting.ko.md") for h in hints.values())

    broken = {**DIAG_OK, "ice": None, "autoq": {"on": True, "quality": "720p60", "picked": "1080p60"}, "capture": {"devices": [], "format": None}, "bluetooth": {"adapters": 0, "blocked": False},
              "encoder": {"running": False, "fps": None, "preset": None, "lowlat": None}, "stream": {"api": False}}
    ctx, page, _ = _open_diag(browser, base, broken)
    assert page.inner_text("#diagSum") == "문제 3" and page.evaluate("diagSum.classList.contains('bad')")
    page.click('[data-page="pageDiag"]')
    levels = {k: level for k, level, _ in page.evaluate(DIAG_ROWS)}
    no_ice = page.evaluate("document.querySelector('[data-key=ice] .diag-val').textContent")
    ctx.close()
    assert no_ice == "설정 안 함" and levels["autoq"] == "warn"
    assert [levels[k] for k in ("capture", "bluetooth", "encoder", "stream")] == ["bad", "bad", "bad", "warn"]

    # 기기마다 따로 조절하는 중(levels): 단계별 기기 수. 낮춘 기기가 있을 때만 주의. 좁은 화면에서도 "단계 N대" 중간에서는 줄이 안 끊김
    for on, counts, row in ((True, {"1080p60": 2, "1080p60-low": 1}, ["autoq", "warn", "켜짐 · 1080p60\u00a02대 · 1080p60\u2011low\u00a01대"]),
                            (True, {"1080p60": 3}, ["autoq", "ok", "켜짐 · 1080p60\u00a03대"]), (False, {"1080p60": 3}, ["autoq", "ok", "꺼짐"])):
        ctx, page, _ = _open_diag(browser, base, {**DIAG_OK, "autoq": {"on": on, "quality": "1080p60", "picked": "1080p60", "levels": counts}})
        page.click('[data-page="pageDiag"]')
        assert row in page.evaluate(DIAG_ROWS)
        ctx.close()

    for data in (None, {"version": "old"}):  # 서버가 없거나 모양이 다른 응답
        ctx, page, _ = _open_diag(browser, base, data)
        page.click('[data-page="pageDiag"]')
        rows = page.evaluate(DIAG_ROWS)
        ctx.close()
    assert rows[0] == ["server", "bad", "응답 없음"] and "capture" not in [r[0] for r in rows]


def test_diagnostics_latency_rows(browser, base):
    """지연 줄: 영상 = 수신 버퍼 + 디코드 + 왕복 절반, 입력 = 왕복 절반. 두 번째부터는 그 사이 구간 평균. 잴 수 없으면 줄이 없음."""
    ctx, page, _ = _open_diag(browser, base, DIAG_OK)
    page.click('[data-page="pageDiag"]')
    page.wait_for_selector("#diagList [data-key=version]")
    none = [k for k, _, _ in page.evaluate(DIAG_ROWS) if k.startswith("lat")]
    page.evaluate("""async () => { clearInterval(diagTimer);
      const st = (jd, jc, dt, fd) => new Map([['v', { type: 'inbound-rtp', kind: 'video', jitterBufferDelay: jd, jitterBufferEmittedCount: jc, totalDecodeTime: dt, framesDecoded: fd }],
        ['c', { type: 'candidate-pair', state: 'succeeded', nominated: true, currentRoundTripTime: 0.028 }]]);
      window.__cur = st(2.0, 100, 0.4, 100);
      pc = { connectionState: 'connected', getStats: async () => window.__cur, close() {} };
      inputRtt = 12.4; await refreshDiag(); window.__first = document.querySelector('[data-key=latVideo] .diag-val').textContent;
      window.__cur = st(2.6, 120, 0.5, 120); await refreshDiag(); }""")
    rows = {k: (level, val.replace(" ", " ")) for k, level, val in page.evaluate(DIAG_ROWS)}  # 줄이 값 중간에서 끊기지 않게 넣은 공백
    first, fits, report, pings = page.evaluate("[window.__first.replace(/\u00a0/g, ' '), (" + SETTINGS_FIT + ")(), diagReportText().replace(/\u00a0/g, ' '), window.__sent.filter(([, d]) => d.includes('ping')).length]")
    ctx.close()
    assert none == [] and pings >= 2 and fits
    assert first == "38 ms (버퍼 20 + 디코드 4 + 전송 14)"  # 처음은 연결 뒤 전체 평균
    assert rows["latVideo"] == ("ok", "49 ms (버퍼 30 + 디코드 5 + 전송 14)")
    assert rows["latInput"] == ("ok", "6 ms")
    assert "영상 지연: 49 ms" in report and "입력 지연 (서버까지): 6 ms" in report


def test_stats_overlay_segment_percentiles(browser, base):
    """구간별 지연: 60초 창의 p50/p95, 브라우저가 주지 않는 값은 "—", 오버레이를 끄면 모은 값도 버림."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 844, "height": 390}, locale="ko-KR")
    pct = page.evaluate("""[percentile([], 50), percentile([7], 95), percentile([4, 1, 3, 2], 50), percentile([4, 1, 3, 2], 95),
      percentile(Array.from({ length: 100 }, (_, i) => 100 - i), 50), percentile(Array.from({ length: 100 }, (_, i) => 100 - i), 95),
      percentile([NaN, 9, undefined, 3], 50)]""")
    off = page.evaluate("segPush('rtt', 5); Object.keys(segSamples).length")  # 꺼져 있으면 모으지 않음
    page.evaluate("""async () => { setStatsEnabled(true, false); clearInterval(statsTimer);
      const st = (n) => new Map([['v', { type: 'inbound-rtp', kind: 'video', timestamp: n * 1000, jitter: 0.002 * n, framesDropped: 3 * n,
          jitterBufferDelay: 0.02 * n * n, jitterBufferEmittedCount: n }],  // totalDecodeTime 없음 (Safari · Firefox 처럼)
        ['c', { type: 'candidate-pair', state: 'succeeded', nominated: true, currentRoundTripTime: 0.01 * n }]]);
      for (let n = 1; n <= 4; n++) { pc = { connectionState: 'connected', getStats: async () => st(n), close() {} }; prevStats && (prevStats.pc = pc); await sampleStats(); }
      segSamples.input = [{ t: performance.now(), v: 8 }, { t: performance.now() - 61000, v: 900 }]; renderStats(); }""")
    lines = page.evaluate("document.getElementById('stats').textContent.split(String.fromCharCode(10))")
    page.click("#settingsBtn")
    page.click('[data-page="pageDiag"]')
    page.wait_for_selector("#diagList [data-key=latSeg]")
    row = page.evaluate("document.querySelector('[data-key=latSeg] .diag-val').textContent")
    cleared = page.evaluate("setStatsEnabled(false, false); [Object.keys(segSamples).length, renderDiag().some((r) => r.key === 'latSeg')]")
    ctx.close()
    assert pct[0] != pct[0] and pct[1:] == [7, 2, 4, 50, 95, 3] and off == 0  # 값이 없으면 NaN
    # 왕복 10~40 ms, 지터 2~8 ms, 버퍼 60 · 100 · 140 ms(구간 평균, 첫 값은 뺌), 디코드는 못 잼, 입력은 60초 넘은 900 ms 를 버림, 드롭 3×3
    assert lines[-2] == "60초 p50/p95 ms · 왕복 20/40 · 지터 4.0/8.0 · 버퍼 100/140 · 디코드 — · 입력 왕복 8.0/8.0 · 드롭 9"
    assert lines[-1] == "캡처 · 인코딩 구간은 포함 안 됨" and row == lines[-2] and cleared == [0, False]


def test_diagnostics_copy_hides_private_values(browser, base):
    """복사한 글에는 주소 · IP · MAC · 토큰이 없어야 함. 클립보드를 못 쓰면(평문 http) 글을 보여 줘 직접 복사하게 함."""
    leaky = {**DIAG_OK, "capture": {"devices": ["Cam 192.0.2.7 aa:bb:cc:dd:ee:ff fd7a:115c:a1e0::1234 tok3n-secret"], "format": "nv12"}}
    clip = "Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (s) => { if (window.__noClip) throw new Error('no'); window.__clip = s; } } });"
    ctx, page, _ = _open_diag(browser, base + "?k=tok3n-secret", leaky, INIT + FAKE_NET + clip)
    page.click('[data-page="pageDiag"]')
    page.click("#diagCopyBtn")
    page.wait_for_function("window.__clip")
    text, msg, shown = page.evaluate("[window.__clip, diagCopyMsg.textContent, !diagText.hidden]")
    page.evaluate("window.__noClip = true")
    page.click("#diagCopyBtn")
    page.wait_for_function("!diagText.hidden")
    manual = page.evaluate("[diagText.value, diagCopyMsg.textContent, document.activeElement === diagText]")
    ctx.close()
    for secret in ("192.0.2.7", "aa:bb:cc:dd:ee:ff", "fd7a", "tok3n-secret", "127.0.0.1"):
        assert secret not in text
    assert "[OK]   캡처 장치: Cam [hidden] [hidden] [hidden] [hidden] · nv12 · 59.9 fps" in text
    assert "[WARN] 접속 방식: HTTP · 토큰 사용" not in text and "[WARN] 접속 방식: HTTP · 토큰 없음" in text
    assert text.startswith("switch2-remote diagnostics\n") and "\nBrowser: Mozilla/" in text
    assert msg.startswith("복사했습니다") and not shown
    assert manual == [text, "자동 복사가 안 됩니다. 아래 글을 길게 눌러 복사하세요.", True]


def test_wake_button_shows_first_when_asleep_and_registers(browser, base):
    """절전(추정)이고 등록돼 있을 때만 스위치 깨우기 버튼이 화면에 보이고, 누르면 요청을 보내며 연결되면 사라짐. 등록은 설정 → 컨트롤러."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 844, "height": 390}, locale="en-US")
    page.wait_for_timeout(300)
    toast = "document.getElementById('slotToast').textContent"
    slot = {"state": "connecting", "mode": "pro", "users": 0, "pairing": False, "claimed": {"claimers": 0, "you": False}}

    def status(reg, asleep, scan=False):
        st = dict(slot, state="connecting" if asleep else "connected")
        page.evaluate(STATUS, {"slots": [st], "state": st["state"], "wake": {"reg": reg, "scan": scan, "asleep": asleep}})

    assert not page.is_visible("#wakeBtn")
    status(False, True)  # 등록 전에는 깨울 수 없으므로 버튼 없음
    assert not page.is_visible("#wakeBtn")
    status(True, True)
    assert page.is_visible("#wakeBtn") and page.text_content("#wakeBtn") == "Wake Switch"
    box = page.locator("#wakeBtn").bounding_box()
    assert abs(box["x"] + box["width"] / 2 - 422) < 2 and box["height"] >= 44, "화면 가운데, 누르기 충분한 크기"
    page.evaluate("window.__sent.length = 0")
    page.click("#wakeBtn")
    assert [json.loads(d) for _, d in page.evaluate("window.__sent")] == [{"wake": True}]
    assert page.is_disabled("#wakeBtn") and page.text_content("#wakeBtn") == "Waking…"
    status(True, False)  # 깨어나 연결됨
    assert not page.is_visible("#wakeBtn") and page.evaluate(toast) == "Switch connected"

    # 서버가 거절하면 이유를 알리고 버튼을 다시 누를 수 있게 함
    status(True, True)
    page.click("#wakeBtn")
    page.evaluate(STATUS, {"wake": "busy"})
    assert page.is_enabled("#wakeBtn") and page.evaluate(toast) == "Try again in a moment"
    page.evaluate("hideSlotToast()")

    # 등록: 설정 → 스위치 연결. 현재 값과 진행 상태를 보임
    status(False, True)
    page.click("#settingsBtn")
    page.click("[data-page=pageSeats]")
    assert page.text_content("#wakeRegVal") == "Not registered"
    page.evaluate("window.__sent.length = 0")
    page.click("#wakeRegBtn")
    assert [json.loads(d) for _, d in page.evaluate("window.__sent")] == [{"wake_reg": True}]
    assert page.is_disabled("#wakeRegBtn") and "Waiting" in page.text_content("#wakeRegHint")
    page.evaluate(STATUS, {"wake_reg": "ok"})
    status(True, True)
    assert page.text_content("#wakeRegVal") == "Registered" and page.is_enabled("#wakeRegBtn")
    assert page.text_content("#wakeRegHint").startswith("Registered.")
    assert page.evaluate(SETTINGS_FIT)
    ctx.close()


@pytest.mark.parametrize("size", [(390, 844), (844, 390)])
def test_wake_help_opens_and_closes_by_click_and_keyboard(browser, base, size):
    """설정 → 스위치 연결의 ! 버튼이 깨우기 등록 방법(그림 · 단계)을 열고 닫음. 키보드로도 되고, 닫으면 초점이 ! 버튼으로 돌아오며 등록은 시작하지 않음."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": size[0], "height": size[1]}, locale="en-US")
    page.wait_for_timeout(300)
    page.click("#settingsBtn")
    page.click("[data-page=pageSeats]")
    assert page.get_attribute("#wakeHelpBtn", "aria-label") == "How to register Switch Wake"
    box = page.locator("#wakeHelpBtn").bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44
    assert page.evaluate(SETTINGS_FIT)
    page.evaluate("window.__sent.length = 0")

    page.click("#wakeHelpBtn")
    assert page.is_visible("#wakeHelpDlg") and page.is_visible("#wakeHelpDlg svg")
    assert page.locator("#wakeHelpDlg ol > li").count() == 3
    assert all(t.strip() for t in page.locator("#wakeHelpDlg [data-i18n]").all_text_contents())
    assert page.evaluate("""() => { const d = document.getElementById('wakeHelpDlg'), r = d.getBoundingClientRect();
      return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && d.scrollWidth <= d.clientWidth; }""")
    page.click("#wakeHelpClose")
    assert not page.is_visible("#wakeHelpDlg") and page.is_visible("#wakeRegBtn")

    page.focus("#wakeHelpBtn")
    page.keyboard.press("Enter")
    assert page.is_visible("#wakeHelpDlg") and page.evaluate("document.activeElement.id") == "wakeHelpClose"
    page.keyboard.press("Escape")
    assert not page.is_visible("#wakeHelpDlg") and page.is_visible("#wakeRegBtn"), "설명만 닫히고 설정은 그대로"
    assert page.evaluate("document.activeElement.id") == "wakeHelpBtn"
    assert page.evaluate("window.__sent") == [], "설명을 여닫는 것만으로는 등록을 시작하지 않음"


# 가짜 게임패드: window.__padDown 에 넣은 인덱스가 눌린 표준 패드 하나
FAKE_PAD = """
window.__padDown = new Set();
navigator.getGamepads = () => [{ id: 'Fake Xbox Controller (STANDARD GAMEPAD Vendor: 045e Product: 0b13)', index: 0,
  mapping: 'standard', connected: true, timestamp: performance.now(), axes: [0, 0, 0, 0],
  buttons: Array.from({ length: 17 }, (_, i) => ({ pressed: window.__padDown.has(i), value: window.__padDown.has(i) ? 1 : 0 })) }];
"""


def _sent_buttons(page, action):
    """action 을 하는 동안 Switch 로 나간 버튼 묶음들 (빈 묶음 제외)."""
    page.evaluate("window.__sent.length = 0")
    action()
    page.wait_for_timeout(80)
    return {tuple(json.loads(d).get("b", [])) for _, d in page.evaluate("window.__sent")} - {()}


def _pad_tap(page, i):
    page.evaluate("(i) => { window.__padDown.add(i); window.dispatchEvent(new Event('gamepadconnected')); }", i)
    page.wait_for_timeout(80)
    page.evaluate("(i) => window.__padDown.delete(i)", i)


def test_button_remap_keyboard_and_gamepad(browser, base):
    """버튼 재지정: 줄을 누르고 키·패드 버튼을 누르면 그 입력이 그 Switch 버튼으로 나가고, 옛 주인과 맞바뀌며,
    잡는 동안의 누름은 Switch 로 가지 않고, 다시 열어도 남고, 되돌리면 기본값."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + FAKE_PAD, viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page.wait_for_timeout(300)
    assert _sent_buttons(page, lambda: page.keyboard.press("KeyJ", delay=40)) == {("Y",)}
    assert _sent_buttons(page, lambda: _pad_tap(page, 2)) == {("Y",)}

    page.click("#settingsBtn")
    page.click('[data-page="pageControls"]')
    assert page.locator("#remapSum").inner_text() == "기본값"
    page.click('[data-page="pageRemap"]')
    row_x = page.locator('[data-remap="X"]')
    assert page.locator('[data-remap="A"] .nav-row-val').inner_text() == "Enter / L · B"  # 표준 배치 패드는 그 패드의 버튼 이름
    row_x.click()
    assert row_x.get_attribute("aria-pressed") == "true"
    page.keyboard.press("KeyW")  # 스틱 키는 못 씀: 계속 기다림
    assert row_x.get_attribute("aria-pressed") == "true"
    page.keyboard.press("KeyJ")  # J 는 Y 의 키였음 → X 가 J, Y 가 I
    assert row_x.get_attribute("aria-pressed") == "false"
    row_x.click()
    during = _sent_buttons(page, lambda: _pad_tap(page, 2))  # 패드 2번은 Y 였음 → X 가 2번, Y 가 4번
    page.wait_for_timeout(80)
    assert during == set() and row_x.locator(".nav-row-val").inner_text() == "J · X"
    assert page.locator('[data-remap="Y"] .nav-row-val').inner_text() == "I · Y"
    row_x.click()
    page.keyboard.press("Escape")  # 기다리는 중의 Esc 는 취소만, 화면은 그대로
    assert page.evaluate(VISIBLE, "remapList") and row_x.get_attribute("aria-pressed") == "false"
    page.click("#settingsBack")
    assert page.locator("#remapSum").inner_text() == "바꿈"
    page.click('[data-page="pageKeyboard"]')  # 키보드 그림도 재지정을 따라감
    page.click("#kbdMapSummary")
    marks = "() => Object.fromEntries([...document.querySelectorAll('#kbdFig [data-code]')].map((e) => [e.dataset.code, e.textContent]))"
    fig = page.evaluate(marks)
    assert (fig["KeyJ"], fig["KeyI"], fig["KeyW"], fig["Enter"]) == ("X", "Y", "LS", "A") and len(fig) == 31
    assert not page.evaluate(VISIBLE, "kbdMapOther")
    page.evaluate("window.keyboardRemap.set('A', 'Space')")  # 그림에 없는 키는 그림 아래 줄에
    fig = page.evaluate(marks)
    assert "Enter" not in fig and "KeyL" not in fig and page.locator("#kbdMapOtherList").inner_text() == "Space = A"
    page.evaluate("window.keyboardRemap.set('A', 'Enter')")
    assert page.evaluate("(() => { const f = document.querySelector('.keyfig'); return f.scrollWidth <= f.clientWidth; })()")
    page.click("#settingsBack")
    page.click("#settingsClose")
    assert _sent_buttons(page, lambda: page.keyboard.press("KeyJ", delay=40)) == {("X",)}
    assert _sent_buttons(page, lambda: page.keyboard.press("KeyI", delay=40)) == {("Y",)}
    assert _sent_buttons(page, lambda: _pad_tap(page, 2)) == {("X",)}
    assert _sent_buttons(page, lambda: _pad_tap(page, 3)) == {("Y",)}
    assert _sent_buttons(page, lambda: _pad_tap(page, 0)) == {("B",)}  # 안 바꾼 버튼은 그대로

    page.reload()  # 이 기기에 저장됨
    page.click("#start")
    page.wait_for_timeout(300)
    assert _sent_buttons(page, lambda: page.keyboard.press("KeyJ", delay=40)) == {("X",)}
    assert _sent_buttons(page, lambda: _pad_tap(page, 2)) == {("X",)}
    stored = page.evaluate("Object.keys(localStorage).filter((k) => k.startsWith('remap:')).sort()")
    assert stored == ["remap:kbd", "remap:pad:Fake Xbox Controller (STANDARD GAMEPAD Vendor: 045e Product: 0b13)"]

    page.click("#settingsBtn")
    page.click('[data-page="pageControls"]')
    page.click('[data-page="pageRemap"]')
    page.click("#remapReset")
    page.click("#settingsBack")
    assert page.locator("#remapSum").inner_text() == "기본값"
    page.click("#settingsClose")
    assert page.evaluate("Object.keys(localStorage).filter((k) => k.startsWith('remap:'))") == []
    assert _sent_buttons(page, lambda: page.keyboard.press("KeyJ", delay=40)) == {("Y",)}
    assert _sent_buttons(page, lambda: _pad_tap(page, 2)) == {("Y",)}
    ctx.close()


def test_diagnostics_log_bundle_download(browser, base):
    """로그 묶음: 토큰을 붙여 /diag/bundle 을 받아 zip 으로 저장하고, 서버가 거부하면 그 사실을 알림."""
    ctx, page, _ = _open_diag(browser, base + "?k=tok3n-secret", DIAG_OK)
    asked, status = [], [200]
    page.route("**/diag/bundle*", lambda route: (asked.append(route.request.url),
                                                 route.fulfill(status=status[0], body=b"PK-zip", content_type="application/zip")))
    page.click('[data-page="pageDiag"]')
    with page.expect_download() as dl:
        page.click("#diagBundleBtn")
    name = dl.value.suggested_filename
    page.wait_for_function("!diagBundleBtn.disabled")
    done = page.text_content("#diagBundleMsg")
    status[0] = 403
    page.click("#diagBundleBtn")
    page.wait_for_function("diagBundleMsg.textContent.includes('받지 못했습니다')")
    fits = page.evaluate("settingsDlg.scrollWidth <= settingsDlg.clientWidth && diagBundleBtn.getBoundingClientRect().height >= 44")
    ctx.close()
    assert name == "switch2-remote-logs.zip" and done.startswith("로그 묶음을 저장했습니다")
    assert len(asked) == 2 and all(u.endswith("/diag/bundle?k=tok3n-secret") for u in asked) and fits


# 연결하면 움직이는 그림(canvas) 트랙을 주는 가짜 영상 연결: 화질 전환 때 화면을 어떻게 바꾸는지 봄
LIVE_VIDEO = """
window.__pcs = [];
window.RTCPeerConnection = class extends FakePC {
  constructor() { super(); this.closed = false; }
  addTransceiver() { if (!this.isVideo) { this.isVideo = true; window.__pcs.push(this); } }  // 입력 채널용 연결은 세지 않음
  close() { this.closed = true; this.connectionState = 'closed'; clearInterval(this.timer); }
  async setRemoteDescription() {
    if (!this.isVideo) return;
    const c = document.createElement('canvas'); c.width = 64; c.height = 36;
    const g = c.getContext('2d'); let n = 0;
    this.timer = setInterval(() => { g.fillStyle = `rgb(${n++ % 255},0,0)`; g.fillRect(0, 0, 64, 36); }, 30);
    this.track = c.captureStream(30).getVideoTracks()[0];
    this.connectionState = 'connected';
    if (this.onconnectionstatechange) this.onconnectionstatechange();
    this.ontrack({ track: this.track, receiver: {} });
  }
};
const realFetch = window.fetch;
window.fetch = (u, o) => String(u).includes('whep') ? Promise.resolve(new Response('v=0', { status: 201 })) : realFetch(u, o);
"""


def test_quality_change_swaps_the_picture_without_a_restart(browser, base):
    """인코더가 모든 화질을 함께 내보낼 때(ladder): 보여 주던 연결을 켜 둔 채 새 화질을 연결하고,
    첫 화면이 나온 뒤 같은 MediaStream 안에서 트랙만 바꿈(<video> 를 다시 시작하지 않음). 그 뒤에 예전 연결을 닫음."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO, viewport={"width": 1280, "height": 720}, locale="en-US")
    page.wait_for_function("window.__pcs.length === 1 && video.srcObject && video.srcObject.getVideoTracks().length === 1")
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "1080p60", "ladder": True, "autoq": "on"})
    page.evaluate("window.__stream = video.srcObject")

    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "720p60", "ladder": True, "autoq": "on"})
    assert page.evaluate("window.__pcs[0].closed") is False  # 새 화면이 준비되기 전에는 예전 연결을 끊지 않음
    page.wait_for_function("window.__pcs.length === 2 && window.__pcs[0].closed")
    assert page.evaluate("video.srcObject === window.__stream")
    assert page.evaluate("video.srcObject.getVideoTracks().length === 1 && video.srcObject.getVideoTracks()[0] === window.__pcs[1].track")
    assert page.evaluate("pc === window.__pcs[1] && !pc.closed && !pc.prev")
    assert page.evaluate("document.getElementById('slotToast').textContent") == "Auto quality: 720p 60fps · 5Mbps"

    # 새 화질이 연결되지 않으면: 보여 주던 영상은 그대로 두고 다시 시도
    page.evaluate("() => { window.__failNext = true; const F = window.RTCPeerConnection;"
                  "window.RTCPeerConnection = class extends F { async setRemoteDescription() { if (window.__failNext) { window.__failNext = false; throw new Error('x'); } return super.setRemoteDescription(); } }; }")
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "720p30", "ladder": True, "autoq": "on"})
    page.wait_for_function("window.__pcs.length === 3 && window.__pcs[2].closed")
    assert page.evaluate("pc === window.__pcs[1] && !pc.closed && video.srcObject.getVideoTracks()[0] === window.__pcs[1].track")
    page.wait_for_function("window.__pcs.length === 4 && window.__pcs[1].closed && video.srcObject.getVideoTracks()[0] === window.__pcs[3].track", timeout=10000)

    # 인코더가 화질 하나만 내보낼 때(ladder 아님)는 예전처럼 바로 끊고 다시 연결
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "1080p60", "ladder": False, "autoq": "on"})
    assert page.evaluate("window.__pcs[3].closed")
    ctx.close()


FREEZE = "clearInterval(pc.timer)"  # 연결은 그대로인데 새 그림이 오지 않음
# 통계를 읽을 때마다 영상 패킷이 하나씩 더 와 있음 (__cut: 회선이 끊겨 안 옴)
PACKETS = """const QuietPC = window.RTCPeerConnection; let got = 600;
window.RTCPeerConnection = class extends QuietPC { async getStats() {
  return new Map([['v', { type: 'inbound-rtp', kind: 'video', packetsLost: 300, packetsReceived: window.__cut ? got : ++got, nackCount: 100 }]]); } };"""


def test_frozen_picture_is_reported_and_reconnected(browser, base):
    """영상 패킷은 오는데 새 그림이 안 나오면(크롬은 이때도 video.currentTime 이 흐름) 3초쯤 뒤 영상만 다시 연결함. 패킷도 안 오면
    회선이 잠깐 끊긴 것이라 그대로 둠: 돌아오면 이어지는데 다시 연결하면 더 늦음.
    그 연결이 5초를 못 채웠어도 끊기 전에 손실을 서버로 보고해야 느린 회선에서 자동 화질이 내려감."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO + PACKETS +
                      "window.setInterval = ((real) => (f, ms) => ms === 5000 ? 0 : real(f, ms))(window.setInterval);",  # 5초 검사가 끼어들지 않게
                      viewport={"width": 1280, "height": 720})
    page.wait_for_function("window.__pcs.length === 1 && video.videoWidth > 0")
    page.evaluate("() => { setInterval(() => ws.onmessage({ data: '{}' }), 1000); }")  # 서버의 1초 상태: 4초 넘게 없으면 WebSocket 을 새로 엶
    page.wait_for_timeout(4500)
    assert page.evaluate("window.__pcs.length") == 1  # 그림이 오는 동안은 그대로
    page.evaluate("window.__cut = true")
    page.evaluate(FREEZE)
    page.wait_for_timeout(4500)
    assert page.evaluate("window.__pcs.length === 1 && !window.__pcs[0].closed")
    page.evaluate("async () => { await checkNet(); window.__sent.length = 0; window.__cut = false; }")  # 5초 검사가 막 한 번 지나간 새 연결이어도 처음부터 셈
    for n in (0, 1):  # 두 번째 연결은 5초 검사가 한 번도 없었던 경우
        page.wait_for_function(f"window.__pcs[{n}].closed", timeout=9000)
        assert [json.loads(d)["net"] for _, d in page.evaluate("window.__sent") if "net" in json.loads(d)] == [{"loss": 0.4, "rtt": None}]
        page.wait_for_function(f"pc && pc === window.__pcs[{n + 1}] && pc.connectionState === 'connected'")
        page.evaluate("window.__sent.length = 0")
        page.evaluate(FREEZE)
    ctx.close()


def test_connection_without_a_first_picture_is_retried(browser, base):
    """연결은 됐는데 첫 그림이 안 나오면 패킷이 안 와도 다시 연결함."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO.replace("g.fillRect(0, 0, 64, 36);", ""), viewport={"width": 1280, "height": 720})
    page.wait_for_function("window.__pcs.length === 2 && window.__pcs[0].closed", timeout=9000)
    ctx.close()


def test_quality_change_on_a_frozen_picture_drops_the_old_stream_first(browser, base):
    """화면이 이미 멈췄으면 예전 연결을 켜 둔 채 옮기지 않음: 좁은 회선을 예전 영상이 다 써서 새 화질이 들어오지 못함."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO + PACKETS, viewport={"width": 1280, "height": 720})
    page.wait_for_function("window.__pcs.length === 1 && video.videoWidth > 0")
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "1080p60", "ladder": True, "autoq": "on"})
    page.evaluate(FREEZE)
    page.wait_for_function("stalls === 1", timeout=4000)
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "720p30", "ladder": True, "autoq": "on"})
    assert page.evaluate("window.__pcs[0].closed")
    page.wait_for_function("window.__pcs.length === 2 && pc === window.__pcs[1] && pc.connectionState === 'connected' && !pc.prev")
    ctx.close()


def test_old_picture_that_freezes_during_a_quality_change_is_not_kept(browser, base):
    """화질 전환 중에 보여 주던 화면이 멈추면: 새 연결을 버리고 멈춘 화면으로 돌아가지 않고, 둘 다 끊고 새 화질로 바로 다시 엶."""
    still = "const LivePC = window.RTCPeerConnection; window.RTCPeerConnection = class extends LivePC { async setRemoteDescription() { await super.setRemoteDescription(); if (window.__pcs.length === 2) clearInterval(this.timer); } };"
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO + PACKETS + still, viewport={"width": 1280, "height": 720})
    page.wait_for_function("window.__pcs.length === 1 && video.videoWidth > 0")
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "1080p60", "ladder": True, "autoq": "on"})
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "720p30", "ladder": True, "autoq": "on"})
    page.evaluate("clearInterval(window.__pcs[0].timer)")
    assert page.wait_for_function("window.__pcs[1]?.closed ? { old: window.__pcs[0].closed } : null", timeout=9000).json_value() == {"old": True}
    page.wait_for_function("window.__pcs.length === 3 && pc === window.__pcs[2] && pc.connectionState === 'connected' && !pc.prev")
    ctx.close()


WHEP_LOG = "window.__whep = []; const liveFetch = window.fetch; window.fetch = (u, o) => { if (String(u).includes('whep')) window.__whep.push(String(u)); return liveFetch(u, o); };"
STUCK_FIRST = """const LivePC = window.RTCPeerConnection;
window.RTCPeerConnection = class extends LivePC { async setRemoteDescription() { return window.__pcs.length > 1 ? super.setRemoteDescription() : new Promise(() => {}); } };"""


@pytest.mark.parametrize("first_video", ["connected", "connecting"])
def test_lowered_device_opens_its_own_quality_after_a_reload(browser, base, first_video):
    """영상은 첫 상태보다 먼저 고른 화질로 열림(화질 없이 요청). 서버가 이 기기를 낮춰 둔 상태면 알림 없이 그 화질로 옮기고,
    그 뒤로는 /whep 에 자기 화질을 붙임. WebSocket 이 끊겼다 붙어도 같은 화질이면 영상은 그대로."""
    init = INIT + FAKE_NET + LIVE_VIDEO + WHEP_LOG + (STUCK_FIRST if first_video == "connecting" else "")
    ctx, page = _open(browser, base + "?k=tok", init, viewport={"width": 1280, "height": 720}, locale="en-US")
    toast = "document.getElementById('slotToast').textContent"
    page.wait_for_function(f"window.__whep.length === 1 && pc.connectionState === '{'connected' if first_video == 'connected' else 'new'}'")
    lowered = {"quality": "1080p60", "qualityNow": "720p60", "ladder": True, "autoq": "on"}
    page.evaluate(STATUS, lowered)
    page.wait_for_function("window.__pcs.length === 2 && window.__pcs[0].closed && pc === window.__pcs[1] && !pc.prev", timeout=1900)  # 다시 시도(2초)를 기다리지 않음
    assert page.evaluate("window.__whep") == ["whep?k=tok", "whep?k=tok&q=720p60"] and page.evaluate(toast) == ""
    assert "720p 60fps" in page.evaluate("autoqHint.textContent")

    page.evaluate("ws.onclose()")
    page.wait_for_function("window.__wsCount === 2")
    page.evaluate(STATUS, lowered)
    page.wait_for_timeout(200)
    assert page.evaluate("window.__pcs.length") == 2 and page.evaluate(toast) == ""

    page.evaluate(STATUS, {**lowered, "qualityNow": "540p30"})
    page.wait_for_function("window.__pcs.length === 3 && window.__pcs[1].closed")
    assert page.evaluate("window.__whep.at(-1)") == "whep?k=tok&q=540p30" and page.evaluate(toast) == "Auto quality: 540p 30fps · 1.2Mbps"
    ctx.close()


def test_first_status_before_the_video_request_opens_it_once(browser, base):
    """첫 상태가 /whep 요청보다 먼저 오면(후보를 모으는 동안, 대개 그럼): 하던 연결을 버리고 다시 시작하지 않고 바로 이 기기의 화질로 엶."""
    gathering = "const LivePC = window.RTCPeerConnection; window.RTCPeerConnection = class extends LivePC { constructor(...a) { super(...a); this.iceGatheringState = 'gathering'; } };"
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO + WHEP_LOG + gathering, viewport={"width": 1280, "height": 720})
    page.wait_for_function("Boolean(pc?.onicegatheringstatechange)")  # 함수 값 그대로 넘기면 불러 버림
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "720p60", "ladder": True, "autoq": "on"})
    page.evaluate("() => { window.__pcs[0].iceGatheringState = 'complete'; window.__pcs[0].onicegatheringstatechange(); }")
    page.wait_for_function("window.__whep.length > 0 && pc?.connectionState === 'connected'")
    assert page.evaluate("[window.__whep, window.__pcs.length]") == [["whep?q=720p60"], 1]
    ctx.close()


def test_first_status_leaves_a_shared_stream_alone(browser, base):
    """인코더가 화질 하나만 내보낼 때(ladder 아님)는 주소가 하나뿐: 처음부터 낮춰져 있어도 다시 연결하지 않음."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + LIVE_VIDEO + WHEP_LOG, viewport={"width": 1280, "height": 720})
    page.wait_for_function("pc?.connectionState === 'connected'")
    page.evaluate(STATUS, {"quality": "1080p60", "qualityNow": "720p60", "ladder": False, "autoq": "on"})
    page.wait_for_timeout(300)
    assert page.evaluate("window.__pcs.length") == 1 and page.evaluate("window.__whep") == ["whep"]
    ctx.close()
