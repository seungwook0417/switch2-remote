"""설정 창의 묶음 배치: 첫 화면 → 묶음 → 하위 화면, 옛 설정 창의 조작이 모두 남아 있는지, 역할 · 언어 · 화면 크기별 모양 (가짜 게임패드 · 가짜 전송로)."""
import json
import re

import pytest

from test_web import DIAG_OK, FAKE_NET, INIT, STATUS, WEB, base, browser  # noqa: F401 (base · browser 는 픽스처)
from test_web_fail_reason import KICKED, REFUSED, SILENT, SLOT, UP
from test_web_seats import FAKE_PADS, _seat_of_press

PAD = "DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)"
RAW = "(m) => ws.onmessage({ data: JSON.stringify(m) })"  # Moonlight 응답은 상태 없이 옴
LINKS = [{"k": "w" * 18 + "AAAA", "role": "watch"}, {"k": "s" * 18 + "BBBB", "role": "seat", "slot": 2}]
CLIENTS = [{"id": "3194099194728284253", "ip": None}, {"id": "5494086340665792620", "ip": "192.0.2.7"}]
REQ = {"secret": "8C0C74A1BC4C86F2", "ip": "192.0.2.9"}
FOUR = [UP, UP, SILENT, UP]  # 3P 만 끊김
ROLES = {"admin4": {}, "admin1": {"slots": [SILENT], "full": False}, "seat": {"role": "seat", "full": False}, "watch": {"role": "watch", "full": False}}
# 글꼴 폭은 PC 마다 달라(리눅스 기본 글꼴은 폰보다 13% 넓음) 고정함: 폰 글꼴과 폭이 비슷한 Arial, 훨씬 넓은 Verdana 와 리눅스의 같은 폭 글꼴
NORMAL, WIDE = "Arial, 'Liberation Sans'", "Verdana, 'DejaVu Sans'"
SEEN = "(sel) => [...document.querySelectorAll(sel)].filter((e) => e.checkVisibility()).map((e) => e.dataset.page || e.id)"


def _settings(browser, base, size=(360, 800), lang="ko-KR", slots=FOUR, role="admin", full=True, extra="", font=NORMAL):
    """패드 2개를 꽂고 설정 첫 화면을 연 페이지. full: 링크 공유(토큰)와 Moonlight 를 켠 서버."""
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, locale=lang)
    ctx.add_init_script(INIT + FAKE_NET + FAKE_PADS + "try { localStorage.getItem('seat:default') ?? localStorage.setItem('seat:default', '0'); } catch {}" + extra)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.route("**/diag*", lambda r: r.fulfill(json=DIAG_OK))
    page.goto(base)
    page.add_style_tag(content=f"* {{ font-family: {font}, sans-serif !important; }}")
    page.click("#start")
    page.wait_for_timeout(100)
    page.st = {"slots": slots, "state": slots[0]["state"], "role": role, "own": 1 if role == "seat" else 0, "wake": {"reg": False, "scan": False, "asleep": False},
               **({"links": LINKS, "moonlight": True} if full else {})}
    for _ in range(2):  # 서버는 매초 보냄
        page.evaluate(STATUS, page.st)
    for i in (0, 1):
        page.evaluate("(i) => window.__plug(i)", i)
    page.wait_for_timeout(100)
    _open_settings(page)
    return ctx, page


def _open_settings(page):
    page.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
    page.evaluate(STATUS, page.st)
    page.evaluate("settingsBtn.click()")
    if page.st.get("moonlight"):
        page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ], "clients": CLIENTS}})


def _go(page, path):
    """줄(data-page)을 누르고, 접힌 칸(details)은 폄."""
    for step in path.split():
        if step.startswith("page"):
            page.click(f'#settingsDlg [data-page="{step}"]')
        else:
            page.click(f"{step}:not([open]) > summary")


def _sent(page):
    """조작이 보낸 것. 늘 오가는 것(입력 · 시각 재기 · 자리 차지 · 목록 물음)은 뺌."""
    return [m for via, d in page.evaluate("window.__sent") if via == "ws" and not {"b", "m", "ping", "net", "seat"} & (m := json.loads(d)).keys() and m != {"ml": "list"}]


