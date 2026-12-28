"""한 기기의 패드 여러 개가 자리를 나누는 것: 위쪽 자리 바 · 자리 정하기 창 · 번호 진동.
실제 server.py(가짜 nxbt)에 가짜 패드로 붙어, 스위치에서 눌린 버튼과 패드가 받은 진동을 봄."""
import json

import pytest

pytest.importorskip("playwright.sync_api")
from test_web_combo import A, DUALSENSE, KINDS, L, PLUS, R, _combo, _kind, _seats  # noqa: E402
from test_web_multi import PADS, _device, _press, _reload, browser, srv  # noqa: E402,F401 (browser · srv 는 픽스처)

OPEN = "padSeatDlg.open"
TOAST = "slotToast.textContent"
FOCUS = "document.activeElement.dataset.slot ?? document.activeElement.id"
PRESS = "패드의 L1 + R1 을 함께 누르세요"
TOO = f"{PRESS}. 자리가 있는 패드로 눌러도 됩니다"
KBD = "화면 컨트롤러 · 키보드"
KBD_SEAT = "getSourceSlot(KBD_TOUCH_KEY)"
four = pytest.mark.parametrize("srv", [4], indirect=True)
# 태블릿 한 대에 듀얼센스(0번)와 T50(1번, Xbox 패드로 잡힘)
T50 = f"{{ const all = navigator.getGamepads; navigator.getGamepads = () => all().map((g) => (g.index === 1 ? {{ ...g, id: '{KINDS['xbox'][0]}' }} : g)); }}"
TABLET = {"extra": T50, "viewport": {"width": 1180, "height": 820}, "has_touch": True}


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


def _card(page, seat):
    page.click(f"#padSeatCards button >> nth={seat}")


def _pick(page, i):
    """창에 보이는 i 번째 이름을 눌러 고름."""
    page.click(f"#padSeatList button >> nth={i}")


def _win(page, *names):
    """창에 보이는 글자(안 보이는 것은 None). 이름을 안 주면 모두."""
    got = page.evaluate("""() => { const text = (e) => (e.checkVisibility({ visibilityProperty: true }) ? e.innerText.replace(/\\s+/g, ' ').trim() : null);
      return { who: text(padSeatTitle), how: text(padSeatHow), cards: [...padSeatCards.children].map(text), pads: [...padSeatList.children].map(text), done: text(padSeatDone), said: padSeatSaid.textContent }; }""")
    return got[names[0]] if len(names) == 1 else [got[n] for n in names or got]


def _lit(page):
    """위쪽 바에서 켜진 자리들."""
    return page.evaluate("[...seatRadios.children].flatMap((b, i) => (b.getAttribute('aria-pressed') === 'true' ? [i] : []))")


def _rows(page):
    """설정의 패드 줄: 이름과 자리들. 지금 자리(굵은 글자)에는 * 를 붙임."""
    return page.evaluate("[...slotSources.children].map((li) => [li.firstChild.textContent, ...[...li.lastChild.children].map((s) => (s.matches('strong') ? '*' : '') + s.textContent)])")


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
def test_tapping_a_seat_asks_and_the_pad_that_presses_takes_it(browser, srv):
    """위쪽 3P 를 누르고 1번 패드가 L1 + R1: 1P 도 3P 도 그 패드의 것. 그 뒤 1P 는 묻지 않고, 남이 쓰는 자리는 두 패드의 자리를 통째로 맞바꿈."""
    page = _device(browser, srv, pads=(0, 1))
    assert _buzz(page) == [1, 2] and _lit(page) == [0, 1]  # 붙으면 자리 번호만큼
    _bar(page, 2)
    assert _win(page, "who", "how", "cards", "done", "said") == ["3P 할 사람", TOO, [None] * 4, None, ""] and page.evaluate(TOAST) == ""
    assert _win(page, "pads") == ["DualSense #1 1P", "DualSense #2 2P", f"{KBD} 1P"]
    _play(page, 0, [A])
    assert page.evaluate("[...padSeatList.children].map((b) => b.classList.contains('on'))") == [True, False, False]  # 누르고 있는 패드가 밝음
    _play(page, 0, [A, L], [A, L, R])
    assert not page.evaluate(OPEN) and page.evaluate(TOAST) == "DualSense #1 → 3P. 1P 도 그대로 맡습니다"
    assert _seats(page) == [2, 1] and _owned(page) == [[0, 2], []] and _saved(page) == ["0,2"] and _lit(page) == [1, 2]
    assert not page.evaluate("Boolean(document.activeElement.closest('#seatBar'))")  # 눌러서 열었으면 화살표 키가 자리 바에 묶이지 않음
    page.wait_for_timeout(300)
    assert srv.presses() == []  # 닫힌 뒤에도 다 뗄 때까지는 게임에 가지 않음
    _play(page, 0, [], [A], [])
    assert srv.presses() == [[2, "A"]] and _buzz(page) == [3, 0]
    page.wait_for_function("slotsInfo.map((s) => s.claimed.you).join() === 'true,true,true,false'")  # 지금 안 앉은 1P 도 이 기기의 자리로 남음

    _bar(page, 0)
    assert not page.evaluate(OPEN) and page.evaluate(TOAST) == "DualSense #1 → 1P" and _seats(page) == [0, 1]
    _bar(page, 3)
    _chord(page, 1)
    _bar(page, 1)
    assert not page.evaluate(OPEN) and _seats(page) == [0, 1] and _owned(page) == [[0, 2], [1, 3]]
    _buzz(page)
    _bar(page, 0)
    assert _win(page, "how") == f"{PRESS}. 1P 를 쓰던 패드와 자리를 맞바꿉니다"
    _chord(page, 1)
    assert page.evaluate(TOAST) == "2P ↔ 1P" and _seats(page) == [1, 0] and _owned(page) == [[1, 3], [0, 2]]
    assert _buzz(page) == [2, 1]  # 옮긴 패드마다 한 묶음
    _bar(page, 0)
    _chord(page, 1)  # 그 자리에 있던 패드가 누르면 그대로
    assert page.evaluate(TOAST) == "DualSense #2 → 1P" and _seats(page) == [1, 0] and _owned(page) == [[1, 3], [0, 2]]
    assert _buzz(page) == [0, 1] and srv.presses() == []
    _bar(page, 1)
    _pick(page, 2)  # 터치 · 키보드는 같은 자리에 앉을 뿐, 패드의 자리를 뺏지 않음
    assert page.evaluate(KBD_SEAT) == 1 and _seats(page) == [1, 0] and _owned(page) == [[1, 3], [0, 2]]
    _reload(page, pads=(0, 1))  # 다시 열어도 그대로
    assert _seats(page) == [1, 0] and _owned(page) == [[1, 3], [0, 2]] and page.errors == []


