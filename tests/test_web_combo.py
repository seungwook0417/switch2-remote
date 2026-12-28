"""패드의 자리 바꾸기 조합(선택 버튼 + L1/R1): 실제 server.py(가짜 nxbt)에 가짜 패드로 붙어, 스위치에서 눌린 버튼을 봄."""
import pytest

pytest.importorskip("playwright.sync_api")
from test_web_multi import PADS, _device, _press, browser, srv  # noqa: E402,F401 (browser · srv 는 픽스처)

A, L, R, SEL, PLUS, LS, RS = 1, 4, 5, 8, 9, 10, 11
DUALSENSE = "DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)"  # PADS 의 패드
# id, mapping, 도움말에서 열릴 탭
KINDS = {
    "xbox": ("Xbox Wireless Controller (STANDARD GAMEPAD Vendor: 045e Product: 0b13)", "standard", "xbox"),
    "pro": ("Pro Controller (STANDARD GAMEPAD Vendor: 057e Product: 2009)", "standard", "nintendo"),
    "unknown": ("Unknown Pad (STANDARD GAMEPAD Vendor: 1234 Product: 5678)", "standard", "nintendo"),
    "unknown-raw": ("Unknown Pad (Vendor: 1234 Product: 5678)", "", "nintendo"),
}


def _kind(name):
    """그 종류의 패드로 바꾼 PADS 와 id."""
    pad_id, mapping, *_ = KINDS[name]
    return PADS.replace(DUALSENSE, pad_id).replace("mapping: 'standard'", f"mapping: '{mapping}'"), pad_id


def _play(page, i, *steps, ms=60):
    """패드 i 에 눌린 버튼을 ms 마다 차례로 바꿈. 시간은 페이지 안에서 잼: 시험 쪽이 느려도 짧은 누름이 길어지지 않게."""
    page.evaluate("""async ([i, steps, ms]) => { for (const down of steps) {
      window.__down[i] = down; await new Promise((r) => setTimeout(r, ms)); } }""", [i, steps, ms])


def _sent(page, *steps):
    """(시각 ms, 눌린 버튼…) 을 차례로 넣고 단계마다 스위치로 보내는 버튼: 실제 시간과 상관없이 같은 결과."""
    return page.evaluate("""(steps) => { const t = performance.now(); return steps.map(([ms, ...down]) => {
      window.__down[0] = down; flushInput(t + ms); return [...lastSlotInput.values()].map((v) => v.bKey).join(''); }); }""", steps)


def _combo(page, i, shoulder):
    _play(page, i, [SEL], [SEL, shoulder], [SEL], [])
    page.wait_for_timeout(150)  # 뗀 뒤에 − 가 가는지까지


def _seats(page):
    return page.evaluate("getPads().map((g) => getSourceSlot(gpKey(g)))")


def test_short_press_sends_minus_once_when_released(browser, srv):
    page = _device(browser, srv, pads=(0,))
    _play(page, 0, [SEL], ms=100)
    assert srv.presses() == []  # 조합일 수 있는 동안은 보내지 않음
    _play(page, 0, [], ms=250)
    assert srv.presses() == [[0, "MINUS"]] and not any(srv.pressed())
    # 화면이 잠깐 멈춰 떼는 것을 늦게 봐도 눌림이 사라지지 않음
    page.evaluate("""async () => { window.__down[0] = [8]; await new Promise((r) => setTimeout(r, 50)); window.__down[0] = [];
      for (const t = performance.now(); performance.now() - t < 500;); }""")
    page.wait_for_timeout(250)
    assert srv.presses() == [[0, "MINUS"]] and not any(srv.pressed())
    assert _seats(page) == [0] and page.errors == []


def test_next_press_ends_the_minus_still_being_sent(browser, srv):
    """떼고 0.08초 안에 다른 것을 누름: 두 번이 한 번으로 뭉치거나 − 가 한 번 더 가지 않음."""
    page = _device(browser, srv, pads=(0,))
    assert _sent(page, [0, SEL], [30], [50, SEL], [70], [140], [160]) == ["", "MINUS", "", "MINUS", "MINUS", ""]
    assert _sent(page, [0, SEL], [30], [40, PLUS], [60]) == ["", "MINUS", "PLUS", ""]
    assert _sent(page, [0, SEL], [30], [40, SEL, R], [60]) == ["", "MINUS", "", ""] and _seats(page) == [1]


