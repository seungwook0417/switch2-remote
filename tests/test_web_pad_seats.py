"""한 기기의 패드 여러 개가 자리를 나누는 것: 패드로 자리 정하기 · 자리 바 · 번호 진동.
실제 server.py(가짜 nxbt)에 가짜 패드로 붙어, 스위치에서 눌린 버튼과 패드가 받은 진동을 봄."""
import pytest

pytest.importorskip("playwright.sync_api")
from test_web_combo import A, L, R, _combo, _kind, _seats  # noqa: E402
from test_web_multi import PADS, _device, _press, _reload, browser, srv  # noqa: E402,F401 (browser · srv 는 픽스처)

ASK = "document.getElementById('padSeatAsk').textContent"
OPEN = "document.getElementById('padSeatDlg').open"
four = pytest.mark.parametrize("srv", [4], indirect=True)


def _play(page, i, *steps):
    """패드 i 에 눌린 버튼을 차례로 바꿈. 창은 화면을 그릴 때마다 패드를 보므로 단계마다 한 번 그려질 때까지 기다림."""
    page.evaluate("""async ([i, steps]) => { for (const down of steps) {
      window.__down[i] = down; await new Promise((r) => setTimeout(r, 50)); await new Promise(requestAnimationFrame); } }""", [i, steps])


def _chord(page, i):
    """패드 i 의 L1 + R1 을 함께 눌렀다 뗌(실제처럼 조금 어긋나게)."""
    _play(page, i, [L], [L, R], [R], [])


def _open(page):
    page.click("#settingsBtn")
    page.click('[data-page="pageSeats"]')
    page.click("#padSeatBtn")


def _bar(page, seat):
    page.click(f'#seatBar [data-slot="{seat}"]')


def _owned(page):
    return page.evaluate("getPads().map((g) => ownSeats(gpKey(g)))")


def _saved(page):
    return page.evaluate("Object.keys(localStorage).filter((k) => k.startsWith('own:')).map((k) => localStorage.getItem(k))")


def _buzz(page):
    """패드마다 지난번 뒤로 받은 번호 진동의 수. 4P 의 진동 네 번이 다 갈 때까지 기다림."""
    page.wait_for_timeout(950)
    got = page.evaluate("() => { const b = window.__buzz; window.__buzz = {}; return window.__live.map((i) => b[i] || []); }")
    assert all(ms == 90 for b in got for ms in b), got
    return [len(b) for b in got]