@four
def test_assigning_from_settings_asks_every_seat_and_closes_by_itself(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    _buzz(page)
    _open(page)
    assert _win(page) == ["1P 할 사람", PRESS, ["1P 정하는 중…", "2P 아직 없음", "3P 아직 없음", "4P 아직 없음"], ["DualSense #1", "DualSense #2", KBD], None, ""]
    _play(page, 0, [A], [L], [], [R], [])  # 하나씩 누른 것은 아님
    assert _win(page, "who") == "1P 할 사람"
    _play(page, 0, [L], [L, R], [R], [L, R], [L, R, A])
    page.wait_for_timeout(700)  # 다 떼기 전에는 다시 눌러도 다음 자리를 받지 않음
    assert _win(page, "who", "how", "done", "said") == ["2P 할 사람", PRESS, "이대로 저장 Options", f"1P는 DualSense #1. 2P 할 사람. {PRESS}"]
    _play(page, 0, [])
    _chord(page, 1)
    assert _win(page, "who", "how", "cards") == ["3P 할 사람", TOO, ["1P DualSense #1", "2P DualSense #2", "3P 정하는 중…", "4P 아직 없음"]]
    _chord(page, 0)
    assert _owned(page) == [[], []]  # 끝날 때 한꺼번에 바뀜
    _chord(page, 1)
    _chord(page, 0)  # 끝 화면에서 누른 것은 받지 않음
    assert _win(page) == ["모두 정했습니다", "잠시 뒤 닫힙니다. 고치려면 자리를 누르세요", ["1P DualSense #1", "2P DualSense #2", "3P DualSense #1", "4P DualSense #2"], [None] * 3,
                          "이대로 저장 Options", "4P는 DualSense #2. 모두 정했습니다"]
    page.wait_for_function(f"!{OPEN}")
    assert _seats(page) == [0, 1] and _owned(page) == [[0, 2], [1, 3]]
    assert _rows(page) == [["DualSense #1", "*1P", "3P"], ["DualSense #2", "*2P", "4P"], [KBD, "*1P"]]
    assert _buzz(page) == [1 + 3, 2 + 4]  # 받을 때마다. 끝나고 또 울리지 않음
    page.keyboard.press("Escape")
    assert srv.presses() == [], "정하는 동안 누른 것은 게임에 가지 않아야 함"
    assert page.evaluate("slotsInfo.map((s) => s.claimed.you)") == [True] * 4

    for pad, shoulder, want in ((0, R, [2, 1]), (0, R, [0, 1]), (1, L, [0, 3]), (1, R, [0, 1]), (1, R, [0, 3])):
        _combo(page, pad, shoulder)  # 단축키는 맡은 자리 사이만
        assert _seats(page) == want
    assert srv.presses() == [] and [_press(page, srv, i) for i in (0, 1)] == [[0], [3]]
    _reload(page, pads=(1, 0))  # 다시 열면 기억한 자리로, 번호로 알림
    assert _owned(page) == [[1, 3], [0, 2]] and _buzz(page) == [4, 1]
    assert page.errors == []


@four
def test_cancel_changes_nothing_and_cards_skip_or_fix(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    other = _device(browser, srv, pads=(0,))  # 다른 기기가 3P 를 씀
    assert _press(other, srv, 0) == [2] and srv.presses() == [[2, "A"]]
    page.wait_for_function("otherClaimersCount(slotsInfo[2])")
    _open(page)
    leave = [lambda: page.click("#padSeatClose"), lambda: page.keyboard.press("Escape")]
    for go in leave:  # 묻는 도중에 닫으면 그대로
        _chord(page, 1)
        go()
        assert not page.evaluate(OPEN) and _seats(page) == [0, 1] and _saved(page) == []
        page.click("#padSeatBtn")
    for go, picks, seats, saved in zip(leave, [(1, 0, 1), (0, 1, 1)], [[1, 0], [0, 1]], ["0,3", "1,3"]):  # 다 정한 화면은 어떻게 닫아도 저장
        for i in picks:
            _pick(page, i)
        assert _win(page, "who") == "모두 정했습니다"
        go()
        assert not page.evaluate(OPEN) and _seats(page) == seats and _saved(page) == [saved]
        page.evaluate("setSourceSlot(gpKey(getPads()[1]), 3)")
        page.wait_for_timeout(1900)
        assert _seats(page) == [seats[0], 3]  # 저절로 닫으려던 타이머가 나중에 또 적지 않음
        page.click("#padSeatBtn")
    page.mouse.click(4, 4)  # 바깥을 누르거나, 하나도 안 정하고 Options 를 누르면 안 닫힘
    _play(page, 0, [PLUS], [])
    assert page.evaluate(OPEN)
    _chord(page, 1)
    _card(page, 3)  # 2P 는 건너뜀
    _pick(page, 1)
    assert _win(page, "who", "cards") == ["2P 할 사람", ["1P DualSense #2", "2P 정하는 중…", "3P 다른 기기", "4P DualSense #2"]]  # 건너뛴 자리로 돌아옴
    _card(page, 2)  # 다른 기기가 쓰는 자리는 카드를 눌러야 물음
    assert _win(page, "how", "said") == [how := f"{PRESS}. 다른 기기도 쓰는 자리입니다. 맡으면 함께 조작합니다", f"3P 할 사람. {how}"]
    _card(page, 1)
    _pick(page, 2)
    assert _win(page, "who", "cards") == ["모두 정했습니다", ["1P DualSense #2", f"2P {KBD}", "3P 다른 기기", "4P DualSense #2"]]
    _card(page, 0)  # 끝 화면에서 고침
    assert _win(page, "who") == "1P 할 사람"
    page.wait_for_timeout(1900)
    assert page.evaluate(OPEN)  # 고치는 동안에는 저절로 닫히지 않음
    _chord(page, 0)
    assert _win(page, "who", "cards") == ["모두 정했습니다", ["1P DualSense #1", f"2P {KBD}", "3P 다른 기기", "4P DualSense #2"]]
    _play(page, 1, [PLUS])  # 패드의 Options 로 기다리지 않고 끝냄
    assert not page.evaluate(OPEN) and _seats(page) == [0, 3] and page.evaluate(KBD_SEAT) == 1
    _play(page, 1, [])
    assert srv.presses() == []

    page.click("#padSeatBtn")
    _pick(page, 2)
    page.click("#padSeatDone")  # 안 누른 패드는 아무도 안 맡은 자리로
    assert page.evaluate(KBD_SEAT) == 0 and _seats(page) == [1, 3] and _saved(page) == []
    page.click("#padSeatBtn")
    _chord(page, 0)
    # 창에서 쥔 버튼은 뗄 때까지 안 가고, 창 안에서 다 뗀 패드는 닫히자마자 눌러도 게임에 감
    page.evaluate("window.__down[1] = [1]; flushInput(); padSeatDone.click(); window.__down[0] = [1]; flushInput()")
    for i in (0, 1):
        _play(page, i, [])
    assert srv.presses() == [[0, "A"]] and page.errors == other.errors == []


def _phone(browser, srv, page):
    """자리를 안 맡고 화면만 켠 다른 기기. 부르면 그 기기가 그 자리들을 맡고, page 가 그것을 알 때까지 기다림."""
    phone = _device(browser, srv)
    phone.evaluate("seatDlg.close()")

    def sit(*seats):
        phone.wait_for_function("(s) => ws?.readyState === 1 && (ws.send(JSON.stringify({ seat: s })), true)", arg=seats)
        page.wait_for_function("(s) => slotsInfo.every((info, i) => (otherClaimersCount(info) > 0) === s.includes(i))", arg=seats)
        page.evaluate("() => new Promise(requestAnimationFrame)")  # 창은 화면을 그릴 때 고침

    return sit


def _stay(page):
    """끝 화면이 저절로 닫힐 때까지의 시간만 적고 닫지는 않음."""
    page.evaluate("""() => { const wait = setTimeout; window.__closing = [];
      window.setTimeout = (f, ms, ...a) => (f === finishPadSeats ? (window.__closing.push(ms), 0) : wait(f, ms, ...a)); }""")


def _drop(page, ago=0):
    """와이파이가 끊김(1초 뒤 페이지가 다시 연결함). 서버는 아직 몰라 옛 연결의 자리를 다른 기기처럼 셈. ago: 마지막 상태를 받은 지 이만큼(ms) 지난 것으로 봄."""
    page.evaluate("""(ago) => { const id = youId; (window.__old ??= []).push(ws); ws.onmessage = ws.onclose = ws = null; wsHeardAt = performance.now() - ago; onWsClosed();
      window.__back = () => youId !== id && slotsInfo.some((s) => s.claimed.you); }""", ago)


def _back(page):
    page.wait_for_function("window.__back()")
    page.evaluate("() => new Promise(requestAnimationFrame)")


def _forget(page):
    """서버가 옛 연결이 끊긴 것을 알아챔."""
    page.evaluate("window.__old.splice(0).forEach((w) => w.close())")


@four
def test_a_seat_another_device_takes_while_assigning_is_not_saved(browser, srv):
    """차례로 정하는 중에 다른 기기가 앉음: 정한 자리면 카드에서 빼고, 묻던 자리면 다음 자리를 물음. 글과 화면 낭독기로 알리고 겹쳐 저장하지 않음."""
    page = _device(browser, srv, pads=(0, 1))
    sit = _phone(browser, srv, page)
    lost = "방금 다른 기기가 {} 를 맡았습니다"
    _open(page)
    for i in (0, 1, 0):
        _chord(page, i)
    sit(2)
    assert _win(page, "who", "how", "cards") == ["4P 할 사람", how := f"{lost.format('3P')}. {TOO}", ["1P DualSense #1", "2P DualSense #2", "3P 다른 기기", "4P 정하는 중…"]]
    assert _win(page, "said") == f"4P 할 사람. {how}"
    sit(2, 3)  # 묻던 자리: 더 물을 자리가 없음
    how = f"{lost.format('4P')}. 잠시 뒤 닫힙니다. 고치려면 자리를 누르세요"
    assert _win(page, "who", "how", "said") == ["모두 정했습니다", how, f"모두 정했습니다. {how}"]
    page.wait_for_function(f"!{OPEN}")
    assert _seats(page) == [0, 1] and _saved(page) == []

    sit()
    _stay(page)
    page.click("#padSeatBtn")
    for i in (0, 1, 0, 1):
        _chord(page, i)
    assert _win(page, "who") == "모두 정했습니다"
    sit(1, 2)  # 끝 화면에서: 읽을 틈을 더 줌
    assert _win(page, "how", "cards") == [f"{lost.format('2P · 3P')}. 잠시 뒤 닫힙니다. 고치려면 자리를 누르세요", ["1P DualSense #1", "2P 다른 기기", "3P 다른 기기", "4P DualSense #2"]]
    assert page.evaluate("window.__closing") == [1800, 3600]
    page.evaluate("finishPadSeats()")
    assert _seats(page) == [0, 3] and _saved(page) == []
    page.wait_for_function("slotsInfo.map((s) => s.claimed.you).join() === 'true,false,false,true'")

    page.click("#padSeatBtn")
    sit(1)  # 3P 가 남: 빈 자리만 물음
    _chord(page, 1)
    assert _win(page, "who") == "3P 할 사람"
    _card(page, 1)  # 다른 기기가 쓰는 줄 알고 고른 자리는 같이 씀
    _chord(page, 0)
    sit(0, 1)  # 2번 패드는 하나뿐인 자리를 잃음
    assert _win(page, "who", "cards") == ["3P 할 사람", ["1P 다른 기기", "2P DualSense #1", "3P 정하는 중…", "4P 아직 없음"]]
    page.click("#padSeatDone")
    assert _seats(page) == [1, 2] and page.errors == []  # 못 받은 패드는 빈 자리로


@four
def test_nothing_is_saved_when_every_seat_is_taken_while_assigning(browser, srv):
    """하나도 못 정했는데 모두 다른 기기가 앉으면 끝내지 않고 계속 물음: 다 정한 줄 알고 지금 자리까지 지우지 않게."""
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true))")
    sit = _phone(browser, srv, page)
    _open(page)
    _chord(page, 1)
    sit(0, 1, 2, 3)
    assert _win(page, "who", "done") == ["2P 할 사람", None]
    page.wait_for_timeout(1900)
    assert page.evaluate(OPEN) and _owned(page) == [[0, 2], [1, 3]] and page.errors == []