def test_page_hidden_while_select_is_held(browser, srv):
    page = _device(browser, srv, pads=(0,))
    hide = """([before, after]) => { const hide = (v) => { Object.defineProperty(document, 'hidden', { value: v, configurable: true });
      document.dispatchEvent(new Event('visibilitychange')); };
      for (const down of before) { window.__down[0] = down; flushInput(); }
      hide(true); window.__down[0] = after; hide(false); }"""
    page.evaluate(hide, [[[SEL]], []])  # 가려진 사이에 뗀 − 는 돌아와서 보내지 않음
    page.wait_for_timeout(250)
    assert srv.presses() == [] and _seats(page) == [0]
    page.evaluate(hide, [[[SEL], [SEL, R]], [SEL, R]])  # 조합을 누른 채 가려졌다 돌아옴: 한 번 더 바뀌지 않음
    _play(page, 0, [SEL, R], [])
    page.wait_for_timeout(150)
    assert _seats(page) == [1] and srv.presses() == [] and page.errors == []


def test_long_press_holds_minus_until_release(browser, srv):
    page = _device(browser, srv, pads=(0,))
    _play(page, 0, [SEL], ms=1100)
    assert srv.presses() == [[0, "MINUS"]] and srv.pressed()[0]
    page.wait_for_timeout(400)
    assert srv.pressed()[0]
    _play(page, 0, [], ms=250)
    assert srv.presses() == [] and not any(srv.pressed())  # 뗄 때 한 번 더 보내지 않음
    # 0.8초 안의 조합은 아무것도 새지 않음. 넘기면 − 가 먼저 가고 자리는 그대로 바뀜
    assert _sent(page, [0, SEL], [790, SEL], [795, SEL, R], [799]) == [""] * 4 and _seats(page) == [1]
    assert _sent(page, [0, SEL], [810, SEL], [820, SEL, R], [830]) == ["", "MINUS", "", ""] and _seats(page) == [2]


def test_combo_only_moves_the_seat(browser, srv):
    page = _device(browser, srv, pads=(0,))
    _combo(page, 0, R)
    assert _seats(page) == [1]
    _combo(page, 0, L)
    _combo(page, 0, L)
    assert _seats(page) == [2]
    _play(page, 0, [SEL], [SEL, R], [SEL], [SEL, R], [R], [])  # 누른 채 여러 번, 선택 버튼을 먼저 뗌
    assert _seats(page) == [1]
    _play(page, 0, [SEL], [SEL, LS], [SEL, LS, L], [LS], [])  # 왼쪽 스틱까지 누르던 예전 조합
    assert _seats(page) == [0]
    _play(page, 0, [SEL], [SEL, R])
    page.wait_for_timeout(1000)  # 조합 뒤에도 계속 누르고 있음
    _play(page, 0, [], ms=150)
    assert _seats(page) == [1]
    assert srv.presses() == [], "−·L·R 이 어느 자리에도 가지 않아야 함"
    assert _press(page, srv, 0) == [1] and page.errors == []


def test_combo_still_works_while_other_buttons_are_mashed(browser, srv):
    """선택 버튼을 누른 사이 A 를 눌러도 조합은 그대로: A 만 게임으로 가고 −·L 은 가지 않음."""
    page = _device(browser, srv, pads=(0,))
    _play(page, 0, [A], [A, SEL], [SEL], [SEL, A], [SEL], [SEL, L], [], ms=40)
    page.wait_for_timeout(150)
    assert _seats(page) == [2] and srv.presses() == [[0, "A"], [0, "A"]]


