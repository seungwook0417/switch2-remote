"""여러 패드 자동 자리 · 차례 따라가기 · 패드로 시작 (가짜 게임패드 · 가짜 전송로)."""
import json
import re

import pytest

from test_moonlight_bridge import TURN_RUNS, check_turn_replay, check_turn_rules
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
RUMBLE = "(m) => ws.onmessage({ data: JSON.stringify({ rumble: [0.1, 0.1], lh: [0.1, 0.1], ...m }) })"  # 차례 알림 세기
# 실기 기록을 그 시각대로 흘려 넣음(10ms 마다). hands: 첫 패드를 손으로 옮기는 [ms, 자리]. 반환값: 차례 따라가기가 옮긴 [ms, 패드, 자리]
REPLAY = """([run, hands]) => {
  const keys = getPads().map(gpKey), moves = [];
  const due = (q) => q.splice(0, q.filter(([at]) => at <= t).length);
  let t = 0;
  performance.now = () => t;
  turnRumbles.clear();
  if (run.start !== undefined) setSourceSlot(keys[0], run.start);
  seatUsedAt.clear();
  for (const end = run.rumble.at(-1)[0] + 1500; t < end; t += 10) {
    for (const [, s] of due(hands)) setSourceSlot(keys[0], s);
    window.__down[0] = due(run.press).some(([, s]) => s === getSourceSlot(keys[0])) ? [1] : [];
    flushInput(t);
    for (const [, s, v] of due(run.rumble)) handleRumbleMessage({ rumble: [v, v], s });
    const was = keys.map(getSourceSlot);
    followTurn(getPads(), t);
    keys.forEach((k, i) => { if (getSourceSlot(k) !== was[i]) moves.push([t, i, getSourceSlot(k)]); });
  }
  delete performance.now;
  return moves;
}"""
FOLLOW = "try { localStorage.setItem('turnFollow', '1'); } catch {}"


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

    page.evaluate("window.__unplug(2)")  # 혼자: 여럿일 때 단축키로 가서 누르면 두 자리를 맡고 첫 자리에서 시작함
    page.evaluate("window.cyclePrimarySlot(1)")  # 직접 고른 자리가 자동 자리보다 먼저, 다시 열어도 남음
    assert _seat_of_press(page, 0) == 1
    page.reload()
    page.click("#start")
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 1
    page.click("#settingsBtn")
    page.click('[data-page="pageSeats"]')
    assert page.locator("#slotSources .slot-seats").first.inner_text() == "2P"
    ctx.close()


def test_first_pad_skips_seats_other_devices_hold(browser, base):
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [TAKEN, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0)")
    assert _seat_of_press(page, 0) == 1
    ctx.close()


def _slots(*taken, n=4, off=()):
    """자리 n 개, 그중 taken 은 다른 기기가 쓰고 off 는 스위치에 붙어 있지 않음."""
    return {"slots": [{**(TAKEN if s in taken else SLOT), **({"state": "connecting"} if s in off else {})} for s in range(n)], "state": "connected"}


def test_automatic_seat_is_one_the_switch_has(browser, base):
    """패드가 처음 받는 자리는 스위치에 붙어 있는 빈 자리부터. 기억한 자리는 안 붙어 있어도 그대로, 붙어 있는 자리가 없으면 앞자리부터."""
    ctx, page = _page(browser, base)
    page.wait_for_timeout(100)

    def join(st, pads=(0, 1, 2), forget=True):
        page.evaluate("(forget) => { for (const i of [...window.__live]) window.__unplug(i); if (forget) localStorage.clear(); }", forget)
        page.evaluate(STATUS, st)
        return page.evaluate("(pads) => { pads.forEach(window.__plug); return getPads().map((g) => getSourceSlot(gpKey(g))); }", pads)

    assert join(_slots(off=(0, 2))) == [1, 3, 0]
    assert join(_slots(off=(0,)), forget=False) == [1, 3, 0]  # 기억한 1P 가 끊겨 있어도 옮기지 않음
    assert join(_slots(1, off=(0, 2))) == [3, 0, 2]  # 붙어 있어도 다른 기기가 쓰면 지나침
    assert join(_slots(off=range(4))) == [0, 1, 2]  # 스위치가 자는 중
    page.evaluate("localStorage.clear(); localStorage.setItem('seat:default', '2')")
    assert join(_slots(0, n=2), pads=(0,), forget=False) == [1]  # 처음 고른 3P 가 없어졌으면 다른 기기가 있는 1P 가 아니라 빈 자리로
    ctx.close()