@four
def test_a_taken_seat_stays_announced_until_the_window_closes(browser, srv):
    """다른 기기가 앉았다는 글은 다음 L1 + R1 에 지워지지 않고 끝 화면까지 남음. 자리를 눌러 고치기 시작하면 지움."""
    page = _device(browser, srv, pads=(0, 1))
    sit = _phone(browser, srv, page)
    _stay(page)
    lost = "방금 다른 기기가 1P 를 맡았습니다. "
    _open(page)
    _chord(page, 0)
    sit(0)
    for i, who in ((1, "3P 할 사람"), (0, "4P 할 사람"), (1, "모두 정했습니다")):
        _chord(page, i)
        assert _win(page, "who") == who and _win(page, "how").startswith(lost) and f"{who}. {lost}" in _win(page, "said")
    _card(page, 3)
    assert _win(page, "who", "how") == ["4P 할 사람", TOO]
    _chord(page, 0)
    assert _win(page, "how") == "잠시 뒤 닫힙니다. 고치려면 자리를 누르세요"
    assert page.evaluate("window.__closing") == [3600, 1800] and page.errors == []


@four
def test_reconnecting_while_assigning_is_not_another_device(browser, srv):
    """정하는 중에 와이파이가 끊겼다 붙음: 서버에 몇 초 남은 내 옛 연결 때문에 알리거나, 정한 자리를 빼거나, 내 자리를 건너뛰지 않음."""
    page = _device(browser, srv, pads=(0, 1))
    sit = _phone(browser, srv, page)
    _stay(page)
    _bar(page, 0)
    _drop(page)
    _back(page)
    assert _win(page, "who", "how") == ["1P 할 사람", f"{PRESS}. 1P 를 쓰던 패드와 자리를 맞바꿉니다"]
    page.keyboard.press("Escape")
    assert "다른 기기" not in page.inner_text("#seatRadios")
    _open(page)
    _chord(page, 0)
    _drop(page)  # 서버에 옛 연결이 둘
    _back(page)
    assert _win(page, "who", "how", "cards") == ["2P 할 사람", PRESS, ["1P DualSense #1", "2P 정하는 중…", "3P 아직 없음", "4P 아직 없음"]]
    for i in (1, 0, 1):
        _chord(page, i)
    _drop(page, ago=6000)
    _back(page)
    assert _win(page, "who", "how") == ["모두 정했습니다", "잠시 뒤 닫힙니다. 고치려면 자리를 누르세요"]
    _forget(page)
    page.evaluate("finishPadSeats()")
    assert _seats(page) == [0, 1] and sorted(_saved(page)) == ["0,2", "1,3"]

    # 다른 기기와 같이 쓰는 줄 알고 고른 자리: 옛 연결이 지워질 때가 지나도 새로 앉은 것으로 보지 않음
    page.evaluate("clearAllSourceOverrides()")
    sit(0)
    page.click("#padSeatBtn")
    _card(page, 0)
    _chord(page, 0)
    _drop(page, ago=6000)
    _back(page)
    _forget(page)
    page.wait_for_function("performance.now() > oldSeats.get(1) + 1200")
    assert _win(page, "who", "how") == ["2P 할 사람", PRESS] and page.evaluate("padSeat.picks.has(0)") and page.errors == []


