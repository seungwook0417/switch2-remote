"""moonlight-bridge: Wolf(Moonlight 호스트)가 만든 가상 패드를 읽어 nxbt 에 로컬 WS 좌석 클라이언트로 넘긴다.
입력은 브라우저와 같은 JSON {b,l,r,m,held,s,seq}, nxbt 가 보낸 {rumble, lh} 는 패드의 FF 진동으로 돌려보낸다."""
import asyncio
import glob
import json
import os
import signal
import time
from urllib.parse import quote

# linux/input-event-codes.h 값(커널 ABI 라 바뀌지 않음). evdev 없이도 테스트가 돌도록 숫자로 둠
EV_SYN, EV_KEY, EV_ABS, EV_FF = 0x00, 0x01, 0x03, 0x15
SYN_DROPPED = 3
ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ, ABS_HAT0X, ABS_HAT0Y = 0, 1, 2, 3, 4, 5, 16, 17
FF_RUMBLE = 0x50
# 버튼은 글자가 아니라 위치로 옮김: 아래쪽 버튼(BTN_SOUTH, Xbox A · PS ✕) → Switch 의 아래쪽 버튼 B
KEYS = {0x130: "B", 0x131: "A", 0x133: "X", 0x134: "Y", 0x135: "CAPTURE", 0x136: "L", 0x137: "R",
        0x138: "ZL", 0x139: "ZR", 0x13A: "MINUS", 0x13B: "PLUS", 0x13C: "HOME", 0x13D: "LS", 0x13E: "RS",
        0x220: "DPAD_UP", 0x221: "DPAD_DOWN", 0x222: "DPAD_LEFT", 0x223: "DPAD_RIGHT"}