def test_automatic_seat_shared_by_accident_is_given_up_once(browser, base):
    """자리를 받자마자 다른 기기도 그 자리를 맡은 것을 알게 됨(거의 동시에 붙음). 다시 보는 때(무작위)는 100ms 로 고정."""
    ctx, page = _page(browser, base, "Math.random = () => 0;")
    page.wait_for_timeout(100)

    def join(after, pads=(0,), then=""):
        page.evaluate("for (const i of [...window.__live]) window.__unplug(i); localStorage.clear(); sourceSlots.clear();")
        page.evaluate(STATUS, _slots())
        page.evaluate(f"([m, pads]) => {{ pads.forEach(window.__plug); getPads().map((g) => getSourceSlot(gpKey(g))); {then}; ({STATUS})(m); }}", [after, pads])
        page.wait_for_timeout(300)
        return page.evaluate("getPads().map((g) => getSourceSlot(gpKey(g)))")

    assert join(_slots(0)) == [1] and page.evaluate("localStorage.getItem('auto:' + gpKey(getPads()[0]))") == "1"  # 새 자리를 기억함
    assert join(_slots(0), pads=(0, 1)) == [2, 1]  # 이 기기의 다른 패드 자리도 아닌 곳으로
    assert join(_slots(0), then="setSourceSlot(gpKey(getPads()[0]), 0)") == [0]  # 직접 고른 자리는 그대로
    assert join(_slots(0), then="window.__unplug(0)") == []  # 다시 보기 전에 빠진 패드의 기억도 그대로
    assert page.evaluate("Object.entries(localStorage).filter(([k]) => k.startsWith('auto:')).map(([, v]) => v)") == ["0"]
    assert join(_slots()) == [0]
    page.evaluate(STATUS, _slots(0))  # 앉아서 하던 중에 다른 기기가 들어온 것은 비키지 않음
    page.wait_for_timeout(300)
    assert page.evaluate("getSourceSlot(gpKey(getPads()[0]))") == 0
    assert join(_slots(0, 1, 2, 3)) == [0]  # 다 찼으면 같이 씀. 알림도 되풀이하지 않음
    page.wait_for_timeout(1000)
    assert page.evaluate("document.getElementById('slotToast').textContent") == ""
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
    page.evaluate("setSourceSlot(gpKey(getPads()[0]), 1)")  # 패드 0 을 직접 2P 로: 자동으로 2P 였던 패드 1 이 비켜 줌
    assert [_seat_of_press(page, i) for i in (0, 1)] == [1, 0]
    page.evaluate("clearSourceSlot(gpKey(getPads()[0]))")  # 패드 0 을 다시 자동으로: 패드 1 이 있는 1P 로 돌아가지 않음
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
    # 자리가 모자라 같이 앉은 패드도, 자리가 나면 그 자리를 직접 고른 패드에게 비켜 줌
    page.evaluate("clearAllSourceOverrides()")
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected"})
    first, second, third = page.evaluate("getPads().map((g) => g.index)")
    page.evaluate("(i) => { window.__unplug(i); setSourceSlot(gpKey(getPads()[0]), 0); }", second)
    assert [_seat_of_press(page, i) for i in (first, third)] == [0, 1]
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


@pytest.mark.parametrize("font", ["Arial, 'Liberation Sans'", "Verdana, 'DejaVu Sans'"], ids=["normal", "wide"])
@pytest.mark.parametrize("lang, others", [("ko-KR", "다른 기기"), ("en-US", "Others")])
def test_seat_bar_keeps_its_help_button_when_others_play(browser, base, lang, others, font):
    """폰에서 네 자리를 모두 다른 기기가 써도 자리 버튼과 ! 버튼이 바 안에 들어감. 화면 낭독기에는 몇 대인지까지."""
    ctx, page = _page(browser, base, lang=lang)
    page.add_style_tag(content=f"* {{ font-family: {font}, sans-serif !important; }}")
    page.wait_for_timeout(100)
    seats = [{**TAKEN, "mode": "joycon_l", "player": 4 - i} for i in range(4)]  # 가장 긴 글자: 조이콘 · 게임이 준 번호
    for size, states in (((360, 640), 3), ((667, 375), 2), ((844, 390), 3)):
        page.set_viewport_size({"width": size[0], "height": size[1]})
        for slots in ([SLOT, TAKEN, SLOT, SLOT], [TAKEN] * 4, seats)[:states]:
            page.evaluate(STATUS, {"slots": slots, "state": "connected"})
            out = page.evaluate("""() => { const bar = seatBar.getBoundingClientRect();
              return [...seatBar.querySelectorAll('button, .seat-btn > :not([hidden], .visually-hidden)')].filter((e) => { const r = e.getBoundingClientRect(), b = e.closest('button').getBoundingClientRect();
                return r.left < Math.max(bar.left, b.left) || r.right > Math.min(bar.right, b.right); }).map((e) => e.id || e.innerText); }""")
            assert out == [] and page.evaluate("seatBar.scrollWidth - seatBar.clientWidth") == 0, (size, out)
    assert page.locator(".seat-others").all_inner_texts() == [others] * 4
    full = page.evaluate("t('seatOtherDevices', { n: 1 })")
    assert page.locator("#seatBar").get_by_role("button", name=full).count() == 4
    ctx.close()


def test_turn_follow_moves_an_idle_pad_to_the_rumbling_seat(browser, base):
    ctx, page = _page(browser, base, FOLLOW)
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
    page.evaluate(RUMBLE, {"s": 1, "rseq": 2})  # 다른 기기가 맡은 자리로는 안 넘어감
    page.wait_for_timeout(300)
    assert _seat_of_press(page, 0) == 2
    page.evaluate("turnFollowOpt.click()")  # 끄면 원래 자리로, 직접 고른 자리로 남지 않음
    assert _seat_of_press(page, 0) == 0 and page.evaluate("localStorage.getItem('slot:' + Object.keys(localStorage).find((k) => k.startsWith('auto:')).slice(5))") is None
    ctx.close()


def test_turn_follow_rules_match_the_bridge(browser, base):
    """규칙 표와 실기 기록: moonlight-bridge 와 같은 것을 봄."""
    ctx, page = _page(browser, base, FOLLOW)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT] * 4, "state": "connected"})
    page.evaluate("window.__plug(0)")
    check_turn_rules(lambda *a: page.evaluate("""([events, used, now]) => { const r = new Map();
      for (const [t, s, v] of events) noteTurnRumble(r, s, v, t);
      return turnSignal(r, new Map(used), now); }""", a))
    check_turn_replay(lambda run, hands: [[t, s] for t, _, s in page.evaluate(REPLAY, [run, hands])])
    for hands, want in (([], [[0, 2]]), ([[2600, 0]], [])):  # 방금 고른 자리에서는 데려가지 않음
        assert [m[1:] for m in page.evaluate(REPLAY, [{**WAVES[2], "start": 1}, hands])] == want
    ctx.close()


