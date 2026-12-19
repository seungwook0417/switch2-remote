"""선명하게(WebGL2 CAS): 기본 꺼짐, 켜면 캔버스가 영상 자리를 그대로 덮고 가장자리만 또렷해짐, 못 쓰면 <video> 로 돌아감.
영상은 캔버스로 만든 합성 스트림(회색 바탕 + 가장자리가 부드러운 밝은 상자 + 왼쪽 위 빨간 표시)."""
import pytest

from test_web import INIT, _open, base, browser  # noqa: F401 (base · browser 는 픽스처)

FEED = """
window.__feed = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'); let n = 0;
  const paint = () => { x.filter = 'none'; x.fillStyle = '#404040'; x.fillRect(0, 0, w, h);
    x.filter = 'blur(1px)'; x.fillStyle = '#d0d0d0'; x.fillRect(w / 4, h / 4, w / 2, h / 2);
    x.filter = 'none'; x.fillStyle = '#c00000'; x.fillRect(0, 0, 20, 20);
    x.fillStyle = n++ % 2 ? '#404040' : '#414141'; x.fillRect(w - 2, h - 2, 2, 2); };  // 프레임이 계속 나오게 한 점을 바꿈
  paint(); setInterval(paint, 33); video.srcObject = c.captureStream(30); return video.play(); };
// 같은 프레임의 원본(<video>)과 결과(캔버스)를 읽음: 가운데 가로줄의 빨강 값, 왼쪽 위 점
window.__grab = () => new Promise((res) => video.requestVideoFrameCallback(() => { const w = video.videoWidth, h = video.videoHeight;
  const c = document.createElement('canvas'); c.width = w; c.height = h * 2; const x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(video, 0, 0); if (!sharpCanvas.hidden) x.drawImage(sharpCanvas, 0, h);
  const row = (y) => [...x.getImageData(0, y, w, 1).data].filter((_, i) => i % 4 === 0);
  res({ hidden: sharpCanvas.hidden, size: [sharpCanvas.width, sharpCanvas.height], src: row(h / 2), out: row(h + h / 2),
    srcTL: [...x.getImageData(5, 5, 1, 1).data], outTL: [...x.getImageData(5, h + 5, 1, 1).data] }); }));
"""
RECTS = "[video, sharpCanvas].map((e) => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })"


def _steepest(row):
    return max(abs(a - b) for a, b in zip(row, row[1:]))


def _settings(page):
    page.click("#settingsBtn")
    page.click('[data-page="pageDisplay"]')


