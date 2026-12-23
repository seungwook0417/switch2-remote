"""게임패드 자체 자이로(WebHID): 리포트 해석 · 보정 · 자리별 전송 (가짜 HID 장치 · 가짜 게임패드 · 가짜 전송로).
리포트 바이트는 실제 패드에서 녹화한 것이 아니라 Linux hid-playstation.c 와 dekuNukem 문서의 배치대로 만든 것."""
import json
import struct

import pytest

from test_web import FAKE_NET, INIT, STATUS, base, browser  # noqa: F401 (base · browser 는 픽스처)
from test_web_seats import FAKE_PADS, SLOT

K = 2048 / 32767  # 보정을 못 읽었을 때의 자이로 눈금(deg/s per LSB)
FAKE_HID = """
window.__granted = []; window.__pick = []; window.__forgot = 0;
window.__dev = (vendorId, productId, productName, bt) => ({ vendorId, productId, productName, opened: false, sent: [], features: [],
  collections: [{ inputReports: [{ reportId: bt ? 0x11 : 0x01 }] }],
  async open() { this.opened = true; }, async close() {}, async forget() { window.__forgot++; },
  async sendReport(id, data) { this.sent.push([id, ...data]); },
  async receiveFeatureReport(id) { this.features.push(id); return new DataView(new Uint8Array(window.__cal || 41).buffer); } });
Object.defineProperty(navigator, 'hid', { configurable: true, value: Object.assign(new EventTarget(),
  { getDevices: async () => window.__granted, requestDevice: async () => window.__pick }) });
window.__report = (dev, id, bytes) => dev.oninputreport({ reportId: id, data: new DataView(new Uint8Array(bytes).buffer) });
"""
PARSE = "([kind, id, bytes, cal]) => parsePadMotion(kind, id, new DataView(new Uint8Array(bytes).buffer), cal ?? undefined)"
CAL = "([bytes, grouped]) => psCalibration(new DataView(new Uint8Array(bytes).buffer), grouped)"


def report(size, off, gyro, accel):
    """리포트 번호를 뺀 입력 리포트: off 부터 자이로 3 · 가속도 3 (Pro 컨트롤러는 이 순서가 반대라 호출 쪽에서 바꿔 넣음)."""
    buf = bytearray(size)
    struct.pack_into("<6h", buf, off, *gyro, *accel)
    return list(buf)


def calibration(grouped, with_id=True):
    bias, plus, minus = (5, -3, 2), [8839 + b for b in (5, -3, 2)], [-8839 + b for b in (5, -3, 2)]
    pairs = plus + minus if grouped else [v for pm in zip(plus, minus) for v in pm]
    body = struct.pack("<17h", *bias, *pairs, 540, 540, 8300, -8100, 8300, -8100, 8300, -8100)
    return list((b"\x05" if with_id else b"") + body + bytes(6 if grouped or with_id else 2))


def _page(browser, base, extra="", **kw):
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR", **kw)
    ctx.add_init_script(INIT + FAKE_NET + FAKE_PADS + extra)
    page = ctx.new_page()
    page.goto(base)
    page.click("#start")
    page.wait_for_timeout(100)
    return ctx, page


def _motion(page):
    return [m for m in (json.loads(d) for _, d in page.evaluate("window.__sent")) if "m" in m]