REST = ["L", "R", "ZL", "ZR", "MINUS", "PLUS", "LS", "RS", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "HOME", "CAPTURE"]
# 옛 설정 창(메뉴 11개)에 있던 조작: 가는 길, {누를 것: 고르거나 넣을 값 · 누를 키}, 결과.
# 결과는 옛 창에서 같은 조작을 했을 때와 같음 — dict: 서버로 보낸 것, 짝: 이 기기에 저장한 것(키 이름을 바꾸면 쓰던 설정이 사라짐), 글자: 나타나는 것
OPS = [
    ("", {"#qualitySel": "720p60"}, {"quality": "720p60"}),
    ("", {"#autoqOpt": None}, {"autoq": "off"}),
    ("", {"#videoOffOpt": None}, ("videoOff", "1")),
    ("", {"#reconnectBtn": None}, {"reconnect": True, "s": 2}),
    ("pageSeats", {"#padSeatBtn": None}, "#padSeatDlg"),
    ("pageSeats", {"#settingsSeatHelpBtn": None}, "#seatHelpDlg"),
    ("pageSeats", {"#turnFollowOpt": None}, ("turnFollow", "1")),
    ("pageSeats", {"#wakeRegBtn": None}, {"wake_reg": True}),
    ("pageSeats", {"#wakeHelpBtn": None}, "#wakeHelpDlg"),
    ("pageSeats", {"#seatLines li:nth-child(3) button": None}, {"reconnect": True, "s": 2}),
    ("pageSeats #slotTypes", {"[data-slot-mode='1']": "joycon_l", "#modeOk": None}, {"mode": "joycon_l", "s": 1}),
    ("pageSeats", {"[data-slot-mode='1'] + button": None, "#modeOk": None}, {"pair": True, "s": 1}),
    ("pageControls", {"#tpLayoutBtn": None, "#tpScaleOpt": "ArrowRight"}, ("tpScale", "101")),
    ("pageControls", {"#tpLayoutBtn": None, "#tpOpacityOpt": "ArrowRight"}, ("tpOpacity", "61")),
    ("pageControls", {"#tpLayoutBtn": None, "#tpLayoutBack": None}, "#swapAbOpt"),
    ("pageControls", {"#deadzoneBtn": None, "#deadzoneOpt": "ArrowRight"}, ("deadzone", "9")),
    ("pageControls", {"#deadzoneBtn": None, "#deadzoneBack": None}, "#swapAbOpt"),
    ("pageControls", {"#swapAbOpt": None}, ("swapAB", "1")),
    ("pageControls pageRemap", {"[data-remap=X]": None, "[data-remap=X][aria-pressed=true]": "KeyJ"}, ("remap:kbd", '{"Y":"KeyI","X":"KeyJ"}')),
    ("pageControls pageRemap", {"#remapReset": None}, ("remap:kbd", None)),
    ("pageControls pageMotion", {"#motionOpt": None}, "#motionZeroBtn"),
    ("pageControls pageMotion", {"#motionZeroBtn": None}, "#motionStatus"),
    ("pageControls pageMotion", {"#motionHelpBtn": None}, "#motionHelpDlg"),
    ("pageControls pageKeyboard", {"#kbdOpt": None}, ("keyboard", "0")),
    ("pageControls pageKeyboard", {"#kbdMapSummary": None}, "#kbdFig"),
    ("pageVideo", {"#jbufSel": "40"}, ("jbuf", "40")),
    ("pageVideo", {"#lowlatOpt": None}, {"lowlat": "off"}),
    ("pageVideo", {"#avUnsyncOpt": None}, ("avUnsync", "0")),  # 이름을 "소리와 화면 맞추기" 로 뒤집어도 저장된 값의 뜻은 그대로: 0 = 맞춤
    ("pageVideo", {"#sharpenOpt": None}, ("sharpen", "1")),
    ("pageVideo", {"#sharpenAmt": "ArrowRight"}, ("sharpenAmt", "55")),
    ("pageVideo", {"#autoFullscreenOpt": None}, ("autoFullscreen", "1")),
    ("pageVideo", {"#rumbleVisOpt": None}, ("rumbleVisual", "1")),
    ("pageVideo", {"#statsOpt": None}, ("stats", "1")),
    ("pageShare", {"#linkKindSel": "2", "#linkTtlSel": "86400", "#linkAddBtn": None}, {"link_add": 2, "ttl": 86400}),
    ("pageShare", {"#linkList li:nth-child(2) [data-link-act=copy]": None}, "#linkText"),
    ("pageShare", {"#linkList li:nth-child(1) [data-link-act=del]": None, "#modeOk": None}, {"link_del": LINKS[0]["k"]}),
    ("pageShare", {"#mlPin0": "4821"}, {"ml": "pair", "secret": REQ["secret"], "pin": "4821"}),
    ("pageShare", {"#mlList li:nth-child(2) button": None, "#modeOk": None}, {"ml": "unpair", "id": CLIENTS[1]["id"]}),
    ("pageShare pageMlMap", {"#mlPadSel": "1", "#mlMapSwap": None}, {"mlmap": ["A", "B", "X", "Y", *REST], "n": 1}),
    ("pageShare pageMlMap", {"#mlMap_L": "5"}, {"mlmap": ["B", "A", "Y", "X", "R", "L", *REST[2:]], "n": 1}),
    ("pageShare pageMlMap", {"#mlMapReset": None}, {"mlmap": None, "n": 1}),
    ("pageDiag", {"#diagCopyBtn": None}, "#diagText"),
    ("pageDiag", {"#diagBundleBtn": None}, "#diagBundleMsg"),
    ("", {"#langSel": "en"}, ("lang", "en")),
    ("pageControls", {"#tpLayoutBtn": None, "#tpEditBtn": None}, "#tpEditBar"),
]
NO_CLIPBOARD = "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async () => { throw new Error('막힘'); } } });"
SENSOR = "DeviceMotionEvent.requestPermission = async () => 'granted';"


OLD_IDS = """qualitySel autoqOpt statsOpt videoOffOpt reconnectBtn settingsSeatHelpBtn turnFollowOpt mode pairBtn wakeRegBtn wakeHelpBtn
  swapAbOpt deadzoneBtn deadzoneBack deadzoneOpt motionOpt motionZeroBtn padMotionBtn padMotionOffBtn motionHelpBtn tpLayoutBtn tpLayoutBack tpScaleOpt tpOpacityOpt tpEditBtn
  kbdOpt kbdMapSummary remapReset jbufSel lowlatOpt avUnsyncOpt autoFullscreenOpt rumbleVisOpt sharpenOpt sharpenAmt langSel linkText linkKindSel linkTtlSel linkAddBtn
  mlPadSel mlMapSwap mlMapReset diagCopyBtn diagText diagBundleBtn""".split()