@four
def test_another_device_that_sits_down_while_disconnected_is_announced(browser, srv):
    """끊긴 사이 진짜 다른 기기가 앉음: 정해 둔 빈 자리면 바로, 내가 앉아 있던 자리면 서버에 내 옛 연결이 남아 있을 때가 지난 뒤에 알림."""
    page = _device(browser, srv, pads=(0, 1))
    sit = _phone(browser, srv, page)
    _open(page)
    for i in (0, 1, 0):
        _chord(page, i)
    _drop(page, ago=6000)
    sit(2)
    assert _win(page, "how", "cards") == [f"방금 다른 기기가 3P 를 맡았습니다. {TOO}", ["1P DualSense #1", "2P DualSense #2", "3P 다른 기기", "4P 정하는 중…"]]
    _forget(page)
    sit(0, 2)
    assert _win(page, "how", "cards") == [f"방금 다른 기기가 1P 를 맡았습니다. {PRESS}", ["1P 다른 기기", "2P DualSense #2", "3P 다른 기기", "4P 정하는 중…"]]
    assert page.errors == []


@four
def test_the_seat_asked_from_the_bar_is_taken_by_another_device(browser, srv):
    """위쪽 바에서 비어 있던 4P 를 눌러 묻는 사이 다른 기기가 앉음: 닫고 알림. 다시 누르면 같이 쓰는지 물음."""
    page = _device(browser, srv, pads=(0, 1))
    sit = _phone(browser, srv, page)
    _bar(page, 3)
    sit(2)  # 묻지 않은 자리는 상관없음
    assert page.evaluate(OPEN)
    page.evaluate("""() => { const show = showSlotToast; showSlotToast = (text, ms) => { window.__ms = ms; show(text, ms); };
      wakeChrome.until = 0; wakeChrome(0); setSeatBarDim(true); }""")
    page.wait_for_function("document.body.classList.contains('chrome-idle')")  # 묻는 동안 위쪽 바가 숨음
    sit(3)
    assert not page.evaluate(OPEN) and page.evaluate(TOAST) == "방금 다른 기기가 4P 를 맡았습니다"
    assert page.evaluate("[document.body.classList.contains('chrome-idle'), seatBar.classList.contains('dim'), window.__ms]") == [False, False, 4000]  # 다시 누를 바가 보이고, 읽을 틈이 있음
    assert _seats(page) == [0, 1] and _saved(page) == []
    _bar(page, 3)
    assert _win(page, "how") == f"{PRESS}. 다른 기기도 쓰는 자리입니다. 맡으면 함께 조작합니다"
    page.wait_for_timeout(1100)  # 서버는 매초 상태를 보냄
    _chord(page, 0)
    assert _seats(page) == [3, 1] and _saved(page) == ["0,3"] and page.errors == []


@four
def test_giving_a_seat_saves_only_the_seats_that_were_picked(browser, srv):
    """단축키로 가서 눌러 배운 자리는 창에서 4P 를 더 맡아도 저장하지 않음: 지금은 셋 다 오가고, 다음에 켜면 하던 자리와 4P 만."""
    page = _device(browser, srv, pads=(0, 1))

    def learn_and_give(i, way):
        _combo(page, i, way)
        _press(page, srv, i)
        _bar(page, 3)
        _chord(page, i)

    learn_and_give(0, R)
    assert page.evaluate(TOAST) == "DualSense #1 → 4P. 1P · 3P 도 그대로 맡습니다"
    assert _seats(page) == [3, 1] and _owned(page) == [[0, 2, 3], []] and _saved(page) == ["0,3"]
    _combo(page, 0, L)  # 배운 3P 에 있다가 꺼도 저장한 첫 자리에서 시작함
    assert _seats(page) == [2, 1]
    _reload(page, pads=(0, 1))
    assert _seats(page) == [0, 1] and _owned(page) == [[0, 3], []]

    page.evaluate("clearAllSourceOverrides(); getPads().forEach((g, i) => setSourceSlot(gpKey(g), i * 2))")  # 1P 와 3P 에서
    learn_and_give(1, L)  # 3P 에서 하다 배운 2P 가 더 앞이어도 하던 3P 를 저장함
    assert _seats(page) == [0, 3] and _owned(page) == [[], [1, 2, 3]] and _saved(page) == ["2,3"]
    # 맞바꾸거나 다른 패드에게 넘겨도 배운 자리가 저장한 자리로 바뀌지 않음
    page.evaluate("moveSource(gpKey(getPads()[0]), 1)")  # 1P 와 배운 2P 를 맞바꿈
    assert _owned(page)[1] == [0, 2, 3] and _saved(page) == ["2,3"]
    page.evaluate("moveSource(gpKey(getPads()[0]), 2)")  # 2P 와 저장한 3P 를 맞바꿈
    assert _owned(page)[1] == [0, 1, 3] and _saved(page) == ["1,3"]
    _bar(page, 3)
    _chord(page, 0)  # 앉아 있는 2번 패드와 통째로
    assert _seats(page) == [3, 2] and _owned(page) == [[0, 1, 3], []] and _saved(page) == ["1,3"]
    page.evaluate("giveSeats(gpKey(getPads()[1]), [2, 1], true)")  # 저장한 자리를 다른 패드가 맡음
    assert _owned(page) == [[0, 3], [1, 2]] and _saved(page) == ["1,2"] and page.errors == []


@four
def test_a_learned_seat_is_saved_once_it_is_picked(browser, srv):
    """단축키로 배운 자리라도 창에서 고르거나, 하나 남은 자리가 되거나, 새로 정한 뒤 앉은 자리면 저장함."""
    page = _device(browser, srv, pads=(0, 1))

    def learn():
        page.evaluate("clearAllSourceOverrides(); getPads().forEach((g, i) => setSourceSlot(gpKey(g), i))")
        _combo(page, 0, R)
        _press(page, srv, 0)
        assert _owned(page) == [[0, 2], []] and _saved(page) == []

    learn()
    _combo(page, 0, L)
    page.evaluate("assignSeat(gpKey(getPads()[0]), 2, true)")  # 1P 로 돌아와 배운 3P 를 창에서도 고름
    page.evaluate("moveSource(gpKey(getPads()[1]), 0)")
    assert _owned(page) == [[1, 2], []] and _saved(page) == ["1,2"]
    learn()
    page.evaluate("const [a, b] = getPads().map(gpKey); assignSeat(b, 0, true); assignSeat(a, 3, true)")  # 1P 를 넘겨 3P 만 남음
    assert _owned(page) == [[2, 3], [0, 1]] and sorted(_saved(page)) == ["0,1", "2,3"]
    learn()
    page.evaluate("clearAllSourceOverrides(); getPads().forEach((g, i) => setSourceSlot(gpKey(g), [2, 0][i])); assignSeat(gpKey(getPads()[0]), 3, true)")
    assert _owned(page) == [[2, 3], []] and _saved(page) == ["2,3"] and page.errors == []