def test_reports_become_pro_controller_motion(browser, base):
    ctx, page = _page(browser, base)
    gyro, flat = (100, -200, 300), (0, 8192, 0)  # 평평히 놓인 패드: 위쪽(Y)으로 1G
    want = [0, 0, 1, -300 * K, -100 * K, -200 * K]
    for kind, rid, size, off in (("ds", 0x01, 63, 15), ("ds", 0x31, 77, 16), ("ds4", 0x01, 63, 12), ("ds4", 0x11, 77, 14)):
        assert page.evaluate(PARSE, [kind, rid, report(size, off, gyro, flat), None]) == pytest.approx(want), (kind, rid)
    # 블루투스 단순 모드(보정 리포트를 읽기 전)의 짧은 0x01 리포트와 다른 번호에는 모션이 없음
    assert page.evaluate(PARSE, ["ds", 0x01, [0] * 9, None]) is None
    assert page.evaluate(PARSE, ["ds4", 0x01, [0] * 9, None]) is None
    assert page.evaluate(PARSE, ["ds", 0x21, [0] * 63, None]) is None

    # Pro 컨트롤러 0x30: 가속도 · 자이로 순서, 축 그대로. 서버가 다시 곱하는 눈금의 역이라 원래 값으로 돌아감
    pro = report(48, 12, (0, 0, 4096), (1000, -2000, 14))
    assert page.evaluate(PARSE, ["pro", 0x30, pro, None]) == pytest.approx([0, 0, 1, 1000 * 936 / 13371, -2000 * 936 / 13371, 14 * 936 / 13371])
    assert page.evaluate(PARSE, ["pro", 0x30, [0] * 48, None]) is None, "IMU 가 꺼져 있으면(모두 0) 보내지 않음"
    assert page.evaluate(PARSE, ["pro", 0x21, pro, None]) is None

    # 공장 보정: 자이로 눈금 = (속도+ + 속도−) / (|+ − 0점| + |− − 0점|), 가속도는 ± 기준값의 가운데가 0
    cal = page.evaluate(CAL, [calibration(False), False])
    assert cal["gyro"] == pytest.approx([1080 / 17678] * 3) and cal["acc"] == pytest.approx([2 / 16400] * 3) and cal["accBias"] == [100] * 3
    assert page.evaluate(CAL, [calibration(True), True]) == cal, "DualShock 4 블루투스는 + 3개, − 3개 순서"
    assert page.evaluate(CAL, [calibration(False, with_id=False), False]) == cal, "리포트 번호가 앞에 없어도 같음"
    assert page.evaluate(CAL, [[0] * 41, False]) == page.evaluate("PS_CAL_DEFAULT"), "빈 보정값은 기준 눈금으로"
    got = page.evaluate(PARSE, ["ds", 0x01, report(63, 15, (17678, 0, 0), (100, 8300, 100)), cal])
    assert got == pytest.approx([0, 0, 1, 0, -1080, 0])
    ctx.close()


def test_gyro_zero_point_follows_a_still_pad_only(browser, base):
    ctx, page = _page(browser, base)
    out = page.evaluate("""() => { const st = newGyroBias(); let t = 0, last;
      const feed = (n, f) => { for (let i = 0; i < n; i++, t += 4) last = gyroBiasStep(st, f(i), t); return last; };
      const still = feed(300, (i) => [3 + (i % 2) * 0.1, -2, 1]);                 // 1.2초 가만히: 0점이 잡힘
      const moving = feed(300, (i) => [3 + 50 * Math.sin(i / 10), -2, 1]);        // 움직이는 동안 0점은 그대로
      const turning = feed(600, () => [30, -2, 1]);                               // 고르게 도는 것은 0점이 아님
      t += 2000; feed(1, () => [6, 0, 0]); t += 1500; feed(1, () => [6.5, 0, 0]); // 끊겼다 이어진 두 값으로는 0점을 잡지 않음
      return { still, bias: st.bias, moving, turning }; }""")
    assert out["still"] == pytest.approx([0, 0, 0], abs=0.1)
    assert out["bias"] == pytest.approx([3.05, -2, 1], abs=0.01)
    assert out["turning"] == pytest.approx([26.95, 0, 0], abs=0.01)
    ctx.close()