def test_turn_follow_with_two_pads_stays_inside_the_seats_each_one_plays(browser, base):
    """패드 둘로 넷이 함(인생게임 기록): 그 자리를 맡은 패드만, 맡은 자리 안에서 옮김. 맡은 자리를 정하지 않았으면 그대로."""
    ctx, page = _page(browser, base, FOLLOW)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT] * 4, "state": "connected"})
    page.evaluate("window.__plug(0); window.__plug(1)")
    games = [{"press": [], "rumble": TURN_RUNS[k]["rumble"]} for k in ("life-0", "life-5")]  # 차례: 3P · 2P, 4P · 3P
    replay = lambda: [[m[1:] for m in page.evaluate(REPLAY, [g, []])] for g in games]
    assert replay() == [[], []]
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2]))")  # 1P · 3P 와 2P · 4P
    assert replay() == [[[0, 2]], [[1, 3]]]  # 2P 와 둘째 판의 3P 는 그 패드가 이미 앉아 있음
    seats = "getPads().map((g) => getSourceSlot(gpKey(g)))"
    page.evaluate("window.__plug(2)")  # 다른 패드가 붙고 빠져도 차례로 옮긴 자리는 그대로
    assert page.evaluate(seats)[:2] == [2, 3]
    page.evaluate("window.__unplug(2)")
    assert page.evaluate(seats) == [2, 3]
    page.evaluate("setOwnSeats(gpKey(getPads()[0]), [0, 1]); setOwnSeats(gpKey(getPads()[1]), [])")  # 3P · 4P 는 아무도 안 맡음
    page.evaluate("getPads().forEach((g, i) => setSourceSlot(gpKey(g), i * 3))")
    assert replay() == [[[0, 1]], []]
    page.evaluate("window.__unplug(1); setSourceSlot(gpKey(getPads()[0]), 0)")  # 패드가 하나만 남으면 혼자 모든 자리를 함
    assert replay() == [[[0, 2], [0, 1]], [[0, 3], [0, 2]]]
    ctx.close()


# 3P 가 다시 붙음. 서버는 상태를 1초마다, 진동은 바로 보냄: 페이지는 3P 가 붙은 것을 3000ms 에 앎. 반환값: 차례 따라가기가 옮긴 [패드, 자리]
JOIN = """(rumble) => {
  const keys = getPads().map(gpKey), up = slotsInfo, off = up.map((s, i) => (i === 2 ? { ...s, state: 'connecting' } : s)), moves = [];
  let t = 0;
  performance.now = () => t;
  keys.forEach((k, i) => setSourceSlot(k, i));
  turnRumbles.clear();
  seatUsedAt.clear();
  for (; t < 14000; t += 10) {
    if (t % 1000 === 0) applySlotsInfo(t < 3000 ? off : up);
    for (const [at, s, v, ms] of rumble) if (t === at || t === at + ms) handleRumbleMessage({ rumble: [t === at ? v : 0, 0], s });
      else if (t > at && t < at + ms && (t - at) % 60 === 0) handleRumbleMessage({ rumble: [v, 0], s });
    const was = keys.map(getSourceSlot);
    followTurn(getPads(), t);
    keys.forEach((k, i) => { if (getSourceSlot(k) !== was[i]) moves.push([i, getSourceSlot(k)]); });
  }
  delete performance.now;
  return moves;
}"""


def test_rumble_while_a_seat_connects_is_not_a_turn(browser, base):
    """스위치는 붙은 자리를 등록하며 한 번 세게 떪(0.1초 안팎). 서버가 바빠 멈춤이 늦게 오면 차례만큼 길어 보임.
    태블릿 한 대의 패드 둘이 1P · 3P 와 2P · 4P 를 맡고 쉬는 중."""
    ctx, page = _page(browser, base, FOLLOW)
    page.wait_for_timeout(100)
    page.evaluate(STATUS, _slots())
    page.evaluate("window.__plug(0); window.__plug(1); getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true))")
    for at in (2700, 3300, 5600):  # 상태 메시지보다 먼저, 바로 뒤, 몇 초 뒤
        assert page.evaluate(JOIN, [[at, 2, 1, 350]]) == [], at
    turn = [.1, 400]
    assert page.evaluate(JOIN, [[3300, 2, 1, 350], [9000, 2, *turn], [11000, 3, *turn]]) == [[0, 2], [1, 3]]  # 그 뒤의 차례는 따라감
    assert page.evaluate(JOIN, [[3300, 2, 1, 350], [3350, 3, *turn]]) == [[1, 3]]  # 다른 자리의 차례를 가리지도 않음
    ctx.close()


# --- 눌러서 배움: 단축키로 옮겨 간 자리에서 버튼을 누르면 두 자리를 함께 맡음 ---
WAVES = [{"press": [], "rumble": [[2500 + t, s, .1 if t < 400 else 0] for t in range(0, 401, 50)]} for s in range(4)]  # 그 자리의 차례


def _play(page, i, *steps):
    """패드 i 에 눌린 버튼을 차례로 바꿈. 단계마다 바로 처리하므로 실제 시간과 상관없음."""
    page.evaluate("""([i, steps]) => { const t = performance.now();
      steps.forEach((down, n) => { window.__down[i] = down; flushInput(t + n * 50); }); }""", [i, steps])


def _go(page, i, shoulder):
    r = 5 if shoulder == "R" else 4
    _play(page, i, [8], [8, r], [8], [])


def _tap(page, i):
    _play(page, i, [1], [])


def _who(page):
    """패드마다 [지금 자리, 맡은 자리들]."""
    return page.evaluate("getPads().map((g) => [getSourceSlot(gpKey(g)), ownSeats(gpKey(g))])")