@four
def test_a_press_counts_once_and_only_after_letting_go(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("window.__down[0] = [4, 5]; openPadSeats()")  # 열 때 이미 쥐고 있던 패드
    page.wait_for_timeout(200)
    assert _win(page, "who") == "1P 할 사람"
    again = page.evaluate("""async () => { const frame = () => new Promise(requestAnimationFrame), at = [];
      for (const n of [1, 2]) { window.__down[0] = []; await frame(); await frame(); window.__down[0] = [4, 5]; for (let i = 0; i < 600 && padSeat.picks.size < n; i++) await frame(); at.push(padSeat.lastAt); }
      return at[1] - at[0]; }""")
    assert again >= 700  # 떼자마자 다시 눌러도 0.7초 안에는 받지 않음
    page.evaluate("padSeatDlg.close(); window.__down[0] = []")
    page.evaluate("openPadSeats(3); window.__down[2] = [4, 5]; window.__plug(2)")  # 버튼을 눌러 이제 막 보인 패드도 받음. 저절로 받은 3P 는 더하지 않음
    page.wait_for_function(f"!{OPEN}")
    assert _seats(page) == [0, 1, 3] and _owned(page) == [[], [], []] and page.evaluate(TOAST) == "DualSense #3 → 4P"
    _play(page, 2, [])
    page.evaluate("openPadSeats(2); window.__down[0] = window.__down[1] = [4, 5]; padSeatPoll(); flushInput()")
    for i in (0, 1):
        _play(page, i, [])
    assert _seats(page) == [2, 1, 3] and srv.presses() == []  # 둘이 같은 순간에 누르면 하나만 받고, 둘 다 게임에는 안 감
    page.evaluate("() => { openPadSeats(); const get = navigator.getGamepads; navigator.getGamepads = () => get().map((g) => ({ ...g, axes: [1, 0, 0, 0] })); }")
    for want in ([0] * 4, [0, 100, 100, 100]):  # 스틱도 창이 닫힌 뒤에만
        page.wait_for_timeout(200)
        assert [p and p["L_STICK"]["X_VALUE"] for p in json.loads(srv.get("__t/sent"))] == want
        page.evaluate("padSeatDlg.close()")
    assert page.errors == []


@four
def test_swapping_saves_only_the_seats_that_were_saved(browser, srv):
    """단축키로 가서 눌러 배운 자리는 창에서 맞바꿔도 저장하지 않음: 다음에 켰을 때 이 기기가 네 자리를 다 차지하지 않게."""
    page = _device(browser, srv, pads=(0, 1))
    for i in (0, 1):
        _combo(page, i, R)
        _press(page, srv, i)
    assert _seats(page) == [2, 3] and _owned(page) == [[0, 2], [1, 3]]
    for _ in range(2):  # 맡은 자리라 처음에는 옮기기만 하고, 다시 누르면 물음
        _bar(page, 0)
    _chord(page, 1)
    assert _seats(page) == [3, 0] and _owned(page) == [[1, 3], [0, 2]] and _saved(page) == []
    _reload(page, pads=(0, 1))
    assert _seats(page) == [1, 0] and _owned(page) == [[], []]
    # 2번만 창에서 정한 1P · 3P 는 저장된 채로 1번에게
    _bar(page, 2)
    _chord(page, 1)
    _combo(page, 0, R)
    _press(page, srv, 0)
    assert _owned(page) == [[1, 3], [0, 2]] and _saved(page) == ["0,2"]
    _bar(page, 2)
    _chord(page, 0)
    assert _owned(page) == [[0, 2], [1, 3]] and _saved(page) == ["0,2"]
    _reload(page, pads=(0, 1))
    assert _owned(page) == [[0, 2], []] and page.errors == []


@four
def test_a_pad_that_borrowed_a_seat_keeps_it_when_given_another(browser, srv):
    """셋째 패드가 비어 있던 첫 패드의 1P 에 앉아 있다가 4P 를 더 맡으면, 1P 도 이제 그 패드의 것. 그 전에는 빌린 것일 뿐."""
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true)); setSourceSlot(gpKey(getPads()[0]), 2); window.__plug(2); window.__unplug(1)")
    assert _seats(page) == [2, 0]
    _bar(page, 2)
    _chord(page, 0)  # 첫 패드가 3P 를 다시 눌러도 빌려준 1P 를 잃지 않음
    assert sorted(_saved(page)) == ["0,2", "1,3"]
    _bar(page, 3)
    _chord(page, 2)
    assert _seats(page) == [2, 3] and _owned(page) == [[], [0, 3]]
    page.evaluate("window.__plug(1)")
    assert _owned(page) == [[], [0, 3], []]
    page.evaluate("window.__unplug(1)")
    _bar(page, 1)
    _chord(page, 2)
    assert _owned(page) == [[], [0, 1, 3]]
    page.evaluate("window.__plug(1)")
    _bar(page, 0)
    page.evaluate("window.__unplug(1)")  # 1P 를 빌려 쓰던 패드가 묻는 사이에 빠지면, 맡은 자리를 다시 맡음
    _chord(page, 2)
    assert page.evaluate(TOAST) == "DualSense #3 → 1P. 2P · 4P 도 그대로 맡습니다" and _saved(page) == ["0,1,3"] and page.errors == []