def test_every_old_control_still_does_the_same(browser, base):
    """옛 창의 조작이 모두 새 창 어딘가에서 눌리고, 보내는 명령 · 저장하는 값 · 여는 창이 그대로."""
    left = [i for i in OLD_IDS if f"'#{i}'" not in str(OPS)]
    assert left == ["mode", "pairBtn", "padMotionBtn", "padMotionOffBtn"]  # 자리 1개는 아래 시험이, 패드 자이로는 test_web_padmotion 이 누름
    ctx, page = _settings(browser, base, extra=NO_CLIPBOARD + SENSOR)
    page.set_default_timeout(3000)
    for path, steps, want in OPS:
        _open_settings(page)
        _go(page, path)
        page.evaluate("window.__sent.length = 0")
        for sel, val in steps.items():
            el = page.locator(sel)
            kind = el.evaluate("(e) => e.type ?? e.tagName")
            if val is None:
                el.click()
            elif kind == "select-one":
                el.select_option(val)
            elif kind == "text":
                el.fill(val)
                el.press("Enter")
            else:
                el.press(val)
        where = f"{path or '첫 화면'}: {list(steps)}"
        if isinstance(want, str):
            page.locator(want).wait_for()
        elif isinstance(want, tuple):
            page.wait_for_timeout(30)
            assert page.evaluate("(k) => localStorage.getItem(k)", want[0]) == want[1], where
        else:
            for _ in range(20):  # 확인 창을 거치는 것은 창이 닫힌 뒤에 보냄
                if _sent(page):
                    break
                page.wait_for_timeout(50)
            assert _sent(page) == [want], where
    assert page.errors == []
    ctx.close()


def test_one_seat_install_has_one_plain_page(browser, base):
    """자리가 1개면 자리 이야기 없이 스위치 연결 한 단: 상태 · 다시 연결 → 종류 → 다시 페어링 → 깨우기."""
    ctx, page = _settings(browser, base, **ROLES["admin1"])
    assert page.evaluate(SEEN, "#settingsHome :is(select, input, button)") == [
        "qualitySel", "autoqOpt", "videoOffOpt", "reconnectBtn", "pageSeats", "pageControls", "pageVideo", "pageDiag", "langSel"]
    assert page.inner_text('[data-page="pageSeats"]').split("\n") == ["스위치 연결", "끊김"] and page.inner_text("#reconnectBtn") == "지금 다시 연결"
    for steps, want in (({"#reconnectBtn": None}, {"reconnect": True}), ({'[data-page="pageSeats"]': None, "#seatLines button": None}, {"reconnect": True}),
                        ({'[data-page="pageSeats"]': None, "#mode": "joycon_r", "#modeOk": None}, {"mode": "joycon_r"}),
                        ({'[data-page="pageSeats"]': None, "#pairBtn": None, "#modeOk": None}, {"pair": True})):
        _open_settings(page)
        page.evaluate("window.__sent.length = 0")
        for sel, val in steps.items():
            page.select_option(sel, val) if val else page.click(sel)
        page.wait_for_timeout(100)
        assert _sent(page) == [want], steps
    _open_settings(page)
    _go(page, "pageSeats")
    assert page.inner_text("#settingsTitle") == "스위치 연결"
    assert page.evaluate(SEEN, "#pageSeats :is(select, input, button, summary)") == ["", "mode", "pairBtn", "wakeRegBtn", "wakeHelpBtn"]
    assert page.evaluate(SEEN, "#padCol, .slot-subhead, .slot-tag, #slotTypes") == []
    page.evaluate(STATUS, {**page.st, "slots": [{**SLOT, "pairing": True}]})
    assert page.get_attribute("#seatLines button", "aria-label") == "페어링 취소"  # 글자는 "취소" 뿐이라 이름에 무엇인지 넣음
    page.evaluate(STATUS, {**page.st, "slots": [REFUSED]})
    assert page.evaluate(SEEN, "#pageSeats button") == ["", "pairBtn", "wakeRegBtn", "wakeHelpBtn"] and page.errors == []  # 거절: 다시 연결, 그 아래 다시 페어링
    assert page.inner_text("#seatLines button") == "다시 연결" and page.text_content("#seatsSum") == "연결 거절"
    ctx.close()


@pytest.mark.parametrize("slots, sel", [(FOUR, "[data-slot-mode='1']"), ([UP], "#mode")], ids=["four seats", "one seat"])
def test_settings_stay_open_after_changing_the_controller_type(browser, base, slots, sel):
    """종류를 바꿔도 보던 화면 그대로: 이어서 다른 자리도 바꿀 수 있고, 그 자리가 페어링 대기로 바뀌는 것이 보임."""
    ctx, page = _settings(browser, base, slots=slots)
    many = len(slots) > 1
    _go(page, "pageSeats #slotTypes" if many else "pageSeats")
    page.evaluate("window.__sent.length = 0")
    page.focus(sel)
    page.select_option(sel, "joycon_l")
    page.click("#modeOk")
    page.wait_for_function("pendingAction === null")  # 창이 닫힌 뒤에 보냄
    assert _sent(page) == [{"mode": "joycon_l", **({"s": 1} if many else {})}]
    seen = [page.evaluate(SEEN, "#pageSeats button")]
    assert page.evaluate("settingsDlg.open") and page.is_visible(sel) and page.evaluate("(sel) => document.activeElement === document.querySelector(sel)", sel)
    if many:
        page.focus("[data-slot-mode='2']")  # 이어서 3P 로: 서버가 2P 를 바꾸기 전의 상태가 와도 고른 종류가 되돌아가 보이지 않음
    page.evaluate(STATUS, page.st)
    assert page.input_value(sel) == "joycon_l" and page.evaluate(SEEN, "#pageSeats button") == seen[0]
    wait = {**UP, "state": "connecting", "mode": "joycon_l", "pairing": True}
    page.evaluate(STATUS, {**page.st, "slots": [slots[0], wait, *slots[2:]] if many else [wait], "mode": slots[0]["mode"] if many else "joycon_l"})
    assert page.input_value(sel) == "joycon_l" and page.locator("#seatLines .slot-badge").nth(int(many)).inner_text() == "페어링 대기"
    page.evaluate(STATUS, page.st)  # 다른 기기에서 다시 Pro 로
    if many:
        assert page.input_value(sel) == "pro"
        page.select_option(sel, "joycon_r")
        page.click("#modeDlg [value=cancel]")  # 취소해도 그대로
        page.wait_for_function("pendingAction === null")
        assert page.input_value(sel) == "pro" and page.evaluate("settingsDlg.open")
    assert page.errors == []
    ctx.close()


