"""프로젝트 사이트(docs/ 의 생성된 HTML) 검사: 링크와 앵커가 살아 있는지, 폰 폭에서 옆으로 넘치지 않는지."""
import functools
from html.parser import HTMLParser
import http.server
import inspect
import json
from pathlib import Path
import re
import threading

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"
SITE = "https://seungwook0417.github.io/switch2-remote/"
PAGES = [d + sub + "index.html" for sub in ("", "install/", "api/") for d in ("", "ko/")]


class _Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids, self.links = set(), []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.ids.add(a.get("id"))
        self.links += [a[k] for k in ("href", "src") if a.get(k)]


@pytest.mark.parametrize("name", PAGES)
def test_site_links_resolve(name):
    page, dead = _Page(DOCS / name), []
    for link in page.links:
        path, _, anchor = link.partition("#")
        if path.startswith(SITE):
            target = DOCS / path[len(SITE):]
        elif "://" in path:
            continue
        else:
            target = (DOCS / name).parent / path if path else DOCS / name
        if target.is_dir():
            target /= "index.html"
        if not target.is_file() or (anchor and anchor not in _Page(target).ids):
            dead.append(link)
    assert not dead


def test_sitemap_lists_every_page():
    locs = re.findall(r"<loc>(.*?)</loc>", (DOCS / "sitemap.xml").read_text(encoding="utf-8"))
    assert sorted(locs) == sorted(SITE + p.removesuffix("index.html") for p in PAGES)


def test_api_reference_matches_the_server():
    """API 문서에 서버의 HTTP 경로와 WebSocket 메시지(보내는 것 · 받는 것)가 빠짐없이 있고 서버에 없는 것은 없음. 고를 수 있는 값도 서버와 같음."""
    if not hasattr(pytest.importorskip("aiohttp"), "__version__"):
        pytest.skip("aiohttp 없음")
    from test_slots import server
    routes = {(r.method, r.resource.canonical) for r in server.make_app().router.routes() if r.method != "HEAD"}
    commands = set(re.findall(r'"(\w+)" in data', inspect.getsource(server.ws_handler))) | {"input", "motion"}
    answers = {a or b for a, b in re.findall(r'(?:json\.dumps\(|msg = )\{\s*"(\w+)"|_wake_reply\(sock, "(\w+)"', inspect.getsource(server))}  # 받는 메시지의 첫 키
    for lang in ("", "ko/"):
        page, file = (json.loads((DOCS / lang / "api" / f).read_text(encoding="utf-8")) for f in ("page.json", "openapi.json"))
        assert {(m.upper(), p) for p, ops in page["paths"].items() for m in ops if m != "additionalOperations"} == routes
        messages = {(m, p.removeprefix("/ws#")) for p, ops in page["paths"].items() for m in ops.get("additionalOperations", {})}
        assert {n for m, n in messages if m == "SEND"} == commands
        # 내려받는 파일: 다른 도구가 읽을 수 있는 3.1 이고, 메시지는 모두 스키마로 있음
        schemas = file["components"]["schemas"]
        assert file["openapi"] == "3.1.1" and {(m.upper(), p) for p, ops in file["paths"].items() for m in ops} == routes
        assert {s for s in schemas if s.endswith("Message")} == {n.title().replace("_", "") + "Message" for _, n in messages}
        got = [schemas[n.title() + "Message"] for m, n in messages if m == "RECEIVE"] + [s for n, s in schemas.items() if n.endswith("Reply")]
        assert {next(iter(v["properties"])) for s in got for v in s.get("oneOf", [s])} == answers
        assert set(schemas["Button"]["enum"]) == server.VALID_BUTTONS and schemas["ControllerType"]["enum"] == list(server.MODES)
        assert schemas["Quality"]["enum"] == list(server.QUALITIES) and schemas["LinkAddMessage"]["properties"]["ttl"]["enum"] == list(server.LINK_TTLS)


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def base():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Handler, directory=str(DOCS)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("width", [360, 390, 1280])
@pytest.mark.parametrize("name", PAGES)
def test_site_fits_the_screen(browser, base, name, width):
    """본문이 화면 폭을 넘지 않고(긴 명령은 상자 안에서만 스크롤), 그림이 모두 뜸."""
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.goto(base + name.removesuffix("index.html"))
    if "api/" in name:  # 접힌 항목을 모두 펼쳐서 잼. 이 사이트에는 서버가 없으니 요청을 보내는 단추가 없어야 함
        page.wait_for_selector(".opblock")
        page.evaluate("document.querySelectorAll('.opblock-summary-control').forEach((b) => b.click())")
        page.wait_for_function("document.querySelectorAll('.opblock-body').length === document.querySelectorAll('.opblock').length")
        page.evaluate("document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        assert page.locator(".try-out").count() == 0
    page.evaluate("document.querySelectorAll('img').forEach((i) => { i.loading = 'eager'; })")
    page.wait_for_function("[...document.images].every((i) => i.complete)")
    assert page.evaluate("[...document.images].filter((i) => !i.naturalWidth).map((i) => i.src)") == []
    wide = page.evaluate("""[...document.querySelectorAll('body *')].filter((e) => !e.closest('pre, svg, .skip')
        && e.getBoundingClientRect().right > document.documentElement.clientWidth + 1)
        .map((e) => e.tagName + '.' + e.className).slice(0, 5)""")
    assert wide == [] and page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.close()