def _turns(page, seats):
    return [[m[1:] for m in page.evaluate(REPLAY, [WAVES[s], []])] for s in seats]


def _couch(browser, base, pads=(0, 1), slots=4, extra=""):
    ctx, page = _page(browser, base, extra)
    page.wait_for_timeout(100)
    return page, lambda again=False: _sit(page, pads, slots, again)


def _sit(page, pads, slots, again):
    if again:
        page.reload()
        page.click("#start")
        page.wait_for_timeout(100)
    page.evaluate(STATUS, {"slots": [SLOT] * slots, "state": "connected"})
    for i in pads:
        page.evaluate("(i) => window.__plug(i)", i)


def test_two_players_learn_nothing_and_are_never_moved(browser, base):
    page, sit = _couch(browser, base)
    sit()
    _tap(page, 0)
    _tap(page, 1)
    for name, run in TURN_RUNS.items():
        assert page.evaluate(REPLAY, [{"press": run["press"], "rumble": run["rumble"]}, []]) == [], name
    assert _who(page) == [[0, []], [1, []]] and page.evaluate("localStorage.getItem('turnFollow')") is None
    page.context.close()


def test_pressing_on_a_seat_reached_by_the_shortcut_shares_the_seats(browser, base):
    """패드 둘로 넷이: 게임이 자리마다 버튼을 누르라고 할 때 가서 누르기만 하면 됨."""
    page, sit = _couch(browser, base)
    sit()
    for i in (0, 1):
        _tap(page, i)
    for i, toast in ((0, "1P · 3P 조작 중"), (1, "2P · 4P 조작 중")):
        _go(page, i, "R")
        assert _who(page)[i] == [i + 2, []]
        _tap(page, i)
        assert page.evaluate("document.getElementById('slotToast').textContent") == toast
    shared = [[2, [0, 2]], [3, [1, 3]]]
    assert _who(page) == shared and page.evaluate("lastSentSeatJson") == "[0,1,2,3]"  # 서버에도 알림
    assert _turns(page, (0, 1, 2, 3)) == [[[0, 0]], [[1, 1]], [[0, 2]], [[1, 3]]]  # 맡은 패드만 감
    saved = "getPads().map((g) => localStorage.getItem('slot:' + gpKey(g)))"
    assert page.evaluate(saved) == ["0", "1"]  # 배운 것은 잊으므로 다음에 켜면 1P · 2P 부터
    assert _turns(page, (0,)) == [[[0, 0]]]
    _go(page, 0, "R")
    _go(page, 0, "L")  # 3P 에서 바로 1P 로
    assert _who(page) == [[0, [0, 2]], [3, [1, 3]]]
    page.click("#settingsBtn")
    page.click('[data-page="pageSeats"]')  # 차례 따라가기는 저절로 켜짐. 저장하지 않음
    assert page.is_checked("#turnFollowOpt") and page.evaluate("localStorage.getItem('turnFollow')") is None
    assert _turns(page, (1, 2)) == [[], []]  # 창이 열려 있는 동안은 그대로 둠
    page.uncheck("#turnFollowOpt")  # 사람이 끄면 꺼진 채로
    page.evaluate("settingsDlg.close()")
    assert _turns(page, (1, 2)) == [[], []]
    page.evaluate("localStorage.removeItem('turnFollow')")

    page.evaluate("setSourceSlot(KBD_TOUCH_KEY, 1); keyboardInput.buttons.add('A'); flushInput(); keyboardInput.buttons.clear(); flushInput()")
    assert [own for _, own in _who(page)] == [[0, 2], [1, 3]], "키보드 · 터치로 누른 자리는 맡은 자리를 바꾸지 않음"
    page.evaluate("window.__unplug(1)")  # 한 패드가 빠진 동안 혼자 돌아다니며 눌러도
    for _ in range(3):
        _go(page, 0, "R")
        _tap(page, 0)
    assert _who(page) == [[3, []]]
    page.evaluate("window.__plug(1)")  # 돌아오면 저마다 맡은 자리로
    assert _who(page) == [[0, [0, 2]], [3, [1, 3]]]

    _go(page, 0, "R")  # 둘 다 뒤 자리에서 끝나도
    assert _who(page) == shared and page.evaluate(saved) == ["0", "1"]
    page.evaluate("window.__unplug(1)")
    _go(page, 0, "R")  # 하나가 먼저 빠지고 남은 패드가 그 패드의 자리에서 끝나도
    assert _who(page) == [[3, []]]
    sit(again=True)  # 새로고침하면 배운 것은 잊고 저마다 맡은 첫 자리에서 시작
    assert _who(page) == [[0, []], [1, []]] and not page.evaluate("turnFollowOpt.checked")
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true))")  # 창에서 정한 것은 남음
    sit(again=True)
    assert [own for _, own in _who(page)] == [[0, 2], [1, 3]] and page.evaluate("turnFollowOpt.checked")
    page.context.close()


