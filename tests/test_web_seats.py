"""여러 패드 자동 자리 · 차례 따라가기 · 패드로 시작 (가짜 게임패드 · 가짜 전송로)."""
import json
import re

import pytest

from test_web import FAKE_NET, INIT, STATUS, base, browser  # noqa: F401 (base · browser 는 픽스처)

SLOT = {"state": "connected", "mode": "pro", "users": 0, "pairing": False, "claimed": {"claimers": 0, "you": False}}
TAKEN = {**SLOT, "claimed": {"claimers": 1, "you": False}}
# 같은 모델 패드 여러 개: __plug(i) 로 붙이고 __down[i] 에 눌린 버튼 번호를 넣음
FAKE_PADS = """
window.__live = []; window.__down = {};
navigator.getGamepads = () => window.__live.map((i) => ({ id: 'DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)',
  index: i, mapping: 'standard', connected: true, timestamp: performance.now(), axes: [0, 0, 0, 0],
  buttons: Array.from({ length: 17 }, (_, b) => ({ pressed: (window.__down[i] || []).includes(b), value: 0 })) }));
window.__plug = (i) => { window.__live.push(i); window.dispatchEvent(new Event('gamepadconnected')); };
window.__unplug = (i) => { window.__live = window.__live.filter((x) => x !== i); window.dispatchEvent(new Event('gamepaddisconnected')); };
"""
RUMBLE = "(m) => ws.onmessage({ data: JSON.stringify({ rumble: [0.5, 0.5], lh: [0.5, 0.5], ...m }) })"


def _page(browser, base, extra="", start=True, lang="ko-KR"):
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale=lang)
    ctx.add_init_script(INIT + FAKE_NET + FAKE_PADS + extra)
    page = ctx.new_page()
    page.goto(base)
    if start:
        page.click("#start")
    return ctx, page


def _seat_of_press(page, i):
    """패드 i 의 A 를 눌렀을 때 그 입력이 간 자리."""
    page.evaluate("window.__sent.length = 0")
    page.evaluate("(i) => { window.__down[i] = [1]; }", i)
    page.wait_for_timeout(60)
    page.evaluate("(i) => { window.__down[i] = []; }", i)
    page.wait_for_timeout(60)
    seats = {m.get("s", 0) for m in (json.loads(d) for _, d in page.evaluate("window.__sent")) if m.get("b")}
    assert len(seats) == 1, seats
    return seats.pop()


def test_pads_get_seats_in_order_and_keep_them(browser, base):
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected"})
    for i in (0, 1, 2):
        page.evaluate("(i) => window.__plug(i)", i)
    assert [_seat_of_press(page, i) for i in (0, 1, 2)] == [0, 1, 2]
    assert not page.is_visible("#seatDlg"), "패드가 자리를 받았으면 자리 고르기 창을 띄우지 않음"
    claims = [json.loads(d)["seat"] for _, d in page.evaluate("window.__sent") if "seat" in d] or [[0, 1, 2]]
    assert claims[-1] == [0, 1, 2]

    page.reload()  # 다시 열고 다른 순서로 붙여도 같은 패드(번호)는 같은 자리
    page.click("#start")
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(2)")
    assert _seat_of_press(page, 2) == 2
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 0

    page.evaluate("window.cyclePrimarySlot(1)")  # 직접 고른 자리가 자동 자리보다 먼저, 다시 열어도 남음
    assert _seat_of_press(page, 0) == 1
    page.reload()
    page.click("#start")
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 1
    page.click("#settingsBtn")
    page.click('[data-page="slotsFieldset"]')
    assert page.locator("#slotSources select").nth(1).locator("option").first.inner_text() == "자동 (1P)"
    ctx.close()