@four
def test_touch_or_keyboard_can_be_picked_for_a_seat(browser, srv):
    """화면에서 "화면 컨트롤러 · 키보드"를 고름: 바에서는 그 자리로 옮기고(패드와 같은 자리도 됨), 차례로 정할 때는 여러 자리도 맡음."""
    page = _device(browser, srv, pads=(0, 1), has_touch=True)
    page.tap('#seatBar [data-slot="1"]')
    page.tap("#padSeatList button >> nth=2")
    assert not page.evaluate(OPEN) and page.evaluate(KBD_SEAT) == 1 and _seats(page) == [0, 1] and page.evaluate(TOAST) == f"{KBD} → 2P" and _saved(page) == []
    page.tap("#settingsBtn")
    page.tap('[data-page="pageSeats"]')
    page.tap("#padSeatBtn")
    for i in (0, 1, 2, 2):
        page.tap(f"#padSeatList button >> nth={i}")
    page.wait_for_function(f"!{OPEN}")
    assert _rows(page) == [["DualSense #1", "*1P"], ["DualSense #2", "*2P"], [KBD, "*3P", "4P"]]
    page.wait_for_function("slotsInfo.every((s) => s.claimed.you)")
    page.evaluate("settingsDlg.close()")
    _bar(page, 2)
    _pick(page, 2)  # 지금 있는 자리를 다시 고르면 그대로
    assert page.evaluate(KBD_SEAT) == 2 and _saved(page) == ["2,3"]
    _bar(page, 3)  # 맡은 자리면 묻지 않고 옮김
    assert not page.evaluate(OPEN) and page.evaluate(KBD_SEAT) == 3 and _seats(page) == [0, 1]
    # 3P 를 기억하는 패드가 돌아와도 비켜 감
    page.evaluate("localStorage.setItem('auto:' + gpKey(getPads()[0]).replace(/0$/, '2'), '2'); window.__unplug(1); window.__plug(2)")
    assert _seats(page) == [0, 1]
    _open(page)
    _pick(page, 0)
    page.click("#padSeatDone")  # 다시 정할 때 안 고르면 1P 로
    assert page.evaluate(KBD_SEAT) == 0 and _saved(page) == []
    page.click("#padSeatBtn")
    for i in (0, 2, 2, 2):
        _pick(page, i)
    page.click("#padSeatDone")  # 남은 자리가 없으면 안 고른 패드는 지금 비어 있는 3P 로
    assert page.evaluate(KBD_SEAT) == 1 and _seats(page) == [0, 2]
    # 빈 자리도 없으면 다른 패드가 아니라 터치 · 키보드와 같이 앉음
    assert page.evaluate("(applySlotsInfo(slotsInfo.slice(0, 2)), getPads().map((g) => getSourceSlot(gpKey(g))))") == [0, 1] and page.errors == []


