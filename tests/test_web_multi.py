"""여러 기기가 한 서버에 붙는 시험: 실제 server.py(가짜 nxbt, 자리 3개) + Chromium 여러 컨텍스트(각자 한 기기) + 가짜 게임패드.
aiohttp 나 playwright 가 없으면 건너뜀."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

if not hasattr(pytest.importorskip("aiohttp"), "__version__"):  # test_slots 가 끼운 가짜 aiohttp 는 서버를 못 띄움
    pytest.skip("aiohttp 없음", allow_module_level=True)
sync_api = pytest.importorskip("playwright.sync_api")
from test_web import INIT, browser  # noqa: E402,F401 (browser 는 픽스처)

RUNNER = Path(__file__).with_name("fake_server.py")
# 같은 모델 패드 여러 개: __plug(i) · __unplug(i) 로 붙이고 떼며, __down[i] 에 눌린 버튼 번호를 넣음. 받은 진동은 __fx[i] 에 쌓임
PADS = """
window.__live = []; window.__down = {}; window.__fx = {};
navigator.getGamepads = () => window.__live.map((i) => ({ id: 'DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)',
  index: i, mapping: 'standard', connected: true, timestamp: performance.now(), axes: [0, 0, 0, 0],
  vibrationActuator: { playEffect: async () => { window.__fx[i] = (window.__fx[i] || 0) + 1; }, reset: async () => {} },
  buttons: Array.from({ length: 17 }, (_, b) => ({ pressed: (window.__down[i] || []).includes(b), value: 0 })) }));