def test_button_held_through_a_seat_change_says_it_was_not_pressed_there(browser, srv):
    """누른 채 옮겨 온 버튼뿐인 자리의 입력에는 held 를 붙임: 서버는 끊긴 자리에서 새로 누른 때만 스위치를 부름. 패드 · 키보드가 같은 규칙."""
    page = _device(browser, srv)
    page.evaluate("""() => { window.__marks = []; for (const P of [WebSocket.prototype, RTCDataChannel.prototype]) { const send = P.send;
      P.send = function (d) { const m = JSON.parse(d); if (m.b?.length) __marks.push([m.s, m.b.join(''), m.held ?? null]); return send.call(this, d); }; } }""")

    def marks(*steps):
        """[패드 0 의 버튼, 패드 1 의 버튼] 을 차례로 누름 → 그동안 보낸 [자리, 버튼, held]. 되풀이는 한 번만."""
        return page.evaluate("""(steps) => { const t = performance.now(); steps.forEach(([a, b], i) => { window.__down = { 0: a, 1: b }; flushInput(t + i * 20); });
          return __marks.splice(0).filter((m, i, all) => m.join() !== all[i - 1]?.join()); }""", steps)

    move = [[A, SEL]], [[A, SEL, R]], [[A, SEL]]
    page.evaluate("window.__down[0] = [1]; window.__plug(0)")  # 패드는 처음 누를 때 나타남: 그 누름도 새로 누른 것
    assert marks([[A]], *move, *move, [[]], [[A]], [[]]) == [[0, "A", None], [1, "A", True], [2, "A", True], [2, "A", None]]
    assert marks([[A]], *move, [[A, SEL, 0]], [[A, SEL]], [[]]) == [[2, "A", None], [0, "A", True], [0, "AB", None], [0, "A", None]], "든 채로 B 를 새로 누름"
    page.evaluate("window.__plug(1); setSourceSlot(gpKey(getPads()[0]), 0); setSourceSlot(gpKey(getPads()[1]), 2)")
    assert marks([[A]], *move) == [[0, "A", None], [1, "A", True]]
    page.evaluate("setSourceSlot(gpKey(getPads()[1]), 1)")
    assert marks([[A], [0]], [[A], []], [[], []]) == [[1, "AB", None], [1, "A", True]], "같은 자리에서 다른 패드가 새로 누름"
    page.evaluate("[1, 0].forEach(window.__unplug)")
    page.keyboard.down("KeyL")
    for _ in range(2):
        page.keyboard.press("BracketRight")
        page.evaluate("flushInput()")
    page.keyboard.up("KeyL")
    page.keyboard.press("KeyL")
    seats, buttons, held = zip(*marks())
    assert held == (None, True, True, None) and len(set(seats)) == 3 and seats[2] == seats[3] and set(buttons) == {"A"}
    assert page.errors == []


def test_other_chords_with_select_are_kept(browser, srv):
    page = _device(browser, srv, pads=(0,))
    _play(page, 0, [R], [R, SEL], [R, SEL, L], [])  # R 을 먼저 누르고 있었음: 게임 조작
    assert srv.presses() == [[0, "R"], [0, "MINUS"], [0, "L"]]
    _play(page, 0, [SEL], [SEL, PLUS], [])  # HOME
    _play(page, 0, [PLUS], [])
    _play(page, 0, [SEL], [], [PLUS], [PLUS], [], ms=40)  # − 를 떼자마자 + : 겹쳐서 HOME 이 되지 않음
    page.wait_for_timeout(150)
    assert srv.presses() == [[0, b] for b in ("HOME", "PLUS", "MINUS", "PLUS")]
    _play(page, 0, [SEL], [SEL, RS])  # 흔들기: 그동안의 L 은 게임으로
    assert page.evaluate("lastSlotInput.get(0).shake")
    _play(page, 0, [SEL, RS, L], [SEL], [])
    page.wait_for_timeout(150)
    assert srv.presses() == [[0, "L"]] and _seats(page) == [0]


def test_seat_link_has_no_shortcut_and_no_delay(browser, srv):
    admin = _device(browser, srv)
    admin.evaluate("ws.send(JSON.stringify({ link_add: 1 }))")
    admin.wait_for_function("document.querySelectorAll('#linkList li').length >= 1")
    guest = _device(browser, srv, k=srv.links()[0]["k"], pads=(0,))
    _play(guest, 0, [SEL], ms=150)
    assert srv.presses() == [[1, "MINUS"]]
    _play(guest, 0, [SEL, R], ms=150)
    assert srv.presses() == [[1, "R"]] and srv.pressed() == [False, True, False] and guest.evaluate("window.__buzz") == {}


