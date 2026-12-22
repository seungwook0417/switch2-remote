"""설정의 Moonlight 페어링 화면 (Playwright Chromium)."""
import json

from test_web import FAKE_NET, INIT, STATUS, _open, base, browser  # noqa: F401 (base · browser 는 픽스처)

SLOT = {"state": "connected", "mode": "pro", "users": 0, "pairing": False, "claimed": {"claimers": 0, "you": False}}
ST = {"slots": [SLOT], "state": "connected", "role": "admin"}
REQ = {"secret": "8C0C74A1BC4C86F2", "ip": "192.0.2.7"}
RAW = "(m) => ws.onmessage({ data: JSON.stringify(m) })"  # 페어링 응답은 상태 없이 옴
DEV = [{"id": "3194099194728284253", "ip": None}, {"id": "5494086340665792620", "ip": "192.0.2.7"}]


def _sent(page):
    return [json.loads(d) for _, d in page.evaluate("window.__sent")]


def test_admin_pairs_and_unpairs_moonlight(browser, base):
    """Wolf 가 켜진 서버의 관리자만 Moonlight 페어링이 보이고, PIN 넣기 · 해제(확인 뒤)를 보냄."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 390, "height": 844}, locale="en-US")
    page.wait_for_timeout(300)
    page.evaluate(STATUS, ST)
    page.click("#settingsBtn")
    assert not page.is_visible("#navShare") and {"ml": "list"} not in _sent(page)  # Moonlight 를 안 켠 설치: 지금과 같음
    page.evaluate(STATUS, {**ST, "moonlight": True})
    assert {"ml": "list"} in _sent(page)
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [], "clients": DEV[:1]}})
    assert page.text_content("#shareSum") == ""
    page.click("#navShare")
    assert page.text_content("#settingsTitle") == "Moonlight"  # 토큰 없는 서버: 이름에 링크 공유가 없음
    assert page.text_content("#mlPending") == "No requests waiting. Pick this server in Moonlight and it appears here."
    assert page.evaluate("[...mlList.children].map((li) => li.firstChild.textContent)") == ["Device 1 · …4253"]

    # Moonlight 에서 페어링을 시작하면 요청이 뜸: 4자리가 아니면 보내지 않음
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ], "clients": DEV[:1]}})
    assert page.text_content("#mlPending label") == "PIN for the request from 192.0.2.7"
    page.evaluate("window.__sent.length = 0")
    page.fill("#mlPin0", "48")
    page.press("#mlPin0", "Enter")
    assert _sent(page) == []
    page.fill("#mlPin0", "4821")
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ], "clients": DEV[:1]}})  # 같은 목록이 다시 와도
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ, {"secret": "FF", "ip": "192.0.2.9"}], "clients": DEV[:1]}})  # 요청이 늘어도
    assert page.input_value("#mlPin0") == "4821"  # 넣던 PIN 은 남음
    page.press("#mlPin0", "Enter")
    assert _sent(page) == [{"ml": "pair", "secret": REQ["secret"], "pin": "4821"}]
    assert page.text_content("#mlMsg").startswith("PIN sent.")
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [], "clients": DEV}})
    assert page.text_content("#mlMsg") == "Device paired."
    assert page.evaluate("[...mlList.children].map((li) => li.firstChild.textContent)") == [
        "Device 1 · …4253", "Device 2 · …2620 · streaming (192.0.2.7)"]
    fit = page.evaluate("""() => { const d = settingsDlg.getBoundingClientRect();
      return settingsDlg.scrollWidth <= settingsDlg.clientWidth && [...mlCol.querySelectorAll('button, input')].every((b) => {
        const r = b.getBoundingClientRect(); return r.height >= 44 && r.right <= d.right; }); }""")
    assert fit

    page.evaluate("window.__sent.length = 0")
    page.click("#mlList li:nth-child(2) button")
    assert page.text_content("#modeTitle") == "Unpair Device 2 · …2620?"
    page.click("#modeDlg [value=cancel]")
    page.wait_for_function("!modeDlg.open")
    page.wait_for_timeout(50)
    assert _sent(page) == []
    page.click("#mlList li:nth-child(2) button")
    page.click("#modeOk")
    page.wait_for_function("window.__sent.length > 0")  # dialog 의 close 이벤트는 비동기
    assert _sent(page) == [{"ml": "unpair", "id": DEV[1]["id"]}]
    page.evaluate(RAW, {"ml": {"ok": False, "pending": [], "clients": []}})
    assert page.text_content("#mlMsg").startswith("The Moonlight host (Wolf) is not answering.")
    ctx.close()


def test_moonlight_pairing_hidden_from_links(browser, base):
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 844, "height": 390}, locale="ko-KR")
    page.wait_for_timeout(300)
    page.evaluate(STATUS, {**ST, "role": "seat", "own": 0, "moonlight": True})
    page.click("#settingsBtn")
    assert page.is_visible('[data-page="pageControls"]') and not page.is_visible("#navShare")
    ctx.close()


def test_moonlight_says_what_to_do_when_pairing_does_not_finish(browser, base):
    """Moonlight 가 이미 기다리기를 그만둔 요청에 PIN 을 넣으면 기기가 늘지 않음: 10초 뒤 다시 하는 법을 알리고, 되면 지움."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 390, "height": 844}, locale="en-US")
    page.wait_for_timeout(300)
    page.evaluate(STATUS, {**ST, "moonlight": True})
    page.click("#settingsBtn")
    page.click("#navShare")
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [REQ], "clients": []}})
    page.clock.install()
    page.fill("#mlPin0", "4821")
    page.press("#mlPin0", "Enter")
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [], "clients": []}})
    assert page.text_content("#mlMsg").startswith("PIN sent.")
    page.clock.fast_forward(11000)
    assert page.text_content("#mlMsg").startswith("Pairing did not finish.") and page.evaluate("mlMsg.classList.contains('err')")
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [], "clients": []}})
    assert page.evaluate("mlMsg.classList.contains('err')"), "같은 목록이 다시 와도 안내는 남음"
    page.evaluate(RAW, {"ml": {"ok": True, "pending": [], "clients": DEV[:1]}})
    assert page.text_content("#mlMsg") == "Device paired." and not page.evaluate("mlMsg.classList.contains('err')")
    ctx.close()