@pytest.mark.parametrize("slots, sel", [(FOUR, "[data-slot-mode='1']"), ([UP], "#mode")], ids=["four seats", "one seat"])
def test_a_type_change_lost_with_the_connection_shows_the_real_type(browser, base, slots, sel):
    """종류를 바꾸라는 말이 끊긴 연결에서 사라졌으면, 다시 연결된 뒤 서버의 종류로 보임(고른 칸에 초점이 남아 있어도). 닿았으면 고른 종류 그대로."""
    ctx, page = _settings(browser, base, slots=slots)
    _go(page, "pageSeats #slotTypes" if len(slots) > 1 else "pageSeats")
    same, changed = ({**page.st, "mode": m, "slots": [{**s, "mode": m} if i == len(slots) // 4 else s for i, s in enumerate(slots)]} for m in ("pro", "joycon_l"))
    if len(slots) > 1:  # 끊기지 않았으면 고르는 중인 칸은 그사이 온 상태로 덮지 않음
        page.focus(sel)
        page.evaluate(STATUS, changed)
        assert page.input_value(sel) == "pro"
    for st, shown in ((same, "pro"), (changed, "joycon_l")):
        page.evaluate(STATUS, same)
        page.focus(sel)
        page.select_option(sel, "joycon_l")
        page.click("#modeOk")
        page.wait_for_function("pendingAction === null")
        page.evaluate(STATUS, same)  # 아직 바꾸기 전의 상태
        assert page.input_value(sel) == "joycon_l"
        n = page.evaluate("window.__wsCount")
        page.evaluate("ws.onclose()")
        page.wait_for_function("(n) => window.__wsCount > n", arg=n)
        page.evaluate(STATUS, st)
        assert page.input_value(sel) == shown and page.evaluate("(sel) => document.activeElement === document.querySelector(sel)", sel)
    assert page.errors == []
    ctx.close()


def test_lost_seats_show_on_the_first_screen(browser, base):
    """끊긴 자리: 첫 화면에서 글자로 보이고, 연결이 거절된 자리까지 한 번에 다시 연결. 페어링 중 · 기다리는 중 · USB 자리는 세지 않음."""
    ctx, page = _settings(browser, base)
    other = {**SILENT, "fail": {"why": "other", "errno": "EHOSTUNREACH"}}
    pairing, waiting, usb = {**SLOT, "pairing": True}, SLOT, {**SLOT, "state": "disconnected", "mode": "usb"}
    for slots, text, button in (([UP, UP, SILENT, UP], "3P 끊김", "3P 다시 연결"), ([UP, SILENT, other, UP], "자리 2개 끊김", "끊긴 자리 2개 다시 연결"),
                                ([UP, UP, REFUSED, UP], "3P 연결 거절", "3P 다시 연결"), ([UP, REFUSED, SILENT, UP], "자리 2개 끊김", "끊긴 자리 2개 다시 연결"),
                                ([UP, pairing, waiting, usb], "페어링 · 깨우기", None), ([UP, UP, UP, UP], "페어링 · 깨우기", None),
                                ([UP, UP, {**SLOT, "state": "reconnecting"}, UP], "페어링 · 깨우기", None)):  # 처음 부르는 중: 아직 끊김이 아님
        page.evaluate(STATUS, {**page.st, "slots": slots})
        assert page.inner_text("#seatsSum") == text
        assert (page.inner_text("#reconnectBtn") if page.is_visible("#reconnectBtn") else None) == button, text
    seen = []
    for now in ({**SLOT, "state": "crashed"}, {**SLOT, "state": "initializing"}, {**SLOT, "state": "reconnecting"}, SILENT, {**pairing, "state": "initializing"}, UP, {**SLOT, "state": "initializing"}):
        page.evaluate(STATUS, {**page.st, "slots": [UP, UP, now, UP]})
        seen.append(page.is_visible("#reconnectBtn"))
    assert seen == [True, True, True, True, False, False, False]  # 끊긴 자리를 서버가 다시 만드는 동안 깜빡이지 않음. 다시 페어링을 누른 뒤에는 바로 빠짐
    page.st["slots"] = [UP, SILENT, other, UP]
    _open_settings(page)
    page.evaluate("window.__sent.length = 0")
    page.click("#reconnectBtn")
    assert _sent(page) == [{"reconnect": True, "s": 1}, {"reconnect": True, "s": 2}] and not page.evaluate("settingsDlg.open")

    page.st["slots"] = [REFUSED, pairing, UP, usb]  # 줄마다 고치는 버튼 하나, 고칠 것이 없는 줄에는 없음
    _open_settings(page)
    _go(page, "pageSeats")
    rows = "[...seatLines.children].map((li) => [li.innerText.split(/\\s*\\n\\s*/).join(' '), li.querySelector('button').checkVisibility() && li.querySelector('button').ariaLabel])"
    assert page.evaluate(rows)[:3] == [["1P Pro 연결 거절 다시 연결", "1P 다시 연결"], ["2P Pro 페어링 대기 취소", "2P 페어링 취소"], ["3P Pro 연결됨", False]]
    assert not page.is_visible("#seatLines li:nth-child(4) button")
    for i, want in ((1, {"reconnect": True, "s": 0}), (2, {"pair": False, "s": 1})):
        _open_settings(page)
        _go(page, "pageSeats")
        page.evaluate("window.__sent.length = 0")
        page.click(f"#seatLines li:nth-child({i}) button")
        assert _sent(page) == [want]
    assert page.errors == []
    ctx.close()


@pytest.mark.parametrize("lang, row", [("ko-KR", "스위치에서는 {}번"), ("en-US", "Player {} on the Switch")])
def test_seat_rows_show_the_number_the_switch_gave(browser, base, lang, row):
    """스위치가 준 번호는 자리 번호와 다른 줄에만, 하나라도 다르면 목록 아래에 맞추는 법도. 자리가 1개면 번호를 쓰지 않으므로 없음."""
    ctx, page = _settings(browser, base, lang=lang)
    _go(page, "pageSeats")
    look = "[[...document.querySelectorAll('.slot-game')].map((e) => (e.checkVisibility() ? e.innerText : '')), numberHint.checkVisibility()]"
    for given, shown in (((4, 2, None, 1), (4, 0, 0, 1)), ((1, 2, 3, 4), (0, 0, 0, 0)), ((1, 3, None, None), (0, 3, 0, 0)), ((2,), (0,))):
        page.evaluate(STATUS, {**page.st, "slots": [{**UP, **({"player": n} if n else {})} for n in given]})
        assert page.evaluate(look) == [[row.format(n) if n else "" for n in shown], any(shown)], given
    assert page.errors == []
    ctx.close()


def test_a_seat_the_game_does_not_take(browser, base):
    """게임이 받지 않는 자리는 다시 이어도 그대로라 끊김으로 세지 않음. 이 기기가 쓰는 자리면 첫 화면에 알리고, 안에서 고치는 법을 보임."""
    held = {**KICKED, "state": "initializing"}  # 서버는 다음에 다시 이을 때(최대 5분 뒤)까지 이 상태로 보냄
    look = "[seatsSum.innerText, seatsSum.classList.contains('bad'), reconnectBtn.checkVisibility() && reconnectBtn.innerText, !kickedHint.hidden]"
    ctx, page = _settings(browser, base)  # 이 기기의 패드 2개: 1P · 2P
    for slots, want in (([UP, UP, held, KICKED], ["페어링 · 깨우기", False, False, False]), ([UP, SILENT, held, KICKED], ["2P 끊김", True, "2P 다시 연결", False]),
                        ([UP, held, UP, UP], ["2P · 게임이 받지 않음", True, False, True]), ([held, KICKED, SILENT, UP], ["자리 2개 받지 않음", True, "3P 다시 연결", True])):
        page.evaluate(STATUS, {**page.st, "slots": slots})
        assert page.evaluate(look) == want
    _go(page, "pageSeats")
    top, hint, fold = (page.locator(sel).bounding_box()["y"] for sel in ("#seatLines", "#kickedHint", "#slotTypes"))
    assert top < hint < fold and "조이콘 R" in page.inner_text("#kickedHint")
    page.evaluate("window.__sent.length = 0")
    page.click("#seatLines li:nth-child(1) button")  # 다음 차례를 기다리지 않고 지금 이을 수 있음
    assert _sent(page) == [{"reconnect": True, "s": 0}]
    for i in (0, 1):
        page.evaluate("(i) => window.__unplug(i)", i)
    page.st["slots"] = [held, held, UP, UP]
    _open_settings(page)
    assert page.evaluate(look) == ["페어링 · 깨우기", False, False, False]  # 화면만 켜 둔 기기: 쓰는 자리가 없음
    page.evaluate("tpToggle.click()")
    _open_settings(page)
    assert page.evaluate(look) == ["1P · 게임이 받지 않음", True, False, True]  # 패드 없이 화면 컨트롤러로 하는 기기: 기본 자리 하나
    page.select_option("#langSel", "en")
    assert page.inner_text("#seatsSum") == "1P not accepted"
    page.st["slots"] = [held]  # 자리가 1개인 설치: 늘 이 기기의 자리
    _open_settings(page)
    assert page.evaluate(look) == ["not accepted", True, False, True] and page.errors == []
    ctx.close()


def test_the_same_status_leaves_the_buttons_alone(browser, base):
    """서버는 바뀐 것이 없어도 매초 상태를 보냄. 누르는 동안 버튼의 글자가 다시 쓰이면 사파리는 그 눌림을 버리므로, 같은 상태로는 버튼 안을 다시 쓰지 않음."""
    ctx, page = _settings(browser, base)
    page.wait_for_function("diagSum.textContent !== ''")

    def again():
        page.evaluate(STATUS, page.st)
        page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ], "clients": CLIENTS}})
    again()
    page.evaluate("""() => { window.__again = []; new MutationObserver((list) => list.forEach(({ target }) => { const b = (target.closest ? target : target.parentElement)?.closest('button, summary, select, label, a');
      if (b) __again.push(b.id || b.dataset.page || b.textContent.trim()); })).observe(settingsDlg, { subtree: true, childList: true, characterData: true }); }""")
    again()
    assert page.is_visible("#reconnectBtn") and page.inner_text("#shareSum") == "PIN 대기"
    assert page.evaluate("window.__again") == []
    page.evaluate(STATUS, {**page.st, "slots": [UP] * 4})
    page.wait_for_function("window.__again.includes('pageSeats')")  # 바뀌면 다시 씀
    ctx.close()