def test_seats_only_passed_or_shared_are_not_learned(browser, base):
    page, sit = _couch(browser, base)
    sit()
    none = [[0, []], [1, []]]
    _go(page, 0, "R")  # 3P 에 갔다가 안 누르고 돌아와 누름
    _go(page, 0, "L")
    _tap(page, 0)
    assert _who(page) == none
    _play(page, 0, [7], [7, 8], [7, 8, 5], [7, 8], [7, 8, 5], [7, 8], [7])  # 다른 데서 누르던 버튼을 누른 채 3P 를 지나 4P 로
    page.evaluate("""() => { const get = navigator.getGamepads; navigator.getGamepads = () => get().map((g) => ({ ...g, axes: [1, 0, 0, 0] }));
      window.__down[0] = []; flushInput(); flushInput(); navigator.getGamepads = get; flushInput(); }""")  # 스틱만 기울임
    assert _who(page) == [[3, []], [1, []]]
    _tap(page, 0)
    assert _who(page) == [[3, [0, 3]], [1, []]]  # 누른 자리와 처음 떠나온 자리
    _go(page, 0, "L")  # 그 사이만 오감: 비어 있는 3P 는 지나침
    page.evaluate("setOwnSeats(gpKey(getPads()[0]), [0, 2, 3], true)")  # 창에서 셋을 정한 패드가 오가며 눌러도 그대로
    _tap(page, 0)
    assert _who(page) == [[0, [0, 2, 3]], [1, []]]
    _go(page, 0, "L")
    _tap(page, 0)
    assert _who(page) == [[3, [0, 2, 3]], [1, []]]

    page.evaluate("localStorage.clear()")
    sit(again=True)
    _go(page, 0, "R")
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, TAKEN, SLOT], "state": "connected"})  # 다른 기기가 3P 에 들어옴
    _tap(page, 0)
    assert _who(page) == [[2, []], [1, []]]
    _go(page, 0, "R")  # 떠나온 자리가 다른 기기의 것이어도
    _tap(page, 0)
    assert _who(page) == [[3, []], [1, []]]

    page.evaluate("localStorage.clear()")
    sit(again=True)
    _go(page, 1, "R")
    page.evaluate("window.__plug(2)")  # 떠나온 자리를 그사이 셋째 패드가 받음
    _tap(page, 1)
    page.evaluate("window.__unplug(2)")
    assert _who(page) == [[0, []], [2, []]]
    page.context.close()


def test_one_pad_learns_nothing_and_swaps_trade_seats(browser, base):
    page, sit = _couch(browser, base, pads=(0,))
    sit()
    for shoulder in "RL":  # 혼자 2P 에서 눌러 보고 돌아온 뒤 둘째 패드가 붙음
        _go(page, 0, shoulder)
        _tap(page, 0)
    page.evaluate("window.__plug(1)")
    assert _who(page) == [[0, []], [1, []]]
    _go(page, 0, "R")  # 옮긴 뒤 누르기 전에 혼자가 되거나, 혼자 옮긴 뒤 둘이 된 것도 배우지 않음
    page.evaluate("window.__unplug(1)")
    _tap(page, 0)
    page.evaluate("window.__plug(1)")
    assert _who(page) == [[2, []], [1, []]]
    page.evaluate("window.__unplug(1)")
    _go(page, 0, "R")
    page.evaluate("window.__plug(1)")
    _tap(page, 0)
    assert _who(page) == [[3, []], [1, []]]
    _go(page, 0, "R")  # 단축키로 옮긴 뒤 설정이나 자리 바에서 다른 자리를 고름
    page.evaluate("setSourceSlot(gpKey(getPads()[0]), 2)")
    _tap(page, 0)
    assert _who(page) == [[2, []], [1, []]]
    _go(page, 0, "R")  # 옮긴 뒤 누르기 전에 빠졌다 붙음
    page.evaluate("window.__unplug(0); window.__plug(0); flushInput()")
    _tap(page, 0)
    assert _who(page) == [[1, []], [3, []]]  # 붙은 순서대로
    page.context.close()

    page, sit = _couch(browser, base, slots=2)  # 자리가 둘: 맞바꾼 뒤 한 패드만 눌러도 그대로
    sit()
    _go(page, 0, "R")
    _tap(page, 0)
    assert _who(page) == [[1, []], [0, []]] and not page.evaluate("isTurnFollowOn()")
    assert page.evaluate("getPads().map((g) => hasExplicitSourceSlot(gpKey(g)))") == [True, False], "밀려난 패드는 직접 고른 것이 아님"
    page.context.close()

    page, sit = _couch(browser, base, slots=3)  # 자리가 셋: 남이 맡은 자리는 건너뛰고, 갈 곳이 없으면 맡은 자리까지 맞바꿈
    sit()
    _go(page, 0, "R")
    _tap(page, 0)
    assert _who(page) == [[2, [0, 2]], [1, []]]
    _go(page, 1, "R")
    assert _who(page) == [[1, [0, 1]], [2, []]]
    _tap(page, 1)
    _go(page, 1, "L")
    assert _who(page) == [[2, [0, 2]], [1, []]]
    _go(page, 1, "L")  # 맡은 패드가 지금 안 앉아 있는 자리여도
    assert _who(page) == [[2, [1, 2]], [0, []]]
    assert not page.evaluate("Object.keys(localStorage).some((k) => k.startsWith('own:'))")  # 배운 것은 맞바꿔도 저장하지 않음
    sit(again=True)  # 앉아 있지 않던 자리만 내준 패드도 다음에 켤 때 겹치지 않음
    assert _who(page) == [[1, []], [0, []]]
    page.evaluate("giveSeats(gpKey(getPads()[0]), [1], false); setSourceSlot(gpKey(getPads()[0]), 2)")  # 하나만 남은 목록은 없는 것과 같음: 고른 자리에서 시작
    sit(again=True)
    assert _who(page) == [[2, []], [0, []]]
    page.context.close()


