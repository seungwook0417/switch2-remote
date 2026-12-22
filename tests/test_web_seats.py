"""여러 패드 자동 자리 · 차례 따라가기 · 패드로 시작 (가짜 게임패드 · 가짜 전송로)."""
import json

from test_web import DIAG_OK, DIAG_ROWS, FAKE_NET, INIT, STATUS, _open_diag, base, browser  # noqa: F401 (base · browser 는 픽스처)

SLOT = {"state": "connected", "mode": "pro", "users": 0, "pairing": False, "claimed": {"claimers": 0, "you": False}}
TAKEN = {**SLOT, "claimed": {"claimers": 1, "you": False}}
USB, USB_CLOSED = {**SLOT, "state": "open", "mode": "usb"}, {**SLOT, "state": "closed", "mode": "usb"}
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


def _page(browser, base, extra="", start=True):
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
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
    assert _seat_of_press(page, 0) == 0  # 마지막으로 조작한 패드 0 을 2P 로: 자동으로 2P 였던 패드 1 이 비켜 줌
    page.evaluate("window.cyclePrimarySlot(1)")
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
    page.evaluate(RUMBLE, {"s": 2, "rseq": 2})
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


def test_usb_seats_hide_pairing_and_never_say_connected(browser, base):
    """USB 자리에는 페어링 · 재연결 · 종류 선택이 없음. 직렬 포트가 열린 것만 알 수 있으므로 "연결됨" 이라고 하지 않음."""
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, USB, USB_CLOSED], "state": "connected"})
    picker = page.locator("#seatPickGrid .seat-pick-card").all_inner_texts()
    page.click("#seatPickGrid .seat-pick-card:nth-child(2)")
    bar = page.locator("#seatBar [role=radio]").all_text_contents()
    page.click("#settingsBtn")
    page.click("#navSlots")
    cards = page.locator("#slotCards .slot-card")
    texts = cards.all_inner_texts()
    controls = "[...document.querySelectorAll('#slotCards .slot-card')].map((c) => [...c.querySelectorAll('select, button')].filter((e) => e.checkVisibility()).length)"
    assert page.evaluate(controls) == [3, 0, 0]
    for lines in (picker, texts):
        assert "연결됨" in lines[0] and not any("연결됨" in x or "페어링" in x for x in lines[1:])
        assert "USB 포트 열림" in lines[1] and "끊김" in lines[2] and all("USB · 진동과 모션 없음" in x for x in lines[1:])
    assert ["USB" in b for b in bar] == [False, True, True] and "USB 포트 열림" in bar[1]
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, USB], "state": "connected"})  # 서버 구성이 바뀌면 다시 보임
    assert page.evaluate(controls) == [3, 3, 0]
    page.evaluate("i18n.setLang('en')")
    page.evaluate(STATUS, {"slots": [SLOT, USB, USB], "state": "connected"})
    assert all("USB port open" in x and "USB · no rumble or motion" in x for x in cards.all_inner_texts()[1:])
    ctx.close()


def test_usb_seats_next_to_a_sleeping_switch(browser, base):
    """못 붙는 이유는 블루투스 자리에만 나오고, USB 자리는 직렬 포트 상태를 그대로 보임."""
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    asleep = {**SLOT, "state": "connecting", "fail": {"why": "silent", "errno": "EHOSTDOWN"}}
    page.evaluate(STATUS, {"slots": [asleep, {**USB, "fail": None}, {**USB_CLOSED, "fail": None}], "state": "connecting"})
    page.wait_for_timeout(60)  # 상태 줄은 다음 프레임에 그려짐
    assert page.locator("#seatPickGrid .slot-badge").all_text_contents() == ["응답 없음 (절전·꺼짐)", "USB 포트 열림", "끊김"]
    assert "1P 응답 없음 (절전·꺼짐) · 2P USB · 3P 끊김" in page.text_content("#status")
    ctx.close()


def test_eighth_seat_is_reachable_on_a_landscape_phone(browser, base):
    """USB 자리로 8자리가 되면 자리 바가 길어짐: 끝 자리가 오른쪽 위 버튼 밑에 깔리지 않게 바 안에서 넘김."""
    ctx, page = _page(browser, base)
    page.set_viewport_size({"width": 844, "height": 390})
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT] + [USB] * 7, "state": "connected"})
    page.click("#seatPickGrid .seat-pick-card:nth-child(2)")
    page.click("#seatBar [role=radio]:nth-child(8)", timeout=3000)
    assert page.get_attribute("#seatBar [role=radio]:nth-child(8)", "aria-checked") == "true"
    ctx.close()


def test_diagnostics_row_for_usb_seats(browser, base):
    """USB 자리는 직렬 포트 하나를 같이 쓰므로 진단도 한 줄. 열렸어도 스위치가 인식했다고는 하지 않음."""
    for seat, want, hinted in ((USB, ("ok", "USB 포트 열림 · Switch가 인식했는지는 알 수 없음"), False), (USB_CLOSED, ("bad", "USB 포트를 열지 못함"), True)):
        slots = [{"state": s["state"], "mode": s["mode"], "pairing": False} for s in (SLOT, seat, seat)]
        ctx, page, _ = _open_diag(browser, base, {**DIAG_OK, "slots": slots})
        page.click('[data-page="pageDiag"]')
        rows = [(k, level, val) for k, level, val in page.evaluate(DIAG_ROWS) if k == "usb" or k.startswith("slot")]
        hint = page.locator("#diagList [data-key=usb] .diag-hint").all_text_contents()
        ctx.close()
        assert rows == [("slot0", "ok", "연결됨 · Pro"), ("usb", *want)]
        assert bool(hint) == hinted and all("PICO_SERIAL" in h for h in hint)
