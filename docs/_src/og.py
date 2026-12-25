"""Builds docs/images/site/og.png and og.ko.png (1200x630 Open Graph previews).

Run from the repository root:  python docs/_src/og.py .
Uses Playwright Chromium to render static SVGs built in the style and palette of
docs/images/wiki/hero.svg (no logos, game art, product photos, or latency claims).
"""
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
OUT = REPO / "docs/images/site"

COPY = {
    "en": {
        "file": "og.png",
        "lang": "en",
        "meta": "Open source · MIT",
        "headline": "One Switch 2, played from anywhere",
        "sub": "Browser or Moonlight · Stock console · Friends join via link",
        "bt": "Bluetooth controller",
        "host": "LINUX HOST",
        "video": "WebRTC video",
        "input": "input",
        "c1": "Switch 2 in its dock",
        "c1s": "stock firmware, nothing installed",
        "c2": "Linux box next to it",
        "c2s": "capture card + Bluetooth adapter",
        "c3": "Phone, tablet, or PC",
        "c3s": "plays in the browser",
    },
    "ko": {
        "file": "og.ko.png",
        "lang": "ko",
        "meta": "오픈 소스 · MIT",
        "headline": "Switch 2 한 대를 어디서나",
        "sub": "브라우저와 Moonlight · 순정 본체 그대로 · 링크로 친구와 함께",
        "bt": "블루투스 컨트롤러",
        "host": "리눅스 호스트",
        "video": "WebRTC 영상",
        "input": "입력",
        "c1": "독에 꽂힌 Switch 2",
        "c1s": "정식 펌웨어 그대로, 설치 없음",
        "c2": "옆에 둔 리눅스 박스",
        "c2s": "캡처카드 + 블루투스 어댑터",
        "c3": "폰·태블릿·PC",
        "c3s": "브라우저에서 바로 플레이",
    },
}