@four
def test_keyboard_alone_goes_all_the_way(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    page.focus('#seatBar [data-slot="2"]')
    page.keyboard.press("Enter")
    assert page.evaluate(OPEN) and page.evaluate(FOCUS) == "padSeatTitle"
    page.keyboard.press("Escape")
    assert page.evaluate(FOCUS) == "2"  # 닫으면 눌렀던 곳
    page.keyboard.press("ArrowRight")  # 화살표는 초점만
    assert page.evaluate(FOCUS) == "3" and not page.evaluate(OPEN) and _seats(page) == [0, 1]
    for key in ("Enter", "Tab", "Tab", "Enter"):  # 닫기 다음이 첫 패드
        page.keyboard.press(key)
    assert _seats(page) == [3, 1] and page.evaluate(FOCUS) == "3"
    page.click("#settingsBtn")
    page.click('[data-page="pageSeats"]')
    page.focus("#padSeatBtn")
    page.keyboard.press("Enter")
    page.focus("#padSeatList button")
    for _ in range(4):
        page.keyboard.press("Enter")
    assert page.evaluate(FOCUS) == "padSeatTitle"  # 끝 화면에서는 목록이 숨으므로 제목으로
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")  # 1P 를 다시 물음
    assert _win(page, "who") == "1P 할 사람"
    page.click("#padSeatDone")
    assert page.evaluate(FOCUS) == "padSeatBtn" and _saved(page) == ["0,1,2,3"] and _seats(page) == [0, 1] and page.errors == []


def test_bar_with_one_pad_or_none_moves_at_once(browser, srv):
    page = _device(browser, srv)
    page.evaluate("seatDlg.close()")
    where = "getSourceSlot(barSourceKey())"
    for pads in ([], [0]):
        for i in pads:
            page.evaluate("(i) => window.__plug(i)", i)
        for step, seat in ((lambda: _bar(page, 1), 1), (lambda: (page.focus('#seatBar [data-slot="1"]'), page.keyboard.press("ArrowRight")), 2), (lambda: _bar(page, 0), 0)):
            step()
            assert not page.evaluate(OPEN) and page.evaluate(where) == seat and _lit(page) == [seat] and page.evaluate(TOAST) == f"{seat + 1}P 조작 중"
        assert _seats(page) == [0] * len(pads)
    assert page.errors == []


def test_game_rumble_waits_until_the_window_closes(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    _buzz(page)
    page.evaluate("rumbleVisOpt.click(); new MutationObserver(() => { if (rumbleFx.classList.contains('on')) window.__fx.screen = 1; }).observe(rumbleFx, { attributes: true })")
    fx = "Object.keys(window.__fx).sort()"
    for one in (None, 2):
        srv.get("__t/rumble?s=0")  # 서버는 울리는 동안 약 60ms 마다 다시 보냄
        page.wait_for_function(f"{fx}.join() === '0,screen'")
        # 다음 메시지를 기다리지 않고 여는 순간 멈춤. 열린 동안 한 번만 온 둘째 패드의 진동도 브라우저가 이어서 울리지 않음
        assert page.evaluate("""(one) => { const on = () => rumbleFx.classList.contains('on'); handleRumbleMessage({ s: 0, rumble: [1, 1] });
          const was = on(); openPadSeats(one); window.__fx = {}; const open = on();
          handleRumbleMessage({ s: 1, rumble: [1, 1], rseq: 1 }); return [was, open]; }""", one) == [True, False]
        page.wait_for_timeout(200)
        # 닫힌 뒤 늦게 도착한 옛 진동은 버림: 멈춤이 먼저 와 있으면 끝없이 떪
        assert page.evaluate(f"""async () => {{ padSeatDlg.close(); handleRumbleMessage({{ s: 1, rumble: [1, 1], rseq: 0 }});
          await null; return {fx}; }}""") == []
    srv.rumble([0, 1], 300)
    page.wait_for_function(f"{fx}.join() === '0,1,screen'")
    assert page.errors == []


def test_the_second_new_pad_says_where_it_went(browser, srv):
    """처음 보는 둘째 패드부터 어느 자리를 받았는지와 바꾸는 곳을 4초 알리고, 흐려진 바와 숨은 버튼을 6초 깨움. 아는 패드가 다시 붙으면 조용함."""
    page = _device(browser, srv, pads=(0,))
    plug = """(i) => { const t = performance.now(), hid = window.__hid = [];
      for (const [e, c] of [[document.body, 'chrome-idle'], [seatBar, 'dim']]) {
        new MutationObserver((_, o) => { if (e.classList.contains(c)) { hid.push(performance.now() - t); o.disconnect(); } }).observe(e, { attributes: true });
        e.classList.add(c);
      }
      hideSlotToast(); window.__plug(i);
      return [slotToast.textContent, document.body.classList.contains('chrome-idle'), seatBar.classList.contains('dim')]; }"""
    assert page.evaluate(plug, 1) == [said := "DualSense #2 → 2P. 바꾸려면 위쪽에서 자리를 누르세요", False, False]
    page.wait_for_timeout(1500)
    assert page.evaluate(TOAST) == said
    page.wait_for_function("window.__hid.length === 2")
    assert min(page.evaluate("window.__hid")) > 5900
    page.evaluate("window.__unplug(1)")
    assert page.evaluate(plug, 1) == ["", True, True] and not page.evaluate(OPEN)
    page.evaluate("window.__unplug(1); window.__plug(2)")
    assert page.evaluate(plug, 1) == ["3P 조작 중", True, True]  # 기억한 2P 를 셋째 패드가 받았음
    assert page.errors == []


@four
def test_assigning_again_forgets_everything_before(browser, srv):
    """설정에서 다시 정하면 처음부터: 그때 빠져 있던 패드가 예전 자리로 돌아와 새로 맡은 패드의 자리를 뺏지 않음."""
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("getPads().forEach((g, i) => { setOwnSeats(gpKey(g), [i, i + 2], true); setSourceSlot(gpKey(g), [2, 1][i]); }); window.__unplug(1); openPadSeats()")
    for _ in range(2):
        _pick(page, 0)
    # 끝나면 바로: 위쪽 바를 깨워 1P 를 켜고, 서버에 알리고, 2P 차례가 와도 1초는 그대로 둠
    assert page.evaluate("""() => {
      const turn = (t) => { turnRumbles.set(1, { since: t - 300, last: t, at: t, sum: 300, max: 0.1 }); followTurn(getPads(), t); return getSourceSlot(gpKey(getPads()[0])); };
      seatBar.classList.add('dim'); seatUsedAt.clear(); padSeatDone.click();
      const now = performance.now(), lit = [...seatRadios.children].map((b) => b.getAttribute('aria-pressed'));
      const got = [seatBar.classList.contains('dim'), lit.indexOf('true'), lastSentSeatJson, turn(now + 500), turn(now + 5000)];
      turnRumbles.clear(); openPadSeats(); return got; }""") == [False, 0, "[0]", 0, 1]
    for _ in range(2):
        _pick(page, 0)
    page.click("#padSeatDone")
    assert _seats(page) == [0]  # 차례를 따라 2P 에 가 있던 것도 잊음
    page.evaluate("window.__plug(1)")
    assert _seats(page) == [0, 2] and _owned(page) == [[0, 1], []]
    _reload(page, pads=(1, 0))  # 예전 패드가 먼저 보여도
    assert _seats(page) == [2, 0] and _owned(page) == [[], [0, 1]]
    # 단축키로 4P 를 떠나온 것도 잊음: 새로 받은 자리에서 눌러도 4P 를 함께 맡지 않음
    page.evaluate("() => { const [b] = getPads().map(gpKey); setSourceSlot(b, 3); cycleSourceSlot(b, -1); openPadSeats(); }")
    _pick(page, 1)
    page.click("#padSeatDone")
    _play(page, 1, [])
    assert _seats(page) == [1, 0] and _press(page, srv, 1) == [1]
    assert _owned(page) == [[], []] and _saved(page) == [] and page.errors == []


@four
def test_assigning_again_forgets_the_first_seat_picked_for_this_device(browser, srv):
    """처음 접속 창에서 고른 3P 도 잊음: 안 고른 패드와 처음 보는 패드가 앞자리부터 받음. 새로고침해도 그 창이 다시 뜨지는 않음."""
    page = _device(browser, srv)
    page.click("#seatPickGrid button >> nth=2")
    page.wait_for_function("localStorage.getItem(SEAT_DEFAULT_KEY) === '2'")
    page.evaluate("for (const i of [0, 1]) window.__plug(i)")
    assert _seats(page) == [2, 0]
    _open(page)
    _pick(page, 0)
    page.click("#padSeatDone")
    assert _seats(page) == [0, 1] and page.evaluate(KBD_SEAT) == 0
    _reload(page, pads=())
    assert not page.evaluate("seatDlg.open")
    page.evaluate("window.__plug(2)")
    assert _seats(page) == [0] and page.errors == []


@four
def test_pads_remembered_on_the_same_seat_are_split(browser, srv):
    """1번이 빠진 사이 2번이 1P 로 옮겨 하던 중 1번이 돌아옴: 나중에 온 쪽이 빈 자리로. 기억은 그대로라 혼자 붙으면 다시 1P."""
    page = _device(browser, srv, pads=(0, 1))
    page.evaluate("getPads().forEach((g, i) => setSourceSlot(gpKey(g), i)); window.__unplug(0)")
    _bar(page, 0)
    page.evaluate("window.__plug(0)")
    assert _seats(page) == [0, 1] and page.evaluate(TOAST) == "2P 조작 중"  # 2번, 1번 차례
    _reload(page, pads=(0,))
    assert _seats(page) == [0]
    # 자리 정보보다 패드가 먼저 보인 때(페이지를 다시 연 직후): 안 겹치면 기억한 자리 그대로
    for seat, want in ((2, [0, 2]), (0, [0, 1])):
        page.evaluate("""([key, seat]) => { const all = slotsInfo; setSourceSlot(key, seat); for (const i of [...window.__live]) window.__unplug(i);
          applySlotsInfo([]); for (const i of [0, 1]) window.__plug(i); applySlotsInfo(all); }""", [f"{DUALSENSE}#1", seat])
        assert _seats(page) == want
    # 자리를 나눠 맡았으면 돌아온 1번이 비키지 않고 2번이 제자리로. 진짜 브라우저처럼 번호가 앞인 1번이 먼저 보임
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true)); window.__unplug(0)")
    _bar(page, 0)
    page.evaluate("window.__live.unshift(0); window.dispatchEvent(new Event('gamepadconnected'))")
    assert _seats(page) == [0, 1]
    # 3P · 4P 에 있는데 자리가 둘로 줄었다가 돌아옴. 터치 · 키보드가 비켜 앉은 자리(저장 안 함)도 그대로
    assert page.evaluate("""() => { const all = slotsInfo, keys = [...getPads().map(gpKey), KBD_TOUCH_KEY];
      keys.forEach((k, i) => setSourceSlot(k, [2, 3, 1][i], { save: i < 2 }));
      return [all.slice(0, 2), all].map((now) => { applySlotsInfo(now); return keys.map(getSourceSlot); }); }""") == [[0, 1, 1], [2, 3, 1]]
    assert page.errors == []