def test_focus_stays_when_the_reconnect_button_goes_away(browser, base):
    """서버가 먼저 다시 이으면 다시 연결 버튼이 사라짐: 거기 있던 초점은 창의 머리줄로 감 (키보드 · 화면 읽기)."""
    ctx, page = _settings(browser, base)
    for path, button, want in (("", "#reconnectBtn", "settingsClose"), ("pageSeats", "#seatLines li:nth-child(3) button", "settingsBack")):
        page.evaluate(STATUS, page.st)
        _go(page, path)
        page.focus(button)
        page.evaluate(STATUS, {**page.st, "slots": [UP] * 4})
        assert not page.is_visible(button) and page.evaluate("document.activeElement.id") == want, path
    assert page.errors == []
    ctx.close()


def test_pads_and_seats_fit_and_the_pressed_pad_lights_up(browser, base):
    """폰 가로: 패드 줄 · 자리 4줄 · 끊긴 3P 의 버튼이 스크롤 없이 보임. 누른 패드의 줄이 밝아지고, 그 패드만 옮겨짐."""
    ctx, page = _settings(browser, base, size=(800, 360))
    _go(page, "pageSeats")
    shown = "(sel) => [...document.querySelectorAll(sel)].map((e) => e.getBoundingClientRect()).every((r) => r.height > 0 && r.top >= settingsClose.getBoundingClientRect().bottom && r.bottom <= settingsDlg.getBoundingClientRect().bottom)"
    assert page.evaluate(shown, "#slotSources .field, #seatLines li, #seatLines li:nth-child(3) button")
    names = page.evaluate("[...slotSources.children].map((f) => f.firstChild.textContent)")
    assert names == ["DualSense #1", "DualSense #2", "화면 컨트롤러 · 키보드"]
    lit = "[...slotSources.children].map((f) => f.classList.contains('live'))"
    assert _seat_of_press(page, 1) == 1
    page.wait_for_function(f"String({lit}) === 'false,true,false'")
    page.evaluate("setSourceSlot(gpKey(getPads()[1]), 2)")  # 2번 패드를 3P 로: 1번 패드는 그대로
    assert [_seat_of_press(page, i) for i in (1, 0)] == [2, 0]
    page.wait_for_function(f"String({lit}) === 'true,false,false'")
    page.wait_for_function(f"!String({lit}).includes('true')")  # 손을 떼고 조금 지나면 꺼짐
    page.evaluate("setSourceSlot(gpKey(getPads()[1]), 3)")
    page.evaluate(STATUS, page.st)
    assert page.evaluate(lit) == [False] * 3 and page.errors == []  # 줄을 새로 그려도 마지막에 누른 1번 줄이 다시 밝아지지 않음
    ctx.close()