@pytest.mark.parametrize("srv", [1], indirect=True)
def test_single_seat_has_no_delay(browser, srv):
    page = _device(browser, srv, pads=(0,))
    _play(page, 0, [SEL], ms=150)
    assert srv.presses() == [[0, "MINUS"]] and srv.pressed() == [True]
    _play(page, 0, [], ms=150)
    assert srv.presses() == [] and srv.pressed() == [False] and page.evaluate("window.__buzz") == {}  # 알릴 번호가 없음


@pytest.mark.parametrize("srv", [4], indirect=True)
def test_two_pads_skip_each_others_seat(browser, srv):
    """기기 하나에 패드 둘(같은 모델), 자리 넷."""
    page = _device(browser, srv, pads=(0, 1))
    assert _seats(page) == [0, 1]
    for pad, shoulder, want in ((0, R, [2, 1]), (0, R, [3, 1]), (0, R, [0, 1]), (1, L, [0, 3]), (1, L, [0, 2]), (0, R, [1, 2])):
        _combo(page, pad, shoulder)
        assert _seats(page) == want
    assert srv.presses() == []
    other = _device(browser, srv, pads=(0,))
    assert _seats(other) == [0]
    page.wait_for_function("otherClaimersCount(slotsInfo[0])")
    _combo(page, 0, L)  # 다른 기기가 하는 1P 도 건너뜀
    assert _seats(page) == [3, 2]
    other.wait_for_function("!otherClaimersCount(slotsInfo[1])")
    other.evaluate("window.__plug(1)")
    assert _seats(other) == [0, 1]
    page.wait_for_function("otherClaimersCount(slotsInfo[1])")
    _combo(page, 0, R)  # 빈 자리가 없음: 다른 기기의 1P 로 가지 않고 내 패드끼리 맞바꿈
    assert _seats(page) == [2, 3] and [_press(page, srv, i) for i in (0, 1)] == [[2], [3]]
    third = _device(browser, srv, pads=(0,))
    assert _seats(third) == [0]
    _combo(third, 0, R)  # 바꿀 내 패드도 없으면 다른 기기가 하는 자리로
    assert _seats(third) == [1] and page.errors == other.errors == third.errors == []


@pytest.mark.parametrize("srv", [2], indirect=True)
def test_two_pads_swap_when_there_is_no_other_seat(browser, srv):
    page = _device(browser, srv, pads=(0, 1))
    toast = "document.getElementById('slotToast').textContent"
    _combo(page, 0, R)
    assert _seats(page) == [1, 0] and page.evaluate(toast) == "1P ↔ 2P"
    page.evaluate("setSourceSlot(gpKey(getPads()[0]), 0)")  # 맞바꾼 뒤 설정에서 1P: 가만히 있던 둘째는 자동 자리 그대로라 비켜 줌
    assert _seats(page) == [0, 1]
    for pad, shoulder, want in ((0, R, [1, 0]), (0, L, [0, 1]), (1, R, [1, 0])):
        _combo(page, pad, shoulder)
        assert _seats(page) == want
    assert page.evaluate(toast) == "2P ↔ 1P"  # 누른 패드가 2P 에서 1P 로
    assert srv.presses() == [] and [_press(page, srv, i) for i in (0, 1)] == [[1], [0]]
    page.evaluate("window.__fx = {}")
    srv.rumble([0])  # 진동도 바뀐 자리를 따라감
    assert page.evaluate("[0, 1].map((i) => Boolean(window.__fx[i]))") == [False, True]
    page.evaluate("window.__plug(2)")  # 자리가 없어 셋째 패드는 1P 를 같이 씀
    assert _seats(page) == [1, 0, 0]
    _combo(page, 1, R)  # 둘째가 첫째와 맞바꿈: 가만히 있던 셋째는 그대로
    assert _seats(page) == [0, 1, 0]
    page.reload()  # 맞바꾼 자리는 다시 열어 다른 순서로 붙여도 그대로
    page.click("#start")
    page.wait_for_function("slotsInfo.length > 0")
    for i in (1, 0):
        page.evaluate("(i) => window.__plug(i)", i)
    assert _seats(page) == [1, 0] and page.errors == []  # 붙인 순서(둘째, 첫째)대로


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_of_pad(browser, srv, kind):
    """같은 id 의 패드 둘. 둘째는 진동이 없는 패드."""
    _, mapping, tab = KINDS[kind]
    pads, pad_id = _kind(kind)
    page = _device(browser, srv, pads=(0, 1), extra=pads.replace("vibrationActuator: {", "vibrationActuator: i === 1 ? null : {"))
    assert page.evaluate("getPads().map((g) => [g.id, g.mapping])") == [[pad_id, mapping]] * 2
    _combo(page, 0, R)
    assert _seats(page) == [2, 1] and srv.presses() == []
    _play(page, 1, [SEL], [], ms=100)
    page.wait_for_timeout(150)
    assert srv.presses() == [[1, "MINUS"]]
    assert [_press(page, srv, i) for i in (0, 1)] == [[2], [1]]
    srv.rumble([1])
    assert page.evaluate("window.__fx") == {}
    srv.rumble([2])
    assert page.evaluate("Object.keys(window.__fx)") == ["0"]
    page.click("#settingsBtn")
    page.click('[data-page="pageSeats"]')
    page.evaluate("seatHelpBtn.click()")
    assert page.get_attribute('#padTabList [aria-selected="true"]', "data-pad-tab") == tab
    assert page.errors == []