def test_admin_remaps_moonlight_buttons(browser, base):
    """Moonlight 버튼 재지정: 컨트롤러 번호를 고르고, 프리셋 한 번 · 버튼별 선택(맞바꿈) · 기본값을 서버로 보냄. 표는 상태의 mlmap 을 따름."""
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": 390, "height": 844}, locale="en-US")
    page.wait_for_timeout(300)
    st = {**ST, "moonlight": True}
    page.evaluate(STATUS, st)
    page.click("#settingsBtn")
    page.click("#navShare")
    page.click('[data-page="pageMlMap"]')
    base_map = page.evaluate("MAP")
    swap = ["A", "B", "X", "Y", *base_map[4:]]
    val = "(b) => document.getElementById('mlMap_' + b).selectedOptions[0].text"
    assert page.text_content('label[for="mlMap_A"]') == "A" and page.evaluate(val, "A") == "○/B"
    assert page.evaluate(val, "DPAD_UP") == "D-Pad ↑" and page.evaluate(val, "CAPTURE") == "Capture"
    assert page.evaluate("[...mlPadSel.options].map((o) => o.text)") == [f"Controller {n}" for n in (1, 2, 3, 4)]

    page.evaluate("window.__sent.length = 0")
    page.click("#mlMapSwap")  # 프리셋: 버튼 한 번
    assert _sent(page) == [{"mlmap": swap, "n": 0}]
    assert page.get_attribute("#mlMapSwap", "aria-pressed") == "true" and page.evaluate(val, "A") == "×/A"  # 답을 기다리지 않고 반영

    page.evaluate("window.__sent.length = 0")
    page.select_option("#mlMap_L", "5")  # L 을 R 자리 버튼으로: R 은 L 자리로 맞바뀜
    custom = [*swap[:4], "R", "L", *swap[6:]]
    assert _sent(page) == [{"mlmap": custom, "n": 0}]  # 앞의 변경 위에 얹힘
    assert page.evaluate(val, "R") == "L1/LB" and page.get_attribute("#mlMapSwap", "aria-pressed") == "true"
    page.evaluate(STATUS, st)  # 서버에 안 닿았으면 다음 상태가 되돌림
    assert page.evaluate(val, "R") == "R1/RB" and page.get_attribute("#mlMapSwap", "aria-pressed") == "false"
    page.evaluate(STATUS, {**st, "mlmap": {"0": custom}})
    page.evaluate("window.__sent.length = 0")
    page.click("#mlMapSwap")  # 다시 누르면 글자만 되돌리고 L ↔ R 은 남음
    assert _sent(page) == [{"mlmap": [*base_map[:4], "R", "L", *base_map[6:]], "n": 0}]
    page.evaluate(STATUS, {**st, "mlmap": {"0": custom}})

    page.select_option("#mlPadSel", "1")  # 다른 컨트롤러는 따로: 아직 기본값
    assert page.evaluate(val, "A") == "○/B"
    page.select_option("#mlPadSel", "0")
    page.evaluate("window.__sent.length = 0")
    page.click("#mlMapReset")
    assert _sent(page) == [{"mlmap": None, "n": 0}]
    page.evaluate(STATUS, st)
    assert page.evaluate(val, "A") == "○/B" and page.evaluate(val, "L") == "L1/LB"
    ctx.close()