def test_third_pad_borrows_an_empty_seat(browser, base):
    page, sit = _couch(browser, base)
    sit()
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true))")
    page.evaluate("window.__plug(2)")  # 아무도 안 앉은 3P. 그동안 3P 는 셋째 패드 것
    assert _who(page) == [[0, []], [1, [1, 3]], [2, []]] and _turns(page, (2, 3)) == [[], [[1, 3]]]
    page.evaluate("window.__unplug(2)")
    assert _who(page) == [[0, [0, 2]], [3, [1, 3]]]

    new = "() => { localStorage.removeItem('auto:' + gpKey({ id: getPads()[0].id, index: 2 })); window.__plug(2); }"  # 처음 온 셋째
    page.evaluate("getPads().forEach((g, i) => setSourceSlot(gpKey(g), i)); setOwnSeats(gpKey(getPads()[1]), [1], true)")
    page.evaluate(new)  # 첫 패드가 맡은 3P 는 비어 있어도 지나침
    assert _who(page) == [[0, [0, 2]], [1, []], [3, []]]
    page.evaluate("window.__unplug(2); setOwnSeats(gpKey(getPads()[0]), [0, 3], true); window.__plug(2)")  # 기억한 4P 를 그사이 첫 패드가 맡음
    assert _who(page) == [[0, [0, 3]], [1, []], [2, []]]
    page.evaluate("window.__unplug(2); setOwnSeats(gpKey(getPads()[0]), [0, 2], true)")
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT, TAKEN], "state": "connected"})
    page.evaluate(new)  # 아무도 안 맡은 4P 는 다른 기기가 씀: 비어 있는 3P 로
    assert _who(page)[2] == [2, []]
    page.context.close()


def test_a_seat_has_one_owner_even_when_pads_come_and_go(browser, base):
    """다른 날 따로 정한 목록이 겹치거나, 빠져 있는 패드의 자리를 그사이 다른 패드가 맡거나 맞바꾼 뒤 돌아와도."""
    owned = "[...ownSeatLists.values()].flat().sort().join()"
    page, sit = _couch(browser, base, pads=(0, 1, 2))
    sit()
    page.evaluate("getPads().forEach((g, i) => localStorage.setItem('own:' + gpKey(g), ['0,2', '0,2', '1,2,3'][i]))")
    sit(again=True)  # 먼저 붙은 패드의 것
    assert _who(page) == [[0, [0, 2]], [1, []], [3, []]] and page.evaluate(owned) == "0,1,2,3"

    lists = "getPads().forEach((g, i) => setOwnSeats(gpKey(g), [[0, 2], [1, 3], []][i], true))"
    page.evaluate(f"{lists}; window.__unplug(1); setSourceSlot(gpKey(getPads()[1]), 1)")
    page.evaluate("moveSource(gpKey(getPads()[1]), 2)")  # 2P 에 앉은 셋째가 첫 패드의 3P 와 맞바꿈
    assert _who(page) == [[0, [0, 1]], [2, []]] and page.evaluate(owned) == "0,1,2,3"
    page.evaluate(f"window.__plug(1); getPads().forEach((g) => setSourceSlot(gpKey(g), g.index)); [0, 2, 1].forEach((i, n) => setOwnSeats(gpKey(getPads()[n]), [[0, 2], [1, 3], []][i], true)); window.__unplug(1); setSourceSlot(gpKey(getPads()[1]), 1)")
    _go(page, 2, "R")  # 셋째가 2P 와 4P 에서 누름: 마지막에 누른 패드의 것
    _tap(page, 2)
    assert _who(page) == [[0, [0, 2]], [3, [1, 3]]] and page.evaluate(owned) == "0,1,2,3"
    page.evaluate("setOwnSeats('빠져 있는 패드', [1, 3], false); setOwnSeats(gpKey(getPads()[1]), [], true); openPadSeats()")
    page.evaluate("for (const s of [0, 1, 2, 3]) padSeat.picks.set(s, gpKey(getPads()[s % 2])); finishPadSeats()")  # 창에서 다시 나눔
    assert _who(page) == [[0, [0, 2]], [1, [1, 3]]] and page.evaluate(owned) == "0,1,2,3"
    page.context.close()


def test_own_seats_do_not_pull_a_pad_onto_another_device(browser, base):
    """혼자 다른 자리에서 하던 패드: 다른 패드가 붙으면 맡은 자리로 돌아가되, 다른 기기가 쓰는 자리는 말고."""
    page, sit = _couch(browser, base, pads=(0,))
    sit()
    page.evaluate("setOwnSeats(gpKey(getPads()[0]), [0, 2], true); setSourceSlot(gpKey(getPads()[0]), 3)")
    for taken, seat in (((0, 2), 3), ((0,), 2)):
        page.evaluate(STATUS, _slots(*taken))
        page.evaluate("window.__plug(1)")
        assert _who(page)[0] == [seat, [0, 2]]
        page.evaluate("window.__unplug(1)")
    page.context.close()


def test_own_seats_when_the_server_changes_its_seats_and_after_a_reset(browser, base):
    page, sit = _couch(browser, base)
    sit()
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true)); setSourceSlot(gpKey(getPads()[0]), 3)")
    for slots, want in ((2, [[0, []], [1, []]]), (4, [[0, [0, 2]], [1, [1, 3]]])):  # 자리가 줄면 쉬고, 돌아오면 맡은 자리로
        page.evaluate(STATUS, {"slots": [SLOT] * slots, "state": "connected"})
        assert _who(page) == want
    page.evaluate("clearAllSourceOverrides()")  # 첫 접속 창에서 자리를 고름
    assert _who(page) == [[0, []], [1, []]] and not page.evaluate("Object.keys(localStorage).some((k) => k.startsWith('own:'))")
    page.context.close()


