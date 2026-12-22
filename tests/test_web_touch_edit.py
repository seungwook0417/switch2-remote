"""화면 컨트롤러 버튼 배치 편집: 끌어 옮기기 · 숨기기 · 되돌리기, 가로·세로 따로 저장, 편집 중 입력 차단."""
import json

import pytest

from test_web import FAKE_NET, INIT, _open, base, browser  # noqa: F401 (base · browser 는 픽스처)

A, B = '#tp [data-btn="A"]', '#tp [data-btn="B"]'
LAYOUT = "JSON.parse(localStorage.getItem('tpLayout:landscape'))"


def _center(page, sel):
    b = page.locator(sel).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def _pressed(page):
    return [n for _, d in page.evaluate("window.__sent") for n in json.loads(d).get("b", [])]


def _start_edit(page):
    page.click("#settingsBtn")
    page.click('[data-page="pageControls"]')
    page.click("#tpLayoutBtn")
    page.click("#tpEditBtn")


def test_edit_moves_hides_resets_and_sends_no_input(browser, base):
    ctx, page = _open(browser, base, INIT + FAKE_NET + "localStorage.setItem('touchpad', 'on');",
                      viewport={"width": 844, "height": 390}, has_touch=True, is_mobile=True, locale="ko-KR")
    page.wait_for_timeout(300)
    x, y = _center(page, A)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.up()
    assert "A" in _pressed(page)  # 평소에는 입력이 나감

    _start_edit(page)
    state = page.evaluate("[document.body.classList.contains('tp-edit'), document.activeElement.id, tpEditBar.hidden, settingsDlg.open,"
                          " tpEditBar.getAttribute('aria-label'), getComputedStyle(topActions).visibility]")
    assert state == [True, "tpEditDone", False, False, "버튼 배치 편집", "hidden"]
    page.evaluate("window.__sent.length = 0")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 50, y - 20, steps=3)
    page.mouse.move(x - 100, y - 50, steps=3)
    page.mouse.up()
    bx, by = _center(page, B)
    page.mouse.move(bx, by)  # 제자리에서 누르고 떼면 숨김
    page.mouse.down()
    page.mouse.up()
    page.wait_for_timeout(80)
    assert _pressed(page) == []  # 편집 중에는 입력이 나가지 않음
    ax, ay = _center(page, A)
    assert abs(ax - (x - 100)) < 1 and abs(ay - (y - 50)) < 1
    saved = page.evaluate(LAYOUT)
    assert set(saved) == {"A", "B"} and saved["B"] == [0, 0, 1] and saved["A"][2] == 0
    assert abs(saved["A"][0] + 100 / 844) < 1e-3 and abs(saved["A"][1] + 50 / 390) < 1e-3  # 화면 대비 비율
    assert page.evaluate(f"getComputedStyle(document.querySelector('{B}')).visibility") == "visible"  # 편집 중에는 흐리게 보임

    # 키보드: 편집 중에는 키가 스위치로 가지 않고(Enter 는 A 가 아님), 화살표로 옮기고 Enter 로 숨기거나 보임
    page.evaluate("window.__sent.length = 0")
    page.focus('#tp [data-stick="l"]')
    label = page.get_attribute('#tp [data-stick="l"]', "aria-label")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_timeout(80)
    stick = page.evaluate(LAYOUT)["stick-l"]
    assert label == "왼쪽 스틱" and page.get_attribute('#tp [data-stick="l"]', "aria-label") == "왼쪽 스틱 (숨김)"
    assert abs(stick[0] - 0.05 * 390 / 844) < 1e-3 and abs(stick[1] - 0.01) < 1e-3 and stick[2] == 1
    page.keyboard.press("Enter")
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.press("ArrowUp")
    assert set(page.evaluate(LAYOUT)) == {"A", "B"} and page.evaluate("tp.getAttribute('aria-hidden')") is None
    page.focus("#tpEditReset")
    page.keyboard.press("Enter")  # 버튼을 누르는 것이지 A 입력이 아님
    page.wait_for_function("modeDlg.open")
    page.keyboard.press("Escape")
    page.wait_for_function("!modeDlg.open")
    assert _pressed(page) == [] and not any(json.loads(d).get("l", [0, 0]) != [0, 0] for _, d in page.evaluate("window.__sent"))
    # 편집 막대 밑으로는 놓이지 않음(다시 잡을 수 없으므로 제자리로)
    hx, hy = _center(page, '#tp [data-btn="HOME"]')
    mx, my = _center(page, "#tpEditDone")
    page.mouse.move(hx, hy)
    page.mouse.down()
    page.mouse.move(mx, my, steps=4)
    page.mouse.up()
    assert set(page.evaluate(LAYOUT)) == {"A", "B"}

    page.keyboard.press("Escape")
    assert page.evaluate("[document.body.classList.contains('tp-edit'), document.activeElement.id, tpEditBar.hidden]") == [False, "settingsBtn", True]
    assert page.evaluate("[tp.getAttribute('aria-hidden'), document.querySelector('#tp [data-stick=\"l\"]').getAttribute('role'), document.querySelector('#tp [data-btn=\"A\"]').tabIndex]") == ["true", None, -1]
    assert page.evaluate(f"getComputedStyle(document.querySelector('{B}')).visibility") == "hidden"
    page.mouse.move(ax, ay)
    page.mouse.down()
    page.mouse.up()
    assert set(_pressed(page)) == {"A"}  # 옮긴 자리에서 그대로 눌림

    # 다시 열어도 남고, 화면 크기가 바뀌면 비율대로, 세로는 따로(기본 배치)
    page.reload()
    page.click("#start")
    assert page.evaluate(f"document.querySelector('{A}').style.translate") == "-100px -50px"
    page.set_viewport_size({"width": 1688, "height": 780})
    page.wait_for_function(f"document.querySelector('{A}').style.translate === '-200px -100px'")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function(f"document.querySelector('{A}').style.translate === ''")
    assert page.evaluate(f"document.querySelector('{B}').classList.contains('tp-hid')") is False
    page.set_viewport_size({"width": 844, "height": 390})
    page.wait_for_function(f"document.querySelector('{A}').style.translate === '-100px -50px'")

    # 기본값으로: 확인한 뒤에만 되돌림
    _start_edit(page)
    page.click("#tpEditReset")
    assert page.text_content("#modeTitle") == "버튼 배치를 기본값으로 되돌릴까요?"
    page.click("#modeOk")
    page.wait_for_function("localStorage.getItem('tpLayout:landscape') === null")
    assert page.evaluate(f"[localStorage.getItem('tpLayout:landscape'), document.querySelector('{A}').style.translate,"
                         f" document.querySelector('{B}').classList.contains('tp-hid')]") == [None, "", False]
    page.click("#tpEditDone")
    assert page.evaluate("document.body.classList.contains('tp-edit')") is False
    ctx.close()


