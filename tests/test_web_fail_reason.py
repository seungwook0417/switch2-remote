"""스위치에 못 붙는 이유의 웹 문구: 역할별(관리자 · 관전 · 자리 링크), 재시도 중 깜빡임, 깨우기 버튼, 진단 (Playwright Chromium)."""
import pytest

from test_web import DIAG_OK, DIAG_ROWS, FAKE_NET, INIT, STATUS, _open, _open_diag, base, browser  # noqa: F401 (base · browser 는 픽스처)

SLOT = {"state": "connecting", "mode": "pro", "users": 0, "pairing": False, "claimed": {"claimers": 0, "you": False}, "fail": None}
UP = {**SLOT, "state": "connected"}
SILENT, REFUSED, OTHER = ({**SLOT, "fail": {"why": why, "errno": errno}}
                          for why, errno in (("silent", "EHOSTDOWN"), ("refused", "EBADE"), ("other", "EHOSTUNREACH")))
KICKED = {**SLOT, "fail": {"why": "kicked"}}
LINE = "document.getElementById('status').textContent"
TOAST = "document.getElementById('slotToast').textContent"


def _show(page, *slots, role="admin", asleep=True):
    page.evaluate(STATUS, {"slots": list(slots), "state": slots[0]["state"], "role": role, "own": 0,
                           "wake": {"reg": True, "scan": False, "asleep": asleep}})
    page.wait_for_timeout(60)  # 상태 줄은 다음 프레임에 그려짐


def _page(browser, base, lang="en-US", size=(844, 390)):
    ctx, page = _open(browser, base, INIT + FAKE_NET, viewport={"width": size[0], "height": size[1]}, locale=lang)
    page.wait_for_timeout(300)
    return ctx, page


@pytest.mark.parametrize("lang, silent, refused, repair, kicked, other", [
    ("en-US", "No answer (asleep or off)", "Refused (pairing problem)", "Refused (re-pair in Settings)",
     "Not accepted (player count or controller type)", "Failed (EHOSTUNREACH)"),
    ("ko-KR", "응답 없음 (절전·꺼짐)", "연결 거절 (페어링 문제)", "연결 거절 (설정에서 다시 페어링)", "게임이 받지 않음 (인원·컨트롤러 종류)", "연결 실패 (EHOSTUNREACH)"),
])
def test_reason_text_and_wake_button_by_role(browser, base, lang, silent, refused, repair, kicked, other):
    """응답 없음이면 관리자에게 깨우기 버튼, 거절이면 관리자에게만 다시 페어링 안내. 링크로 들어온 사람은 이유만."""
    ctx, page = _page(browser, base, lang)
    for role in ("admin", "seat", "watch"):
        for slot, text in ((SILENT, silent), (REFUSED, repair if role == "admin" else refused), (KICKED, kicked), (OTHER, other)):
            asleep = slot not in (REFUSED, KICKED)
            _show(page, slot, role=role, asleep=asleep)
            assert f": {text} · " in page.evaluate(LINE), (role, page.evaluate(LINE))
            assert page.is_visible("#wakeBtn") is (role == "admin" and asleep)
        _show(page, SILENT, SILENT, REFUSED, UP, role=role)  # 자리가 여럿: 같은 이유가 이어지면 한 번만
        assert f": 1P · 2P {silent} · 3P {repair if role == 'admin' else refused} · 4P " in page.evaluate(LINE), (role, page.evaluate(LINE))
    ctx.close()


def test_reason_does_not_flicker_while_retrying(browser, base):
    """재시도로 상태가 initializing → reconnecting → connecting 을 오가도 상태 줄과 자리 표시가 그대로."""
    ctx, page = _page(browser, base)
    look = f"[{LINE}, ...[...document.querySelectorAll('#seatBar .seat-btn')].map((b) => b.className + b.querySelector('.seat-sr-state').textContent)]"
    for slots in (lambda s: [s], lambda s: [s, UP]):
        seen = []
        for state in ("connecting", "initializing", "reconnecting", "unknown", "connecting"):
            _show(page, *slots({**SILENT, "state": state}))
            seen.append(page.evaluate(look))
        assert "No answer (asleep or off)" in seen[0][0] and all(s == seen[0] for s in seen), seen
    assert "disconnected" in seen[0][1] and ", No answer (asleep or off)" in seen[0][1]
    _show(page, UP, UP, asleep=False)
    assert "No answer" not in str(page.evaluate(look))
    ctx.close()