def test_off_by_default_then_sharper_edges_in_the_same_place(browser, base):
    ctx, page = _open(browser, base, INIT + FEED, viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page.evaluate("window.__feed(320, 180)")
    off = page.evaluate("window.__grab()")
    assert off["hidden"] and page.evaluate("getComputedStyle(sharpCanvas).display") == "none", "기본은 <video> 그대로"
    _settings(page)
    assert not page.is_checked("#sharpenOpt") and not page.is_visible("#sharpenAmt")
    assert page.evaluate("window.sharpenTiming()") is None

    page.click("#sharpenOpt")
    page.wait_for_function("!sharpCanvas.hidden")
    assert page.is_visible("#sharpenAmt") and page.evaluate("localStorage.getItem('sharpen')") == "1"
    on = page.evaluate("window.__grab()")
    assert on["size"] == [320, 180], "캔버스는 영상 원본 크기"
    rects = page.evaluate(RECTS)
    assert rects[0] == rects[1] and page.evaluate("getComputedStyle(sharpCanvas).objectFit") == "contain"
    assert on["outTL"][0] > 150 and on["outTL"][1] < 40 and on["srcTL"][0] > 150, "위아래가 뒤집히지 않음(빨간 표시는 왼쪽 위)"
    assert abs(on["out"][160] - on["src"][160]) <= 2 and abs(on["out"][5] - on["src"][5]) <= 2, "고른 면은 그대로"
    mid = _steepest(on["out"])
    assert mid > _steepest(on["src"]), "부드러운 가장자리가 더 가팔라짐"

    # 세기: 0% 도 조금은 선명하게(CAS 의 가장 약한 값), 100% 가 가장 셈. 값은 저장됨
    page.evaluate("sharpenAmt.value = 0; sharpenAmt.dispatchEvent(new Event('input'))")
    low = _steepest(page.evaluate("window.__grab()")["out"])
    page.evaluate("sharpenAmt.value = 100; sharpenAmt.dispatchEvent(new Event('input'))")
    high = _steepest(page.evaluate("window.__grab()")["out"])
    assert _steepest(on["src"]) < low < mid < high
    assert page.inner_text("#sharpenVal") == "100%" and page.evaluate("localStorage.getItem('sharpenAmt')") == "100"

    # 처리 시간은 진단 화면에 보임
    timing = page.evaluate("window.sharpenTiming()")
    assert float(timing["draw"]) < 50 and timing["late"] >= 0
    row = page.evaluate("diagRows(null).find((r) => r.key === 'sharpen')")
    assert row["name"] == "선명하게" and row["val"].startswith("그리기 ") and row["val"].endswith(" ms 늦음")

    # 영상이 끊기면 마지막 그림을 남기지 않고, 다시 오면 다시 그림
    page.evaluate("video.srcObject = null")
    page.wait_for_function("sharpCanvas.hidden")
    page.evaluate("window.__feed(640, 360)")
    page.wait_for_function("!sharpCanvas.hidden && sharpCanvas.width === 640")

    page.reload()  # 켠 채로 다시 열면 켜진 채로
    page.click("#start")
    page.evaluate("window.__feed(320, 180)")
    page.wait_for_function("!sharpCanvas.hidden")
    _settings(page)
    assert page.is_checked("#sharpenOpt") and page.input_value("#sharpenAmt") == "100"
    page.click("#sharpenOpt")
    assert page.evaluate("sharpCanvas.hidden") and not page.is_visible("#sharpenAmt")
    ctx.close()


def test_canvas_follows_the_video_in_portrait_with_touch_controls(browser, base):
    ctx, page = _open(browser, base, INIT + FEED + "try { localStorage.setItem('sharpen', '1'); } catch {}",
                      viewport={"width": 390, "height": 844}, has_touch=True)
    page.evaluate("window.__feed(320, 180)")
    page.wait_for_function("!sharpCanvas.hidden")
    for tp in (False, True):
        page.evaluate("(on) => document.body.classList.toggle('tp-on', on)", tp)
        rects = page.evaluate(RECTS)
        assert rects[0] == rects[1], f"tp-on={tp}"
    assert rects[1][3] == pytest.approx(390 * 9 / 16, abs=1), "세로 화면 + 화면 컨트롤러: 영상은 위쪽 16:9 칸"
    # 캔버스는 누름을 가로채지 않음: 그 자리의 누름은 전처럼 <video> 가 받음
    assert page.evaluate("document.elementFromPoint(195, 100).id") == "video"
    ctx.close()


def test_without_webgl2_the_plain_video_stays(browser, base):
    no_gl = "const gc = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...a) { return k === 'webgl2' ? null : gc.call(this, k, ...a); };"
    ctx, page = _open(browser, base, INIT + FEED + no_gl + "try { localStorage.setItem('sharpen', '1'); } catch {}",
                      viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page.evaluate("window.__feed(320, 180)")
    assert page.evaluate("window.__grab()")["hidden"]
    _settings(page)
    assert not page.is_checked("#sharpenOpt") and page.is_disabled("#sharpenOpt")
    assert page.inner_text("#sharpenHint") == "이 브라우저에서는 쓸 수 없어 원래 화면으로 보여 줍니다(WebGL2 필요)."
    ctx.close()


def test_lost_graphics_context_shows_the_plain_video_until_it_returns(browser, base):
    ctx, page = _open(browser, base, INIT + FEED + "try { localStorage.setItem('sharpen', '1'); } catch {}", viewport={"width": 1280, "height": 720})
    page.evaluate("window.__feed(320, 180)")
    page.wait_for_function("!sharpCanvas.hidden")
    page.evaluate("window.__ext = sharpCanvas.getContext('webgl2').getExtension('WEBGL_lose_context'); window.__ext.loseContext()")
    page.wait_for_function("sharpCanvas.hidden")
    page.evaluate("sharpenOpt.click(); sharpenOpt.click()")  # 잃은 동안 껐다 켜도 못 쓰는 것으로 굳지 않음
    page.wait_for_timeout(200)
    assert page.evaluate("sharpCanvas.hidden && sharpenOpt.checked && !sharpenOpt.disabled"), "되살아나기 전에는 그리지 않음"
    page.evaluate("window.__ext.restoreContext()")
    page.wait_for_function("!sharpCanvas.hidden")
    out = page.evaluate("window.__grab()")
    assert _steepest(out["out"]) > _steepest(out["src"])
    ctx.close()