# Wolf 의 Xbox 가상 패드만 0x133 이 왼쪽(X), 0x134 가 위쪽(Y) 버튼임 (DualSense · Nintendo 는 코드가 곧 위치)
XBOX_KEYS = {**KEYS, 0x133: "Y", 0x134: "X"}
# 버튼 재지정 표의 순서(브라우저 app.js 의 MAP 과 같음): 표의 i 번째 = 이 순서 i 번째 자리의 버튼이 보낼 Switch 버튼
MAP = ["B", "A", "Y", "X", "L", "R", "ZL", "ZR", "MINUS", "PLUS", "LS", "RS",
       "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "HOME", "CAPTURE"]

PAD_PREFIX, PAD_SUFFIX = "Wolf ", "(virtual) pad"
TRIGGER_ON = 0.3        # 아날로그 트리거(ABS_Z/RZ)를 ZL/ZR 누름으로 보는 깊이
KEEPALIVE_SEC = 0.1     # nxbt 는 0.3초 동안 입력이 없으면 중립으로 돌림
MIN_SEND_SEC = 1 / 120  # nxbt 가 스위치에 보내는 주기보다 자주 보내지 않음
RUMBLE_HOLD_SEC = 0.25  # nxbt 는 진동 중 60ms 마다 다시 보냄: 끊기면 여기서 멈춤
SCAN_SEC = 0.1          # Wolf 는 첫 입력 때 패드를 만듦: 그 입력을 놓치지 않게 자주 봄
RETRY_SEC, DENIED_RETRY_SEC = 2, 30
STATE_FILE = "/state/pads.json"  # 컨트롤러 번호 기록(compose 의 bridge 볼륨)
COMBO = {"MINUS", "LS", "L", "R"}  # −(선택 버튼)를 누른 채 L / R: 자리 바꾸기(브라우저와 같은 조합). LS 는 왼쪽 스틱까지 누르던 예전 조합
SELECT_HOLD_SEC = 0.8   # 조합인지 알 수 없어 미룬 − 를, 이만큼 누르고 있으면 그때부터 누른 것으로 보냄
SELECT_TAP_SEC = 0.08   # 그전에 떼면 이만큼 − 를 누른 것으로 보냄
STICK_IDLE = 20         # 이보다 작은 스틱 기울기(-100..100)는 조작으로 안 봄
# 차례 따라가기(브라우저 app.js 와 같은 값): 이만큼 쉰 패드만, 다른 자리가 울리기 시작하고 이만큼 지켜본 뒤에, 이 시간 안에 울린 자리가 하나뿐일 때 넘어감
TURN_IDLE_SEC, TURN_CONFIRM_SEC, TURN_QUIET_SEC = 1.0, 0.15, 0.5
# 차례 알림은 약함(인생게임 0.1, 게임전집51 0.06). 그보다 세면 이만큼 떨려야 차례로 봄(짧고 센 것은 연출). 0.02 는 앞 진동의 꼬리
TURN_FEEL, TURN_WEAK, TURN_STRONG_SEC = 0.03, 0.12, 0.2
TURN_REPLY_SEC = 2.0    # 조작한 자리가 이 안에 울리기 시작하면 차례가 아니라 그 조작에 대한 반응
TURN_JOIN_SEC = 5.0     # 스위치는 붙은 자리를 등록하며 한 번 떪: 붙은 뒤 이 동안의 진동은 차례로 치지 않음
SEAT_FORGET_SEC = 600   # 패드가 모두 빠지고 이만큼 지나면 맡은 자리를 잊음
BUZZ, BUZZ_SEC, BUZZ_GAP_SEC, BUZZ_PAUSE_SEC = (45875, 45875), 0.09, 0.13, 0.3  # 자리를 옮기면 새 자리 번호만큼 떪(브라우저와 같은 세기와 길이)


def log(*a):
    print(*a, flush=True)


def is_pad(name):
    return name.startswith(PAD_PREFIX) and name.endswith(PAD_SUFFIX)


def motion_to_pro(val, res):
    """DualSense 모션(evdev: X 오른쪽 · Y 위 · Z 몸쪽, 값/해상도 = G · deg/s)
    → nxbt m = Pro 컨트롤러 축 [앞, 왼쪽, 위] 가속도(G) 3 + 같은 축 자이로(deg/s) 3."""
    v = lambda c: val.get(c, 0) / (res.get(c) or 1)
    return [round(x, 4) for x in (-v(ABS_Z), -v(ABS_X), v(ABS_Y), -v(ABS_RZ), -v(ABS_RX), v(ABS_RY))]


def parse_maps(raw):
    """nxbt 상태의 mlmap {"컨트롤러 번호": 표} → {번호: {자리의 버튼: 보낼 버튼 | None(안 보냄)}}. 모양이 틀린 표는 버림(기본 매핑)."""
    out = {}
    for num, table in raw.items() if isinstance(raw, dict) else ():
        if (num.isascii() and num.isdigit() and isinstance(table, list) and len(table) <= len(MAP)
                and all(b is None or (isinstance(b, str) and b in MAP) for b in table)):
            out[int(num)] = dict(zip(MAP, table))
    return out


def note_turn_rumble(rumbles, s, amp, now):
    """자리의 진동을 이어진 묶음(끊김이 TURN_QUIET_SEC 이하)으로 모음. sum: 떨린 시간의 합, max: 가장 센 값."""
    b = rumbles.get(s)
    if b and b["on"]:
        b["sum"] += now - b["at"]
    on = amp >= TURN_FEEL
    if on and not (b and now - b["last"] <= TURN_QUIET_SEC):
        b = rumbles[s] = {"since": now, "sum": 0.0, "max": 0.0}
    if b:
        b.update(on=on, at=now)
        if on:
            b.update(last=now, max=max(b["max"], amp))


def turn_signal(rumbles, used_at, now):
    """차례가 온 자리(없으면 None). used_at: {자리: 우리가 마지막으로 조작한 때}.
    울리기 직전(TURN_CONFIRM_SEC)부터 다른 자리도 울렸으면 차례 알림이 아니라 모두에게 가는 연출로 봄."""
    for s, b in rumbles.items():
        if (now - b["last"] <= TURN_QUIET_SEC and now - b["since"] >= TURN_CONFIRM_SEC
                and (b["max"] <= TURN_WEAK or b["sum"] >= TURN_STRONG_SEC)
                and b["since"] - used_at.get(s, float("-inf")) >= TURN_REPLY_SEC
                and all(o == s or x["last"] < b["since"] - TURN_CONFIRM_SEC for o, x in rumbles.items())):
            return s
    return None


def make_effect(strong, weak):
    from evdev import ff
    # Wolf 는 재생 길이를 지키지 않고 커널(uhid DualSense)은 지킴: 길게 주고 멈춤은 직접 보냄
    return ff.Effect(FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(60000, 0),
                     ff.EffectType(ff_rumble_effect=ff.Rumble(strong_magnitude=strong, weak_magnitude=weak)))


class Pad:
    """가상 패드 하나의 입력 상태와 진동. dev 는 evdev.InputDevice(테스트에서는 가짜)."""

    def __init__(self, dev, name, uniq, absinfo=(), held=()):
        self.dev, self.name, self.uniq = dev, name, uniq
        self.keymap = XBOX_KEYS if "X-Box" in name else KEYS
        # − 버튼: "" 안 누름 | wait 미루는 중 | held 길게 눌러 보내는 중 | game 뗄 때까지 게임 조작 | combo 다 뗄 때까지 안 보냄
        self.sel, self.sel_at, self.tap_until = "", 0.0, 0.0
        self.tap = False          # 짧게 눌렀다 뗀 − 를 보내는 중
        self.remap = {}           # 버튼 재지정(parse_maps 의 표 하나). 자리 바꾸기 조합은 패드의 원래 버튼으로 봄
        self.sync(dict(absinfo), held)
        self.num = None           # 컨트롤러 번호(0 부터): 자리를 정하는 기준
        self.key = None           # 번호를 적어 둘 때 쓰는 장치 이름
        self.seat = None          # 맡은 자리(없으면 입력을 보내지 않음)
        self.prev = set()         # 직전에 눌려 있던 버튼
        self.sent = set()         # 직전에 스위치로 보낸 버튼
        self.pressed_on = None    # 그 버튼을 누른 자리(누른 채 다른 자리에서 옮겨 왔으면 None)
        self.task = self.motion_task = None
        self.motion_path = None   # 짝인 모션 장치
        self.motion_val, self.motion_res = {}, {}
        self.want = self.have = (0, 0)  # 진동 (strong, weak) 0..65535
        self.fx = None
        self.buzz = 0             # 떨림으로 알릴 자리 번호(없으면 0)
        self.rumble_at = 0.0
        self.dirty = asyncio.Event()
        self.rumble_evt = asyncio.Event()

    def sync(self, absinfo, held):
        """장치의 지금 상태로 맞춤: 붙을 때(이미 눌려 있던 것)와 커널이 이벤트를 버렸을 때."""
        self.rng = {c: a[:2] for c, a in absinfo.items() if a[0] < a[1]}  # {ABS 코드: (최소, 최대)}, 범위 없는 축은 뺌(0 으로 나눔)
        self.abs = {c: a[3] for c, a in absinfo.items()}
        self.keys = {self.keymap[k] for k in held if k in self.keymap}

    def sync_motion(self, absinfo, held=()):
        self.motion_res = {c: a[2] for c, a in absinfo.items()}
        self.motion_val = {c: a[3] for c, a in absinfo.items()}

    def feed(self, etype, code, value):
        if etype == EV_KEY and code in self.keymap:
            (self.keys.add if value else self.keys.discard)(self.keymap[code])
        elif etype == EV_ABS:
            self.abs[code] = value

    def feed_motion(self, etype, code, value):
        if etype == EV_ABS:
            self.motion_val[code] = value

    def _stick(self, code):  # -100..100
        if code not in self.abs or code not in self.rng:
            return 0
        lo, hi = self.rng[code]
        return max(-100, min(100, round((self.abs[code] - (lo + hi) / 2) / ((hi - lo) / 2) * 100)))

    def combo_step(self, now):
        """자리 바꾸기 조합을 한 번 진행(규칙은 브라우저 app.js 의 seatComboStep 과 같음). 반환값: 옮길 방향 -1 | 0 | 1."""
        b = set(self.keys)
        new, self.prev = b - self.prev, b
        if "MINUS" not in b:
            if self.sel == "wait":
                self.tap_until = now + SELECT_TAP_SEC
            if self.sel != "combo" or not b & COMBO:
                self.sel = ""
        else:
            if not self.sel:
                self.sel_at, self.tap_until = now, 0.0  # 방금 뗀 − 를 아직 보내는 중이면 거기서 끝냄
                self.sel = "game" if (b - new) & {"L", "R"} else "wait"  # L / R 을 먼저 누르고 있었으면 게임 조작
            maybe = self.sel in ("wait", "held")
            if "LS" in b or (maybe and new & {"L", "R"}):
                self.sel = "combo"
            elif maybe and "PLUS" in b:
                self.sel = "game"
            elif maybe and now - self.sel_at >= SELECT_HOLD_SEC:
                self.sel = "held"
        self.tap = now < self.tap_until
        return ("R" in new) - ("L" in new) if self.sel == "combo" and "MINUS" in b else 0

    def snapshot(self):
        # 자리 바꾸기 조합과 아직 미루는 − 는 스위치로 안 보냄
        b = self.keys - (COMBO if self.sel == "combo" else {"MINUS"} if self.sel == "wait" else set())
        if self.tap:
            b.add("MINUS")
        for code, name in ((ABS_Z, "ZL"), (ABS_RZ, "ZR")):
            if code in self.abs and code in self.rng:
                lo, hi = self.rng[code]
                if (self.abs[code] - lo) / (hi - lo) > TRIGGER_ON:
                    b.add(name)
        hx, hy = self.abs.get(ABS_HAT0X, 0), self.abs.get(ABS_HAT0Y, 0)
        if hx:
            b.add("DPAD_RIGHT" if hx > 0 else "DPAD_LEFT")
        if hy:
            b.add("DPAD_DOWN" if hy > 0 else "DPAD_UP")
        # evdev 스틱 Y 는 아래가 +, nxbt 는 위가 +
        b = {self.remap.get(n, n) for n in b} - {None}
        return {"b": sorted(b), "l": [self._stick(ABS_X), -self._stick(ABS_Y)],
                "r": [self._stick(ABS_RX), -self._stick(ABS_RY)]}

    def message(self, seq):
        msg = {**self.snapshot(), "s": self.seat, "seq": seq}
        if self.motion_path:
            msg["m"] = motion_to_pro(self.motion_val, self.motion_res)
        return msg

    def set_rumble(self, lo, hi, now=None):
        """nxbt lh(저 · 고주파 0..1) → FF strong · weak. 실제 재생은 apply_rumble 이 함."""
        self.want = tuple(max(0, min(65535, int(v * 65535))) for v in (lo, hi))
        self.rumble_at = time.monotonic() if now is None else now
        self.rumble_evt.set()

    def apply_rumble(self, want=None):
        """장치 호출이 막힐 수 있어 스레드에서 부름(uinput FF 업로드는 Wolf 의 응답을 기다림)."""
        want = want or self.want
        if want == self.have:
            return
        self.have = None  # 중간에 실패하면 다음 요청 때 다시 함
        try:
            if self.fx is not None:
                self.dev.erase_effect(self.fx)  # 재생 중인 효과는 지우면 멈춤
                self.fx = None
            if any(want):
                self.fx = self.dev.upload_effect(make_effect(*want))
                self.dev.write(EV_FF, self.fx, 1)
            self.have = want
        except (OSError, ValueError):
            pass  # 패드가 빠지는 중(닫힌 장치는 ValueError)이거나 진동이 없는 패드


def load_nums(path, boot):
    """저장해 둔 {장치: 컨트롤러 번호}. 파일이 없거나 깨졌거나 다른 부팅 때 것이면 빈 값(번호를 순서대로 다시 매김)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data["boot"] != boot:
            return {}
        return {k: v for k, v in data["nums"].items() if isinstance(v, int) and not isinstance(v, bool) and v >= 0}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


class Bridge:
    def __init__(self, url, list_inputs, open_dev, follow=True, state=None, dev_id=None, boot=""):
        self.url = url
        # 브리지가 다시 떠도 패드가 같은 번호(자리)로 돌아오게 적어 둠. 장치는 커널 이름(inputN)으로 가림:
        # 부팅 안에서 다시 쓰이지 않으므로 Wolf 가 패드를 새로 만들면 옛 기록과 맞지 않음. 주소(uniq)는 적지 않음
        self.state, self.dev_id, self.boot = state, dev_id or (lambda path: path), boot
        self.saved = load_nums(state, boot) if state else {}
        self.follow = follow            # 차례 따라가기
        self.owners = {}                # 자리 → 그 자리에서 마지막으로 버튼을 누른 컨트롤러 번호: 그 자리가 울리면 이 패드만 감
        self.gone_at = 0.0              # 마지막으로 패드가 빠진 때
        self.rumbles = {}               # 자리 → 이어진 진동(note_turn_rumble)
        self.used_at = {}               # 자리 → 우리 패드가 마지막으로 조작하거나 옮겨 온 때
        self.joined_at = {}             # 스위치에 붙어 있는 자리 → 붙은 것을 안 때(처음 받은 상태에 이미 붙어 있던 자리는 -inf)
        self.list_inputs = list_inputs  # () → [(경로, 이름, uniq)]
        self.open_dev = open_dev        # 경로 → (장치, {ABS 코드: (최소, 최대, 해상도, 지금 값)}, 눌린 키 코드들)
        self.pads = {}                  # 경로 → Pad
        self.ws = None
        self.seq = 0
        self.claimed = None
        self.slots = []                 # nxbt 가 알려 준 자리들(상태 메시지의 slots)
        self.maps = {}                  # 컨트롤러 번호 → 버튼 재지정 표(상태 메시지의 mlmap: 웹 설정에서 바꾸면 바로 옴)
        self.seat_count = 0             # 지난 scan 때의 자리 수
        self.dev_state = dev_state      # 장치 → (ABS 정보, 눌린 키): 이벤트를 놓쳤을 때 다시 읽음

    # --- 장치 ---
    def taken(self, i):
        """다른 접속(브라우저)이 맡은 자리인지."""
        claimed = self.slots[i].get("claimed") or {}
        return claimed.get("claimers", 0) - bool(claimed.get("you")) > 0

    def seat_for(self, num):
        """컨트롤러 번호 → 자리: 다른 접속(브라우저)이 안 맡은 자리부터 번호 순서대로. 한 번 정한 자리는 패드가 빠질 때까지 유지.
        자리는 nxbt 의 블루투스 어댑터 수만큼이라, 그보다 큰 번호는 자리가 없음(입력을 보내지 않음)."""
        ours = {p.seat for p in self.pads.values()}
        order = sorted(range(len(self.slots)), key=lambda i: (self.taken(i), i))
        if num >= len(order):
            return None
        # 그 자리를 우리 다른 패드가 이미 쓰면(브라우저가 드나든 뒤) 남은 자리로
        return order[num] if order[num] not in ours else next((i for i in order if i not in ours), order[num])

    async def scan(self):
        """붙고 빠진 Wolf 가상 패드와 모션 장치를 반영."""
        found = {p: (name, uniq) for p, name, uniq in self.list_inputs()}
        gone = [p for p, pad in self.pads.items() if p not in found or pad.task.done()]
        for path in gone:
            await self.detach(path)
        changed = bool(gone)
        new = {p: self.dev_id(p) for p, (name, _) in found.items() if is_pad(name) and p not in self.pads}
        # 번호를 적어 둔 패드 먼저(새 패드가 그 번호를 가져가지 않게), 나머지는 event2 < event10: 만든 순서
        for path in sorted(new, key=lambda p: (new[p] not in self.saved, len(p), p)):
            name, uniq = found[path]
            try:
                dev, absinfo, held = self.open_dev(path)
            except OSError as e:
                log(f"패드를 열지 못함 {path}: {e}")
                continue
            pad = Pad(dev, name, uniq, absinfo, held)
            # Wolf 는 Moonlight 컨트롤러 번호를 장치에 남기지 않음: Moonlight 와 같은 규칙(가장 낮은 빈 번호)으로 따라감.
            # 패드가 빠졌다 다시 붙으면 Moonlight 가 같은 번호를 주므로 같은 자리로 돌아옴
            used = {p.num for p in self.pads.values()}
            pad.key, num = new[path], self.saved.get(new[path])
            pad.num = num if num is not None and num not in used else min(set(range(len(self.pads) + 1)) - used)
            if not self.pads and time.monotonic() - self.gone_at >= SEAT_FORGET_SEC:
                self.owners.clear()
            self.pads[path] = pad
            changed = True
            pad.dirty.set()  # Wolf 는 첫 입력 때 패드를 만듦: 이미 눌린 버튼을 유지 전송을 기다리지 않고 바로 보냄
            log(f"패드 연결: {name} ({path}) 컨트롤러 {pad.num + 1}")
            pad.task = asyncio.create_task(self.run_pad(pad))
        if changed:
            self.save_nums()
        if len(self.slots) != self.seat_count:  # nxbt 가 자리 수를 바꿔 다시 뜸: 컨트롤러 번호 순서대로 다시 앉힘
            self.seat_count = len(self.slots)
            self.owners.clear()
            for pad in self.pads.values():
                pad.seat = None
        for path, pad in self.pads.items():
            pad.remap = self.maps.get(pad.num, {})
            if pad.seat is None:
                pad.seat = self.seat_for(pad.num)
                if pad.seat is not None:
                    log(f"자리 {pad.seat + 1}: {pad.name} ({path})")
            if pad.motion_task is None or pad.motion_task.done():
                self.attach_motion(pad, found)
        await self.claim()

    def save_nums(self):
        self.saved = {pad.key: pad.num for pad in self.pads.values()}
        if not self.state:
            return
        try:
            with open(self.state + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"boot": self.boot, "nums": self.saved}, f)
            os.replace(self.state + ".tmp", self.state)  # 쓰다 죽어도 반쯤 쓴 파일이 남지 않게
        except OSError as e:
            log(f"컨트롤러 번호를 적지 못함: {e}")

    def attach_motion(self, pad, found):
        """패드와 uniq(패드마다 다른 주소)가 같은 모션 장치를 붙임."""
        pad.motion_task = pad.motion_path = None
        used = {p.motion_path for p in self.pads.values()}
        for path, (name, uniq) in sorted(found.items()):
            if name == pad.name + " Motion Sensors" and uniq == pad.uniq and path not in used:
                try:
                    dev, absinfo, _ = self.open_dev(path)
                except OSError:
                    return
                pad.sync_motion(absinfo)
                pad.motion_path = path
                pad.motion_task = asyncio.create_task(self.read(dev, pad.feed_motion, pad.sync_motion, pad.dirty))
                log(f"모션 연결: {name} ({path})")
                return

    async def detach(self, path):
        pad = self.pads.pop(path)
        self.gone_at = time.monotonic()
        for task in (pad.task, pad.motion_task):
            if task:
                task.cancel()
        log(f"패드 빠짐: {pad.name} ({path})")
        if pad.seat is not None:  # 눌린 채로 남지 않게 중립을 한 번 보냄
            pad.keys.clear()
            pad.abs.clear()
            pad.tap = False
            pad.motion_path = None
            await self.send(pad)

    def next_seat(self, pad, now):
        """자리를 옮겨야 하면 그 자리, 아니면 None. 수동 조합(− 를 누른 채 L / R)이 먼저, 다음이 차례 따라가기."""
        keys, n = pad.keys, len(self.slots)
        snap = pad.snapshot()
        if keys or snap["b"] or any(abs(v) > STICK_IDLE for v in snap["l"] + snap["r"]):
            self.used_at[pad.seat] = now
        if pad.seat is None or n < 2:
            pad.sel, pad.tap, pad.prev = "", False, set(keys)  # 옮길 자리가 없으면 조합도 없으므로 − 를 미루지 않음
            return None
        step = pad.combo_step(now)
        ours = {p.seat for p in self.pads.values() if p is not pad}
        if step:  # 가는 방향으로 가까운 빈 자리 → 우리 다른 패드의 자리(move 가 그 패드와 맞바꿈) → 다른 접속이 맡은 자리
            order = [(pad.seat + step * i) % n for i in range(1, n)]
            return min(order, key=lambda s: 1 if s in ours else 2 * self.taken(s))
        if self.follow and now - self.used_at.get(pad.seat, float("-inf")) >= TURN_IDLE_SEC:
            seat = turn_signal(self.rumbles, self.used_at, now)
            # 이 패드가 맡은 자리로만. 우리 다른 패드가 앉아 있거나 다른 접속이 쓰는 자리로는 안 넘어감
            if (seat not in (None, pad.seat) and seat < n and self.owners.get(seat) == pad.num
                    and seat not in ours and not self.taken(seat)):
                return seat
        return None

    async def move(self, pad, seat):
        old, pad.seat, pad.buzz = pad.seat, seat, seat + 1  # 기다리는 동안 scan 이나 다른 패드의 맞바꿈이 옛 값을 보지 않게 먼저 바꿈
        self.used_at[seat] = time.monotonic()  # 방금 온 자리를 차례 따라가기가 바로 되돌리지 않게
        for other in self.pads.values():
            if other is not pad and other.seat == seat:  # 그 자리에 있던 우리 다른 패드와 맞바꿈
                other.seat, other.buzz = old, old + 1
                other.set_rumble(0, 0)
                other.dirty.set()
                log(f"자리 {old + 1}: {other.name} (맞바꿈)")
        self.seq += 1  # 떠나는 자리에 눌린 채로 남지 않게 중립을 한 번 보냄
        await self._send({"b": [], "l": [0, 0], "r": [0, 0], "s": old, "seq": self.seq})
        pad.set_rumble(0, 0)  # 떠난 자리의 진동은 멈춤(새 자리가 울리는 중이면 nxbt 가 60ms 안에 다시 보냄)
        log(f"자리 {seat + 1}: {pad.name} (옮김)")
        await self.claim()

    async def read(self, dev, feed, sync, dirty):
        """장치 이벤트를 상태에 반영. 장치가 사라지면(OSError) 끝남."""
        try:
            async for ev in dev.async_read_loop():
                if ev.type == EV_SYN:
                    if ev.code == SYN_DROPPED:  # 놓친 이벤트(버튼 떼기 등)가 있음: 장치에서 다시 읽음
                        sync(*self.dev_state(dev))
                    dirty.set()
                else:
                    feed(ev.type, ev.code, ev.value)
        except OSError:
            pass
        finally:
            dirty.set()
            try:
                dev.close()
            except OSError:
                pass

    async def run_pad(self, pad):
        """바뀔 때마다, 안 바뀌어도 KEEPALIVE_SEC 마다 입력을 보냄. 장치가 사라지면 끝나고 다음 scan 이 정리함."""
        reader = asyncio.create_task(self.read(pad.dev, pad.feed, pad.sync, pad.dirty))
        rumbler = asyncio.create_task(self.rumble_loop(pad))
        try:
            while not reader.done():
                try:
                    await asyncio.wait_for(pad.dirty.wait(), KEEPALIVE_SEC)
                except asyncio.TimeoutError:
                    pass
                pad.dirty.clear()
                if reader.done():  # 빠진 패드의 마지막 상태를 다시 보내지 않음 (scan 이 중립을 보냄)
                    break
                if any(pad.want) and time.monotonic() - pad.rumble_at > RUMBLE_HOLD_SEC:
                    pad.set_rumble(0, 0)
                elif pad.have is None and not any(pad.want):  # 멈춤이 실패했음: nxbt 는 멈춤을 한 번만 보내므로 될 때까지 다시
                    pad.rumble_evt.set()
                seat = self.next_seat(pad, time.monotonic())
                if seat is not None:
                    await self.move(pad, seat)
                await self.send(pad)
                await asyncio.sleep(MIN_SEND_SEC)
        finally:
            reader.cancel()
            rumbler.cancel()

    async def rumble_loop(self, pad):
        while True:
            await pad.rumble_evt.wait()
            pad.rumble_evt.clear()
            while pad.buzz:  # 번호를 알리는 동안 게임 진동은 넘기지 않음
                times, pad.buzz = pad.buzz, 0
                for _ in range(times):
                    for want, sec in ((BUZZ, BUZZ_SEC), ((0, 0), BUZZ_GAP_SEC)):
                        await asyncio.to_thread(pad.apply_rumble, want)
                        await asyncio.sleep(sec)
                    if pad.buzz:  # 그사이 또 옮김: 이어서 떨면 횟수를 잘못 세므로 쉬었다가 새 번호만
                        await asyncio.sleep(BUZZ_PAUSE_SEC)
                        break
            await asyncio.to_thread(pad.apply_rumble)

    # --- nxbt ---
    async def send(self, pad):
        if self.ws is None or pad.seat is None:
            return
        self.seq += 1
        msg = pad.message(self.seq)
        new, pad.sent = set(msg["b"]) - pad.sent, set(msg["b"])
        pad.pressed_on = pad.seat if new or pad.pressed_on == pad.seat else None
        if msg["b"] and pad.pressed_on is None:
            msg["held"] = True  # nxbt 는 끊긴 자리에서 새로 누른 때만 스위치를 부름
        await self._send(msg)
        if new:  # 버튼을 누른 채 지나가기만 한 자리는 맡지 않음
            self.owners[msg["s"]] = pad.num
            await self.claim()

    async def _send(self, msg):
        try:
            await self.ws.send_str(json.dumps(msg))
        except Exception:  # 끊기는 중(aiohttp 버전마다 예외가 다름): serve 가 다시 붙음
            pass

    async def claim(self):
        """앉은 자리와, 패드 여럿이 나눠 맡았으면 맡은 자리도 nxbt 에 알림(브라우저 화면에 사용 중으로 보임)."""
        nums = {p.num for p in self.pads.values()}
        owners = self.owners if len({*self.owners.values()}) > 1 else {}  # 혼자 다녀온 자리는 비워 둠: 새로 온 기기가 앉을 수 있게
        seats = sorted({p.seat for p in self.pads.values() if p.seat is not None} | {s for s, num in owners.items() if num in nums})
        if self.ws is not None and seats != self.claimed:
            self.claimed = seats
            await self._send({"seat": seats})

    def on_message(self, data):
        """nxbt → 브리지. 반환값: 접속이 거부됐으면 False."""
        if data.get("denied"):
            return False
        now = time.monotonic()
        if isinstance(data.get("slots"), list):
            joined = now if self.slots else float("-inf")
            self.joined_at = {i: self.joined_at.get(i, joined) for i, s in enumerate(data["slots"]) if s.get("state") == "connected"}
            self.slots = data["slots"]
            self.maps = parse_maps(data.get("mlmap"))
            for pad in self.pads.values():
                pad.remap = self.maps.get(pad.num, {})
        if "lh" in data:
            lo, hi = data["lh"]
            s = data.get("s", 0)
            if now - self.joined_at.get(s, now) >= TURN_JOIN_SEC:  # 안 붙어 있는 자리의 진동도 치지 않음
                note_turn_rumble(self.rumbles, s, max(data.get("rumble") or (lo, hi)), now)
            for pad in self.pads.values():
                if pad.seat == s:
                    pad.set_rumble(lo, hi)
        return True

    async def serve(self):
        import aiohttp
        async with aiohttp.ClientSession() as http:
            while True:
                wait = RETRY_SEC
                try:
                    async with http.ws_connect(self.url, heartbeat=10) as ws:
                        log("nxbt 연결됨")
                        self.ws, self.claimed = ws, None
                        await self.claim()
                        async for m in ws:
                            if m.type == aiohttp.WSMsgType.TEXT and not self.on_message(json.loads(m.data)):
                                log("nxbt 가 접속을 거부함: TOKEN 이 nxbt 와 같은지 확인")
                                wait = DENIED_RETRY_SEC
                                break
                except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError) as e:
                    log(f"nxbt 연결 실패: {type(e).__name__}")
                finally:
                    self.ws = None
                    for pad in self.pads.values():
                        pad.set_rumble(0, 0)
                await asyncio.sleep(wait)

    async def run(self):
        server = asyncio.create_task(self.serve())
        while not server.done():
            try:
                await self.scan()
            except Exception as e:  # 장치 하나의 문제로 브리지 전체가 죽지 않게
                log(f"장치 확인 실패: {e!r}")
            await asyncio.sleep(SCAN_SEC)
        await server


def list_inputs():
    """/sys 에서 이름을 읽어 장치를 열지 않고 고름."""
    out = []
    for name_path in glob.glob("/sys/class/input/event*/device/name"):
        base = os.path.dirname(name_path)
        try:
            with open(name_path, errors="replace") as f:
                name = f.read().strip()
            with open(base + "/uniq", errors="replace") as f:
                uniq = f.read().strip()
        except OSError:
            continue
        out.append(("/dev/input/" + os.path.basename(os.path.dirname(base)), name, uniq))
    return out


def dev_state(dev):
    """→ ({ABS 코드: (최소, 최대, 해상도, 지금 값)}, 눌린 키 코드들)"""
    absinfo = {c: (a.min, a.max, a.resolution, a.value) for c, a in dev.capabilities(absinfo=True).get(EV_ABS, [])}
    return absinfo, dev.active_keys()


def open_dev(path):
    import evdev
    dev = evdev.InputDevice(path)
    return (dev, *dev_state(dev))


def dev_id(path):
    """커널이 붙인 장치 이름(inputN): 부팅 안에서 하나뿐이고 다시 쓰이지 않음(eventN 은 다시 쓰임)."""
    return os.path.basename(os.path.realpath(f"/sys/class/input/{os.path.basename(path)}/device"))


def boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id") as f:
            return f.read().strip()
    except OSError:
        return ""


def follow_on(env):
    return env.get("TURN_FOLLOW", "").strip().lower() not in ("0", "false", "no", "off")


def nxbt_url(env):
    host = env.get("HOST") or "127.0.0.1"
    # nxbt 는 같은 호스트에 있음: 모든 주소로 듣는 값(0.0.0.0 · ::)과 IPv6 주소는 루프백으로
    url = f"ws://{'127.0.0.1' if ':' in host or host == '0.0.0.0' else host}:{env.get('PORT') or 8080}/ws"
    return url + ("?k=" + quote(env["TOKEN"], safe="") if env.get("TOKEN") else "")


async def main():
    # 컨테이너의 1번 프로세스는 처리기가 없으면 SIGTERM 을 무시함(10초 뒤 강제 종료). 끝나며 WS 를 닫으면 nxbt 가 눌린 입력을 놓음.
    # signal.signal 의 처리기에서 끝내면 막 깨어나던 태스크가 멈춘 채 남아 종료를 막을 수 있음
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
    try:
        await Bridge(nxbt_url(os.environ), list_inputs, open_dev, follow=follow_on(os.environ),
                     state=STATE_FILE, dev_id=dev_id, boot=boot_id()).run()
    except asyncio.CancelledError:
        pass


if __name__ == "__main__":
    asyncio.run(main())