@four
def test_two_pads_share_four_seats(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    assert _buzz(page) == [1, 2]  # 붙으면 자리 번호만큼
    _combo(page, 0, R)  # 단축키로 가서 누르면 두 자리를 함께 맡고, 서버에도 그렇게 알림
    assert _press(page, srv, 0) == [2] and srv.presses() == [[2, "A"]]
    page.wait_for_function("slotsInfo.map((s) => s.claimed.you).join() === 'true,true,true,false'")
    assert _buzz(page) == [3, 0]
    _open(page)
    assert "1P" in page.evaluate(ASK) and "L1 + R1" in page.evaluate(ASK)
    _play(page, 0, [A], [L], [L, R], [R], [L, R], [L, R, A])  # 다 떼기 전에는 다시 눌러도 다음 자리를 받지 않음
    assert "2P" in page.evaluate(ASK)
    _play(page, 0, [])
    for i in (1, 0, 1):
        assert page.evaluate(OPEN)
        _chord(page, i)
    assert not page.evaluate(OPEN) and _owned(page) == [[0, 2], [1, 3]] and _seats(page) == [0, 1]
    assert _buzz(page) == [1 + 3, 2 + 4]  # 받을 때마다. 끝나고 또 울리지 않음
    assert page.locator("#slotSources select").nth(0).evaluate("(s) => s.selectedOptions[0].textContent") == "1P · 3P"
    page.keyboard.press("Escape")
    assert srv.presses() == [], "정하는 동안 누른 것은 게임에 가지 않아야 함"
    assert page.evaluate("slotsInfo.map((s) => s.claimed.you)") == [True] * 4  # 지금 안 앉은 자리도 맡은 것으로 보임

    for pad, shoulder, want in ((0, R, [2, 1]), (0, R, [0, 1]), (1, L, [0, 3]), (1, R, [0, 1]), (1, R, [0, 3])):
        _combo(page, pad, shoulder)  # 단축키는 맡은 자리 사이만
        assert _seats(page) == want
    assert srv.presses() == [] and [_press(page, srv, i) for i in (0, 1)] == [[0], [3]]
    _reload(page, pads=(1, 0))  # 다시 열면 기억한 자리로, 번호로 알림
    assert _owned(page) == [[1, 3], [0, 2]] and _buzz(page) == [4, 1]
    assert page.errors == []


@four
def test_leave_seats_empty_stop_early_or_cancel(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    other = _device(browser, srv, pads=(0,))  # 다른 기기가 3P 를 씀
    assert _press(other, srv, 0) == [2]
    page.wait_for_function("otherClaimersCount(slotsInfo[2])")
    _open(page)
    _chord(page, 1)
    page.keyboard.press("Escape")  # 그만두면 그대로
    assert not page.evaluate(OPEN) and _seats(page) == [0, 1] and _owned(page) == [[], []]
    _buzz(page)
    page.click("#padSeatBtn")
    _chord(page, 1)
    page.click("#padSeatSkip")  # 2P 는 비워 둠
    assert "4P" in page.evaluate(ASK)  # 다른 기기가 쓰는 3P 는 묻지 않음
    page.click("#padSeatList button >> nth=1")  # 목록에서 골라도 됨
    assert not page.evaluate(OPEN) and _owned(page) == [[], [0, 3]] and _seats(page) == [1, 0]  # 못 받은 패드는 남은 자리로
    assert _buzz(page) == [2, 1 + 4]
    page.click("#padSeatBtn")
    page.click("#padSeatDone")  # 아무것도 안 정하고 끝냄
    assert _owned(page) == [[], [0, 3]] and _seats(page) == [1, 0]
    page.click("#padSeatBtn")
    _chord(page, 0)
    srv.presses()
    page.evaluate("padSeatDone.click(); window.__down[0] = [1]; flushInput()")  # 창 안에서 다 뗀 패드는 닫히자마자 눌러도 게임에 감
    _play(page, 0, [])
    assert srv.presses() == [[0, "A"]]
    assert _owned(page) == [[], []] and _seats(page) == [0, 1] and _saved(page) == []
    page.evaluate("setOwnSeats(gpKey(getPads()[1]), [0, 1], true); renderSlotSources(true)")
    page.locator("#slotSources select").nth(1).select_option("3")  # 설정에서 한 자리를 고르면 그 자리만
    assert _saved(page) == []
    page.keyboard.press("Escape")
    page.wait_for_function("padSeat === null")
    assert [_press(page, srv, i) for i in (0, 1)] == [[0], [3]] and page.errors == other.errors == []


def test_seat_bar_asks_which_pad_plays_the_seat(browser, srv):
    """패드가 둘이면 자리 바가 늘 첫 패드를 옮기던 버그: 누른 패드가 그 자리도 맡고 옮겨 감."""
    page = _device(browser, srv, pads=(0, 1))
    _bar(page, 2)
    assert page.evaluate(OPEN) and "3P" in page.evaluate("document.getElementById('padSeatTitle').textContent")
    assert not page.is_visible("#padSeatFoot")
    lit = "[...document.querySelectorAll('#padSeatList button')].map((b) => b.classList.contains('on'))"
    _play(page, 1, [A])
    assert page.evaluate(lit) == [False, True]  # 누르고 있는 패드가 밝음
    _play(page, 1, [A, L], [A, L, R])
    assert not page.evaluate(OPEN) and _seats(page) == [0, 2] and _owned(page) == [[], [1, 2]]
    assert page.evaluate("document.getElementById('slotToast').textContent") == "3P 조작 중"
    assert not page.evaluate("Boolean(document.activeElement.closest('#seatBar'))")  # 눌러서 열었으면 화살표 키가 자리 바에 묶이지 않음
    page.wait_for_timeout(300)
    assert srv.presses() == []  # 닫힌 뒤에도 다 뗄 때까지는 게임에 가지 않음
    _play(page, 1, [], [A], [])
    assert srv.presses() == [[2, "A"]]
    _play(page, 0, [A])  # 다른 패드가 버튼을 쥔 채 창이 열렸다 닫힘: 그 패드만 뗄 때까지 막힘
    page.evaluate("openPadSeats(2)")
    _chord(page, 1)
    assert srv.presses() == [[0, "A"]]
    _play(page, 1, [A], [])
    _play(page, 0, [A, L], [], [A], [])
    assert srv.presses() == [[2, "A"], [0, "A"]] and _owned(page) == [[], [1, 2]]
    _bar(page, 2)  # 다른 패드가 앉아 있는 자리면 맞바꿈
    _chord(page, 0)
    assert _seats(page) == [2, 0] and _owned(page) == [[], [0, 1]] and srv.presses() == []
    page.focus('#seatBar [aria-checked="true"]')
    page.keyboard.press("Enter")
    assert page.evaluate(OPEN)
    page.keyboard.press("Escape")
    page.keyboard.press("ArrowLeft")  # 화살표는 초점만
    assert not page.evaluate(OPEN) and _seats(page) == [2, 0]
    page.keyboard.press("Enter")  # 2P 를 맡고 1P 에 가 있는 패드: 묻지 않고 옮김
    assert not page.evaluate(OPEN) and _seats(page) == [2, 1] and _owned(page) == [[], [0, 1]]
    page.evaluate("window.__unplug(1)")  # 패드가 하나면 묻지 않고 바로
    _bar(page, 1)
    assert not page.evaluate(OPEN) and _seats(page) == [1] and page.errors == []


@four
def test_seat_bar_moves_the_pad_that_plays_that_seat(browser, srv):
    """자리를 나눠 두었으면 묻지 않음. 맡은 자리가 있는 패드를 다른 패드의 자리로 옮기면 두 자리를 맞바꿈."""
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("setOwnSeats(gpKey(getPads()[0]), [0, 2], true); selectBarSlot(2)")
    assert _seats(page) == [2, 1] and not page.evaluate(OPEN)
    _bar(page, 1)
    _chord(page, 0)
    assert _seats(page) == [1, 2] and _owned(page) == [[0, 1], []] and _saved(page) == ["0,1"]
    _bar(page, 3)  # 아무도 안 맡은 자리는 더 맡음. 다시 열어도 그대로
    _chord(page, 0)
    assert _seats(page) == [3, 2] and _owned(page) == [[0, 1, 3], []]
    _reload(page, pads=(0, 1))
    assert _seats(page) == [3, 2] and _owned(page) == [[0, 1, 3], []] and page.errors == []


@four
def test_a_pad_that_borrowed_a_seat_keeps_it_when_given_another(browser, srv):
    """셋째 패드가 비어 있던 첫 패드의 3P 에 앉아 있다가 4P 를 더 맡으면, 3P 도 이제 그 패드의 것."""
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true)); window.__plug(2); window.__unplug(1)")
    assert _seats(page) == [0, 2]
    _bar(page, 3)
    _chord(page, 2)
    assert _seats(page) == [0, 3] and _owned(page) == [[], [2, 3]]
    page.evaluate("window.__plug(1)")
    assert _owned(page) == [[], [2, 3], []] and page.errors == []