def test_first_pad_skips_seats_other_devices_hold(browser, base):
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [TAKEN, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 1
    ctx.close()


def test_pads_do_not_end_up_on_one_seat(browser, base):
    """자동 자리는 직접 고른 자리 · 먼저 와 있는 패드에게 비켜 줌."""
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    three = {"slots": [SLOT, SLOT, SLOT], "state": "connected"}
    page.evaluate(STATUS, three)
    page.evaluate("window.__plug(0)")
    page.evaluate("window.__plug(1)")
    assert [_seat_of_press(page, i) for i in (0, 1)] == [0, 1]
    assert _seat_of_press(page, 0) == 0
    page.evaluate("selectBarSlot(1)")  # 자리 바에서 패드 0 을 2P 로: 자동으로 2P 였던 패드 1 이 비켜 줌
    assert [_seat_of_press(page, i) for i in (0, 1)] == [1, 0]
    page.click("#settingsBtn")  # 패드 0 을 다시 자동으로: 패드 1 이 있는 1P 로 돌아가지 않음
    page.click('[data-page="slotsFieldset"]')
    page.locator("#slotSources select").nth(1).select_option("default")
    page.keyboard.press("Escape")
    assert sorted(_seat_of_press(page, i) for i in (0, 1)) in ([0, 1], [0, 2])

    page.evaluate("localStorage.clear(); location.reload()")  # 패드 0 이 빠진 사이 그 자리를 받은 패드와 겹치지 않음
    page.click("#start")
    page.wait_for_timeout(100)
    page.evaluate(STATUS, three)
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 0
    page.evaluate("window.__unplug(0)")
    page.evaluate("window.__plug(1)")
    assert _seat_of_press(page, 1) == 0
    page.evaluate("window.__plug(0)")
    assert [_seat_of_press(page, i) for i in (1, 0)] == [0, 1]

    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected"})  # 자리가 줄었다 돌아오면 기억한 자리로
    page.evaluate("window.__plug(2)")
    assert _seat_of_press(page, 2) in (0, 1)
    page.evaluate(STATUS, three)
    assert [_seat_of_press(page, i) for i in (1, 0, 2)] == [0, 1, 2]

    # 키보드 · 터치가 고른 자리는 패드를 밀어내지 않음. 줄어든 동안 밀려난 패드도 돌아오면 기억한 자리로
    page.evaluate("window.__unplug(1)")
    page.evaluate("setSourceSlot('kbd_touch', 1)")
    page.evaluate("window.__plug(1)")
    assert [_seat_of_press(page, i) for i in (1, 0, 2)] == [0, 1, 2]
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected"})
    temp = _seat_of_press(page, 2)
    page.evaluate("(s) => setSourceSlot(gpKey(getPads().find((g) => g.index === 0)), s)", temp)  # 임시 자리를 다른 패드가 직접 고름
    assert _seat_of_press(page, 2) in (0, 1)  # 패드 셋에 자리 둘: 어디든 같이 씀
    page.evaluate(STATUS, three)
    assert _seat_of_press(page, 2) == 2
    ctx.close()


def test_seat_link_keeps_the_servers_seat(browser, base):
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected", "role": "seat", "own": 2})
    page.evaluate("window.__plug(0)")
    page.evaluate("window.__plug(1)")
    assert [_seat_of_press(page, i) for i in (0, 1)] == [2, 2]
    page.evaluate("window.cyclePrimarySlot(1)")  # 자리 바꾸기 단축키: 옮긴 척도 하지 않음
    assert _seat_of_press(page, 0) == 2 and not page.is_visible("#slotToast")
    assert not page.evaluate("Object.keys(localStorage).some((k) => k.startsWith('slot:'))")
    ctx.close()


@pytest.mark.parametrize("lang, text", [("ko-KR", "게임 {}P"), ("en-US", "Game {}P")])
def test_seat_button_shows_the_number_the_switch_gave(browser, base, lang, text):
    """스위치가 준 번호는 자리 번호와 다를 때만 보임. '다른 기기' 줄과 함께여도 바가 높아져 아래 줄을 덮지 않음."""
    ctx, page = _page(browser, base, lang=lang)
    page.wait_for_timeout(100)
    heights = set()
    for given, shown in (((None, None, None), (0, 0, 0)), ((4, 2, 1), (4, 0, 1)), ((4, None, 3), (4, 0, 0)), ((1, 2, 3), (0, 0, 0))):
        page.evaluate(STATUS, {"slots": [{**TAKEN, **({"player": n} if n else {})} for n in given], "state": "connected"})
        seen = [re.findall(r"(?:게임|Game) \S+", s) for s in page.locator(".seat-btn").all_inner_texts()]
        assert seen == [[text.format(n)] if n else [] for n in shown], given
        heights.add(page.evaluate("seatBar.offsetHeight"))
    assert len(heights) == 1, heights
    ctx.close()


def test_turn_follow_moves_an_idle_pad_to_the_rumbling_seat(browser, base):
    ctx, page = _page(browser, base, "try { localStorage.setItem('turnFollow', '1'); } catch {}")
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 0
    page.evaluate(RUMBLE, {"s": 2, "rseq": 1})  # 방금 조작함: 안 넘어감
    page.wait_for_timeout(300)
    assert _seat_of_press(page, 0) == 0
    page.wait_for_timeout(1100)
    page.evaluate(RUMBLE, {"s": 0, "rseq": 1})  # 내 자리도 같이 울림: 모두에게 가는 연출
    page.evaluate(RUMBLE, {"s": 1, "rseq": 1})
    page.wait_for_timeout(300)
    assert _seat_of_press(page, 0) == 0
    page.wait_for_timeout(1100)
    page.evaluate("window.__down[0] = [8]")  # 선택 버튼을 누르는 중: 아직 게임에 안 보내도 조작 중
    page.evaluate(RUMBLE, {"s": 2, "rseq": 2})
    page.wait_for_timeout(300)
    page.evaluate("window.__down[0] = []")
    assert _seat_of_press(page, 0) == 0
    page.wait_for_timeout(1100)
    page.evaluate(RUMBLE, {"s": 2, "rseq": 3})
    page.wait_for_timeout(300)
    assert _seat_of_press(page, 0) == 2
    assert page.evaluate("turnFollowOpt.checked")
    page.wait_for_timeout(1100)
    page.evaluate(STATUS, {"slots": [SLOT, TAKEN, SLOT], "state": "connected"})
    page.evaluate(RUMBLE, {"s": 1, "rseq": 1})  # 다른 기기가 맡은 자리로는 안 넘어감
    page.wait_for_timeout(300)
    assert _seat_of_press(page, 0) == 2
    page.evaluate("turnFollowOpt.click()")  # 끄면 원래 자리로, 직접 고른 자리로 남지 않음
    assert _seat_of_press(page, 0) == 0 and page.evaluate("localStorage.getItem('slot:' + Object.keys(localStorage).find((k) => k.startsWith('auto:')).slice(5))") is None
    ctx.close()


def test_turn_follow_is_off_by_default(browser, base):
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0)")
    page.wait_for_timeout(1100)
    page.evaluate(RUMBLE, {"s": 1, "rseq": 1})
    page.wait_for_timeout(300)
    assert _seat_of_press(page, 0) == 0 and not page.evaluate("turnFollowOpt.checked")
    ctx.close()


def test_pad_button_starts_only_when_the_browser_counts_it_as_a_gesture(browser, base):
    """Chromium 은 진짜 패드 버튼을 사용자 조작으로 침. 가짜 패드는 그렇지 않으므로 안내가 뜨고, 조작이 있은 뒤에는 넘어감."""
    # page.evaluate 는 사용자 조작으로 쳐지므로, 첫 누름은 초기 스크립트의 타이머로 넣음
    first = "setTimeout(() => { window.__plug(0); window.__down[0] = [1]; setTimeout(() => { window.__down[0] = []; }, 150); }, 300);"
    ctx, page = _page(browser, base, first, start=False)
    page.wait_for_timeout(700)
    assert page.is_visible("#start") and page.is_visible("#startHint")
    page.evaluate("window.__down[0] = [1];")
    page.wait_for_timeout(100)
    assert page.evaluate("document.body.classList.contains('playing')") and not page.is_visible("#startHint")
    ctx.close()