def test_only_pads_on_a_seat_that_is_gone_move(browser, base):
    """어댑터를 뺀 채 서버가 다시 떠 뒤쪽 자리가 없어짐: 남은 자리에서 하던 패드는 그대로, 없어진 자리의 패드만 남은 자기 자리나 빈 자리로."""
    page, sit = _couch(browser, base)
    sit()
    for i in (0, 1):  # 눌러서 3P · 4P 도 맡음
        _go(page, i, "R")
        _tap(page, i)
    seats = "getPads().map((g) => getSourceSlot(gpKey(g)))"
    resize = lambda n, *taken: (page.evaluate(STATUS, _slots(*taken, n=n)), page.evaluate(seats))[1]
    assert page.evaluate(seats) == [2, 3]
    assert [resize(n) for n in (3, 4)] == [[2, 1], [2, 1]] and _who(page) == [[2, [0, 2]], [1, [1, 3]]]
    page.evaluate("getPads().forEach((g, i) => { setOwnSeats(gpKey(g), [i, i + 2], true); setSourceSlot(gpKey(g), i + 2); })")  # 창에서 정한 자리는 돌아오면 다시 그 자리로
    assert [resize(n) for n in (3, 4)] == [[2, 1], [2, 3]]
    assert [resize(3, 1), resize(4)] == [[2, 0], [2, 3]]  # 자기 2P 를 다른 기기가 쓰면 빈 자리로
    page.evaluate("getPads().forEach((g, i) => { setOwnSeats(gpKey(g), [[0], [1, 2, 3]][i], true); setSourceSlot(gpKey(g), [1, 3][i]); })")
    assert resize(3) == [1, 2]  # 하던 자리(1P)가 아니라 비어 있는 자기 자리로
    page.evaluate("window.__unplug(1); window.__plug(1)")
    assert page.evaluate(seats) == [1, 2]
    page.evaluate(STATUS, _slots())
    page.evaluate("getPads().forEach((g, i) => { setOwnSeats(gpKey(g), [[0], [1, 2, 3]][i], true); setSourceSlot(gpKey(g), [0, 3][i]); })")
    assert [resize(n) for n in (3, 4)] == [[0, 1], [0, 3]]  # 남은 자기 자리가 둘이어도 돌아오면 하던 4P 로
    # 앞 번호 패드의 1P 에 둘째가 앉아 하던 중: 자리 수가 바뀌어도 하던 둘째가 비키지 않음
    page.evaluate(STATUS, _slots())
    page.evaluate("getPads().forEach((g, i) => { setOwnSeats(gpKey(g), [], true); setSourceSlot(gpKey(g), 0, { save: true }); }); setSourceSlot(gpKey(getPads()[0]), 1, { save: false })")
    assert resize(3) == [1, 0]
    page.evaluate(STATUS, _slots())
    page.evaluate("window.__plug(2); getPads().forEach((g, i) => setSourceSlot(gpKey(g), [0, 1, 3][i]))")
    assert [resize(n) for n in (2, 3, 4)] == [[0, 1, 0], [0, 1, 2], [0, 1, 3]]  # 모자라 겹쳐 앉았다가 자리가 나면 떨어져 앉음
    # 임시로 받은 자리도 남아 있는 동안은 그대로
    page.evaluate("window.__unplug(2); getPads().forEach((g, i) => setSourceSlot(gpKey(g), i * 3))")
    assert resize(3) == [0, 1]
    page.evaluate("window.__unplug(0)")
    assert [resize(n) for n in (2, 3, 4)] == [[1], [1], [3]]
    page.evaluate("window.__plug(0); clearAllSourceOverrides(); setSourceSlot(gpKey(getPads()[0]), 3)")
    assert page.evaluate(seats) == [3, 0]  # 나중 것은 자동으로 받은 1P
    page.evaluate("window.__unplug(0)")
    assert resize(3) == [0]
    page.evaluate("window.__plug(0)")  # 1P 에 임시로 앉은 사이 그 패드가 돌아옴: 잠깐 다른 자리를 써도 기억한 1P 는 그대로
    assert page.evaluate(seats) == [0, 1] and resize(4) == [3, 0]
    # 패드 하나가 차례를 따라 다른 자리에 가 있음
    page.evaluate("window.__unplug(0); turnFollowOpt.checked || turnFollowOpt.click()")
    page.evaluate("setSourceSlot(gpKey(getPads()[0]), 1); setSourceSlot(gpKey(getPads()[0]), 2, { follow: true })")
    assert [resize(n) for n in (3, 2, 3)] == [[2], [1], [1]]
    page.evaluate(STATUS, _slots())
    page.evaluate("setSourceSlot(gpKey(getPads()[0]), 3); setSourceSlot(gpKey(getPads()[0]), 1, { follow: true })")
    assert [resize(n) for n in (3, 4)] == [[1], [1]]  # 고른 4P 가 없어져도 따라가 있던 2P 에 그대로
    page.evaluate("clearAllSourceOverrides()")  # 자동으로 받은 1P: 다시 뜬 서버에 먼저 붙은 다른 기기가 1P 를 받아도 비키지 않음
    assert page.evaluate(seats) == [0]
    page.wait_for_timeout(600)  # 같이 붙은 기기와 겹쳤는지 다시 보는 때가 지난 뒤
    assert resize(3, 0) == [0]
    page.context.close()


def test_learned_seats_are_forgotten_ten_minutes_after_the_last_pad_leaves(browser, base):
    page, sit = _couch(browser, base)
    sit()
    page.evaluate("setOwnSeats(gpKey(getPads()[1]), [1, 3], true)")
    _go(page, 0, "R")
    _tap(page, 0)
    away = "(min) => { for (const i of [0, 1]) window.__unplug(i); const now = Date.now; Date.now = () => now() + min * 60000; for (const i of [0, 1]) window.__plug(i); }"
    assert _turns(page, (0, 2, 3)) == [[[0, 0]], [[0, 2]], [[1, 3]]]
    page.evaluate(away, 9)
    page.evaluate("() => { const now = Date.now; window.__unplug(1); Date.now = () => now() + 36e5; window.__plug(1); }")  # 하나라도 남아 있으면 세지 않음
    assert _who(page) == [[2, [0, 2]], [3, [1, 3]]]
    page.evaluate(away, 10)
    assert _who(page) == [[0, []], [3, [1, 3]]]  # 배운 패드는 첫 자리부터, 창에서 정한 패드는 하던 자리에서
    page.context.close()


