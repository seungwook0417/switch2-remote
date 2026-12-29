"""프로젝트 사이트(docs/ 의 생성된 HTML) 검사: 링크와 앵커가 살아 있는지, 폰 폭에서 옆으로 넘치지 않는지."""
import functools
from html.parser import HTMLParser
import http.server
from pathlib import Path
import re
import threading

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"
SITE = "https://seungwook0417.github.io/switch2-remote/"
PAGES = ["index.html", "ko/index.html", "install/index.html", "ko/install/index.html"]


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
    page.evaluate("document.querySelectorAll('img').forEach((i) => { i.loading = 'eager'; })")
    page.wait_for_function("[...document.images].every((i) => i.complete)")
    assert page.evaluate("[...document.images].filter((i) => !i.naturalWidth).map((i) => i.src)") == []
    wide = page.evaluate("""[...document.querySelectorAll('body *')].filter((e) => !e.closest('pre, svg, .skip')
        && e.getBoundingClientRect().right > document.documentElement.clientWidth + 1)
        .map((e) => e.tagName + '.' + e.className).slice(0, 5)""")
    assert wide == [] and page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.close()