window.__plug = (i) => { window.__live.push(i); window.dispatchEvent(new Event('gamepadconnected')); };
window.__unplug = (i) => { window.__live = window.__live.filter((x) => x !== i); window.dispatchEvent(new Event('gamepaddisconnected')); };
"""


class Server:
    def __init__(self, cfg):
        self.cfg = cfg
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        self.proc = None

    def start(self, slots=3):
        env = {**os.environ, "TOKEN": "adm", "SLOTS": str(slots), "PYTHONIOENCODING": "utf-8"}
        self.proc = subprocess.Popen([sys.executable, str(RUNNER), str(self.port), str(self.cfg)], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(self.url, timeout=1).close()
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("시험 서버가 뜨지 않음")

    def stop(self):
        self.proc.kill()
        self.proc.wait()

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=3) as r:
            return r.read().decode()

    def pressed(self):
        """자리별로 지금 스위치에 눌려 있는 버튼이 있는지."""
        return [bool(p) and any(v is True for v in p.values()) for p in json.loads(self.get("__t/sent"))]

    def rumble(self, seats, ms=350):
        """그 자리들을 ms 동안 울림(서버가 진동 중 60ms 마다 다시 보내는 것처럼)."""
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            for s in seats:
                self.get(f"__t/rumble?s={s}")
            time.sleep(0.05)
        for s in seats:
            self.get(f"__t/rumble?s={s}&v=0")

    def links(self):
        return json.loads((self.cfg / "links").read_text())


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path)
    s.start()
    yield s
    s.stop()


def _device(browser, srv, k="adm", pads=(), extra="", start=True, ctx=None, **ctx_kw):
    """한 기기(브라우저 컨텍스트). 자리 정보를 받은 뒤 패드를 순서대로 붙임. ctx 를 주면 그 기기로 다시 접속(기억이 남아 있음)."""
    if ctx is None:
        ctx = browser.new_context(**{"viewport": {"width": 1280, "height": 720}, "locale": "ko-KR", **ctx_kw})
        ctx.add_init_script(INIT + PADS + extra)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.on("console", lambda m: page.errors.append(m.text) if m.type == "assert" else None)
    page.goto(f"{srv.url}?k={k}")
    if start:
        page.click("#start")
        page.wait_for_function("slotsInfo.length > 0")
    for i in pads:
        page.evaluate("(i) => window.__plug(i)", i)
        page.wait_for_timeout(150)  # 자리 차지가 서버를 거쳐 다른 기기에 닿을 시간
    return page


def _press(page, srv, i):
    """패드 i 의 버튼을 누르고 있는 동안 눌린 자리들."""
    page.evaluate("(i) => { window.__down[i] = [1]; }", i)
    page.wait_for_timeout(150)
    seats = [s for s, on in enumerate(srv.pressed()) if on]
    page.evaluate("(i) => { window.__down[i] = []; }", i)
    page.wait_for_timeout(150)
    assert not any(srv.pressed()), "떼면 중립으로 돌아가야 함"
    return seats


def test_three_pads_on_one_device_replug_and_reload(browser, srv):
    page = _device(browser, srv, pads=(0, 1, 2))
    assert [_press(page, srv, i) for i in (0, 1, 2)] == [[0], [1], [2]]
    page.evaluate("window.__unplug(1)")  # 가운데 패드를 뗐다 붙여도 같은 자리, 남은 패드는 그대로
    assert [_press(page, srv, i) for i in (0, 2)] == [[0], [2]]
    page.evaluate("window.__plug(1)")
    assert _press(page, srv, 1) == [1]
    page.reload()  # 새로고침 뒤 다른 순서로 붙여도 같은 자리
    page.click("#start")
    page.wait_for_function("slotsInfo.length > 0")
    for i in (2, 0, 1):
        page.evaluate("(i) => window.__plug(i)", i)
    assert [_press(page, srv, i) for i in (0, 1, 2)] == [[0], [1], [2]]
    assert page.errors == []


def test_each_device_gets_its_own_seat_and_only_its_rumble(browser, srv):
    a = _device(browser, srv, pads=(0,))
    b = _device(browser, srv, pads=(0,))
    c = _device(browser, srv, pads=(0,))
    assert [_press(p, srv, 0) for p in (a, b, c)] == [[0], [1], [2]]
    srv.rumble([1])
    assert [bool(p.evaluate("window.__fx[0]")) for p in (a, b, c)] == [False, True, False]
    # 같은 자리를 두 기기가 직접 고르면 같이 조작함(서로에게 보임)
    c.evaluate("window.cyclePrimarySlot(1)")  # 3P → 1P
    c.wait_for_timeout(200)
    assert _press(c, srv, 0) == [0] and _press(a, srv, 0) == [0]
    assert a.evaluate("slotsInfo[0].claimed") == {"claimers": 2, "you": True}
    assert a.errors == b.errors == c.errors == []


def _reload(page, pads=(0,)):
    page.reload()
    page.click("#start")
    page.wait_for_function("slotsInfo.length > 0")
    for i in pads:
        page.evaluate("(i) => window.__plug(i)", i)
    page.wait_for_timeout(150)


def test_remembered_seat_taken_by_another_device_gives_the_next_free_one(browser, srv):
    """혼자 접속해 1P 를 기억한 기기 둘이 같이 접속: 나중에 온 기기는 빈 자리로 가고 그 자리를 기억함."""
    b = _device(browser, srv, pads=(0,))
    assert _press(b, srv, 0) == [0]
    ctx = b.context
    b.close()
    a = _device(browser, srv, pads=(0, 1))  # 다른 날 기기 A 가 먼저 와서 패드 둘로 1P · 2P
    assert [_press(a, srv, i) for i in (0, 1)] == [[0], [1]]
    b = _device(browser, srv, pads=(0,), ctx=ctx)
    assert _press(b, srv, 0) == [2] and [_press(a, srv, i) for i in (0, 1)] == [[0], [1]]
    srv.rumble([0])
    assert [bool(p.evaluate("window.__fx[0]")) for p in (a, b)] == [True, False]
    # 새로고침: 방금 닫힌 자기 접속이 맡았던 자리를 남의 것으로 보지 않음(자리가 돌아다니지 않음)
    for _ in range(3):
        _reload(b)
        assert _press(b, srv, 0) == [2]
        _reload(a, pads=(0, 1))
        assert [_press(a, srv, i) for i in (0, 1)] == [[0], [1]]
    # 직접 고른 자리는 다른 기기와 겹쳐도 그대로(같이 씀), 새로고침 뒤에도
    b.evaluate("window.cyclePrimarySlot(1)")  # 3P → 1P
    b.wait_for_timeout(200)
    assert _press(b, srv, 0) == [0]
    _reload(b)
    assert _press(b, srv, 0) == [0] and _press(a, srv, 0) == [0]
    assert a.evaluate("slotsInfo[0].claimed") == {"claimers": 2, "you": True}
    assert a.errors == b.errors == []


def test_seat_link_cannot_leave_its_seat_or_reach_admin(browser, srv):
    admin = _device(browser, srv)
    admin.evaluate("ws.send(JSON.stringify({ link_add: 1 })); ws.send(JSON.stringify({ link_add: 'watch' }))")
    admin.wait_for_function("document.querySelectorAll('#linkList [data-k], #linkList li').length >= 2")
    seat_k = next(ln["k"] for ln in srv.links() if ln["role"] == "seat")
    watch_k = next(ln["k"] for ln in srv.links() if ln["role"] == "watch")
    guest = _device(browser, srv, k=seat_k, pads=(0, 1), extra="try { localStorage.setItem('turnFollow', '1'); } catch {}")
    assert guest.evaluate("role") == "seat" and _press(guest, srv, 0) == [1] and _press(guest, srv, 1) == [1]
    guest.evaluate("window.cyclePrimarySlot(1)")  # 단축키 · 자리 바
    assert _press(guest, srv, 0) == [1]
    guest.evaluate("window.__unplug(1)")  # 차례 따라가기: 패드 하나, 쉬는 동안 다른 자리만 울림
    guest.wait_for_timeout(1100)
    srv.rumble([2])
    assert _press(guest, srv, 0) == [1]
    # 페이지를 거치지 않고 직접 보내도: 다른 자리 입력 · 다른 자리 차지 · 관리자 기능은 서버가 버림
    before = len(srv.links())
    guest.evaluate("""for (const m of [{ b: ['A'], l: [0, 0], r: [0, 0], s: 0, seq: 999999 }, { seat: [0, 2] }, { link_add: 'watch' },
      { link_del: %r }, { mode: 'joycon_l', s: 1 }, { pair: true, s: 1 }, { quality: 'low' }, { wake: true }, { ml: 'list' }]) ws.send(JSON.stringify(m))""" % watch_k)
    guest.wait_for_timeout(300)
    assert srv.pressed() == [False, False, False] and len(srv.links()) == before
    claimers = "slotsInfo.map((s) => s.claimed.claimers)"
    assert admin.evaluate(claimers)[::2] == [0, 0] and admin.evaluate("slotsInfo[1].mode") == "pro"
    guest.click("#settingsBtn")  # 관리자용 설정은 보이지 않음
    assert not guest.is_visible("#navLinks") and not guest.is_visible("#navMoonlight") and not guest.is_visible("#navSlots")
    guest.keyboard.press("Escape")

    viewer = _device(browser, srv, k=watch_k, pads=(0,))  # 관전: 입력도 자리 차지도 없음
    assert viewer.evaluate("role") == "watch" and _press(viewer, srv, 0) == []
    assert admin.evaluate(claimers)[::2] == [0, 0]

    guest.evaluate("window.__down[0] = [1]")  # 누르고 있는 중에 링크를 지움: 끊기고 눌림이 풀림
    guest.wait_for_timeout(150)
    assert srv.pressed() == [False, True, False]
    admin.evaluate("(k) => ws.send(JSON.stringify({ link_del: k }))", seat_k)
    guest.wait_for_function("accessDenied === true")
    assert srv.pressed() == [False, False, False]
    stranger = _device(browser, srv, k=seat_k, start=False)  # 지운 링크 · 틀린 토큰
    stranger.wait_for_function("accessDenied === true")
    assert admin.errors == guest.errors == viewer.errors == []


def test_turn_follow_against_the_real_server(browser, srv):
    on = "try { localStorage.setItem('turnFollow', '1'); } catch {}"
    a = _device(browser, srv, pads=(0,), extra=on)
    assert _press(a, srv, 0) == [0]
    a.wait_for_timeout(1100)
    srv.rumble([0, 1, 2])  # 모든 자리가 같이 울림(맞을 때 등): 안 넘어감
    assert _press(a, srv, 0) == [0]
    a.wait_for_timeout(1100)
    a.evaluate("document.getElementById('seatHelpDlg').showModal()")  # 창이 열려 있는 동안: 안 넘어감
    srv.rumble([1])
    a.wait_for_timeout(600)  # 지나간 진동으로는 닫은 뒤에도 넘어가지 않음
    a.evaluate("document.getElementById('seatHelpDlg').close()")
    assert _press(a, srv, 0) == [0]
    a.wait_for_timeout(1100)
    srv.rumble([1])  # 차례 진동: 넘어감, 서버에도 그 자리를 맡은 것으로 보임
    assert _press(a, srv, 0) == [1]
    assert a.evaluate("slotsInfo.map((s) => s.claimed.you)") == [False, True, False]
    b = _device(browser, srv, pads=(0,))  # 다른 기기가 들어와 남은 앞자리(1P)를 맡음
    assert _press(b, srv, 0) == [0]
    a.wait_for_timeout(1100)
    srv.rumble([0])  # 다른 기기가 맡은 자리로는 안 넘어감
    assert _press(a, srv, 0) == [1]
    a.evaluate("window.__plug(1)")  # 패드가 둘이 되면 잠시 옮긴 자리는 끝: 각자 자기 자리
    a.wait_for_timeout(200)
    seats = sorted(_press(a, srv, i)[0] for i in (0, 1))
    assert len(set(seats)) == 2, "두 패드가 한 자리에 겹치지 않아야 함"
    assert a.errors == b.errors == []


def test_seats_shrink_and_come_back(browser, srv):
    page = _device(browser, srv, pads=(0, 1, 2))
    assert [_press(page, srv, i) for i in (0, 1, 2)] == [[0], [1], [2]]
    srv.stop()
    srv.start(slots=1)  # 어댑터가 하나만 남아 다시 뜸: 모든 패드가 1P
    page.wait_for_function("slotsInfo.length === 1 && ws.readyState === 1", timeout=15000)
    assert [_press(page, srv, i) for i in (0, 1, 2)] == [[0], [0], [0]]
    srv.stop()
    srv.start(slots=3)  # 돌아오면 기억한 자리로
    page.wait_for_function("slotsInfo.length === 3 && ws.readyState === 1", timeout=15000)
    page.wait_for_timeout(300)
    assert [_press(page, srv, i) for i in (0, 1, 2)] == [[0], [1], [2]]
    srv.stop()
    srv.start(slots=2)  # 3P 였던 패드만 남은 자리로, 나머지는 그대로
    page.wait_for_function("slotsInfo.length === 2 && ws.readyState === 1", timeout=15000)
    page.wait_for_timeout(300)
    assert [_press(page, srv, i) for i in (0, 1)] == [[0], [1]] and _press(page, srv, 2) in ([0], [1])
    assert page.errors == []


@pytest.mark.parametrize("size", [(390, 844), (820, 1180), (1440, 900)], ids=["phone", "tablet", "pc"])
def test_seat_screens_fit_every_screen_size(browser, srv, size):
    page = _device(browser, srv, pads=(0, 1, 2), viewport={"width": size[0], "height": size[1]}, has_touch=size[0] < 1000)
    fits = "(sel) => { const r = document.querySelector(sel).getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1 && r.width > 0; }"
    page.click("#settingsBtn")
    page.click('[data-page="slotsFieldset"]')
    assert page.locator("#slotSources select").count() == 4  # 터치 · 키보드 + 패드 3개
    for sel in ("#slotSources", "#turnFollowOpt", "#turnFollowHint", "#slotCards"):
        assert page.evaluate(fits, sel), sel
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "가로로 넘치지 않아야 함"
    page.evaluate("seatHelpBtn.click()")  # 좁은 화면에서는 설정 창 머리글 밑으로 스크롤돼 있을 수 있음
    assert page.evaluate(fits, "#seatHelpDlg") and page.is_visible('[data-i18n="seatHelpAuto1"]')
    assert page.errors == []