def build_svg(c):
    lang_attr = ' xml:lang="ko"' if c["lang"] == "ko" else ""
    h_track = "-1.5px" if c["lang"] == "ko" else "-1px"
    return f'''<svg xmlns="http://www.w3.org/2000/svg"{lang_attr} viewBox="0 0 1200 630" width="1200" height="630">
<style>
  * {{ box-sizing: border-box; }}
  text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif; fill: #e8edf2; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }}
  .brand {{ font-size: 26px; font-weight: 700; fill: #5aa9ff; letter-spacing: -.02em; }}
  .meta {{ font-size: 19px; font-weight: 500; fill: #a2abb6; text-anchor: end; }}
  .h1 {{ font-size: 54px; font-weight: 700; letter-spacing: {h_track}; fill: #e8edf2; }}
  .sub {{ font-size: 23px; font-weight: 400; fill: #a2abb6; }}
  .dev {{ fill: #1e252e; stroke: #56606c; stroke-width: 2; }}
  .pill {{ fill: #171c23; stroke: #323a44; stroke-width: 1.5; }}
  .cap {{ font-size: 21px; font-weight: 600; text-anchor: middle; fill: #e8edf2; }}
  .cap2 {{ font-size: 17px; fill: #a2abb6; text-anchor: middle; }}
  .lbl {{ font-size: 17px; font-weight: 500; text-anchor: middle; }}
  .lv {{ fill: #5aa9ff; }}
  .li {{ fill: #ff9d45; }}
  .pt {{ font-size: 15px; text-anchor: middle; fill: #e8edf2; }}
  .hl {{ font-size: 13px; font-weight: 600; fill: #a2abb6; }}
  .tv {{ stroke: #5aa9ff; stroke-width: 3; fill: none; stroke-dasharray: 8 10; }}
  .ti {{ stroke: #ff9d45; stroke-width: 3; fill: none; }}
  .bt {{ stroke: #ff9d45; stroke-width: 2.5; fill: none; stroke-dasharray: 3 7; stroke-linecap: round; opacity: .85; }}
  .wave {{ stroke: #ff9d45; stroke-width: 2.5; fill: none; stroke-linecap: round; opacity: .8; }}
  .ab {{ fill: rgba(20, 24, 30, .45); stroke: rgba(255, 255, 255, .82); stroke-width: 1.5; }}
  .led {{ fill: #3fb950; }}
</style>
<defs>
  <marker id="av" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path fill="#5aa9ff" d="M0 0L10 5L0 10z"/></marker>
  <marker id="ai" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path fill="#ff9d45" d="M0 0L10 5L0 10z"/></marker>
  <clipPath id="scr"><rect x="910" y="226" width="292" height="140" rx="16"/></clipPath>
</defs>

<rect width="1200" height="630" fill="#0e1116"/>
<rect x="0" y="0" width="1200" height="4" fill="#5aa9ff"/>

<text class="brand mono" x="68" y="80">switch2-remote</text>
<text class="meta" x="1132" y="78">{c["meta"]}</text>
<text class="h1" x="68" y="152">{c["headline"]}</text>
<text class="sub" x="68" y="198">{c["sub"]}</text>

<line x1="68" y1="234" x2="1132" y2="234" stroke="#252c36" stroke-width="1.5"/>

<g transform="translate(-5.4, 150) scale(0.92)">
  <!-- Bluetooth arc: host -> console -->
  <path class="bt" d="M716 198Q478 96 244 202" marker-end="url(#ai)"/>
  <text class="lbl li" x="480" y="180">{c["bt"]}</text>

  <!-- Generic console in dock -->
  <rect class="dev" x="120" y="212" width="180" height="112" rx="14"/>
  <rect x="132" y="224" width="156" height="88" rx="6" fill="#07080b"/>
  <rect class="dev" x="100" y="280" width="220" height="92" rx="14"/>
  <circle class="led" cx="292" cy="354" r="5"/>

  <!-- HDMI: console -> capture card -->
  <path class="tv" d="M320 330H492" marker-end="url(#av)"/>
  <text class="lbl lv mono" x="408" y="314">HDMI</text>

  <!-- Linux host box -->
  <rect class="dev" x="496" y="318" width="46" height="26" rx="5"/>
  <rect class="dev" x="540" y="228" width="200" height="144" rx="16"/>
  <text class="hl" x="556" y="252">{c["host"]}</text>
  <rect class="pill" x="556" y="264" width="168" height="28" rx="8"/><text class="pt mono" x="640" y="283">encoder</text>
  <rect class="pill" x="556" y="298" width="168" height="28" rx="8"/><text class="pt mono" x="640" y="317">mediamtx</text>
  <rect class="pill" x="556" y="332" width="168" height="28" rx="8"/><text class="pt mono" x="640" y="351">nxbt</text>
  <path d="M716 228V200" stroke="#56606c" stroke-width="3" stroke-linecap="round"/>
  <path class="wave" d="M727 190a14 14 0 0 1 0 18M733 184a22 22 0 0 1 0 30"/>

  <!-- WebRTC video & input -->
  <path class="tv" d="M740 262H892" marker-end="url(#av)"/>
  <text class="lbl lv" x="818" y="246">{c["video"]}</text>
  <path class="ti" d="M896 344H744" marker-end="url(#ai)"/>
  <text class="lbl li" x="818" y="370">{c["input"]}</text>

  <!-- Generic phone with geometric scene (no game art) -->
  <rect class="dev" x="896" y="214" width="320" height="164" rx="28"/>
  <g clip-path="url(#scr)">
    <rect x="910" y="226" width="292" height="140" fill="#cfe5f8"/>
    <circle cx="1162" cy="256" r="14" fill="#f6c453"/>
    <g fill="#fff"><ellipse cx="1010" cy="252" rx="22" ry="9"/><ellipse cx="1024" cy="246" rx="14" ry="9"/><ellipse cx="1100" cy="272" rx="16" ry="6"/></g>
    <path d="M910 332Q960 292 1010 332T1110 332T1210 332V366H910z" fill="#93c48b"/>
    <rect x="910" y="338" width="292" height="28" fill="#5b9a52"/>
    <ellipse cx="1056" cy="339" rx="11" ry="2.5" fill="#1d3b1a" opacity=".35"/>
    <rect x="1046" y="318" width="20" height="20" rx="4" fill="#d9532c"/>
    <circle class="ab" cx="948" cy="328" r="20"/><circle cx="948" cy="328" r="9" fill="rgba(255,255,255,.75)"/>
    <circle class="ab" cx="1170" cy="306" r="8"/><circle class="ab" cx="1154" cy="322" r="8"/><circle class="ab" cx="1170" cy="338" r="8"/>
    <circle class="ab" cx="1186" cy="322" r="8" fill="rgba(255,255,255,.88)"/>
  </g>

  <text class="cap" x="210" y="418">{c["c1"]}</text><text class="cap2" x="210" y="446">{c["c1s"]}</text>
  <text class="cap" x="640" y="418">{c["c2"]}</text><text class="cap2" x="640" y="446">{c["c2s"]}</text>
  <text class="cap" x="1056" y="418">{c["c3"]}</text><text class="cap2" x="1056" y="446">{c["c3s"]}</text>
</g>
</svg>'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        for c in COPY.values():
            html = (
                "<!doctype html><html><head><meta charset='utf-8'>"
                "<style>html,body{margin:0;padding:0;width:1200px;height:630px;overflow:hidden;background:#0e1116}</style>"
                f"</head><body>{build_svg(c)}</body></html>"
            )
            page.set_content(html, wait_until="load")
            page.evaluate("() => document.fonts.ready")
            raw = page.screenshot(type="png", full_page=False)
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            dest = OUT / c["file"]
            img.save(dest, format="PNG", optimize=True)
            print(dest, img.size, dest.stat().st_size, "bytes")
        browser.close()


if __name__ == "__main__":
    main()
