"""관전 · 자리 링크 화면과 설정의 링크 공유 화면 (Playwright Chromium)."""
import json

from test_web import FAKE_NET, INIT, STATUS, _open, base, browser  # noqa: F401 (base · browser 는 픽스처)

SLOT = {"state": "connected", "mode": "pro", "users": 0, "pairing": False, "claimed": {"claimers": 0, "you": False}}
WAKE = {"reg": True, "scan": False, "asleep": True}
SHOWN = "(sel) => [...document.querySelectorAll(sel)].filter((e) => e.checkVisibility()).map((e) => e.id || e.dataset.page)"
ADMIN_ONLY = ["qualitySel", "autoqOpt", "reconnectBtn", "navLinks", "pageDiag"]
PLAY = ["videoOffOpt", "pageController", "pageMotion", "tpLayoutBtn", "pageKeyboard", "pageRemap"]
HOME = "#settingsHome :is(select, input, button)"


def _sent(page):
    return [json.loads(d) for _, d in page.evaluate("window.__sent")]


def test_watch_link_screen_hides_controls_and_sends_no_input(browser, base):
    """관전: 입력 · 자리 · 관리자 설정이 화면에 없고, 키를 눌러도 입력을 보내지 않음. 화면 컨트롤러도 뜨지 않음."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, locale="en-US")
    page.wait_for_timeout(300)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "watch", "wake": WAKE})
    page.wait_for_timeout(100)
    assert page.evaluate("document.body.dataset.role") == "watch" and not page.evaluate("document.body.classList.contains('tp-on')")
    assert page.evaluate(SHOWN, "#tpToggle, #seatBar, #wakeBtn, #tp, #seatDlg") == []
    assert page.text_content("#status").startswith("Watching · Switch:")
    page.evaluate("window.__sent.length = 0")
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    assert not [m for m in _sent(page) if "b" in m or "m" in m or m.get("seat")]
    page.click("#settingsBtn")
    shown = page.evaluate(SHOWN, HOME)
    assert shown == ["statsOpt", "pageLatency", "pageDisplay"]
    page.click("[data-page=pageLatency]")
    assert page.evaluate(SHOWN, "#pageLatency :is(select, input)") == ["jbufSel", "avUnsyncOpt"]
    ctx.close()


def test_seat_link_screen_is_fixed_to_its_seat(browser, base):
    """자리 링크: 입력은 그 자리로만 나가고, 자리 고르기 · 관리자 설정은 없음. 조작 설정은 남음."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 844, "height": 390}, locale="en-US")
    page.wait_for_timeout(300)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "seat", "own": 1, "wake": WAKE})
    page.wait_for_timeout(100)
    assert page.evaluate(SHOWN, "#seatBar, #wakeBtn, #seatDlg") == [] and page.is_visible("#tpToggle")
    # HOME · 캡처는 관리자만: 터치 버튼이 없고 안내가 보임 (관리자 화면에서는 반대)
    hidden = "[...document.querySelectorAll('.guest-note, #tp [data-btn=HOME], #tp [data-btn=CAPTURE]')].map((e) => getComputedStyle(e).display === 'none')"
    assert page.evaluate(hidden) == [False, False, True, True]
    page.evaluate("document.body.dataset.role = 'admin'")
    assert page.evaluate(hidden) == [True, True, False, False]
    page.evaluate("document.body.dataset.role = 'seat'")
    assert {"seat": [1]} in _sent(page)
    page.evaluate("window.__sent.length = 0")
    page.keyboard.down("Enter")
    page.wait_for_timeout(100)
    page.keyboard.up("Enter")
    page.wait_for_timeout(60)
    presses = [m for m in _sent(page) if "b" in m]
    assert presses and all(m["s"] == 1 for m in presses)
    page.click("#settingsBtn")
    shown = page.evaluate(SHOWN, HOME)
    assert all(i in shown for i in PLAY) and not any(i in shown for i in ADMIN_ONLY + ["navSlots"])
    page.click("[data-page=pageController]")
    assert page.evaluate(SHOWN, "#pageController :is(select, input, button)") == ["swapAbOpt", "deadzoneBtn"]
    ctx.close()