def test_turn_follow_turns_itself_on_only_when_two_pads_have_been_here(browser, base):
    """둘이 나눠 맡은 다음 날 패드 하나만 붙이면 켜지지 않음. 놀다가 하나가 빠진 동안은 계속 켜 두어 혼자 모든 자리를 함."""
    page, sit = _couch(browser, base)
    sit()
    page.evaluate("getPads().forEach((g, i) => setOwnSeats(gpKey(g), [i, i + 2], true))")
    _sit(page, (0,), 4, True)
    assert _turns(page, (1, 2)) == [[], []] and not page.evaluate("isTurnFollowOn()")
    page.evaluate("window.__plug(1)")
    assert _turns(page, (2,)) == [[[0, 2]]]
    page.evaluate("window.__unplug(1); window.__unplug(0); window.__plug(0)")  # 둘 다 잠깐 끊겼다가 하나만 돌아와도
    assert _turns(page, (1, 3)) == [[[0, 1]], [[0, 3]]]
    page.evaluate("() => { const now = Date.now; window.__unplug(0); Date.now = () => now() + 6e5; window.__plug(0); }")  # 모두 빠지고 10분: 새로고침과 같음
    assert not page.evaluate("isTurnFollowOn()")
    page.context.close()


def test_keyboard_or_touch_sits_down_when_it_is_first_used(browser, base):
    """화면만 켜 둔 동안은 차지하지 않으므로, 쓰기 시작할 때 다른 기기가 앉아 있으면 빈 자리로 감. 서버에는 다음 상태 메시지를 기다리지 않고 알림."""
    page, sit = _couch(browser, base, pads=(), extra="localStorage.setItem('seat:default', '1');")
    press = "() => { for (const f of ['add', 'delete']) { keyboardInput.buttons[f]('A'); flushInput(); } return [getSourceSlot(KBD_TOUCH_KEY), lastSentSeatJson]; }"
    toast = "document.getElementById('slotToast').textContent"
    for taken, seat, said in (((), 1, ""), ((1,), 0, "1P 조작 중"), ((0, 1, 2, 3), 1, "")):  # 다 찼으면 같이 씀. 비켜 간 자리는 기억하지 않음
        sit(again=True)
        page.evaluate(STATUS, _slots(*taken))
        assert page.evaluate("lastSentSeatJson") == "[]"
        assert page.evaluate(press) == [seat, f"[{seat}]"] and page.evaluate(toast) == said
        page.evaluate(STATUS, _slots(seat))  # 쓰는 도중에 누가 앉아도 안 옮김
        assert page.evaluate(press) == [seat, f"[{seat}]"]
    sit(again=True)
    page.evaluate("setSourceSlot(KBD_TOUCH_KEY, 1)")
    page.evaluate(STATUS, _slots(1))  # 직접 고른 자리는 같이 씀
    assert page.evaluate(press) == [1, "[1]"]
    page.evaluate("localStorage.removeItem('slot:' + KBD_TOUCH_KEY)")
    _sit(page, (0,), 4, True)  # 이 기기의 패드가 앉은 자리도 그대로
    page.evaluate(STATUS, {"slots": [SLOT, {**SLOT, "claimed": {"claimers": 2, "you": True}}], "state": "connected"})
    assert page.evaluate(press) == [1, "[1]"]
    sit(again=True)
    page.evaluate(STATUS, {**_slots(1), "role": "seat", "own": 1})  # 자리 링크는 자기 자리뿐
    assert page.evaluate(press)[0] == 1 and page.evaluate(toast) == ""
    page.context.close()


def test_keyboard_or_touch_starts_on_a_seat_the_switch_has(browser, base):
    """처음 쓸 때 스위치에 붙어 있는 빈 자리로. 직접 고른 자리와, 쓰던 자리가 잠깐 끊긴 것이면 그대로."""
    page, sit = _couch(browser, base, pads=())
    press = "() => { for (const f of ['add', 'delete']) { keyboardInput.buttons[f]('A'); flushInput(); } return getSourceSlot(KBD_TOUCH_KEY); }"
    fresh = "localStorage.clear(); localStorage.setItem('slot:other pad', '0')"  # 자리 고르기 창이 뜨지 않게

    def start(st, setup="0"):
        page.evaluate(fresh)
        page.evaluate(setup)
        page.reload()
        page.click("#start")
        page.wait_for_timeout(100)
        page.evaluate(STATUS, st)
        return page.evaluate(press)

    assert start(_slots(off=(0, 1))) == 2 and page.evaluate("slotToast.textContent") == "3P 조작 중"
    assert start(_slots()) == 0
    page.evaluate("lastActiveSource = null")  # 그사이 패드를 씀
    page.evaluate(STATUS, _slots(off=(0,)))
    assert page.evaluate(press) == 0  # 쓰던 1P 가 잠깐 끊김
    assert start(_slots(0, off=(1,))) == 2  # 1P 에 다른 기기: 안 붙어 있는 2P 를 지나침
    assert start(_slots(0, off=(1, 2, 3))) == 1 and start(_slots(off=range(4))) == 0  # 붙어 있는 빈 자리가 없으면 앞자리부터
    assert page.evaluate("sourceSlots.size") == 0  # 옮기지 않았으면 직접 고른 자리로 치지 않음
    assert start(_slots(off=(1,)), "localStorage.setItem('seat:default', '1')") == 1  # 첫 접속 창에서 고른 자리
    assert start(_slots(off=(1,)), "localStorage.setItem('slot:' + KBD_TOUCH_KEY, '1')") == 1
    page.context.close()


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