def test_each_pads_gyro_goes_to_that_pads_seat(browser, base):
    ctx, page = _page(browser, base, FAKE_HID)
    page.evaluate(STATUS, {"slots": [SLOT, SLOT, SLOT], "state": "connected"})
    page.evaluate("window.__plug(0); window.__plug(1)")
    page.wait_for_timeout(100)
    page.click("#settingsBtn")
    page.click('[data-page="pageControls"]')
    page.click('[data-page="pageMotion"]')
    assert page.is_visible("#padMotionBtn") and not page.is_visible("#padMotionOffBtn")
    page.evaluate("window.__pick = [window.__dev(0x054c, 0x0ce6, 'DualSense A'), window.__dev(0x054c, 0x0ce6, 'DualSense B')]")
    page.click("#padMotionBtn")
    page.wait_for_timeout(100)
    assert page.inner_text("#padMotionStatus") == "자이로 연결됨: DualSense A, DualSense B"
    assert page.evaluate("window.__pick.map((d) => d.features)") == [[5], [5]], "보정 리포트를 읽음(블루투스는 이때 모션 리포트로 바뀜)"

    # 둘째 패드만 기울임: 둘째 패드의 자리(2P)로만 감. 자이로에 섞인 0점 오차는 1초쯤 가만히 두면 빠짐
    page.evaluate("window.__sent.length = 0")
    page.evaluate("""async (bytes) => { for (let i = 0; i < 90; i++) { window.__report(window.__pick[1], 0x01, bytes);
      await new Promise((r) => setTimeout(r, 16)); } }""", report(63, 15, (40, -30, 20), (0, 8192, 0)))
    sent = _motion(page)
    assert sent and {m["s"] for m in sent} == {1}
    assert sent[0]["m"] == pytest.approx([0, 0, 1, -20 * K, -40 * K, -30 * K], abs=0.01)
    assert sent[-1]["m"] == pytest.approx([0, 0, 1, 0, 0, 0], abs=0.01), "가만히 둔 패드는 드리프트가 없음"

    page.evaluate("window.__sent.length = 0")
    page.wait_for_timeout(400)
    assert _motion(page) == [], "리포트가 끊기면 보내지 않음(서버가 0.3초 뒤 정지 자세로 돌림)"

    # 폰 기울여 조작을 켰다 꺼도 게임패드 자이로 전송은 멈추지 않음. 자리 정하기 창이 열린 동안에는 쉼
    page.evaluate("startMotion(); stopMotion(); openPadSeats()")
    for sends in (False, True):
        page.evaluate("window.__sent.length = 0")
        page.evaluate("""async (bytes) => { for (let i = 0; i < 5; i++) { window.__report(window.__pick[1], 0x01, bytes);
          await new Promise((r) => setTimeout(r, 16)); } }""", report(63, 15, (0, 0, 0), (0, 8192, 0)))
        assert bool([m for m in _motion(page) if m["m"][2] == 1 and m["s"] == 1]) == sends
        page.evaluate("padSeatDlg.close()")

    # 같은 모델 두 개 중 하나만 Gamepad API 에 보이면 어느 쪽인지 알 수 없어 보내지 않음
    page.evaluate("window.__unplug(0); window.__sent.length = 0")
    page.evaluate("""async (bytes) => { for (let i = 0; i < 5; i++) { window.__report(window.__pick[1], 0x01, bytes);
      await new Promise((r) => setTimeout(r, 16)); } }""", report(63, 15, (0, 0, 0), (0, 8192, 0)))
    assert [m for m in _motion(page) if m["m"][2] == 1] == []

    page.click("#padMotionOffBtn")
    assert page.evaluate("window.__forgot") == 2 and not page.is_visible("#padMotionOffBtn")
    ctx.close()


def test_granted_pro_controller_reopens_and_gets_its_imu_turned_on(browser, base):
    ctx, page = _page(browser, base, FAKE_HID + "window.__granted = [window.__dev(0x057e, 0x2009, 'Pro Controller')];")
    assert page.evaluate("window.__granted[0].opened"), "한 번 허용한 패드는 묻지 않고 다시 엶"
    assert page.evaluate("window.__granted[0].sent") == [[0x01, 0, 0x00, 0x01, 0x40, 0x40, 0x00, 0x01, 0x40, 0x40, 0x40, 0x01]]
    page.evaluate("window.__sent.length = 0")
    page.evaluate("""async (bytes) => { for (let i = 0; i < 5; i++) { window.__report(window.__granted[0], 0x30, bytes);
      await new Promise((r) => setTimeout(r, 16)); } }""", report(48, 12, (0, 0, 4096), (0, 0, 0)))
    sent = _motion(page)
    assert sent and sent[-1]["m"] == [0, 0, 1, 0, 0, 0] and "s" not in sent[-1], "자리가 하나면 s 없이"
    ctx.close()


@pytest.mark.parametrize("ua, text", [
    (None, "이 브라우저는 게임패드의 자이로를 읽지 못합니다. PC · Mac의 Chrome이나 Edge에서 HTTPS로 열면 쓸 수 있습니다."),
    ("Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
     "iPad · iPhone의 브라우저는 게임패드의 자이로를 읽지 못합니다. Moonlight 앱으로 연결하면 DualSense의 자이로를 쓸 수 있습니다."),
])
def test_without_webhid_the_button_is_hidden_and_says_why(browser, base, ua, text):
    ctx, page = _page(browser, base, "delete Navigator.prototype.hid;", **({"user_agent": ua} if ua else {}))
    assert page.evaluate("'hid' in navigator") is False
    page.click("#settingsBtn")
    page.click('[data-page="pageControls"]')
    page.click('[data-page="pageMotion"]')
    assert not page.is_visible("#padMotionBtn") and page.inner_text("#padMotionHint") == text
    ctx.close()