def test_broken_saved_layout_falls_back_to_default(browser, base):
    bad = "localStorage.setItem('touchpad', 'on'); localStorage.setItem('tpLayout:landscape', '{\"A\": [\"x\", 1], \"B\": 5, \"X\": [9, -9, 0]}');"
    ctx, page = _open(browser, base, INIT + FAKE_NET + bad, viewport={"width": 844, "height": 390}, has_touch=True, is_mobile=True)
    got = page.evaluate("['A', 'B', 'X'].map((n) => document.querySelector(`#tp [data-btn=\"${n}\"]`).style.translate)")
    ctx.close()
    assert got == ["", "", "844px -390px"]  # 틀린 항목은 버리고, 범위를 넘는 값은 화면 한 장 안으로


# 기본 배치(847x684 = 폴드8 펼침 실측, DPR 2.36): 화면 컨트롤러 버튼·도구 버튼끼리 겹치지 않고 화면 안에 (폴드 펼침·폰 가로·세로·태블릿, 자리 링크는 HOME·캡처 없음)
NO_OVERLAP = """() => { const r = [...document.querySelectorAll('#tp button, #tp .stick, #tp .dpad, #topActions button')]
  .filter((e) => e.checkVisibility()).map((e) => [e.dataset.btn || e.dataset.action || e.id || e.className, e.getBoundingClientRect()]);
  const bad = r.filter(([, b]) => b.left < 0 || b.top < 0 || b.right > innerWidth || b.bottom > innerHeight).map(([n]) => n);
  r.forEach(([n, a], i) => r.slice(i + 1).forEach(([m, b]) => {
    if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) bad.push(n + '/' + m); }));
  return [r.length, bad]; }"""


@pytest.mark.parametrize("size,role", [((847, 684), "admin"), ((847, 684), "seat"), ((1000, 808), "admin"), ((915, 412), "admin"),
                                       ((412, 915), "admin"), ((1280, 800), "seat")])
def test_default_layout_has_no_overlap(browser, base, size, role):
    ctx, page = _open(browser, base, INIT + FAKE_NET + "localStorage.setItem('touchpad', 'on');",
                      viewport={"width": size[0], "height": size[1]}, has_touch=True, is_mobile=True)
    page.evaluate("(r) => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.body.dataset.role = r; }", role)
    count, bad = page.evaluate(NO_OVERLAP)
    ctx.close()
    assert count == (17 if role == "seat" else 19) and bad == []