FOCUS = "document.activeElement.dataset.page || document.activeElement.id"
OPEN = "[settingsDlg.open && (settingsDlg.querySelector('.page.on')?.id ?? '첫 화면'), %s]" % FOCUS


@pytest.mark.parametrize("safari", [False, True])
def test_back_escape_and_outside_tap_go_up_one_level(browser, base, safari):
    """뒤로 · Esc · 바깥 누르기는 한 단계씩만 올라가고, 초점은 들어갈 때 누른 줄로 돌아옴. safari: closedby 와 CloseWatcher 가 없는 브라우저."""
    ctx, page = _settings(browser, base, size=(360, 800), extra="delete HTMLDialogElement.prototype.closedBy; delete window.CloseWatcher;" if safari else "")
    if safari:
        page.evaluate("document.querySelectorAll('dialog[closedby]').forEach((d) => d.removeAttribute('closedby'))")
    ups = {"뒤로": lambda: page.click("#settingsBack"), "바깥": lambda: page.mouse.click(4, 4)}
    if not safari:  # CloseWatcher 가 없으면 이어 누른 Esc 를 Chromium 이 막게 두지 않음(Safari 에는 없는 제한)
        ups["Esc"] = lambda: page.keyboard.press("Escape")
    for name, up in ups.items():
        for group, sub in (("pageControls", "pageRemap"), ("pageShare", "pageMlMap")):
            _go(page, f"{group} {sub}")
            assert page.evaluate(OPEN) == [sub, "settingsBack"], name
            up()
            page.wait_for_timeout(50)
            assert page.evaluate(OPEN) == [group, sub], name
            up()
            page.wait_for_timeout(50)
            assert page.evaluate(OPEN) == ["첫 화면", group], name
    page.mouse.click(4, 4)
    page.wait_for_timeout(50)
    assert not page.evaluate("settingsDlg.open")
    _open_settings(page)
    _go(page, "pageControls pageRemap")
    page.click("#settingsClose")
    page.wait_for_function("!settingsDlg.open && !pageWatchers.length")  # 안쪽에서 바로 닫아도 게임 화면의 뒤로 · Esc 를 가로챌 것이 안 남음
    assert page.errors == []
    ctx.close()