def test_number_rumble_only_where_the_pad_can_rumble(browser, srv):
    """같은 이름의 패드 둘, 둘째는 진동이 없음."""
    page = _device(browser, srv, pads=(0, 1), extra=PADS.replace("vibrationActuator: {", "vibrationActuator: i === 1 ? null : {"))
    assert _buzz(page) == [1, 0]
    # 알리는 중에 또 옮기면 쉬었다가 새 번호만. 그동안 게임 진동은 쉼
    assert page.evaluate("""async () => { const [pad] = getPads(), wait = (ms) => new Promise((r) => setTimeout(r, ms));
      buzzPad(pad, 4); await wait(50); buzzPad(pad, 3); await wait(250); const pulses = window.__buzz[0].length;
      for (const v of [1, 0]) { handleRumbleMessage({ rumble: [v, v], s: 0 }); await wait(30); }
      return [pulses, window.__fx]; }""") == [1, {}]
    assert _buzz(page) == [1 + 3, 0]
    srv.rumble([0], 300)
    page.wait_for_function("window.__fx[0] > 0")
    page.evaluate("window.__unplug(0)")
    page.wait_for_timeout(50)
    page.evaluate("window.__plug(0)")  # 다시 붙으면 또 번호로 알림
    assert _buzz(page) == [0, 1]
    _open(page)
    for i in (1, 0):
        _chord(page, i)
    page.evaluate("window.__unplug(0)")  # 묻는 중에 빠지면 목록에서도 빠짐
    page.wait_for_timeout(100)
    assert page.locator("#padSeatList button").count() == 1
    _chord(page, 1)
    assert not page.evaluate(OPEN) and _owned(page) == [[]] and page.errors == []  # 혼자면 묶지 않음
    page.evaluate("window.__plug(0)")
    assert _owned(page) == [[0, 2], []] and _seats(page) == [0, 1]


def test_unknown_layout_pad_uses_the_buttons_picked_in_remapping(browser, srv):
    pads, pad_id = _kind("unknown-raw")
    page = _device(browser, srv, pads=(0, 1), extra=pads)
    page.evaluate("(id) => { for (const [b, i] of [['L', 6], ['R', 7]]) setPadButton(id, b, i); }", pad_id)
    _bar(page, 2)
    assert "L + R" in page.evaluate(ASK)
    _chord(page, 1)  # 표준 번호(4 · 5)는 L · R 이 아님
    assert page.evaluate(OPEN)
    _play(page, 1, [6], [6, 7], [])
    assert not page.evaluate(OPEN) and _seats(page) == [0, 2] and page.errors == []