def test_bridge_loss_is_not_hidden_by_an_old_reason(browser, base):
    ctx, page = _page(browser, base)
    _show(page, SILENT)
    page.evaluate("ws.onclose({ code: 1006 })")
    page.wait_for_timeout(60)
    assert "Bridge disconnected" in page.evaluate(LINE)
    ctx.close()


def test_wake_result_message(browser, base):
    """깨운 뒤 알림: 거절하면 asleep 이 풀려도 '연결됐습니다' 가 아니라 기다린 뒤 거절을, 아직 답이 없으면 다시 누르라고, 붙으면 바로 연결을 알림."""
    ctx, page = _open(browser, base, INIT + FAKE_NET + "localStorage.setItem('seat:default', '0');", viewport={"width": 844, "height": 390}, locale="en-US")
    page.wait_for_timeout(300)
    page.clock.install()

    def show(slots, asleep):
        page.evaluate(STATUS, {"slots": slots, "state": slots[0]["state"], "wake": {"reg": True, "scan": False, "asleep": asleep}})

    refused = "Refused (re-pair in Settings)"
    for before, after, asleep, toast in (
        ([SILENT], [REFUSED], False, refused),
        ([UP, SILENT], [UP, REFUSED], False, refused),  # 원래 붙어 있던 자리를 깨우기 결과로 치지 않음
        ([SILENT, REFUSED], [SILENT, REFUSED], True, "Not connected yet. Try again"),  # 기다리는 자리는 1P: 2P 의 거절이 아님
        ([SILENT], [UP], False, None),
        ([SILENT, SILENT], [UP, UP], False, None),
    ):
        page.evaluate("hideSlotToast()")
        show(before, True)
        page.click("#wakeBtn")
        show(after, asleep)
        now = page.evaluate(TOAST)
        assert (now == "Switch connected") is (toast is None), (before, after, now)
        page.clock.fast_forward(21000)
        assert toast is None or page.evaluate(TOAST) == toast, (before, after, page.evaluate(TOAST))
        assert page.is_visible("#wakeBtn") is asleep
    ctx.close()


def test_diagnostics_show_reason_and_hint(browser, base):
    slots = [{k: s[k] for k in ("state", "mode", "pairing", "fail")} for s in (SILENT, REFUSED, OTHER, UP, KICKED)]
    ctx, page, _ = _open_diag(browser, base, {**DIAG_OK, "slots": slots})
    page.click('[data-page="pageDiag"]')
    rows = {k: (level, val) for k, level, val in page.evaluate(DIAG_ROWS)}
    hints = page.evaluate("Object.fromEntries([...document.querySelectorAll('#diagList .diag-hint')].map((p) => [p.parentElement.dataset.key, p.textContent]))")
    ctx.close()
    assert rows["slot0"] == ("warn", "응답 없음 (절전·꺼짐) · Pro") and "스위치 깨우기" in hints["slot0"]
    assert rows["slot1"] == ("warn", "연결 거절 (페어링 문제) · Pro") and "다시 페어링" in hints["slot1"]
    assert rows["slot2"] == ("warn", "연결 실패 (EHOSTUNREACH) · Pro") and "docker compose logs nxbt" in hints["slot2"]
    assert rows["slot3"][0] == "ok" and "slot3" not in hints
    assert rows["slot4"] == ("warn", "게임이 받지 않음 (인원·컨트롤러 종류) · Pro") and "쓰는 자리를 모두 조이콘 R로" in hints["slot4"] and "페어링" not in hints["slot4"]