def test_close_and_back_stay_on_screen_when_scrolled(browser, base):
    """폰 가로에서 긴 화면: 끝까지 내려도 닫기 · 뒤로가 보이고, 초점을 받은 칸과 방금 편 칸은 머리줄이나 창 끝에 가리지 않음."""
    ctx, page = _settings(browser, base, size=(800, 360))
    _go(page, "pageSeats")
    on_top = "(id) => { const b = document.getElementById(id), r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }"
    page.evaluate("settingsDlg.scrollTop = 9999")
    assert page.evaluate("settingsDlg.scrollTop") > 0 and page.evaluate(on_top, "settingsBack") and page.evaluate(on_top, "settingsClose")
    page.evaluate("settingsDlg.scrollTop = 0")
    page.click("#slotTypes summary")  # 창 맨 아래 줄을 펴면 내용이 보이는 곳으로 올라옴
    page.wait_for_function("(r => r.top > settingsClose.getBoundingClientRect().bottom && r.bottom < settingsDlg.getBoundingClientRect().bottom)(document.querySelector('[data-slot-mode]').getBoundingClientRect())")
    page.evaluate("settingsDlg.scrollTop += padSeatBtn.getBoundingClientRect().top - settingsDlg.getBoundingClientRect().top")
    page.focus("#padSeatBtn")  # 머리줄 뒤에 있던 칸도 초점을 받으면 그 아래로 내려옴
    assert page.evaluate("document.activeElement.getBoundingClientRect().top >= document.querySelector('#settingsDlg .dlg-head').getBoundingClientRect().bottom")
    ctx.close()


@pytest.mark.parametrize("size,font", [((800, 360), WIDE), ((882, 344), NORMAL), ((640, 360), NORMAL), ((360, 800), WIDE)])
def test_first_screen_needs_no_scroll(browser, base, size, font):
    """자리 4개 · 토큰 · Moonlight 를 켠 서버의 관리자, 3P 끊김(과 1P 를 게임이 받지 않음): 첫 화면이 스크롤 없이 다 보임. WIDE: 글꼴이 넓은 기기에서도."""
    for lang in ("ko-KR", "en-US"):
        ctx, page = _settings(browser, base, size, lang, font=font)
        page.wait_for_function("diagSum.textContent !== ''")  # 줄마다 상태 글자까지 채워진 뒤에 잼
        assert page.is_visible("#reconnectBtn") and page.inner_text("#shareSum") == {"ko-KR": "PIN 대기", "en-US": "PIN waiting"}[lang]
        for slots in (FOUR, [KICKED, UP, SILENT, UP]):
            page.evaluate(STATUS, {**page.st, "slots": slots})
            assert page.evaluate("[settingsDlg.scrollHeight - settingsDlg.clientHeight, settingsDlg.scrollWidth - settingsDlg.clientWidth]") == [0, 0], (lang, slots[0])
        ctx.close()


# 지금 화면에서 잘못된 곳: 창이나 칸이 넘침, 누르는 곳이 44px 보다 작음, 이름 · 상태가 잘림, 빈 상자
WRONG = """() => { const box = settingsDlg.getBoundingClientRect(), bad = [], seen = (sel) => [...settingsDlg.querySelectorAll(sel)].filter((e) => e.checkVisibility());
  if (settingsDlg.scrollWidth > settingsDlg.clientWidth || box.left < 0 || box.top < 0 || box.right > innerWidth || box.bottom > innerHeight) bad.push('창이 넘침');
  for (const e of seen('button, select, summary, .toggle-field, input:not([type=checkbox])')) { const r = e.getBoundingClientRect();
    if (Math.min(r.width, r.height) < 43.9 || r.left < box.left || r.right > box.right) bad.push(`크기 ${e.id || e.textContent.trim()} ${r.width}x${r.height}`); }
  for (const e of seen('.nav-row > span, h1, h2, button, summary, .slot-badge, .slot-tag, .slot-mode-txt')) if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') bad.push(`잘림 ${e.textContent.trim()}`);
  const pen = document.createElement('canvas').getContext('2d');
  for (const e of seen('select')) { const c = getComputedStyle(e); pen.font = c.font;  // 16: 화살표
    if (pen.measureText(e.selectedOptions[0].text).width > e.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) - 16) bad.push(`잘림 ${e.selectedOptions[0].text}`); }
  for (const e of seen('fieldset, .col, details, .nav-list')) if (![...e.querySelectorAll('button, select, input, li')].some((c) => c.checkVisibility())) bad.push(`빈 상자 ${e.id || e.className}`);
  return bad; }"""