@four
def test_four_players_with_two_pads_on_one_tablet(browser, srv):
    """듀얼센스와 T50 을 넷이 돌려 씀. 1P 가 아직 스위치에 안 붙었을 때 시작하고, 자리를 정하는 사이 폰이 들어왔다 나감."""
    srv.get("__t/state?s=0&v=connecting")
    page = _device(browser, srv, pads=(0, 1), **TABLET)
    assert _seats(page) == [1, 2] and [_press(page, srv, i) for i in (0, 1)] == [[1], [2]]
    srv.get("__t/state?s=0&v=connected")
    page.wait_for_function("slotsInfo[0].state === 'connected'")

    _open(page)
    for i in (0, 1, 0):
        _chord(page, i)
    phone = _device(browser, srv, pads=(0,))  # 폰의 패드는 아직 비어 있는 1P 를 받음
    page.wait_for_function("otherClaimersCount(slotsInfo[0]) > 0 && !padSeat.picks.has(0)")
    assert _win(page, "how").startswith("방금 다른 기기가 1P 를 맡았습니다. ")
    assert _win(page, "who", "cards") == ["4P 할 사람", ["1P 다른 기기", "2P Xbox 컨트롤러", "3P DualSense", "4P 정하는 중…"]]
    _chord(page, 1)
    page.wait_for_function(f"!{OPEN}")
    assert _seats(page) == [2, 1] and _owned(page) == [[], [1, 3]]
    assert [_press(*p) for p in ((page, srv, 0), (page, srv, 1), (phone, srv, 0))] == [[2], [1], [0]]
    phone.close()
    page.wait_for_function("!otherClaimersCount(slotsInfo[0])")
    page.evaluate("settingsDlg.close()")
    page.mouse.move(400, 300)  # 3초 쉬면 숨는 위쪽 바를 깨움
    _bar(page, 0)
    _chord(page, 0)  # 폰이 나간 1P 는 듀얼센스가 더 맡음
    assert _seats(page) == [0, 1] and _owned(page) == [[0, 2], [1, 3]] and sorted(_saved(page)) == ["0,2", "1,3"]

    def turn(seat):
        page.wait_for_timeout(700)
        srv.rumble([seat])
        page.wait_for_timeout(100)
        return _seats(page)

    page.wait_for_timeout(1500)  # 다들 쉬는 중
    assert [turn(s) for s in (3, 2, 1, 0)] == [[0, 3], [2, 3], [2, 1], [0, 1]]  # 차례가 온 자리로 그 자리를 맡은 패드가 감
    for state in ("connecting", "connected"):  # 3P 가 끊겼다 다시 붙음: 등록하며 떠는 것은 차례가 아님
        srv.get(f"__t/state?s=2&v={state}")
        page.wait_for_function(f"slotsInfo[2].state === '{state}'")
    assert turn(2) == [0, 1]
    page.wait_for_timeout(4000)
    assert turn(2) == [2, 1] and [_press(page, srv, i) for i in (0, 1)] == [[2], [1]]
    assert page.errors == phone.errors == []


@four
def test_a_server_that_comes_back_with_fewer_seats_leaves_the_others_alone(browser, srv):
    """4P 의 어댑터를 뺀 채 서버가 다시 뜸: 3P 에서 하던 패드는 그대로, 4P 에서 하던 패드만 자기 2P 로."""
    page = _device(browser, srv, pads=(0, 1), **TABLET)
    for i in (0, 1):
        _combo(page, i, R)
        _press(page, srv, i)
    assert _seats(page) == [2, 3]
    for n in (3, 4):
        srv.stop()
        srv.start(slots=n)
        page.wait_for_function(f"slotsInfo.length === {n} && ws.readyState === 1", timeout=15000)
        assert _seats(page) == [2, 1] and [_press(page, srv, i) for i in (0, 1)] == [[2], [1]]
    assert _owned(page) == [[0, 2], [1, 3]] and page.errors == []


@four
def test_window_starts_at_a_free_seat_and_closes_when_the_seats_change(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    ask = """(taken) => { applySlotsInfo(slotsInfo.map((s, i) => ({ ...s, claimed: { claimers: 1 + taken.includes(i), you: true } }))); openPadSeats();
      const { seat } = padSeat; applySlotsInfo(slotsInfo.slice(0, 2)); return [seat, padSeatDlg.open]; }"""
    for taken, seat in (([0], 1), ([0, 1, 2, 3], 0)):  # 다른 기기가 1P 를, 모든 자리를 쓰고 있을 때
        page.wait_for_function("slotsInfo.length === 4")
        assert page.evaluate(ask, taken) == [seat, False]
    assert page.errors == []


@four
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
    _chord(page, 1)
    _card(page, 3)
    _chord(page, 0)
    page.focus("#padSeatList button >> nth=1")
    page.evaluate("window.__unplug(0)")  # 묻는 중에 빠지면 목록에서도 빠지고, 거기 있던 초점은 제목으로
    page.wait_for_timeout(100)
    assert _win(page, "pads") == ["DualSense", KBD] and page.evaluate(FOCUS) == "padSeatTitle"
    _chord(page, 1)
    page.click("#padSeatDone")
    assert _owned(page) == [[]] and _buzz(page) == [0]  # 혼자면 묶지 않음
    page.evaluate("window.__plug(0)")  # 빠진 사이에도 받은 4P 를 지키고 번호로 알림
    assert _owned(page) == [[0, 1], []] and _seats(page) == [0, 3] and _buzz(page) == [0, 4] and page.errors == []


def test_words_follow_the_pads_and_the_language(browser, srv):
    """종류가 섞였거나 아직 안 보이면 L + R. 패드가 없으면 저장 단추에 버튼 이름도 없음."""
    mixed = PADS.replace(f"'{DUALSENSE}'", f"(i ? '{KINDS['xbox'][0]}' : '{DUALSENSE}')")
    page = _device(browser, srv, extra=mixed)
    page.evaluate("seatDlg.close()")
    _open(page)
    assert _win(page, "how", "pads") == ["패드의 L + R 을 함께 누르세요", [KBD]]
    _pick(page, 0)
    assert _win(page, "how", "done") == ["패드의 L + R 을 함께 누르세요", "이대로 저장"]
    page.evaluate("for (const i of [0, 1]) window.__plug(i)")
    page.wait_for_function("padSeatList.children.length === 3")
    assert _win(page, "how", "pads", "done") == ["패드의 L + R 을 함께 누르세요", ["DualSense", "Xbox 컨트롤러", KBD], "이대로 저장 +"]
    said = _win(page, "said")
    page.evaluate("window.__unplug(1)")
    page.wait_for_function("padSeatList.children.length === 2")
    assert _win(page, "how", "said") == [PRESS, said]  # 안내가 바뀌어도 앞 결과를 또 읽지 않음
    page.evaluate("window.__plug(1)")
    page.evaluate("padSeatDlg.close(); settingsDlg.close(); i18n.setLang('en')")
    _bar(page, 2)
    assert _win(page, "who", "how", "pads") == ["Who’s 3P?", "Press L + R together on your gamepad. A gamepad that already has a seat works too", ["DualSense 1P", "Xbox Controller 2P", "On-screen · Keyboard 1P"]]
    _pick(page, 0)
    assert page.evaluate(TOAST) == "DualSense → 3P. It keeps 1P too"
    page.evaluate("window.__unplug(1)")
    _open(page)
    _chord(page, 0)
    assert _win(page, "cards", "said", "done") == [["1P DualSense", "2P Choosing…", "3P Not set"], "1P is DualSense. Who’s 2P? Press L1 + R1 together on your gamepad. A gamepad that already has a seat works too", "Save Options"]
    assert page.errors == []


def test_unknown_layout_pad_uses_the_buttons_picked_in_remapping(browser, srv):
    pads, pad_id = _kind("unknown-raw")
    page = _device(browser, srv, pads=(0, 1), extra=pads)
    page.evaluate("(id) => { for (const [b, i] of [['L', 6], ['R', 7], ['PLUS', 3]]) setPadButton(id, b, i); }", pad_id)
    _buzz(page)
    _open(page)
    _chord(page, 1)  # 표준 번호(4 · 5)는 L · R 이 아님
    assert _win(page, "who") == "1P 할 사람"
    _play(page, 1, [6], [6, 7], [], [PLUS], [])
    assert _win(page, "who") == "2P 할 사람"
    _play(page, 1, [3], [])
    assert not page.evaluate(OPEN) and _seats(page) == [1, 0] and page.errors == []
    assert _buzz(page) == [2, 1]  # 누를 때 번호를 알린 패드는 창이 닫힌 뒤 또 울리지 않음