def test_admin_creates_copies_and_deletes_links(browser, base):
    """관리자: 서버가 링크 목록을 줄 때만(TOKEN 있음) 링크 공유가 보이고, 만들기 · 복사 · 지우기(확인 뒤)를 보냄."""
    ctx, page = _open(browser, base + "?k=admin-token", INIT + FAKE_NET + "localStorage.setItem('seat:default', '0');", viewport={"width": 844, "height": 390}, locale="en-US",
                      permissions=["clipboard-read", "clipboard-write"])
    page.wait_for_timeout(300)
    links = [{"k": "w" * 18 + "AAAA", "role": "watch"}, {"k": "s" * 18 + "BBBB", "role": "seat", "slot": 1}]
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "admin"})
    page.click("#settingsBtn")
    shown = page.evaluate(SHOWN, HOME)
    assert "navLinks" not in shown and all(i in shown for i in ("qualitySel", "autoqOpt", "pageDiag"))  # TOKEN 없는 설치: 지금과 같음
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "admin", "links": links})
    assert page.text_content("#linksSum") == "2"
    page.click("#navLinks")
    assert page.evaluate("[...linkList.children].map((li) => li.firstChild.textContent)") == ["Watch · …AAAA", "Play Seat 2 · …BBBB"]
    assert page.evaluate("[...linkKindSel.options].map((o) => o.textContent)") == ["Watch", "Play Seat 1", "Play Seat 2"]
    fit = page.evaluate("""() => { const d = settingsDlg.getBoundingClientRect();
      return settingsDlg.scrollWidth <= settingsDlg.clientWidth && [...linkList.querySelectorAll('button')].every((b) => {
        const r = b.getBoundingClientRect(); return r.height >= 44 && r.right <= d.right; }); }""")
    assert fit

    page.evaluate("window.__sent.length = 0")
    page.select_option("#linkKindSel", "1")
    page.click("#linkAddBtn")
    page.select_option("#linkKindSel", "watch")
    page.click("#linkAddBtn")
    page.select_option("#linkTtlSel", "86400")
    page.click("#linkAddBtn")
    assert _sent(page) == [{"link_add": 1}, {"link_add": "watch"}, {"link_add": "watch", "ttl": 86400}]  # 만료 없음이 기본
    # 남은 시간: 서버가 준 초를 그대로 보이고, 값만 바뀌면 줄을 다시 만들지 않음 (초점 유지)
    page.focus("#linkList li:nth-child(2) [data-link-act=copy]")
    for left, text in ((604800, "7 days left"), (86399, "23 hr left"), (3600, "60 min left"), (20, "1 min left")):
        page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "admin", "links": [links[0], {**links[1], "exp": 1, "left": left}]})
        assert page.evaluate("[...linkList.querySelectorAll('.link-left')].map((e) => e.textContent)") == ["Never", text]
    assert page.evaluate("document.activeElement.dataset.linkAct") == "copy"
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "admin", "links": links})

    page.click("#linkList li:nth-child(2) [data-link-act=copy]")
    page.wait_for_function("linkMsg.textContent !== ''")
    assert page.evaluate("navigator.clipboard.readText()") == base + "?k=" + links[1]["k"]
    assert page.text_content("#linkMsg") == "Copied the Play Seat 2 link."

    # 평문 http 처럼 클립보드를 못 쓰면 주소를 보여 주고 골라 둠 (화면을 넘치지 않게)
    page.evaluate("() => { navigator.clipboard.writeText = async () => { throw new Error('no clipboard'); }; }")
    page.click("#linkList li:nth-child(1) [data-link-act=copy]")
    page.wait_for_function("!linkText.hidden")
    assert page.input_value("#linkText") == base + "?k=" + links[0]["k"]
    assert page.evaluate("settingsDlg.scrollWidth <= settingsDlg.clientWidth && linkText.selectionEnd === linkText.value.length")

    page.evaluate("window.__sent.length = 0")
    page.click("#linkList li:nth-child(1) [data-link-act=del]")
    assert page.text_content("#modeTitle") == "Delete the Watch link?"
    page.click("#modeDlg [value=cancel]")
    page.wait_for_function("!modeDlg.open")
    page.wait_for_timeout(50)
    assert _sent(page) == []
    page.click("#linkList li:nth-child(1) [data-link-act=del]")
    page.click("#modeOk")
    page.wait_for_function("window.__sent.length > 0")  # dialog 의 close 이벤트는 비동기
    assert _sent(page) == [{"link_del": links[0]["k"]}]
    page.evaluate(STATUS, {"slots": [SLOT, SLOT], "state": "connected", "role": "admin", "links": links[1:]})
    assert page.evaluate("linkList.children.length") == 1 and page.text_content("#linksSum") == "1"
    ctx.close()
