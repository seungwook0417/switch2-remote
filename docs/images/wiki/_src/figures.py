"""Wiki figures: writes docs/images/wiki/fig-*.svg (English) and fig-*.ko.svg (Korean).

Run from the repository root:  python docs/images/wiki/_src/figures.py
Every figure is a plain SVG with CSS animation in <style>, so it plays inside <img> on GitHub.
Light and dark follow prefers-color-scheme; prefers-reduced-motion stops every animation.
Generic shapes only: no logos, product photos or official artwork.
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent

BASE_CSS = """
svg{--bg:#f6f7f9;--card:#fff;--line:#cfd5dd;--fg:#16181d;--mut:#575e69;--vid:#0a66c2;--inp:#b85400;--rum:#a2307f;--ok:#1a7f37;--bad:#c4302b;--dev:#e9ecf0;--devs:#a9b0ba;--hi:#0a66c2;--tint:#e6eef8;--scr:#0b0d10}
@media (prefers-color-scheme:dark){svg{--bg:#0e1116;--card:#171c23;--line:#3a434e;--fg:#e8edf2;--mut:#a2abb6;--vid:#5aa9ff;--inp:#ff9d45;--rum:#ec7fd0;--ok:#3fb950;--bad:#ff7b72;--dev:#1e252e;--devs:#56606c;--hi:#5aa9ff;--tint:#1a2636;--scr:#05070a}}
text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;fill:var(--fg);font-size:19px}
.m{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}
.b{font-weight:700}.mut{fill:var(--mut)}.c{text-anchor:middle}.r{text-anchor:end}
.cv{fill:var(--vid)}.ci{fill:var(--inp)}.cr{fill:var(--rum)}.cok{fill:var(--ok)}.cbad{fill:var(--bad)}.chi{fill:var(--hi)}
.bg{fill:var(--bg)}.node{fill:var(--card);stroke:var(--line);stroke-width:1.5}.dev{fill:var(--dev);stroke:var(--devs);stroke-width:2}
.tint{fill:var(--tint)}.scr{fill:var(--scr)}.hiS{stroke:var(--hi);stroke-width:3;fill:none}
.ln{fill:none;stroke-width:3;stroke-linecap:round}.lv{stroke:var(--vid)}.li{stroke:var(--inp)}.lr{stroke:var(--rum)}.lm{stroke:var(--mut)}.lh{stroke:var(--hi)}.lok{stroke:var(--ok)}.lbad{stroke:var(--bad)}
.tr{opacity:.28}.dash{stroke-dasharray:3 7}
.flow{stroke-dasharray:8 10;animation:march .6s linear infinite}
.pulse{animation:pulse 2.4s ease-in-out infinite}
.mv{fill:var(--vid)}.mi{fill:var(--inp)}.mr{fill:var(--rum)}.mm{fill:var(--mut)}.cmut{fill:var(--mut)}.mh{fill:var(--hi)}
@keyframes march{from{stroke-dashoffset:18}to{stroke-dashoffset:0}}
@keyframes pulse{0%,100%{opacity:.3}50%{opacity:1}}
"""
REDUCED = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
MARKERS = "".join(
    f'<marker id="a{k}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path class="m{k}" d="M0 0L10 5L0 10z"/></marker>'
    for k in "virmh")


def tw(s, size=19):
    """Rough text width: Hangul and other wide glyphs ~1em, Latin ~0.56em."""
    return sum(size * (1.0 if ord(ch) > 0x2e80 else 0.36 if ch in " .,:;'|!il" else 0.52) for ch in s)


class Fig:
    def __init__(self, name, w, h, lang, title, desc):
        self.name, self.w, self.h, self.lang = name, w, h, lang
        self.title, self.desc = title, desc
        self.parts, self.css, self.uid = [], [], 0

    def t(self, en, ko):
        return ko if self.lang == "ko" else en

    def id(self, p="i"):
        self.uid += 1
        return f"{p}{self.uid}"

    def add(self, s):
        self.parts.append(s)
        return self

    def text(self, x, y, s, cls="", size=None, extra=""):
        st = f' style="font-size:{size}px"' if size else ""
        if st and ' style="' in extra:  # merge into one style attribute (duplicates break the SVG)
            st, extra = "", extra.replace(' style="', f' style="font-size:{size}px;', 1)
        self.add(f'<text x="{x:g}" y="{y:g}" class="{cls}"{st}{extra}>{escape(s)}</text>')

    def lines(self, x, y, rows, cls="", size=19, lh=None):
        lh = lh or round(size * 1.35)
        for i, s in enumerate(rows):
            self.text(x, y + i * lh, s, cls, size)

    def wrap(self, s, maxw, size):
        """Greedy word wrap by estimated width."""
        rows, cur = [], ""
        for w in s.split(" "):
            nxt = f"{cur} {w}".strip()
            if cur and tw(nxt, size) > maxw:
                rows.append(cur); cur = w
            else:
                cur = nxt
        return rows + [cur]

    def rect(self, x, y, w, h, cls="node", rx=12, extra=""):
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" class="{cls}"{extra}/>')

    def path(self, d, cls, marker=None, extra=""):
        m = f' marker-end="url(#a{marker})"' if marker else ""
        self.add(f'<path d="{d}" class="{cls}"{m}{extra}/>')

    def flow(self, d, color="v", animate=True, marker=True, both=False):
        """A connection: faint track with arrowhead, plus marching dashes in the flow direction."""
        mk = f' marker-end="url(#a{color})"' if marker else ""
        if both:
            mk += f' marker-start="url(#a{color})"'
        self.add(f'<path d="{d}" class="ln l{color} tr"{mk}/>')
        if animate:
            self.add(f'<path d="{d}" class="ln l{color} flow"/>')

    def check(self, x, y, ok=True, r=11):
        c = "ok" if ok else "bad"
        mark = f"M{x-5} {y}l4 4 7-8" if ok else f"M{x-5} {y-5}l10 10M{x+5} {y-5}l-10 10"
        self.add(f'<circle cx="{x}" cy="{y}" r="{r}" class="c{c}" opacity=".16"/><path d="{mark}" class="ln l{c}" style="stroke-width:2.6"/>')

    def num(self, x, y, n, r=17):
        self.add(f'<circle cx="{x}" cy="{y}" r="{r}" class="chi"/><text x="{x}" y="{y+6.5}" class="c b" style="font-size:18px;fill:var(--bg)">{n}</text>')

    def steps_css(self, n, period=1.6):
        """Highlight boxes with class st0..st(n-1) one after another."""
        total = n * period
        on = 100 / n
        self.css.append(f"@keyframes hl{n}{{0%,{on-1:.2f}%{{stroke:var(--hi);stroke-width:3}}{on:.2f}%,100%{{stroke:var(--line);stroke-width:1.5}}}}")
        for i in range(n):
            self.css.append(f".st{i}{{animation:hl{n} {total:g}s linear {i*period:g}s infinite}}")

    def svg(self):
        style = BASE_CSS + "".join(self.css) + REDUCED
        lang = ' xml:lang="ko"' if self.lang == "ko" else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg"{lang} viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-labelledby="t d">'
                f'<title id="t">{escape(self.title)}</title><desc id="d">{escape(self.desc)}</desc>'
                f"<style>{style}</style><defs>{MARKERS}</defs>"
                f'<rect class="bg" width="{self.w}" height="{self.h}" rx="20"/>' + "".join(self.parts) + "</svg>\n")

    # ---- drawn objects (generic shapes) ----
    def console(self, x, y, w=200, asleep=False):
        th = w * .56
        self.rect(x + w * .07, y, w * .86, th, "dev", 12)
        self.rect(x + w * .12, y + w * .05, w * .76, th - w * .1, "scr", 5)
        if asleep:
            self.text(x + w * .5, y + th * .55, "z z", "c mut b", 22)
        self.rect(x, y + w * .32, w, w * .44, "dev", 14)
        self.add(f'<circle cx="{x + w*.88:g}" cy="{y + w*.66:g}" r="4.5" class="cok"/>')
        return y + w * .76

    def phone(self, x, y, w, h, screen="scene"):
        r = min(w, h) * .16
        self.rect(x, y, w, h, "dev", r)
        ins = min(w, h) * .07
        sx, sy, sw, sh = x + ins, y + ins, w - 2 * ins, h - 2 * ins
        if screen == "scene":
            self.scene(sx, sy, sw, sh, r * .6)
        elif screen == "dark":
            self.rect(sx, sy, sw, sh, "scr", r * .6)
        return sx, sy, sw, sh

    def scene(self, x, y, w, h, rx=8):
        cid = self.id("clip")
        g = h / 140
        self.add(f'<clipPath id="{cid}"><rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:g}"/></clipPath><g clip-path="url(#{cid})">'
                 f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="#cfe5f8"/>'
                 f'<circle cx="{x + w*.86:g}" cy="{y + h*.22:g}" r="{12*g:g}" fill="#f6c453"/>'
                 f'<path d="M{x:g} {y+h*.76:g}Q{x+w*.17:g} {y+h*.48:g} {x+w*.34:g} {y+h*.76:g}T{x+w*.68:g} {y+h*.76:g}T{x+w:g} {y+h*.76:g}V{y+h:g}H{x:g}z" fill="#93c48b"/>'
                 f'<rect x="{x:g}" y="{y+h*.8:g}" width="{w:g}" height="{h*.2:g}" fill="#5b9a52"/>'
                 f'<rect x="{x+w*.47:g}" y="{y+h*.8-18*g:g}" width="{18*g:g}" height="{18*g:g}" rx="{3*g:g}" fill="#d9532c"/></g>')

    def box(self, x, y, w, h, title, sub=(), cls="node", tsize=20, ssize=17, mono_title=False):
        self.rect(x, y, w, h, cls)
        cx = x + w / 2
        n = 1 + len(sub)
        top = y + h / 2 - (n - 1) * 12 + 6
        self.text(cx, top, title, "c b" + (" m" if mono_title else ""), tsize)
        for i, s in enumerate(sub):
            self.text(cx, top + 26 + i * 23, s, "c mut", ssize)

    def server(self, x, y, w=190, h=130, title=None, sub=()):
        self.rect(x, y, w, h, "dev", 14)
        self.text(x + w / 2, y + 40, title or self.t("Linux host", "리눅스 호스트"), "c b", 19)
        for i, s in enumerate(sub):
            self.text(x + w / 2, y + 68 + i * 23, s, "c mut", 16)

    def dongle(self, x, y, waves=True):
        self.rect(x, y, 34, 20, "dev", 4)
        if waves:
            self.add(f'<path d="M{x+40} {y-2}a12 12 0 0 1 0 24M{x+47} {y-8}a20 20 0 0 1 0 36" class="ln li pulse" style="stroke-width:2.5"/>')

    def pad(self, x, y, s=1.0, labels=False):
        """Generic two-grip gamepad, about 240x150 at s=1, top-left at x,y."""
        tf = f'transform="translate({x:g} {y:g}) scale({s:g})"'
        self.add(f'<g {tf}><path class="dev" d="M70 10H170C205 10 222 30 228 62L240 120C245 146 222 160 200 148L176 126H64L40 148C18 160-5 146 0 120L12 62C18 30 35 10 70 10Z"/>'
                 '<path class="mm" d="M50 52h12v12h12v12H62v12H50V76H38V64h12z" opacity=".75"/>'
                 '<circle cx="190" cy="52" r="8" class="mm" opacity=".75"/><circle cx="174" cy="68" r="8" class="mm" opacity=".75"/>'
                 '<circle cx="206" cy="68" r="8" class="mm" opacity=".75"/><circle cx="190" cy="84" r="8" class="mm" opacity=".75"/>'
                 '<circle cx="92" cy="98" r="15" class="tint" stroke="var(--devs)" stroke-width="2"/><circle cx="148" cy="98" r="15" class="tint" stroke="var(--devs)" stroke-width="2"/>'
                 '<rect x="98" y="50" width="16" height="7" rx="3" class="mm" opacity=".6"/><rect x="126" y="50" width="16" height="7" rx="3" class="mm" opacity=".6"/></g>')

    def tablet(self, x, y, w, h, screen="scene"):
        self.rect(x, y, w, h, "dev", 16)
        self.scene(x + 10, y + 10, w - 20, h - 20, 6) if screen == "scene" else self.rect(x + 10, y + 10, w - 20, h - 20, "scr", 6)

    def laptop(self, x, y, w=150):
        h = w * .6
        self.rect(x + w * .08, y, w * .84, h, "dev", 8)
        self.scene(x + w * .12, y + w * .04, w * .76, h - w * .08, 3)
        self.rect(x, y + h, w, w * .07, "dev", 4)

    def cloud(self, x, y, label):
        self.add(f'<path class="node" d="M{x+40} {y+80}H{x+190}C{x+225} {y+80} {x+232} {y+38} {x+200} {y+30}C{x+196} {y+2} {x+150} {y-8} {x+128} {y+16}C{x+108} {y-4} {x+62} {y+4} {x+60} {y+36}C{x+20} {y+38} {x+12} {y+80} {x+40} {y+80}Z"/>')
        self.text(x + 118, y + 56, label, "c b", 17)


# ------------------------------------------------------------------ figures

def fig_hardware(lang):
    f = Fig("hardware", 1200, 470, lang, f_t(lang, "What goes where", "무엇을 어디에 연결하나"),
            f_t(lang, "The Switch 2 sits in its dock. An HDMI cable goes from the dock to a capture card, the capture card plugs into a USB 3 port on the Linux host, and a Bluetooth adapter on the host stays within a few meters of the Switch. Phones, tablets and PCs reach the host over the LAN or Tailscale.",
                "Switch 2는 독에 꽂아 둡니다. 독의 HDMI를 캡처카드에 잇고, 캡처카드는 리눅스 호스트의 USB 3 포트에 꽂습니다. 호스트의 블루투스 어댑터는 Switch에서 몇 미터 안에 둡니다. 폰·태블릿·PC는 LAN이나 Tailscale로 호스트에 접속합니다."))
    t = f.t
    bottom = f.console(60, 170, 220)
    f.lines(170, bottom + 44, [t("Switch 2 in its dock", "독에 꽂은 Switch 2"), t("TV mode, HDMI out", "TV 모드, HDMI 출력")], "c", 18)
    f.flow("M280 318H396", "v")
    f.text(338, 302, "HDMI", "c m cv b", 17)
    f.rect(400, 300, 104, 36, "dev", 7)
    f.lines(452, 372, [t("Capture card", "캡처카드"), "1080p60 · UVC"], "c", 18)
    f.flow("M504 318H616", "v")
    f.text(560, 302, "USB 3", "c b cv", 18)
    f.text(560, 352, t("not USB 2", "USB 2는 안 됨"), "c mut", 15)
    f.server(620, 228, 240, 180, None, ["x86-64 · Docker", t("Intel iGPU (VAAPI)", "Intel 내장 GPU (VAAPI)")])
    f.dongle(800, 206)
    f.add('<path d="M816 196Q520 40 230 160" class="ln li dash" style="stroke-width:2.5" marker-end="url(#ai)"/>')
    f.text(520, 90, t("Bluetooth adapter: keep it within a few meters", "블루투스 어댑터: Switch에서 몇 미터 안에"), "c ci b", 18)
    f.flow("M864 318H952", "v", both=False)
    f.flow("M952 344H864", "i")
    f.text(908, 296, t("LAN or", "LAN 또는"), "c mut", 16)
    f.text(908, 376, "Tailscale", "c mut", 16)
    f.phone(962, 196, 196, 104)
    f.tablet(990, 318, 140, 96)
    f.lines(1060, 446, [t("Browser on a phone, tablet, or PC", "폰·태블릿·PC의 브라우저")], "c", 18)
    return f


def fig_install(lang):
    f = Fig("install-steps", 1200, 490, lang, f_t(lang, "Install in six steps", "설치 여섯 단계"),
            f_t(lang, "Download compose.yml and .env, set devices in .env if needed, run the environment check, start the stack, pair on the Switch, and open the page on port 8080.",
                "compose.yml과 .env를 받고, 필요하면 .env에 장치를 적고, 환경을 점검하고, 실행하고, Switch에서 페어링한 뒤 8080 포트의 페이지를 엽니다."))
    t = f.t
    steps = [
        (t("Download two files", "파일 두 개 받기"), t("Into an empty folder on the host", "호스트의 빈 폴더에"), ["curl … -o compose.yml", "     … -o .env"]),
        (t("Edit .env (optional)", ".env 고치기 (필요할 때)"), t("Devices, TOKEN, Moonlight", "장치 · TOKEN · Moonlight"), ["VIDEO_DEVICE=/dev/video0", "#COMPOSE_PROFILES=moonlight"]),
        (t("Check the environment", "환경 점검"), t("Bluetooth, capture card, VAAPI", "블루투스·캡처카드·VAAPI"), ["docker compose run --rm", "  nxbt check"]),
        (t("Start", "실행"), t("Three containers start", "컨테이너 세 개가 뜸"), ["docker compose up -d"]),
        (t("Pair on the Switch", "Switch에서 페어링"), t("Change Grip/Order, then press A", "잡는 방법/순서 변경 → A"), []),
        (t("Open the page", "페이지 열기"), t("Press Start, add to Home Screen", "시작 → 홈 화면에 추가"), ["http://<server-ip>:8080"]),
    ]
    f.steps_css(len(steps))
    bw, bh = 352, 186
    for i, (title, desc, code) in enumerate(steps):
        x = 40 + (i % 3) * (bw + 32)
        y = 30 + (i // 3) * (bh + 64)
        f.rect(x, y, bw, bh, f"node st{i}")
        f.num(x + 34, y + 38, i + 1)
        f.text(x + 64, y + 45, title, "b", 21)
        f.text(x + 24, y + 84, desc, "mut", 17)
        if code:
            f.rect(x + 20, y + 102, bw - 40, 28 + 24 * len(code), "tint", 8)
            f.lines(x + 34, y + 126, code, "m", 15, 24)
        if i == 4:
            f.add(f'<g transform="translate({x+30} {y+108})"><rect width="120" height="62" rx="6" class="scr"/><rect x="14" y="14" width="28" height="34" rx="5" class="mh" opacity=".9"/><rect x="50" y="20" width="56" height="7" rx="3" fill="#fff" opacity=".7"/><rect x="50" y="34" width="40" height="7" rx="3" fill="#fff" opacity=".45"/></g>')
            f.text(x + 168, y + 146, t("press A", "A 누르기"), "b chi", 20)
        if i in (0, 1, 3, 4):
            if i % 3 != 2:
                f.flow(f"M{x+bw+4} {y+bh/2}H{x+bw+28}", "h", animate=False)
    f.flow(f"M{40+2*(bw+32)+bw/2} {30+bh+4}V{30+bh+32}H{40+bw/2}V{30+bh+60}", "h", animate=False)
    return f


def fig_pairing(lang):
    f = Fig("pairing", 1200, 450, lang, f_t(lang, "First pairing", "첫 페어링"),
            f_t(lang, "On the Switch 2 open System Settings, Controllers and Accessories, Change Grip/Order. The server joins as a Pro Controller; if it does not appear, press L and R together on the page. Press A on the Switch to close the screen. Later restarts reconnect by themselves.",
                "Switch 2에서 설정 → 컨트롤러와 주변기기 → 컨트롤러 잡는 방법/순서 변경을 엽니다. 서버가 Pro 컨트롤러로 붙습니다. 나타나지 않으면 페이지에서 L과 R을 함께 누릅니다. Switch에서 A로 화면을 닫습니다. 그 뒤로는 다시 시작해도 저절로 붙습니다."))
    t = f.t
    f.steps_css(3, 2.0)
    cols = [40, 420, 800]
    # 1. the Switch screen
    f.rect(cols[0], 30, 360, 300, "node st0")
    f.num(cols[0] + 34, 66, 1)
    f.text(cols[0] + 64, 73, t("On the Switch 2", "Switch 2에서"), "b", 21)
    f.rect(cols[0] + 30, 100, 300, 130, "scr", 8)
    f.add(f'<g style="fill:#e8edf2">' + "".join(f'<text x="{cols[0]+50}" y="{136+i*30}" style="font-size:17px;fill:#e8edf2">{escape(s)}</text>' for i, s in enumerate([t("System Settings", "설정"), t("→ Controllers and Accessories", "→ 컨트롤러와 주변기기"), t("→ Change Grip/Order", "→ 컨트롤러 잡는 방법/순서 변경")])) + "</g>")
    f.lines(cols[0] + 30, 270, [t("Keep this screen open", "이 화면을 연 채로 둡니다")], "mut", 17)
    # 2. server joins
    f.rect(cols[1], 30, 360, 300, "node st1")
    f.num(cols[1] + 34, 66, 2)
    f.text(cols[1] + 64, 73, t("The server joins", "서버가 붙음"), "b", 21)
    f.server(cols[1] + 30, 104, 150, 96, "nxbt", [])
    f.dongle(cols[1] + 150, 92)
    f.flow(f"M{cols[1]+196} {150}H{cols[1]+300}", "i")
    f.pad(cols[1] + 262, 112, .36)
    f.lines(cols[1] + 30, 236, [t("Shows up as a Pro Controller.", "Pro 컨트롤러로 나타납니다."), t("Not there? Press L + R together", "안 보이면 페이지에서"), t("on the page (Q + E on a keyboard).", "L + R 동시에 (키보드 Q + E).")], "", 17, 27)
    # 3. press A
    f.rect(cols[2], 30, 360, 300, "node st2")
    f.num(cols[2] + 34, 66, 3)
    f.text(cols[2] + 64, 73, t("Press A on the Switch", "Switch에서 A"), "b", 21)
    f.rect(cols[2] + 30, 100, 300, 130, "scr", 8)
    for i in range(4):
        cls = "mh" if i == 0 else "mm"
        f.add(f'<rect x="{cols[2]+56+i*66}" y="128" width="46" height="62" rx="8" class="{cls}" opacity="{1 if i == 0 else .35}"/>')
    f.add(f'<text x="{cols[2]+79}" y="214" class="c b" style="font-size:16px;fill:#e8edf2">1P</text>')
    f.lines(cols[2] + 30, 270, [t("The screen closes. Done.", "화면이 닫히면 끝.")], "", 17)
    f.flow(f"M{cols[0]+364} 180H{cols[1]-4}", "h", animate=False)
    f.flow(f"M{cols[1]+364} 180H{cols[2]-4}", "h", animate=False)
    f.rect(40, 352, 1120, 76, "tint", 12)
    f.lines(64, 384, [t("Later restarts reconnect by themselves. To pair again: open Change Grip/Order, then Settings → Switch connection → Re-pair,",
                        "다시 시작하면 저절로 다시 붙습니다. 다시 페어링하려면 잡는 방법/순서 변경을 열고 설정 → 스위치 연결 → 다시 페어링,"),
                      t("or run PAIR=1 docker compose up -d once. Do not run Update Controllers on the Switch.",
                        "또는 PAIR=1 docker compose up -d를 한 번 실행. Switch에서 컨트롤러 업데이트는 하지 마세요.")], "", 17, 26)
    return f


def fig_access(lang):
    f = Fig("remote-access", 1200, 545, lang, f_t(lang, "Three ways to open the page", "페이지를 여는 세 가지 길"),
            f_t(lang, "Plain http on the LAN gives video, the on-screen controller and the keyboard. Tailscale serve or a reverse proxy adds HTTPS, which browsers need for gamepads, screen wake lock and tilt control.",
                "LAN의 평문 http로는 영상, 화면 컨트롤러, 키보드가 됩니다. Tailscale serve나 리버스 프록시로 HTTPS를 더하면 브라우저가 패드, 화면 꺼짐 방지, 기울이기 조작도 허용합니다."))
    t = f.t
    cols = [t("Video", "영상"), t("Touch · keys", "터치·키"), t("Gamepad", "패드"), t("Tilt", "기울이기")]
    for i, c in enumerate(cols):
        f.text(870 + i * 92, 44, c, "c mut b", 16)
    rows = [
        (t("Home LAN", "집 LAN"), "http://<server-ip>:8080", t("router", "공유기"), [1, 1, 0, 0], t("Nothing to set up", "설정 없음")),
        ("Tailscale", "https://<host>.<tailnet>.ts.net", "tailnet", [1, 1, 1, 1], "sudo tailscale serve --bg http://127.0.0.1:8080"),
        (t("Reverse proxy", "리버스 프록시"), "https://<your-domain>", "Caddy · nginx", [1, 1, 1, 1], t("Pass the Host header; set TOKEN", "Host 헤더 전달, TOKEN 설정")),
    ]
    for r, (name, url, mid, oks, note) in enumerate(rows):
        y = 70 + r * 148
        f.rect(30, y, 1140, 132, "node")
        f.text(54, y + 36, name, "b", 21)
        f.text(54, y + 64, url, "m mut", 15)
        f.text(54, y + 104, note, "m" if r == 1 else "mut", 14 if r == 1 else 16)
        f.phone(470, y + 30, 100, 56)
        f.flow(f"M576 {y+58}H616", "v")
        f.rect(620, y + 38, 116, 40, "tint", 20)
        f.text(678, y + 64, mid, "c", 15)
        f.flow(f"M740 {y+58}H776", "v")
        f.rect(780, y + 32, 34, 52, "dev", 6)
        for i, ok in enumerate(oks):
            f.check(870 + i * 92, y + 66, bool(ok))
    f.lines(30, 530, [t("HTTPS is what turns on gamepads, screen wake lock, and tilt control. Without login, keep the page on your LAN or tailnet.",
                        "패드·화면 꺼짐 방지·기울이기는 HTTPS에서만 켜집니다. 로그인이 없으니 LAN이나 tailnet 안에서만 여세요.")], "mut", 16)
    return f


def fig_playscreen(lang):
    f = Fig("play-screen", 1200, 540, lang, f_t(lang, "The play screen", "플레이 화면"),
            f_t(lang, "Map of the play screen: status line at the top left, controller, fullscreen and settings buttons at the top right, the seat bar at the top center when there are two or more adapters, and the on-screen controller over the picture.",
                "플레이 화면 지도: 왼쪽 위 상태 줄, 오른쪽 위 컨트롤러·전체 화면·설정 버튼, 어댑터가 둘 이상이면 가운데 위 자리 바, 화면 위 화면 컨트롤러."))
    t = f.t
    X, Y, W, H = 250, 60, 700, 390
    sx, sy, sw, sh = f.phone(X, Y, W, H)
    f.add(f'<rect x="{sx+14}" y="{sy+14}" width="250" height="20" rx="4" fill="#0b0d10" opacity=".55"/>')
    for i in range(3):
        f.add(f'<rect x="{sx+sw-46-i*44}" y="{sy+10}" width="36" height="36" rx="8" fill="#0b0d10" opacity=".6" stroke="#fff" stroke-opacity=".6"/>')
    f.add(f'<rect x="{sx+sw/2-80}" y="{sy+12}" width="160" height="30" rx="15" fill="#0b0d10" opacity=".55"/>')
    f.add(f'<text x="{sx+sw/2}" y="{sy+33}" class="c b" style="font-size:15px;fill:#fff">1P 2P 3P 4P</text>')
    st = 'fill="rgba(11,13,16,.45)" stroke="rgba(255,255,255,.8)" stroke-width="1.5"'
    f.add(f'<circle cx="{sx+80}" cy="{sy+sh-90}" r="42" {st}/><circle cx="{sx+80}" cy="{sy+sh-90}" r="18" fill="rgba(255,255,255,.8)"/>')
    f.add(f'<path d="M{sx+150} {sy+sh-120}h22v22h22v22h-22v22h-22v-22h-22v-22h22z" {st}/>')
    cx, cy = sx + sw - 130, sy + sh - 120
    for dx, dy in ((0, -28), (-28, 0), (28, 0), (0, 28)):
        f.add(f'<circle cx="{cx+dx}" cy="{cy+dy}" r="15" {st}/>')
    f.add(f'<circle cx="{sx+sw-60}" cy="{sy+sh-60}" r="34" {st}/>')
    for i in range(5):
        f.add(f'<circle cx="{sx+sw/2-100+i*50}" cy="{sy+70}" r="15" {st}/>')
    f.add(f'<rect x="{sx+14}" y="{sy+44}" width="64" height="20" rx="4" fill="#c4302b" opacity=".85"/>')
    callouts = [
        (sx + 140, sy + 24, 40, 96, t("Status line", "상태 줄"), t("Switch · video · input · pad", "Switch·영상·입력·패드"), "start"),
        (sx + 46, sy + 54, 40, 190, t("Unstable network mark", "네트워크 불안정 표시"), t("loss ≥ 2% or RTT ≥ 150 ms", "손실 2%↑ 또는 RTT 150 ms↑"), "start"),
        (sx + 80, sy + sh - 90, 40, 330, t("Stick, D-pad", "스틱, D-pad"), t("slide and drag", "밀고 끌기"), "start"),
        (sx + sw - 90, sy + 28, 1160, 96, t("Controller, fullscreen, settings", "컨트롤러·전체 화면·설정"), t("top right", "오른쪽 위"), "end"),
        (sx + sw / 2 + 60, sy + 27, 1160, 30, t("Seat bar (2+ adapters)", "자리 바 (어댑터 2개 이상)"), "", "end"),
        (sx + sw / 2 + 100, sy + 70, 1160, 190, t("− Capture Shake HOME +", "− 캡처 흔들기 HOME +"), "", "end"),
        (cx, cy, 1160, 330, t("A B X Y, right stick", "A B X Y, 오른쪽 스틱"), t("multi-touch", "여러 손가락 동시에"), "end"),
    ]
    for px, py, lx, ly, a, b, anchor in callouts:
        ex = X - 12 if anchor == "start" else X + W + 12
        f.add(f'<path d="M{px:g} {py:g}L{ex} {ly-6}" class="ln lm" style="stroke-width:1.6"/><circle cx="{px:g}" cy="{py:g}" r="5" class="mh"/>')
        tx = 30 if anchor == "start" else 1170
        cls = "b" + ("" if anchor == "start" else " r")
        f.text(tx, ly, a, cls, 17)
        if b:
            f.text(tx, ly + 23, b, "mut" + ("" if anchor == "start" else " r"), 15)
    f.lines(600, 500, [t("On portrait and near-square screens the controls sit below the picture instead.", "세로·정사각형에 가까운 화면에서는 조작부가 영상 아래로 갑니다.")], "c mut", 17)
    return f


def fig_touch(lang):
    f = Fig("touch-controller", 1200, 400, lang, f_t(lang, "On-screen controller gestures", "화면 컨트롤러 조작"),
            f_t(lang, "Slide a finger across the D-pad for eight directions, drag a stick, press several buttons at once, and hold Shake. Size and opacity are under Settings, Controls, On-screen controller.",
                "D-pad는 손가락을 밀어 8방향, 스틱은 끌기, 버튼은 여러 개를 동시에, 흔들기는 누르고 있기. 크기와 불투명도는 설정 → 조작 → 화면 컨트롤러에서 바꿉니다."))
    t = f.t
    f.css.append("@keyframes slide{0%,10%{transform:translate(0,-34px)}30%{transform:translate(34px,0)}55%{transform:translate(0,34px)}80%,100%{transform:translate(-34px,0)}}"
                 "@keyframes drag{0%,15%{transform:translate(0,0)}40%{transform:translate(26px,-18px)}65%{transform:translate(-22px,20px)}90%,100%{transform:translate(0,0)}}"
                 "@keyframes tap{0%,20%,60%,100%{opacity:.25}30%,50%{opacity:1}}@keyframes tap2{0%,30%,70%,100%{opacity:.25}40%,60%{opacity:1}}"
                 "@keyframes hold{0%,20%{opacity:.25}30%,85%{opacity:1}95%,100%{opacity:.25}}@keyframes shake{0%,100%{transform:rotate(0)}25%{transform:rotate(-8deg)}75%{transform:rotate(8deg)}}"
                 ".fs{animation:slide 4s ease-in-out infinite alternate}.fd{animation:drag 3s ease-in-out infinite}.t1{animation:tap 2s infinite}.t2{animation:tap2 2s infinite}"
                 ".ho{animation:hold 3s infinite}.sh{transform-box:fill-box;transform-origin:center;animation:shake .17s linear infinite}")
    panels = [
        (t("Slide across the D-pad", "D-pad를 밀어서"), t("8 directions, no lifting", "떼지 않고 8방향")),
        (t("Drag a stick", "스틱을 끌어서"), t("analog, both sticks", "아날로그, 양쪽 스틱")),
        (t("Press buttons together", "버튼 여러 개 동시에"), t("multi-touch", "멀티터치")),
        (t("Hold Shake", "흔들기 누르고 있기"), t("top center button", "가운데 위 버튼")),
    ]
    for i, (a, b) in enumerate(panels):
        x = 30 + i * 288
        f.rect(x, 30, 270, 260, "node")
        cx, cy = x + 135, 140
        if i == 0:
            f.add(f'<path d="M{cx-22} {cy-66}h44v44h44v44h-44v44h-44v-44h-44v-44h44z" class="dev"/>')
            f.add(f'<g class="fs"><circle cx="{cx}" cy="{cy}" r="16" class="mh" opacity=".75"/></g>')
        elif i == 1:
            f.add(f'<circle cx="{cx}" cy="{cy}" r="62" class="dev"/>')
            f.add(f'<g class="fd"><circle cx="{cx}" cy="{cy}" r="26" class="mh" opacity=".8"/></g>')
        elif i == 2:
            for k, (dx, dy) in enumerate(((0, -40), (-40, 0), (40, 0), (0, 40))):
                cls = ' class="mh t1"' if k == 2 else ' class="mh t2"' if k == 3 else ' class="mm" opacity=".4"'
                f.add(f'<circle cx="{cx+dx}" cy="{cy+dy}" r="24"{cls}/>')
        else:
            f.add(f'<rect x="{cx-60}" y="{cy-26}" width="120" height="52" rx="26" class="mh ho"/>')
            f.text(cx, cy + 7, t("Shake", "흔들기"), "c b", 19, ' style="fill:var(--bg)"')
            f.add(f'<g class="sh"><rect x="{cx-14}" y="{cy+46}" width="28" height="48" rx="6" class="dev"/></g>')
        f.text(cx, 252, a, "c b", 18)
        f.text(cx, 276, b, "c mut", 16)
    f.lines(30, 340, [t("Settings → Controls → On-screen controller: button size 70–140% (default 100%), opacity 20–100% (default 60%).",
                        "설정 → 조작 → 화면 컨트롤러: 버튼 크기 70–140% (기본 100%), 불투명도 20–100% (기본 60%)."),
                      t("It shows by itself on touch screens without a gamepad, and hides when a gamepad connects.",
                        "패드가 없는 터치 화면에서 저절로 나오고, 패드를 연결하면 숨습니다.")], "", 17, 28)
    return f


KEYMAP = {"1": "ZL", "3": "ZR", "-": "−", "=": "+", "Q": "L", "E": "R", "W": "LS", "A": "LS", "S": "LS", "D": "LS",
          "T": "↑", "F": "←", "G": "↓", "H": "→", "I": "X", "J": "Y", "K": "B", "L": "A", "C": "L3", "V": "R3", "M": "~",
          "[": "◀", "]": "▶", "Enter": "A", "Bksp": "B", "Home": "HOME", "End": "CAP", "↑": "RS", "←": "RS", "↓": "RS", "→": "RS"}
GROUP = {"LS": "i", "RS": "i", "↑": "v", "←": "v", "↓": "v", "→": "v", "A": "h", "B": "h", "X": "h", "Y": "h",
         "L": "r", "R": "r", "ZL": "r", "ZR": "r", "L3": "i", "R3": "i", "−": "m", "+": "m", "HOME": "m", "CAP": "m", "~": "r", "◀": "m", "▶": "m"}


def fig_keyboard(lang):
    f = Fig("keyboard", 1200, 450, lang, f_t(lang, "Default keyboard mapping", "기본 키보드 배치"),
            f_t(lang, "W A S D is the left stick, the arrow keys the right stick, T F G H the D-pad, L or Enter is A, K or Backspace is B, I is X, J is Y, Q and E are L and R, 1 and 3 are ZL and ZR, minus and equals are − and +, Home and End are HOME and Capture, C and V click the sticks, M shakes, and the brackets switch seats.",
                "W A S D는 왼쪽 스틱, 방향키는 오른쪽 스틱, T F G H는 D-pad, L이나 Enter는 A, K나 Backspace는 B, I는 X, J는 Y, Q·E는 L·R, 1·3은 ZL·ZR, - 와 = 는 − 와 +, Home·End는 HOME·캡처, C·V는 스틱 누르기, M은 흔들기, 대괄호는 자리 바꾸기."))
    t = f.t
    f.css.append("@keyframes kp{0%,8%{opacity:1}12%,100%{opacity:0}}.kp{opacity:0;animation:kp 6s infinite}")
    u, g = 58, 6
    rows = [(["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", ("Bksp", 1.9)], 0),
            ([("Tab", 1.5), "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]"], 0),
            ([("Caps", 1.75), "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", ("Enter", 2.15)], 0),
            ([("Shift", 2.25), "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/"], 0)]
    seq = ["W", "Enter", "J", "T", "Q", "M", "↑", "Home"]
    x0, y0 = 30, 30
    pos = {}

    def key(x, y, w, k):
        m = KEYMAP.get(k)
        cls = "node" if m else "tint"
        f.rect(x, y, w, u, cls, 8)
        f.text(x + 9, y + 20, k, "mut" if m else "mut", 14)
        if m:
            grp = GROUP.get(m, "m")
            f.text(x + w / 2, y + 45, m, f"c b c{ {'i':'i','v':'v','h':'hi','r':'r','m':'mut'}[grp]}", 18)
        pos[k] = (x, y, w)

    for r, (keys, _) in enumerate(rows):
        x = x0 + r * 0
        y = y0 + r * (u + g)
        for k in keys:
            k, kw = (k if isinstance(k, tuple) else (k, 1))
            w = kw * u + (kw - 1) * g
            key(x, y, w, k)
            x += w + g
    # navigation cluster
    key(990, y0, 96, "Home")
    key(1092, y0, 96, "End")
    ay = y0 + 2 * (u + g)
    key(1060, ay, u, "↑")
    key(1060 - u - g, ay + u + g, u, "←")
    key(1060, ay + u + g, u, "↓")
    key(1060 + u + g, ay + u + g, u, "→")
    for i, k in enumerate(seq):
        x, y, w = pos[k]
        f.add(f'<rect x="{x}" y="{y}" width="{w}" height="{u}" rx="8" class="hiS kp" style="animation-delay:{i*.75}s"/>')
    legend = [("i", t("Sticks and stick clicks", "스틱·스틱 누르기")), ("v", "D-pad"), ("hi", "A B X Y"),
              ("r", t("L R ZL ZR, shake (~)", "L R ZL ZR, 흔들기(~)")), ("mut", t("− + HOME Capture, seats ◀ ▶", "− + HOME 캡처, 자리 ◀ ▶"))]
    x = 30
    for c, s in legend:
        f.add(f'<rect x="{x}" y="318" width="16" height="16" rx="4" class="c{c}"/>')
        f.text(x + 24, 332, s, "", 16)
        x += 44 + tw(s, 16)
    f.lines(30, 384, [t("Shift+F or Alt+Enter toggles fullscreen. Keys are ignored while a dialog or text field has focus, or with Ctrl, Alt, or Meta held.",
                        "Shift+F나 Alt+Enter로 전체 화면. 대화 상자·입력란에 초점이 있거나 Ctrl·Alt·Meta를 누르고 있으면 무시합니다."),
                      t("Settings → Controls → Button remapping changes any button key; sticks, M, and the brackets stay fixed.",
                        "설정 → 조작 → 버튼 재지정으로 버튼 키를 바꿀 수 있습니다. 스틱 키, M, 대괄호는 고정입니다.")], "mut", 16, 26)
    return f


def fig_gamepad(lang):
    f = Fig("ipad-dualsense", 1200, 500, lang, f_t(lang, "iPad and DualSense", "iPad와 DualSense"),
            f_t(lang, "Hold PS and Create until the light bar flashes, pick the controller in iPad Settings, Bluetooth, open the page in Safari over HTTPS and press any button. Face buttons follow position, Create plus Options is HOME, Create plus R3 is shake.",
                "PS와 Create를 라이트 바가 깜빡일 때까지 누르고, iPad 설정 → Bluetooth에서 고르고, Safari에서 HTTPS로 페이지를 연 뒤 아무 버튼이나 누릅니다. 얼굴 버튼은 위치 기준, Create + Options는 HOME, Create + R3는 흔들기."))
    t = f.t
    f.steps_css(4, 1.8)
    steps = [(t("Hold PS + Create", "PS + Create 누르기"), t("until the light bar flashes", "라이트 바가 깜빡일 때까지")),
             (t("iPad Settings → Bluetooth", "iPad 설정 → Bluetooth"), t("pick the controller (iPadOS 14.5+)", "컨트롤러 선택 (iPadOS 14.5 이상)")),
             (t("Safari over HTTPS", "Safari에서 HTTPS로"), t("add the page to the Home Screen", "홈 화면에 추가")),
             (t("Press any button", "아무 버튼이나"), t("the on-screen controller hides", "화면 컨트롤러가 숨음"))]
    for i, (a, b) in enumerate(steps):
        y = 30 + i * 104
        f.rect(30, y, 440, 90, f"node st{i}")
        f.num(66, y + 45, i + 1)
        f.text(100, y + 40, a, "b", 20)
        f.text(100, y + 68, b, "mut", 16)
    f.pad(640, 110, 1.45)
    # positional face buttons: bottom B, right A, left Y, top X
    gx, gy, s = 640, 110, 1.45
    for (bx, by, lab) in ((190, 52, "X"), (174, 68, "Y"), (206, 68, "A"), (190, 84, "B")):
        f.text(gx + bx * s, gy + by * s + 6, lab, "c b", 15, ' style="fill:var(--bg)"')
    notes = [
        (gx + 190 * s, gy + 40 * s, 1170, 60, t("Face buttons by position", "얼굴 버튼은 위치대로"), t("bottom B, right A (like a Switch)", "아래 B, 오른쪽 A (Switch처럼)")),
        (gx + 120 * s, gy + 52 * s, 520, 410, "Create + Options = HOME", t("the PS button belongs to iPadOS", "PS 버튼은 iPadOS가 씀")),
        (gx + 148 * s, gy + 98 * s, 1170, 380, "Create + R3 = " + t("Shake", "흔들기"), "L1 R1 = L R · L2 R2 = ZL ZR"),
        (gx + 30 * s, gy + 30 * s, 520, 60, t("No Capture button:", "캡처 버튼 없음:"), t("tap it on the on-screen controller", "화면 컨트롤러에서 누르기")),
    ]
    for px, py, lx, ly, a, b in notes:
        anchor_r = lx > 900
        ex = lx - tw(a, 17) - 12 if anchor_r else lx + tw(a, 17) + 12
        f.add(f'<path d="M{px:g} {py:g}L{ex:g} {ly-6}" class="ln lm" style="stroke-width:1.6"/><circle cx="{px:g}" cy="{py:g}" r="5" class="mh"/>')
        f.text(lx, ly, a, "b" + (" r" if anchor_r else ""), 17)
        f.text(lx, ly + 23, b, "mut" + (" r" if anchor_r else ""), 15)
    f.lines(520, 484, [t("Rumble does not work in iPad Safari, so a blue edge flash stands in. Tilt uses the iPad's own sensors.",
                         "iPad Safari는 진동이 안 되어 파란 테두리로 대신합니다. 기울이기는 iPad 센서를 씁니다.")], "mut", 15)
    return f


def fig_rumble(lang):
    f = Fig("rumble-motion", 1200, 430, lang, f_t(lang, "Rumble and motion", "진동과 모션"),
            f_t(lang, "Rumble goes from the Switch through the server to the gamepad, or to phone vibration, or to a blue edge flash on iPad. Shake is a button on every input; tilt control sends the phone's sensors as controller motion over HTTPS.",
                "진동은 Switch에서 서버를 거쳐 패드로, 패드가 없으면 폰 진동으로, iPad에서는 파란 테두리로 갑니다. 흔들기는 모든 입력에 버튼이 있고, 기울이기는 HTTPS에서 폰 센서를 컨트롤러 모션으로 보냅니다."))
    t = f.t
    f.css.append("@keyframes buzz{0%,100%{transform:translate(0,0)}25%{transform:translate(-2px,1px)}75%{transform:translate(2px,-1px)}}.bz{animation:buzz .12s linear infinite}"
                 "@keyframes edge{0%,40%,100%{opacity:.1}50%,70%{opacity:1}}.eg{animation:edge 1.6s infinite}"
                 "@keyframes tilt{0%,100%{transform:rotate(-14deg)}50%{transform:rotate(14deg)}}.tl{transform-box:fill-box;transform-origin:center;animation:tilt 3s ease-in-out infinite}")
    f.rect(30, 30, 640, 370, "node")
    f.text(54, 68, t("Rumble", "진동"), "b", 22)
    f.console(50, 110, 110)
    f.flow("M166 160H206", "r")
    f.server(210, 110, 110, 100, "nxbt", ["HD Rumble"])
    outs = [(t("Gamepad rumbles", "패드 진동"), t("PC, Android, macOS", "PC·Android·macOS")), (t("Phone vibrates", "폰 진동"), t("fixed strength", "세기 고정")), (t("Blue edge flash", "파란 테두리"), "iPad Safari")]
    for i, (a, b) in enumerate(outs):
        y = 90 + i * 100
        f.flow(f"M324 160C350 160 350 {y+30} 370 {y+30}", "r")
        if i == 0:
            f.add('<g class="bz">'); f.pad(376, y, .32); f.add("</g>")
        elif i == 1:
            f.add(f'<g class="bz"><rect x="388" y="{y+4}" width="34" height="56" rx="7" class="dev"/></g>')
        else:
            f.add(f'<rect x="380" y="{y+6}" width="64" height="48" rx="6" class="scr"/><rect x="380" y="{y+6}" width="64" height="48" rx="6" fill="none" stroke="#3b82f6" stroke-width="4" class="eg"/>')
        f.text(462, y + 26, a, "b", 16)
        f.text(462, y + 48, b, "mut", 14)
    f.lines(54, 384, [t("Low band → strong motor, high band → weak motor.", "낮은 대역 → 강한 모터, 높은 대역 → 약한 모터.")], "mut", 15)
    f.rect(690, 30, 480, 370, "node")
    f.text(714, 68, t("Motion", "모션"), "b", 22)
    f.text(714, 110, t("Shake (hold)", "흔들기 (누르고 있기)"), "b", 18)
    rows = [(t("Gamepad", "패드"), "− + R3"), (t("Touch", "터치"), t("Shake button", "흔들기 버튼")), (t("Keyboard", "키보드"), "M")]
    for i, (a, b) in enumerate(rows):
        f.text(714, 144 + i * 30, a, "mut", 16)
        f.text(830, 144 + i * 30, b, "b", 16)
    f.text(714, 260, t("Tilt control (HTTPS)", "기울여 조작 (HTTPS)"), "b", 18)
    f.lines(714, 290, [t("Settings → Controls → Motion → Tilt device to control.", "설정 → 조작 → 모션 → 기기 기울여 조작."), t("Calibrate zero sets the angle you hold as level.", "영점 맞추기는 지금 각도를 수평으로."), t("A gamepad's own gyro cannot be read.", "패드 자체 자이로는 못 읽습니다.")], "", 15, 24)
    f.add('<g class="tl"><rect x="1010" y="120" width="120" height="66" rx="14" class="dev"/></g>')
    f.text(1070, 222, t("tilt", "기울이기"), "c mut", 15)
    return f


def fig_quality(lang):
    f = Fig("auto-quality", 1200, 436, lang, f_t(lang, "How auto quality steps", "자동 화질이 움직이는 방식"),
            f_t(lang, "When packet loss of 2% or more or a round-trip time of 150 ms or more lasts 15 seconds, auto quality lowers the preset one step. After 60 stable seconds it raises one step, never above the preset you picked. With a GPU encoder each device steps on its own.",
                "패킷 손실 2% 이상이나 왕복 시간 150 ms 이상이 15초 이어지면 자동 화질이 프리셋을 한 단계 낮춥니다. 60초 동안 안정되면 한 단계 올리되, 고른 프리셋보다 높이지는 않습니다. GPU 인코더에서는 기기마다 따로 움직입니다."))
    t = f.t
    levels = ["1080p60 · 10M", "1080p60 · 6M", "720p60 · 5M", "720p30 · 2.5M", "540p30 · 1.2M"]
    X0, X1, Y0, dy = 220, 1160, 60, 56
    for i, s in enumerate(levels):
        y = Y0 + i * dy
        f.text(200, y + 6, s, "r m", 15)
        f.add(f'<path d="M{X0} {y}H{X1}" class="ln lm dash" style="stroke-width:1.2;opacity:.5"/>')
    pts = [(220, 0), (420, 0), (420, 1), (520, 1), (520, 2), (760, 2), (760, 1), (1000, 1), (1000, 0), (1160, 0)]
    d = "M" + " L".join(f"{x} {Y0 + l*dy}" for x, l in pts)
    f.add(f'<path d="{d}" class="ln lv" style="stroke-width:4"/>')
    f.css.append(f"@keyframes run{{from{{stroke-dashoffset:0}}to{{stroke-dashoffset:-100}}}}.run{{stroke-dasharray:3 97;animation:run 8s linear infinite}}")
    f.add(f'<path d="{d}" pathLength="100" class="ln lh run" style="stroke-width:12"/>')
    f.add(f'<rect x="300" y="{Y0+5*dy-10}" width="240" height="40" rx="8" class="cbad" opacity=".14"/>')
    f.text(420, Y0 + 5 * dy + 16, t("loss ≥ 2% or RTT ≥ 150 ms", "손실 2%↑ 또는 RTT 150 ms↑"), "c cbad b", 15)
    f.text(420, Y0 + 5 * dy + 42, t("for 15 s → one step down", "15초 → 한 단계 내림"), "c mut", 15)
    f.add(f'<rect x="620" y="{Y0+5*dy-10}" width="260" height="40" rx="8" class="cok" opacity=".14"/>')
    f.text(750, Y0 + 5 * dy + 16, t("60 s stable → one step up", "60초 안정 → 한 단계 올림"), "c cok b", 15)
    f.text(750, Y0 + 5 * dy + 42, t("never above the preset you picked", "고른 프리셋보다 높이지 않음"), "c mut", 15)
    f.text(1160, 30, t("Settings → Auto quality (on by default). With a GPU encoder, each device on its own", "설정 → 자동 화질 (기본 켜짐). GPU 인코더에서는 기기마다 따로"), "r mut", 16)
    return f


def fig_latency(lang):
    f = Fig("latency", 1200, 340, lang, f_t(lang, "What the delay numbers include", "지연 수치에 들어가는 것"),
            f_t(lang, "Video delay in Diagnostics is receive buffer plus decode plus half the network round trip. Input delay is half the round trip to the server. Capture and encoding, the display, and Bluetooth to the Switch (about 8 to 16 ms) are not included.",
                "진단의 영상 지연은 수신 버퍼 + 디코드 + 네트워크 왕복의 절반, 입력 지연은 서버까지 왕복의 절반입니다. 캡처·인코딩, 디스플레이, Switch 까지의 블루투스(약 8–16 ms)는 들어가지 않습니다."))
    t = f.t

    def seg(x, y, w, label, cls, counted=True):
        if counted:
            f.rect(x, y, w, 52, cls, 6)
        else:
            f.rect(x, y, w, 52, "tint", 6, ' stroke="var(--devs)" stroke-dasharray="5 5"')
        f.text(x + w / 2, y + 32, label, "c b" if counted else "c mut", 15)

    f.text(30, 54, t("Video", "영상"), "b", 20)
    seg(150, 30, 200, t("capture + encode", "캡처 + 인코딩"), "", False)
    seg(356, 30, 240, t("buffer ≈ 10 ms", "버퍼 ≈ 10 ms"), "cv")
    seg(602, 30, 160, t("decode < 1 ms", "디코드 < 1 ms"), "cv")
    seg(768, 30, 160, t("network ≈ 1 ms", "전송 ≈ 1 ms"), "cv")
    seg(934, 30, 236, t("display", "화면 표시"), "", False)
    f.text(30, 174, t("Input", "입력"), "b", 20)
    seg(150, 150, 220, t("network ≈ 1 ms", "전송 ≈ 1 ms"), "ci")
    seg(376, 150, 300, t("Bluetooth ≈ 8–16 ms", "블루투스 ≈ 8–16 ms"), "", False)
    seg(682, 150, 300, t("game reacts", "게임 반응"), "", False)
    f.add('<style>.cv,.ci{opacity:.9}</style>')
    f.add('<rect x="150" y="250" width="22" height="22" rx="5" class="cv"/>')
    f.text(182, 267, t("counted in Settings → Diagnostics", "설정 → 진단에 들어감"), "", 16)
    f.add('<rect x="540" y="250" width="22" height="22" rx="5" class="tint" stroke="var(--devs)" stroke-dasharray="4 4"/>')
    f.text(572, 267, t("not counted: film the screens to measure it all", "안 들어감: 전체는 화면을 촬영해서 잽니다"), "", 16)
    f.text(150, 312, t("Example values from our wired LAN setup. Treat the numbers as a lower bound and for comparing networks.", "예시 값은 유선 LAN 인 저희 환경. 하한값이자 네트워크 비교용으로 보세요."), "mut", 15)
    return f


def fig_wake(lang):
    f = Fig("wake", 1200, 470, lang, f_t(lang, "Register once, then wake from the page", "한 번 등록하고 페이지에서 깨우기"),
            f_t(lang, "Register once: put the Switch 2 to sleep, press Register Switch Wake in Settings, Switch connection, and within 30 seconds press HOME on a Switch 2 controller registered on that console. Then the Wake Switch button turns the console on and the controller reconnects, usually within 10 seconds.",
                "한 번 등록: Switch 2를 절전으로 두고, 설정 → 스위치 연결에서 스위치 깨우기 등록을 누르고, 30초 안에 그 본체에 등록된 Switch 2 컨트롤러의 HOME을 누릅니다. 그 뒤 스위치 깨우기 버튼이 본체를 켜고 컨트롤러가 보통 10초 안에 다시 붙습니다."))
    t = f.t
    f.steps_css(6, 1.5)
    f.text(30, 50, t("Register once", "한 번 등록"), "b", 22)
    reg = [(t("Put the Switch 2 to sleep", "Switch 2를 절전으로"), ""),
           (t("Settings → Switch connection", "설정 → 스위치 연결"), t("Register Switch Wake", "스위치 깨우기 등록")),
           (t("Within 30 s press HOME", "30초 안에 HOME"), t("on a Switch 2 controller", "Switch 2 컨트롤러에서"))]
    for i, (a, b) in enumerate(reg):
        x = 30 + i * 384
        f.rect(x, 70, 364, 140, f"node st{i}")
        f.num(x + 34, 108, i + 1)
        if i == 0:
            f.console(x + 262, 136, 84, asleep=True)
        elif i == 1:
            f.rect(x + 60, 150, 220, 40, "tint", 8)
            f.text(x + 170, 177, t("Register Switch Wake", "스위치 깨우기 등록"), "c b chi", 16)
        else:
            f.add(f'<rect x="{x+296}" y="128" width="44" height="72" rx="16" class="dev"/><circle cx="{x+318}" cy="172" r="8" class="mh pulse"/>')
        f.text(x + 64, 114, a, "b", 18)
        if b and i != 1:
            f.text(x + 64, 140, b, "mut", 16)
    f.text(30, 262, t("Use", "사용"), "b", 22)
    use = [(t("Wake Switch", "스위치 깨우기"), t("button in the middle of the page", "페이지 가운데 버튼")),
           (t("Signal sent for 2 s", "신호를 2초 보냄"), t("the one you recorded", "기록해 둔 신호")),
           (t("Console on, controller back", "본체 켜짐, 컨트롤러 연결"), t("usually within 10 s", "보통 10초 안"))]
    for i, (a, b) in enumerate(use):
        x = 30 + i * 384
        f.rect(x, 282, 364, 120, f"node st{i+3}")
        if i == 0:
            f.rect(x + 24, 300, 160, 48, "", 10, ' style="fill:#fff;stroke:var(--line)"')
            f.text(x + 104, 330, a, "c b", 16, ' style="fill:#16181d"')
            f.text(x + 24, 380, b, "mut", 16)
        else:
            f.text(x + 24, 330, a, "b", 18)
            f.text(x + 24, 358, b, "mut", 16)
            if i == 1:
                f.dongle(x + 280, 320)
            else:
                f.console(x + 284, 344, 64)
        if i < 2:
            f.flow(f"M{x+366} 342H{x+382}", "h", animate=False)
    f.lines(30, 440, [t("Needs a Switch 2 controller registered on that console and a Bluetooth 5.0 adapter with extended advertising. Wakes from sleep only.",
                        "그 본체에 등록된 Switch 2 컨트롤러와 확장 광고를 지원하는 블루투스 5.0 어댑터가 필요합니다. 절전에서만 깨어납니다.")], "mut", 15)
    return f


def fig_links(lang):
    f = Fig("share-links", 1200, 450, lang, f_t(lang, "Links for friends", "친구용 링크"),
            f_t(lang, "With TOKEN set, the admin creates a Watch link or a Play 2P link under Settings, Share links · Moonlight. The server checks the role on every request: a watcher gets video and sound only, a seat player controls one seat, and neither can change settings. Deleting a link disconnects everyone on it.",
                "TOKEN이 있으면 관리자가 설정 → 링크 공유 · Moonlight에서 관전 링크나 2P 조작 링크를 만듭니다. 서버가 요청마다 권한을 확인해 관전자는 영상·소리만, 자리 링크는 그 자리만 조작하고, 둘 다 설정은 못 바꿉니다. 링크를 지우면 그 링크로 들어온 모두가 끊깁니다."))
    t = f.t
    f.rect(30, 40, 300, 300, "node")
    f.text(54, 80, t("You (admin)", "나 (관리자)"), "b", 20)
    f.text(54, 108, "?k=<TOKEN>", "m mut", 15)
    f.phone(54, 130, 150, 84, "dark")
    f.lines(54, 250, [t("Settings → Share links · Moonlight", "설정 → 링크 공유 · Moonlight"), t("Create · Copy · Delete", "만들기 · 복사 · 지우기")], "", 14, 26)
    f.flow("M334 190H430", "h")
    f.server(434, 110, 250, 170, t("Server", "서버"), [t("checks the role", "권한을 확인"), t("on every request", "요청마다"), t("links in /config/links", "/config/links에 저장")])
    f.flow("M688 160C740 160 740 110 790 110", "v")
    f.flow("M688 230C740 230 740 290 790 290", "i")
    for y, title, sub, oks in ((50, t("Watch link", "관전 링크"), t("friend A", "친구 A"), [(t("video, sound", "영상·소리"), 1), (t("input", "입력"), 0), (t("settings", "설정"), 0)]),
                               (220, t("Play 2P link", "2P 조작 링크"), t("friend B", "친구 B"), [(t("video, sound", "영상·소리"), 1), (t("2P input", "2P 입력"), 1), (t("settings", "설정"), 0)])):
        f.rect(794, y, 376, 140, "node")
        f.text(818, y + 36, title, "b", 19)
        f.text(1150, y + 36, sub, "r mut", 15)
        x = 830
        for s, ok in oks:
            f.check(x, y + 82, bool(ok))
            f.text(x + 16, y + 88, s, "", 15)
            x += 46 + tw(s, 15)
    f.lines(30, 390, [t("Only when the server has TOKEN set. Delete a link and everyone using it disconnects. Up to 32 links.",
                        "서버에 TOKEN이 있을 때만. 링크를 지우면 그 링크로 들어온 모두가 끊깁니다. 최대 32개."),
                      t("Do not open a friend's link in your admin browser: it replaces your stored token.",
                        "친구 링크를 관리자 브라우저에서 열지 마세요. 저장된 토큰이 바뀝니다.")], "mut", 16, 26)
    return f


def fig_seats(lang):
    f = Fig("seats", 1200, 440, lang, f_t(lang, "One Bluetooth adapter per seat", "어댑터 하나에 자리 하나"),
            f_t(lang, "Each Bluetooth adapter on the server is one controller on the Switch, up to four seats. Each device or gamepad can drive a different seat; one device can switch seats with the 1P to 4P bar or a shortcut.",
                "서버의 블루투스 어댑터 하나가 Switch의 컨트롤러 하나이고, 최대 네 자리입니다. 기기나 패드마다 다른 자리를 맡을 수 있고, 기기 하나로는 1P–4P 바나 단축키로 자리를 바꿉니다."))
    t = f.t
    devs = [(t("Phone", "폰"), "1P"), (t("Tablet + gamepad", "태블릿 + 패드"), "2P"), (t("PC, gamepad A", "PC, 패드 A"), "3P"), (t("PC, gamepad B", "PC, 패드 B"), "4P")]
    cols = ["v", "i", "r", "h"]
    for i, (name, seat) in enumerate(devs):
        y = 40 + i * 84
        f.rect(30, y, 280, 68, "node")
        f.text(52, y + 42, name, "b", 17)
        f.text(290, y + 42, seat, f"r b c{cols[i] if cols[i] != 'h' else 'hi'}", 20)
        f.flow(f"M314 {y+34}H{470}", cols[i])
    f.rect(474, 30, 250, 350, "dev", 16)
    f.text(599, 66, t("Linux host", "리눅스 호스트"), "c b", 19)
    for i in range(4):
        y = 96 + i * 70
        f.rect(500, y, 198, 48, "node", 8)
        f.text(599, y + 31, t(f"adapter {i+1} → seat {i+1}", f"어댑터 {i+1} → 자리 {i+1}"), "c", 16)
        f.add(f'<path d="M728 {y+24}Q860 {y+24} 900 {210}" class="ln li dash" style="stroke-width:2.2"/>')
    f.console(900, 150, 220)
    f.text(1010, 340, "Switch 2", "c b", 18)
    f.lines(30, 410, [t("Experimental, tested with 4 adapters. One device taking turns: the 1P–4P bar, [ and ] on the keyboard, or hold − and press L / R.",
                        "실험적, 어댑터 4개로 확인. 기기 하나로 번갈아: 1P–4P 바, 키보드 [ ], 패드 − 누른 채 L / R.")], "mut", 15)
    return f


def fig_multipad(lang):
    f = Fig("multipad", 1200, 470, lang, f_t(lang, "Several gamepads: seats, turn rumble, follow the turn", "여러 패드: 자리, 차례 진동, 차례 따라가기"),
            f_t(lang, "Three panels. One: gamepads get 1P, 2P and 3P in the order they connect and keep that seat when they reconnect. Two: rumble goes only to the gamepad on that seat, so you feel your turn. Three: with Follow the Turn on, one idle gamepad moves to the seat that rumbles.",
                "세 칸입니다. 하나: 패드는 붙는 순서대로 1P, 2P, 3P 를 받고 다시 연결해도 그 자리로 돌아옵니다. 둘: 진동은 그 자리의 패드만 울려서 자기 차례를 알 수 있습니다. 셋: 차례 따라가기를 켜면 쉬고 있는 패드 하나가 울리는 자리로 넘어갑니다."))
    t = f.t
    cols = ["v", "i", "r"]
    heads = [t("Seats by themselves", "자리는 알아서"), t("Rumble on your turn", "내 차례에만 진동"), t("One gamepad, every seat", "패드 하나로 여러 자리")]
    for i, head in enumerate(heads):
        x = 30 + i * 390
        f.rect(x, 24, 360, 366, "node", 16)
        f.num(x + 34, 60, i + 1)
        f.text(x + 62, 67, head, "b", 20)

    def seat(x, y, n, on=True):  # 자리 표시
        f.rect(x, y, 54, 34, "tint" if on else "node", 17)
        f.text(x + 27, y + 24, f"{n}P", f"c b c{cols[n - 1]}" if on else "c mut", 17)

    def buzz(x, y):  # 울리는 패드 양옆의 떨림 줄
        f.add(f'<path d="M{x-10} {y+16}q-9 12 0 24M{x-24} {y+8}q-14 20 0 40M{x+106} {y+16}q9 12 0 24M{x+120} {y+8}q14 20 0 40" class="ln lr pulse" style="stroke-width:2.5"/>')

    # 1: 붙는 순서대로 1P · 2P · 3P
    for n in (1, 2, 3):
        y = 20 + n * 84
        f.pad(56, y, 0.4)
        f.flow(f"M170 {y+30}H290", cols[n - 1])
        seat(300, y + 13, n)
    if lang == "en":
        f.lines(54, 348, ["In the order they connect.", "Same seat after reconnecting."], "mut", 14, 19)
    else:
        f.lines(54, 356, ["붙는 순서대로. 다시 연결해도 같은 자리."], "mut", 14)
    # 2: 2P 차례 → 2P 패드만 울림
    for n in (1, 2, 3):
        y = 20 + n * 84
        f.pad(476, y, 0.4)
        seat(690, y + 13, n, n == 2)
        if n == 2:
            buzz(476, y)
            f.text(645, y + 36, t("2P's turn", "2P 차례"), "c b cr", 16)
    f.lines(444, 356, [t("Only the gamepad on that seat rumbles.", "그 자리의 패드만 울립니다.")], "mut", 14)
    # 3: 차례 따라가기
    f.pad(900, 112, 0.55)
    seat(836, 220, 1, False)
    f.flow("M896 237H1030", "r")
    seat(1040, 220, 2)
    f.text(963, 226, t("2P rumbles", "2P 가 울림"), "c cr", 14)
    f.lines(834, 278, [t("Off by default.", "기본은 꺼짐."), t("Settings → Seats & Switch connection →", "설정 → 자리 · 스위치 연결 →"), t("Follow the Turn (Moonlight: TURN_FOLLOW=1).", "차례 따라가기 (Moonlight: TURN_FOLLOW=1).")], "", 14, 19)
    f.lines(834, 344, [t("Moves only while the gamepad is idle and", "패드를 쉬는 동안, 다른 자리 하나만"), t("only one other seat rumbles.", "울릴 때만 넘어갑니다.")], "mut", 14, 19)
    f.lines(30, 420, [t("One Bluetooth adapter on the server per seat. iPad Safari has no gamepad rumble: use the Moonlight app there.",
                        "자리마다 서버의 블루투스 어댑터 하나. iPad Safari 는 패드 진동이 없습니다: iPad 에서는 Moonlight 앱을 쓰세요."),
                      t("Browser: press a gamepad button on the start screen (Chrome, Edge); other browsers need one tap. Moonlight: no tap.",
                        "브라우저: 시작 화면에서 패드 버튼을 누르면 됩니다(Chrome · Edge). 다른 브라우저는 화면을 한 번 누릅니다. Moonlight: 누를 것 없음.")], "mut", 15)
    return f


def fig_types(lang):
    f = Fig("controller-types", 1200, 380, lang, f_t(lang, "Controller types", "컨트롤러 종류"),
            f_t(lang, "Pro Controller, or one sideways Joy-Con L or R. Sideways, L and ZL send SL, R and ZR send SR, and the server turns stick and buttons so input stays screen-relative. Register with L plus R, sent as SL plus SR.",
                "Pro 컨트롤러, 또는 옆으로 쥔 조이콘 L·R 하나. 옆으로 쥐면 L·ZL은 SL, R·ZR은 SR로 가고, 서버가 스틱과 버튼을 돌려 입력이 화면 기준 그대로입니다. 등록은 L + R (SL + SR로 보냄)."))
    t = f.t
    f.rect(30, 30, 360, 250, "node")
    f.pad(90, 70, 1.0)
    f.text(210, 254, t("Pro Controller (default)", "Pro 컨트롤러 (기본)"), "c b", 18)
    for i, (name, side) in enumerate(((t("Joy-Con L, sideways", "조이콘 L (옆으로)"), "L"), (t("Joy-Con R, sideways", "조이콘 R (옆으로)"), "R"))):
        x = 410 + i * 380
        f.rect(x, 30, 360, 250, "node")
        f.rect(x + 60, 100, 240, 96, "dev", 48)
        f.add(f'<circle cx="{x+110}" cy="148" r="20" class="tint" stroke="var(--devs)" stroke-width="2"/>')
        for dx, dy in ((0, -18), (-18, 0), (18, 0), (0, 18)):
            f.add(f'<circle cx="{x+222+dx}" cy="{148+dy}" r="8" class="mm" opacity=".7"/>')
        f.add(f'<rect x="{x+100}" y="92" width="40" height="8" rx="4" class="mh"/><rect x="{x+200}" y="92" width="40" height="8" rx="4" class="mh"/>')
        f.text(x + 120, 84, "SL", "c b chi", 15)
        f.text(x + 220, 84, "SR", "c b chi", 15)
        f.text(x + 180, 254, name, "c b", 18)
    f.lines(30, 322, [t("Settings → Switch connection → Controller type. The seat then waits for registration: open Change Grip/Order on the Switch and press L + R.",
                        "설정 → 스위치 연결 → 컨트롤러 종류. 그 자리가 등록을 기다리면 Switch에서 잡는 방법/순서 변경을 열고 L + R."),
                      t("Sideways: L, ZL → SL and R, ZR → SR. Buttons the Joy-Con lacks are ignored. Input stays screen-relative.",
                        "옆으로: L·ZL → SL, R·ZR → SR. 조이콘에 없는 버튼은 무시. 입력은 화면 기준 그대로.")], "mut", 16, 26)
    return f


def fig_trouble(lang):
    f = Fig("troubleshooting", 1200, 610, lang, f_t(lang, "Where to look first", "먼저 볼 곳"),
            f_t(lang, "Start with Settings, Diagnostics. Then match the symptom: no picture, the Switch does not see the controller, gamepad not detected, input says WS, audio slightly off, or the check fails while running, each with its fix.",
                "설정 → 진단부터 엽니다. 그다음 증상에 맞춰: 화면이 안 나옴, Switch가 컨트롤러를 못 찾음, 패드가 안 잡힘, 입력이 WS, 소리가 조금 어긋남, 실행 중 점검 실패, 각각의 해결법."))
    t = f.t
    f.rect(30, 250, 250, 110, "node", 14, ' style="stroke:var(--hi);stroke-width:3"')
    f.lines(155, 292, [t("Settings →", "설정 →"), t("Diagnostics", "진단")], "c b", 20, 28)
    f.text(155, 346, t("OK · Check · Fail", "정상 · 주의 · 문제"), "c mut", 15)
    rows = [
        (t("No picture", "화면이 안 나옴"), t("Capture card on a USB 3 port; set VIDEO_DEVICE / AUDIO_DEVICE", "캡처카드를 USB 3에; VIDEO_DEVICE / AUDIO_DEVICE 확인")),
        (t("Switch does not see the controller", "Switch가 컨트롤러를 못 찾음"), t("Change Grip/Order → Re-pair → L + R; adapter closer", "잡는 방법/순서 변경 → 다시 페어링 → L + R; 어댑터를 가까이")),
        (t("Gamepad not detected", "패드가 안 잡힘"), t("Open over HTTPS, then press a button on the pad", "HTTPS로 열고 패드 버튼 누르기")),
        (t("Input shows WS, not UDP", "입력이 UDP가 아니라 WS"), t("Allow UDP between client and host; it still works", "클라이언트·호스트 사이 UDP 허용; 그래도 동작함")),
        (t("Sound slightly out of sync", "소리가 조금 어긋남"), t("Video & sound → turn on Keep sound and video in sync", "영상 · 소리 → 소리와 화면 맞추기 켜기")),
        (t("nxbt check fails while running", "실행 중 nxbt check 실패"), t("docker compose down, then run the check", "docker compose down 뒤 점검")),
    ]
    for i, (q, a) in enumerate(rows):
        y = 30 + i * 92
        f.add(f'<path d="M284 305C330 305 320 {y+38} 360 {y+38}" class="ln lm tr" marker-end="url(#am)"/>')
        f.rect(364, y, 330, 76, "node")
        f.text(384, y + 45, q, "b", 17)
        f.flow(f"M698 {y+38}H736", "h", animate=False)
        f.rect(740, y, 430, 76, "tint")
        rows_a = f.wrap(a, 390, 16)
        f.lines(760, y + 45 - (len(rows_a) - 1) * 11, rows_a, "", 16, 22)
    return f


def fig_moonlight(lang):
    f = Fig("moonlight", 1200, 480, lang, f_t(lang, "Connect with Moonlight", "Moonlight로 연결"),
            f_t(lang, "Four steps: turn on the compose profile moonlight, add the host in the Moonlight app, which shows a 4-digit PIN, enter the PIN in Settings, Share links · Moonlight, then start the app Switch 2. Below, the path: the Moonlight app sends gamepad input to wolf, moonlight-bridge passes it to nxbt, and nxbt sends it to the Switch 2 over Bluetooth. Video and sound go from the encoder through wolf to the Moonlight app.",
                "네 단계: compose 프로필 moonlight를 켜고, Moonlight 앱에서 호스트를 추가하면 PIN 4자리가 나오고, 설정 → 링크 공유 · Moonlight에 PIN을 넣은 뒤, 앱 Switch 2를 시작합니다. 아래는 경로: Moonlight 앱이 패드 입력을 wolf로 보내고, moonlight-bridge가 nxbt로 넘기고, nxbt가 블루투스로 Switch 2에 보냅니다. 영상과 소리는 인코더에서 wolf를 거쳐 Moonlight 앱으로 갑니다."))
    t = f.t
    f.steps_css(4, 1.6)
    steps = [(t("Turn on the profile", "프로필 켜기"), "COMPOSE_PROFILES=moonlight", True),
             (t("Add the host", "호스트 추가"), t("Moonlight shows a 4-digit PIN", "Moonlight에 PIN 4자리가 나옴"), False),
             (t("Enter the PIN", "PIN 넣기"), t("Settings → Share links · Moonlight", "설정 → 링크 공유 · Moonlight"), False),
             (t("Start “Switch 2”", "“Switch 2” 시작"), t("with a gamepad plugged in", "패드를 연결한 채로"), False)]
    for i, (a, b, mono) in enumerate(steps):
        x = 30 + i * 288
        f.rect(x, 30, 276, 110, f"node st{i}")
        f.num(x + 32, 66, i + 1)
        f.text(x + 60, 72, a, "b", 17)
        f.text(x + 22, 114, b, "mut m" if mono else "mut", 15 if mono else (13 if i == 2 and lang == "en" else 16))
        if i < 3:
            f.flow(f"M{x+278} 85H{x+286}", "h", animate=False, marker=False)
    f.text(30, 190, t("What runs", "동작 경로"), "b", 22)
    f.laptop(40, 232, 130)
    f.pad(66, 330, .32)
    f.text(105, 404, "Moonlight", "c b", 17)
    for x, name, sub in ((300, "wolf", t("Moonlight host", "Moonlight 호스트")), (560, "moonlight-bridge", t("gamepad → seat", "패드 → 자리")),
                         (820, "nxbt", t("Bluetooth controller", "블루투스 컨트롤러"))):
        f.box(x, 250, 200, 90, name, (sub,), tsize=18, ssize=15, mono_title=True)
    f.console(1070, 250, 100)
    f.text(1120, 352, "Switch 2", "c b", 17)
    f.flow("M186 276H292", "i")
    f.flow("M292 314H186", "v")
    f.text(239, 264, t("input", "입력"), "c ci", 14)
    f.text(239, 338, t("video, sound", "영상 · 소리"), "c cv", 14)
    f.flow("M502 295H552", "i")
    f.flow("M762 295H812", "i")
    f.flow("M1022 295H1062", "i")
    f.box(300, 384, 200, 56, "encoder", (), tsize=17, mono_title=True)
    f.flow("M400 384V346", "v")
    f.text(412, 370, "RTSP", "cv m", 14)
    f.lines(560, 400, [t("Rumble comes back the same way. The browser keeps working next to it.", "진동은 같은 길로 돌아옵니다. 브라우저 접속도 그대로 함께 됩니다."),
                       t("Use it on your LAN or Tailscale only. Do not forward these ports on your router.", "집 안 네트워크나 Tailscale에서만 쓰고, 공유기에서 포트를 열지 마세요.")], "mut", 15)
    return f


def fig_twoways(lang):
    f = Fig("two-ways", 1200, 540, lang, f_t(lang, "Two ways to play", "플레이하는 두 가지 방법"),
            f_t(lang, "Two ways to play, and both can be on at the same time. In a browser: nothing to install, touch controller, keyboard or gamepad, HD rumble, and links for friends. In the Moonlight app: a native app on phone, PC, TV or handheld, made for a physical gamepad, each device paired with a PIN. Both reach the same Linux host next to the dock, which sends input to the Switch 2 over Bluetooth and takes its picture from HDMI.",
                "플레이하는 방법은 두 가지이고, 둘을 함께 켜 둘 수 있습니다. 브라우저: 설치할 것이 없고, 터치 컨트롤러 · 키보드 · 게임패드를 쓰고, HD 진동과 친구용 링크가 됩니다. Moonlight 앱: 폰 · PC · TV · 휴대용 게임기의 네이티브 앱이고, 실물 패드에 맞고, 기기마다 PIN으로 페어링합니다. 둘 다 독 옆의 같은 리눅스 호스트로 들어가고, 호스트가 블루투스로 Switch 2에 입력을 보내고 HDMI에서 화면을 받습니다."))
    t = f.t
    cards = [(30, t("Play in a browser", "브라우저로 플레이"), "http://<server>:8080", True,
              [t("Nothing to install", "설치할 것 없음"), t("Touch controller, keyboard, gamepad", "터치 컨트롤러 · 키보드 · 게임패드"),
               t("HD rumble, links for friends", "HD 진동, 친구용 링크")]),
             (615, t("Play in the Moonlight app", "Moonlight 앱으로 플레이"), t("optional · PIN pairing", "선택 · PIN 페어링"), False,
              [t("Native app: phone, PC, TV, handheld", "네이티브 앱: 폰 · PC · TV · 휴대용 게임기"), t("Made for a physical gamepad", "실물 게임패드에 맞음"),
               t("Lower video delay in our test", "우리 시험에서 영상 지연이 더 낮음")])]
    for x, title, sub, mono, rows in cards:
        f.rect(x, 30, 555, 290, "node")
        f.text(x + 220, 80, title, "b", 23)
        f.text(x + 220, 108, sub, "mut m" if mono else "mut", 15 if mono else 16)
        for i, s in enumerate(rows):
            f.check(x + 232, 152 + i * 44)
            f.text(x + 254, 158 + i * 44, s, "", 16)
    f.phone(54, 96, 170, 98)
    f.pad(100, 216, .34)
    f.text(139, 296, t("or touch, keys", "또는 터치 · 키"), "c mut", 14)
    f.laptop(650, 90, 160)
    f.pad(690, 216, .34)
    f.text(730, 296, t("gamepad", "게임패드"), "c mut", 14)
    f.flow("M307 326V378", "h", both=True)
    f.flow("M892 326V378", "h", both=True)
    f.text(321, 358, "WebRTC", "mut", 14)
    f.text(878, 358, t("Moonlight protocol", "Moonlight 프로토콜"), "r mut", 14)
    f.rect(30, 384, 900, 92, "dev", 14)
    f.text(54, 422, t("Linux host next to the dock", "독 옆의 리눅스 호스트"), "b", 19)
    f.text(54, 452, "nxbt · encoder · mediamtx", "m mut", 15)
    f.text(906, 422, t("only with the profile", "프로필을 켰을 때만"), "r mut", 15)
    f.text(906, 452, "wolf · moonlight-bridge", "r m mut", 15)
    f.console(1046, 384, 120)
    f.flow("M936 412H1036", "i")
    f.flow("M1036 448H936", "v")
    f.text(986, 400, t("Bluetooth", "블루투스"), "c ci", 14)
    f.text(986, 470, "HDMI", "c cv", 14)
    f.text(1106, 500, "Switch 2", "c b", 16)
    f.text(30, 514, t("Both can be on at the same time. The browser also holds the settings and the Moonlight pairing screen.",
                      "둘을 함께 켜 둘 수 있습니다. 설정과 Moonlight 페어링 화면은 브라우저에 있습니다."), "mut", 15)
    return f


def fig_mlpair(lang):
    f = Fig("moonlight-pair", 1200, 400, lang, f_t(lang, "Pair a Moonlight device with a PIN", "Moonlight 기기를 PIN으로 페어링"),
            f_t(lang, "Three steps. One: add the server in the Moonlight app, and it shows a 4-digit PIN. Two: in the web app open Settings, Share links · Moonlight, type that PIN into the waiting request and press Pair. Three: Moonlight moves on, the device is in the paired list, and you start the app Switch 2.",
                "세 단계. 하나: Moonlight 앱에서 서버를 추가하면 PIN 4자리가 나옵니다. 둘: 웹 앱의 설정 → 링크 공유 · Moonlight에서 기다리는 요청에 그 PIN을 넣고 페어링을 누릅니다. 셋: Moonlight 화면이 넘어가고 기기가 페어링 목록에 들어가면, 앱 Switch 2를 시작합니다."))
    t = f.t
    f.steps_css(3, 2.4)
    # the four digits appear one by one in step 2, then the check in step 3
    for i in range(5):
        a = 34 + i * 6
        f.css.append(f"@keyframes ty{i}{{0%,{a}%{{opacity:0}}{a+1}%,96%{{opacity:1}}100%{{opacity:0}}}}.ty{i}{{animation:ty{i} 7.2s linear infinite}}")
    heads = [(t("In the Moonlight app", "Moonlight 앱에서"), t("add the server", "서버를 추가")),
             (t("In the web app", "웹 앱에서"), t("Settings → Share links · Moonlight", "설정 → 링크 공유 · Moonlight")),
             (t("Paired", "페어링 끝"), t("start the app “Switch 2”", "앱 “Switch 2” 시작"))]
    for i, (a, b) in enumerate(heads):
        x = 30 + i * 390
        f.rect(x, 30, 360, 300, f"node st{i}")
        f.num(x + 34, 68, i + 1)
        f.text(x + 62, 66, a, "b", 18)
        f.text(x + 62, 90, b, "mut", 15)
        if i < 2:
            f.flow(f"M{x+364} 180H{x+384}", "h", animate=False)
    # 1: Moonlight shows the PIN
    f.rect(54, 118, 312, 188, "dev", 10)
    f.text(210, 152, t("Enter this PIN on the server", "서버에 이 PIN을 넣으세요"), "c mut", 14)
    for k, d in enumerate("4821"):
        f.rect(98 + k * 58, 172, 48, 62, "tint", 8)
        f.text(122 + k * 58, 216, d, "c b m", 30)
    f.text(210, 276, "Switch 2", "c b", 16)
    # 2: the request in Settings, PIN typed in
    f.rect(444, 118, 312, 188, "dev", 10)
    f.text(462, 150, t("PIN for the request from 192.0.2.7", "192.0.2.7에서 온 요청의 PIN"), "mut", 13)
    f.rect(462, 166, 150, 52, "", 8, ' style="fill:var(--card);stroke:var(--hi);stroke-width:2"')
    for k, d in enumerate("4821"):
        f.text(486 + k * 32, 202, d, f"c b m ty{k}", 24)
    f.rect(626, 166, 112, 52, "", 8, ' style="fill:var(--hi)"')
    f.text(682, 199, t("Pair", "페어링"), "c b", 17, ' style="fill:var(--bg)"')
    f.text(462, 262, t("The request shows up within", "요청은 몇 초 안에"), "mut", 14)
    f.text(462, 282, t("a few seconds.", "여기에 뜹니다."), "mut", 14)
    # 3: paired, start the app
    f.rect(834, 118, 312, 70, "dev", 10)
    f.add('<g class="ty4">')
    f.check(864, 153)
    f.add('</g>')
    f.text(886, 148, t("Device 1", "기기 1"), "b", 16)
    f.text(886, 170, "192.0.2.7", "mut m", 13)
    f.laptop(850, 206, 120)
    f.pad(1010, 214, .4)
    f.text(1058, 300, t("press a button", "버튼을 누름"), "c mut", 14)
    f.text(30, 368, t("No request in the list? Check that the profile is on and that the device and the server are on the same LAN or tailnet. A wrong PIN: start pairing again in Moonlight.",
                      "요청이 안 뜨면 프로필이 켜져 있는지, 기기와 서버가 같은 LAN이나 tailnet에 있는지 확인하세요. PIN이 틀리면 Moonlight에서 페어링을 다시 시작합니다."), "mut", 14)
    return f


def fig_why(lang):
    f = Fig("why", 1200, 520, lang, f_t(lang, "One Switch 2, players anywhere", "Switch 2 한 대, 플레이어는 어디서나"),
            f_t(lang, "One Switch 2 stays in its dock and several people play it, each on their own device: a phone in a browser on seat 1, a PC in the Moonlight app on seat 2, a tablet with a gamepad on seat 3, and a friend who watches through a link. A Wake Switch button turns the sleeping console on from the page. Each seat needs one Bluetooth adapter on the host.",
                "Switch 2 한 대는 독에 그대로 있고, 여러 사람이 각자 자기 기기로 플레이합니다. 폰 브라우저가 1P, PC의 Moonlight 앱이 2P, 태블릿과 게임패드가 3P, 그리고 링크로 구경하는 친구. 스위치 깨우기 버튼으로 절전 중인 본체를 페이지에서 켭니다. 자리마다 호스트에 블루투스 어댑터가 하나씩 필요합니다."))
    t = f.t
    f.text(600, 66, t("One Switch 2, players anywhere", "Switch 2 한 대, 플레이어는 어디서나"), "c b", 25)
    f.text(600, 96, t("each on their own device", "각자 자기 기기로"), "c mut", 17)
    f.rect(430, 130, 340, 250, "node")
    f.rect(520, 150, 160, 36, "tint", 18)
    f.add('<circle cx="542" cy="168" r="6" class="mh pulse"/>')
    f.text(610, 174, t("Wake Switch", "스위치 깨우기"), "c b chi", 15)
    f.console(540, 206, 120)
    f.text(600, 326, "Switch 2", "c b", 18)
    f.text(600, 352, t("stays in its dock at home", "집의 독에 그대로"), "c mut", 15)
    cards = [(30, 30, "1P", t("Phone", "폰"), t("browser · touch", "브라우저 · 터치")),
             (910, 30, "2P", "PC", t("Moonlight app · gamepad", "Moonlight 앱 · 게임패드")),
             (30, 330, "3P", t("Tablet", "태블릿"), t("browser · gamepad", "브라우저 · 게임패드")),
             (910, 330, t("Watch", "관전"), t("A friend", "친구"), t("opens a watch link", "관전 링크로 접속"))]
    for i, (x, y, seat, who, how) in enumerate(cards):
        f.rect(x, y, 260, 160, "node")
        f.text(x + 20, y + 36, seat, "b chi", 20)
        f.text(x + 36 + tw(seat, 20), y + 36, who, "b", 17)
        f.text(x + 20, y + 60, how, "mut", 14)
        if i == 0:
            f.phone(x + 20, y + 76, 116, 68)
        elif i == 1:
            f.laptop(x + 20, y + 76, 104)
            f.pad(x + 150, y + 92, .32)
        elif i == 2:
            f.tablet(x + 20, y + 74, 112, 74)
            f.pad(x + 154, y + 92, .32)
        else:
            f.tablet(x + 20, y + 74, 130, 74)
    f.flow("M294 110C370 110 360 220 424 220", "h", both=True)
    f.flow("M906 110C830 110 840 220 776 220", "h", both=True)
    f.flow("M294 410C370 410 360 300 424 300", "h", both=True)
    f.flow("M776 300C840 300 830 410 906 410", "v")
    f.text(600, 428, t("Seats 1–4, one Bluetooth adapter each.", "자리 1~4, 자리마다 블루투스 어댑터 하나."), "c mut", 15)
    f.text(600, 452, t("Invite friends with a seat link or a watch link.", "친구는 자리 링크나 관전 링크로 초대합니다."), "c mut", 15)
    f.text(600, 476, t("They do not need a Switch.", "친구에게 Switch가 없어도 됩니다."), "c b", 15)
    return f


def f_t(lang, en, ko):
    return ko if lang == "ko" else en


FIGS = [fig_hardware, fig_install, fig_pairing, fig_access, fig_playscreen, fig_touch, fig_keyboard, fig_gamepad,
        fig_rumble, fig_quality, fig_latency, fig_wake, fig_links, fig_seats, fig_multipad, fig_types, fig_trouble, fig_moonlight,
        fig_twoways, fig_mlpair, fig_why]

if __name__ == "__main__":
    for fn in FIGS:
        for lang in ("en", "ko"):
            fig = fn(lang)
            name = f"fig-{fig.name}{'.ko' if lang == 'ko' else ''}.svg"
            (OUT / name).write_text(fig.svg(), encoding="utf-8", newline="\n")
            print(name, len(fig.svg()))