def test_pad_with_minus_and_plus_swapped_in_remapping(browser, srv):
    """선택 버튼이 + 를 내도 조합은 그대로 되고, 나머지 하나(− 를 내는 버튼)와 함께 누르면 HOME."""
    page = _device(browser, srv, pads=(0,))
    page.evaluate("(id) => setPadButton(id, 'PLUS', 8)", DUALSENSE)
    _combo(page, 0, R)
    assert _seats(page) == [1] and srv.presses() == []
    _play(page, 0, [SEL], [], [], [SEL], [SEL, PLUS], [], ms=100)
    page.wait_for_timeout(150)
    assert srv.presses() == [[1, "PLUS"], [1, "HOME"]] and page.errors == []


def test_raw_layout_pad_uses_the_buttons_picked_in_remapping(browser, srv):
    """표준 배치가 아닌 패드는 버튼 번호가 제각각: 버튼 재지정에서 고른 −·L·R(여기서는 10 · 6 · 7번)이 조합이 되고, 표준 번호(8 · 5)는 그냥 게임 버튼."""
    pads, pad_id = _kind("unknown-raw")
    page = _device(browser, srv, pads=(0,), extra=pads)
    page.evaluate("(id) => { for (const [b, i] of [['MINUS', 10], ['L', 6], ['R', 7]]) setPadButton(id, b, i); }", pad_id)
    _play(page, 0, [10], [10, 7], [])
    page.wait_for_timeout(150)
    assert _seats(page) == [1] and srv.presses() == []
    _play(page, 0, [SEL], [SEL, R], ms=100)
    assert _seats(page) == [1] and srv.presses() == [[1, "LS"], [1, "ZR"]]  # 맞바뀐 버튼이 바로 감


@pytest.mark.parametrize("srv", [2], indirect=True)
def test_combo_on_sideways_joycon_seats(browser, srv):
    """옆으로 잡은 조이콘 자리(1P 왼쪽, 2P 오른쪽): 조합은 SL·SR·−·+ 로도 새지 않고, 짧게 누른 − 는 그 조이콘에 있는 버튼으로 감."""
    page = _device(browser, srv, pads=(0,))
    page.evaluate("[{ mode: 'joycon_l', s: 0 }, { mode: 'joycon_r', s: 1 }].forEach((m) => ws.send(JSON.stringify(m)))")
    page.wait_for_function("slotsInfo.map((s) => s.mode + s.state).join() === 'joycon_lconnected,joycon_rconnected'")
    srv.presses()
    _play(page, 0, [SEL], [SEL, R], [SEL], [SEL, L], [SEL], [SEL, R], [R], [])
    page.wait_for_timeout(150)
    assert _seats(page) == [1] and srv.presses() == []
    _play(page, 0, [SEL], [SEL, LS], [SEL, LS, L], [LS], [])
    page.wait_for_timeout(150)
    assert _seats(page) == [0] and srv.presses() == []
    _play(page, 0, [SEL], [], [], [], [L], [], [A], [])
    _combo(page, 0, R)
    _play(page, 0, [SEL], [], [], [], [R], [], [A], [])
    assert srv.presses() == [[0, "MINUS"], [0, "JCL_SL"], [0, "DPAD_DOWN"], [1, "PLUS"], [1, "JCR_SR"], [1, "X"]]