@pytest.mark.parametrize("size", [(360, 800), (640, 360)])
@pytest.mark.parametrize("who", ROLES)
def test_every_page_fits_for_every_role(browser, base, who, size):
    """관리자(자리 4개 · 1개), 자리 링크, 관전 × 한국어 · 영어: 모든 화면에서 넘침 · 작은 버튼 · 잘린 글자 · 빈 상자가 없음."""
    want = {"admin4": "pageSeats pageControls pageRemap pageMotion pageKeyboard pageVideo pageShare pageMlMap pageDiag", "admin1": "pageSeats pageControls pageRemap pageMotion pageKeyboard pageVideo pageDiag",
            "seat": "pageControls pageRemap pageMotion pageKeyboard pageVideo", "watch": "pageVideo"}[who].split()
    for lang in ("ko-KR", "en-US"):
        ctx, page = _settings(browser, base, size, lang, **ROLES[who])
        page.wait_for_function("diagSum.textContent !== ''")
        wrong, been = {"첫 화면": page.evaluate(WRONG)}, []

        def visit(rows):
            for name in rows:
                page.click(f'#settingsDlg [data-page="{name}"]')
                page.evaluate("settingsDlg.querySelectorAll('.page.on details').forEach((d) => { d.open = true; })")
                been.append(name)
                wrong[name] = page.evaluate(WRONG)
                visit(page.evaluate(SEEN, ".page.on [data-page]"))
                page.click("#settingsBack")
        visit(page.evaluate(SEEN, "#settingsHome [data-page]"))
        assert been == want and {k: v for k, v in wrong.items() if v} == {}, lang
        if who == "watch":  # 진동이 없는 기기에서는 관전 화면에도 테두리가 뜨므로 끌 곳이 있어야 함
            page.click('[data-page="pageVideo"]')
            page.click("#rumbleVisOpt")
            assert page.evaluate("localStorage.getItem('rumbleVisual')") in ("0", "1")
        assert page.errors == []
        ctx.close()


def test_tab_order_follows_the_layout(browser, base):
    """넓은 화면의 두 단에서도 Tab 은 왼쪽 단 위에서 아래로, 그다음 오른쪽 단."""
    ctx, page = _settings(browser, base, size=(1180, 820))

    def tabs(n):
        out = []
        for _ in range(n):
            page.keyboard.press("Tab")
            out.append(page.evaluate(FOCUS))
        return out
    page.focus("#settingsClose")
    assert tabs(9) == ["qualitySel", "autoqOpt", "videoOffOpt", "reconnectBtn", "pageSeats", "pageControls", "pageVideo", "pageShare", "pageDiag"]
    _go(page, "pageControls")
    assert tabs(7) == ["settingsClose", "tpLayoutBtn", "pageRemap", "pageMotion", "pageKeyboard", "swapAbOpt", "deadzoneBtn"]
    page.click("#settingsBack")
    _go(page, "pageVideo")
    assert tabs(8) == ["settingsClose", "jbufSel", "lowlatOpt", "avUnsyncOpt", "sharpenOpt", "autoFullscreenOpt", "rumbleVisOpt", "statsOpt"]
    ctx.close()


def test_moonlight_request_shows_without_opening_its_page(browser, base):
    """PIN 요청: 첫 화면 줄에 뜨고, 합친 화면 · 재지정 화면을 열어 둔 동안에도 계속 물어서 그 자리에 뜸."""
    ctx, page = _settings(browser, base)
    asked = "window.__sent.some(([, d]) => d === '{\"ml\":\"list\"}')"
    assert page.evaluate(asked) and page.inner_text("#shareSum") == "PIN 대기"
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [], "clients": CLIENTS}})
    assert page.text_content("#shareSum") == ""
    _go(page, "pageShare")
    assert page.inner_text("#settingsTitle") == "링크 공유 · Moonlight" and not page.is_visible("#mlPin0")
    for path in ("", "pageMlMap"):
        _go(page, path)
        page.evaluate("window.__sent.length = 0")
        page.wait_for_function(asked, timeout=4000)
    page.click("#settingsBack")
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ], "clients": CLIENTS}})
    assert page.is_visible("#mlPin0")
    ctx.close()


@pytest.mark.parametrize("lang, arrow", [("ko-KR", "설정 → "), ("en-US", "Settings → ")])
def test_paths_in_the_texts_match_the_menu(browser, base, lang, arrow):
    """화면 글자에 적힌 "설정 → ○○ → ○○" 를 그대로 따라가면 그 이름의 줄 · 칸 · 버튼이 있음 (자리 4개 · 1개)."""
    keys = sorted(set(re.findall(rf"^ +(\w+): .*{arrow}", (WEB / "i18n.js").read_text(encoding="utf-8"), re.M)))
    assert len(keys) >= 6
    # 지금 화면에서 이름이 이 글자로 시작하는(접힌 칸은 품은) 것. 다음 화면으로 가는 줄이면 그 화면 이름을 돌려줌
    step = """(seg) => { const low = seg.toLowerCase(), name = (e) => (e.matches('.nav-row, .toggle-field') ? e.firstElementChild : e).textContent.trim().toLowerCase();
      const hit = [...settingsDlg.querySelectorAll('.nav-row, .toggle-field, .action-btn, summary')].filter((e) => e.checkVisibility())
        .find((e) => (e.matches('summary') ? name(e).split(' · ') : [name(e)]).some((n) => low.startsWith(n)));
      return hit ? hit.dataset.page ?? '' : null; }"""
    for slots in (FOUR, [SILENT]):
        ctx, page = _settings(browser, base, lang=lang, slots=slots)
        for key in keys:
            text = page.evaluate("(k) => t(k, { page: seatsPageName() })", key)
            if len(slots) == 1 and key.startswith("seatHelp"):  # 자리 도움말은 자리가 2개 이상일 때만 열림
                continue
            for seg in text.split(arrow)[1].split(" → "):
                go = page.evaluate(step, seg)
                assert go is not None, f"{key}: '{seg}' 이(가) 화면에 없음"
                if go:
                    page.click(f'#settingsDlg [data-page="{go}"]')
            while page.is_visible("#settingsBack"):
                page.click("#settingsBack")
        ctx.close()