def test_diagnostics_ask_to_pair_only_when_it_helps(browser, base):
    """자리 목록처럼, 등록된 자리가 차례를 기다리거나 스위치를 부르는 동안은 연결 중이고 안내가 없음. 등록을 기다리는 자리와 끊긴 자리는 다시 페어링 안내가 그대로."""
    slots = [{"state": state, "mode": "pro", "pairing": pairing, "fail": None} for state, pairing in (
        ("initializing", False), ("connecting", False), ("reconnecting", False), ("connecting", True), ("unknown", False))]
    ctx, page, _ = _open_diag(browser, base, {**DIAG_OK, "slots": slots})
    page.click('[data-page="pageDiag"]')
    seen = page.evaluate("""[...document.querySelectorAll('#diagList [data-key^=slot]')].map((li) =>
      [li.dataset.level, li.children[2].textContent, li.querySelector('.diag-hint')?.textContent.includes('다시 페어링')])""")
    ctx.close()
    assert seen == [["warn", "연결 중 · Pro", None]] * 3 + [["warn", "페어링 대기 · Pro", True], ["warn", "끊김 · Pro", True]]


def test_seat_cards_show_the_reason(browser, base):
    """자리 고르기 창과 설정의 자리 카드 뱃지: 이유를 보이고, 폰 폭에서 카드 밖으로 넘치지 않음. 자리마다 한 줄인 목록에는 짧은 이유."""
    ctx, page = _page(browser, base, size=(390, 844))
    _show(page, SILENT, REFUSED, UP, KICKED)
    look = """(sel) => [...document.querySelectorAll(sel)].map((b) => [b.className, b.textContent,
      b.checkVisibility() && b.getBoundingClientRect().right <= b.closest('.slot-card, .seat-pick-card').getBoundingClientRect().right])"""
    want = [["slot-badge disconnected", "No answer (asleep or off)", True], ["slot-badge disconnected", "Refused (re-pair in Settings)", True],
            ["slot-badge connected", "Connected", True], ["slot-badge disconnected", "Not accepted (player count or controller type)", True]]
    assert page.evaluate(look, "#seatPickGrid .slot-badge") == want
    page.click("#seatPickGrid .seat-pick-card:nth-child(3)")
    page.click("#settingsBtn")
    page.click('[data-page="pageSeats"]')
    assert page.evaluate("[...document.querySelectorAll('#seatLines .slot-badge')].map((b) => b.textContent)") == ["No answer", "Refused", "Connected", "Not accepted"]
    page.click("#slotTypes summary")
    assert page.evaluate(look, "#slotCards .slot-badge") == want
    ctx.close()


@pytest.mark.parametrize("state", ["initializing", "reconnecting"])  # 차례를 기다림 · 스위치를 부름
@pytest.mark.parametrize("lang, connecting, pairing", [("en-US", "Connecting", "Waiting to pair"), ("ko-KR", "연결 중", "페어링 대기")])
def test_registered_seat_being_reconnected_says_connecting(browser, base, lang, connecting, pairing, state):
    """서버가 자리를 하나씩 다시 잇는 동안 차례를 기다리거나 부르는 자리는 연결 중. 페어링 대기는 정말 등록을 기다리는 자리만, 색은 둘 다 같음."""
    ctx, page = _page(browser, base, lang)
    turn = {**SLOT, "state": state}
    _show(page, UP, turn, {**SLOT, "pairing": True}, {**turn, "pairing": True})
    for sel in ("#seatPickGrid .slot-badge", "#seatLines .slot-badge", "#slotCards .slot-badge"):
        seen = page.evaluate("(sel) => [...document.querySelectorAll(sel)].map((b) => [b.className, b.textContent])", sel)
        assert seen[1:] == [["slot-badge waiting", text] for text in (connecting, pairing, pairing)], sel
    assert page.evaluate("[...document.querySelectorAll('.seat-sr-state')].map((s) => s.textContent)")[1:] == [f", {text}" for text in (connecting, pairing, pairing)]
    ctx.close()
