"""moonlight-bridge 를 가짜 evdev 장치·가짜 nxbt WS 로 검증 (evdev·aiohttp·하드웨어 없이 돎)."""
import asyncio
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as Ev

spec = importlib.util.spec_from_file_location(
    "moonlight_bridge", Path(__file__).resolve().parent.parent / "moonlight-bridge" / "bridge.py")
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)
bridge.log = lambda *a: None
bridge.make_effect = lambda strong, weak: (strong, weak)

B = bridge
# {ABS 코드: (최소, 최대, 해상도, 지금 값)}
XBOX = {B.ABS_X: (-32768, 32767, 0, 0), B.ABS_Y: (-32768, 32767, 0, 0), B.ABS_RX: (-32768, 32767, 0, 0),
        B.ABS_RY: (-32768, 32767, 0, 0), B.ABS_Z: (0, 255, 0, 0), B.ABS_RZ: (0, 255, 0, 0),
        B.ABS_HAT0X: (-1, 1, 0, 0), B.ABS_HAT0Y: (-1, 1, 0, 0)}
DS_MOTION = {c: (-32768, 32768, 8192, 0) for c in (B.ABS_X, B.ABS_Y, B.ABS_Z)} | {
    c: (-2097152, 2097152, 1024, 0) for c in (B.ABS_RX, B.ABS_RY, B.ABS_RZ)}
XBOX_NAME, DS_NAME = "Wolf X-Box One (virtual) pad", "Wolf DualSense (virtual) pad"


class FakeDev:
    def __init__(self):
        self.q = asyncio.Queue()
        self.calls = []
        self.closed = False

    def put(self, *events):  # (type, code, value) 들 + SYN_REPORT
        for t, c, v in events:
            self.q.put_nowait(Ev(type=t, code=c, value=v))
        self.q.put_nowait(Ev(type=B.EV_SYN, code=0, value=0))

    async def async_read_loop(self):
        while True:
            ev = await self.q.get()
            if ev is None:
                raise OSError(19, "No such device")
            yield ev

    def upload_effect(self, effect):
        self.calls.append(("upload", effect))
        return 7

    def erase_effect(self, fx):
        self.calls.append(("erase", fx))

    def write(self, etype, code, value):
        self.calls.append(("write", etype, code, value))

    def close(self):
        self.closed = True


class FakeWs:
    def __init__(self):
        self.sent = []

    async def send_str(self, s):
        self.sent.append(json.loads(s))


def make_bridge(inputs, devs, seats=1, follow=False):
    """inputs: [(경로, 이름, uniq)] (테스트가 바꿔 가며 붙이고 뺌), devs: 경로 → (FakeDev, absinfo, 눌린 키)."""
    br = B.Bridge("ws://x", lambda: list(inputs), lambda path: devs[path], follow=follow)
    br.ws, br.devs = FakeWs(), devs
    br.on_message({"slots": [slot() for _ in range(seats)]})
    return br


def slot(claimers=0, you=False, mode="pro"):
    return {"state": "connected", "mode": mode, "claimed": {"claimers": claimers, "you": you}}


def pad(absinfo=XBOX, name=DS_NAME, held=()):
    return B.Pad(FakeDev(), name, "", absinfo, held)


def test_buttons_map_by_position_and_sticks_flip_y():
    p = pad()
    for code in (0x130, 0x131, 0x133, 0x134, 0x13C):  # SOUTH EAST NORTH WEST MODE
        p.feed(B.EV_KEY, code, 1)
    p.feed(B.EV_KEY, 0x2C0, 1)  # 모르는 버튼은 버림
    p.feed(B.EV_ABS, B.ABS_X, 32767)
    p.feed(B.EV_ABS, B.ABS_Y, 32767)   # evdev 아래 = nxbt -100
    p.feed(B.EV_ABS, B.ABS_RY, -32768)
    assert p.snapshot() == {"b": ["A", "B", "HOME", "X", "Y"], "l": [100, -100], "r": [0, 100]}
    p.feed(B.EV_KEY, 0x130, 0)
    assert "B" not in p.snapshot()["b"]


def test_xbox_pad_swaps_x_and_y_codes():
    """Wolf Xbox 가상 패드는 왼쪽 버튼(X)이 0x133, 위쪽 버튼(Y)이 0x134: 위치로 옮기면 Switch Y · X."""
    p = pad(name=XBOX_NAME)
    p.feed(B.EV_KEY, 0x133, 1)
    assert p.snapshot()["b"] == ["Y"]
    p.feed(B.EV_KEY, 0x134, 1)
    assert p.snapshot()["b"] == ["X", "Y"]


def test_remap_table_changes_what_each_button_sends():
    """버튼 재지정: 표(브라우저 재지정과 같은 꼴)의 i 번째 = MAP i 번째 자리의 버튼이 보낼 Switch 버튼. 트리거 · 방향키도 따름."""
    swap = ["A", "B", "X", "Y"] + B.MAP[4:]  # Xbox 글자대로
    swap[B.MAP.index("ZL")], swap[B.MAP.index("DPAD_UP")], swap[B.MAP.index("HOME")] = "DPAD_UP", "ZL", None
    maps = B.parse_maps({"0": swap, "1": ["A", "B"], "x": swap, "2": ["NOPE"], "3": "A", "4": [["A"]], "5": B.MAP + ["A"], "²": swap})
    assert sorted(maps) == [0, 1]  # 모양이 틀린 표는 버림(기본 매핑)
    assert B.parse_maps(None) == B.parse_maps([swap]) == {}
    p = pad()
    for code in (0x130, 0x134, 0x13C):  # SOUTH WEST MODE
        p.feed(B.EV_KEY, code, 1)
    p.feed(B.EV_ABS, B.ABS_Z, 255)
    p.feed(B.EV_ABS, B.ABS_HAT0Y, -1)
    assert p.snapshot()["b"] == ["B", "DPAD_UP", "HOME", "Y", "ZL"]
    p.remap = maps[0]
    assert p.snapshot()["b"] == ["A", "DPAD_UP", "X", "ZL"]  # 아래 → A, 왼쪽 → X, 트리거 ↔ 방향키 위, HOME 은 안 보냄
    p.remap = maps[1]  # 짧은 표: 나머지 자리는 기본값
    assert p.snapshot()["b"] == ["A", "DPAD_UP", "HOME", "Y", "ZL"]


def test_remap_follows_the_controller_number_and_applies_live(tmp_path):
    """nxbt 상태의 mlmap 은 컨트롤러 번호별: 받는 즉시(다시 시작 없이) 그 번호의 패드에만 적용되고, 지워지면 기본값으로.
    자리 바꾸기 조합은 패드의 원래 버튼으로 보고, 컨트롤러 번호 기록(pads.json)의 형식은 그대로."""
    async def run():
        state = str(tmp_path / "pads.json")
        inputs = [("/dev/input/event7", DS_NAME, ""), ("/dev/input/event8", DS_NAME, "")]
        devs = {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}
        br = B.Bridge("ws://x", lambda: list(inputs), lambda path: devs[path], state=state, boot="b1")
        br.ws = FakeWs()
        status = {"slots": [slot(), slot()]}
        swap = ["A", "B", "X", "Y"] + B.MAP[4:]
        br.on_message({**status, "mlmap": {"1": swap}})  # 패드가 붙기 전에 온 표
        await br.scan()
        p1, p2 = br.pads.values()
        for p in (p1, p2):
            p.feed(B.EV_KEY, 0x130, 1)
        assert (p1.snapshot()["b"], p2.snapshot()["b"]) == (["B"], ["A"])
        br.on_message({**status, "mlmap": {"0": swap}})
        assert (p1.snapshot()["b"], p2.snapshot()["b"]) == (["A"], ["B"])
        br.on_message({"lh": [0, 0], "s": 0})  # 상태가 아닌 메시지는 표를 지우지 않음
        assert p1.snapshot()["b"] == ["A"]
        # L ↔ R 을 바꿔도 − + L스틱 + (패드의) R 이 다음 자리
        lr = list(B.MAP)
        lr[4], lr[5] = "R", "L"
        br.on_message({**status, "mlmap": {"0": lr}})
        p1.feed(B.EV_KEY, 0x130, 0)
        for code in (0x13A, 0x13D, 0x137):  # SELECT THUMBL TR
            p1.feed(B.EV_KEY, code, 1)
        assert br.next_seat(p1, 0.0) == 1 and p1.snapshot()["b"] == []
        br.on_message(status)  # 웹에서 기본값으로 되돌림
        assert p1.remap == {} and p2.snapshot()["b"] == ["B"]
        assert json.loads(Path(state).read_text()) == {"boot": "b1", "nums": {"/dev/input/event7": 0, "/dev/input/event8": 1}}
        for path in list(br.pads):
            await br.detach(path)

    asyncio.run(run())


def test_state_held_at_attach_is_kept():
    p = pad({**XBOX, B.ABS_HAT0X: (-1, 1, 0, 1)}, held=[0x131, 0x2C0])
    assert p.snapshot()["b"] == ["A", "DPAD_RIGHT"]


def test_hat_and_analog_triggers_become_buttons():
    p = pad()
    p.feed(B.EV_ABS, B.ABS_HAT0X, -1)
    p.feed(B.EV_ABS, B.ABS_HAT0Y, 1)
    p.feed(B.EV_ABS, B.ABS_Z, 200)
    p.feed(B.EV_ABS, B.ABS_RZ, 40)  # 얕게 누름
    assert p.snapshot()["b"] == ["DPAD_DOWN", "DPAD_LEFT", "ZL"]


def test_dropped_events_resync_from_device():
    """커널이 이벤트를 버리면(SYN_DROPPED) 떼는 이벤트를 놓쳤을 수 있음: 장치의 지금 상태로 다시 맞춤."""
    async def run():
        dev = FakeDev()
        inputs = [("/dev/input/event7", DS_NAME, "")]
        br = make_bridge(inputs, {"/dev/input/event7": (dev, XBOX, [])})
        br.dev_state = lambda d: (XBOX, [0x130])  # 장치에는 B 만 눌려 있음
        await br.scan()
        dev.put((B.EV_KEY, 0x131, 1), (B.EV_ABS, B.ABS_X, 32767))
        await asyncio.sleep(0.05)
        assert br.ws.sent[-1]["b"] == ["A"] and br.ws.sent[-1]["l"] == [100, 0]
        dev.q.put_nowait(Ev(type=B.EV_SYN, code=B.SYN_DROPPED, value=0))
        await asyncio.sleep(0.05)
        assert br.ws.sent[-1]["b"] == ["B"] and br.ws.sent[-1]["l"] == [0, 0]
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_dualsense_stick_range_centres_on_zero():
    p = pad({B.ABS_X: (0, 255, 0, 128), B.ABS_Y: (0, 255, 0, 128)})
    assert p.snapshot()["l"] == [0, 0]
    p.feed(B.EV_ABS, B.ABS_X, 128)
    p.feed(B.EV_ABS, B.ABS_Y, 0)
    assert p.snapshot()["l"] == [0, 100]


def test_motion_axes_follow_pro_controller():
    res = {c: a[2] for c, a in DS_MOTION.items()}
    # 평평히 놓인 DualSense: 위(Y) +1G → Pro 의 az +1G (nxbt IMU_REST 와 같음)
    assert B.motion_to_pro({B.ABS_Y: 8192}, res) == [0, 0, 1, 0, 0, 0]
    # 몸쪽(Z) +1G → 앞 -1G, 오른쪽(X) +1G → 왼쪽 -1G
    assert B.motion_to_pro({B.ABS_Z: 8192, B.ABS_X: 4096}, res)[:3] == [-1, -0.5, 0]
    # 자이로도 같은 축 회전: 100 deg/s 씩
    assert B.motion_to_pro({B.ABS_RX: 102400, B.ABS_RY: 204800, B.ABS_RZ: -102400}, res)[3:] == [100, -100, 200]


def test_nxbt_url_carries_token_and_port():
    assert B.nxbt_url({}) == "ws://127.0.0.1:8080/ws"
    assert B.nxbt_url({"HOST": "0.0.0.0", "PORT": "9000", "TOKEN": "a b&c"}) == "ws://127.0.0.1:9000/ws?k=a%20b%26c"
    assert B.nxbt_url({"HOST": "::"}) == "ws://127.0.0.1:8080/ws"
    assert B.nxbt_url({"HOST": "100.64.0.1"}) == "ws://100.64.0.1:8080/ws"


def test_attach_input_motion_and_detach():
    async def run():
        dev, mdev = FakeDev(), FakeDev()
        inputs = [("/dev/input/event3", "AT Keyboard", ""),
                  ("/dev/input/event7", DS_NAME, "aa:bb"),
                  ("/dev/input/event8", DS_NAME + " Motion Sensors", "aa:bb"),
                  ("/dev/input/event9", DS_NAME + " Touchpad", "aa:bb")]
        br = make_bridge(inputs, {"/dev/input/event7": (dev, XBOX, []), "/dev/input/event8": (mdev, DS_MOTION, [])})
        await br.scan()
        assert list(br.pads) == ["/dev/input/event7"]
        assert br.ws.sent[-1] == {"seat": [0]}

        dev.put((B.EV_KEY, 0x131, 1), (B.EV_ABS, B.ABS_X, -32768))
        mdev.put((B.EV_ABS, B.ABS_Y, 8192))
        await asyncio.sleep(0.05)
        msg = br.ws.sent[-1]
        assert (msg["b"], msg["l"], msg["s"], msg["m"]) == (["A"], [-100, 0], 0, [0, 0, 1, 0, 0, 0])
        seqs = [m["seq"] for m in br.ws.sent if "seq" in m]
        assert seqs == sorted(set(seqs))  # nxbt 는 순번이 늘지 않는 입력을 버림

        n = len(br.ws.sent)  # 안 바뀌어도 눌린 상태를 유지하도록 다시 보냄
        await asyncio.sleep(B.KEEPALIVE_SEC * 2.5)
        assert len(br.ws.sent) > n and br.ws.sent[-1]["b"] == ["A"]

        dev.q.put_nowait(None)  # 패드가 사라짐
        del inputs[1:]
        await asyncio.sleep(0.05)
        await br.scan()
        assert br.pads == {} and dev.closed
        assert br.ws.sent[-2]["b"] == [] and br.ws.sent[-2]["l"] == [0, 0] and "m" not in br.ws.sent[-2]
        assert br.ws.sent[-1] == {"seat": []}

    asyncio.run(run())


def test_pads_take_free_seats_first_up_to_seat_count():
    async def run():
        inputs = [(f"/dev/input/event{n}", XBOX_NAME, "") for n in (9, 10, 11)]
        br = make_bridge(inputs, {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}, seats=2)
        br.on_message({"slots": [slot(claimers=1), slot()]})  # 자리 1 은 브라우저가 맡음
        await br.scan()
        # 빈 자리 2 부터, 다음 패드는 남은 자리 1 을 같이 씀, 셋째는 자리가 없음 (event9 → 10 → 11 순서)
        assert [p.seat for p in br.pads.values()] == [1, 0, None]
        assert br.ws.sent[-1] == {"seat": [0, 1]}
        await asyncio.sleep(B.KEEPALIVE_SEC * 1.5)
        assert {m["s"] for m in br.ws.sent if "s" in m} == {0, 1}

        # 우리가 맡은 자리(you)는 다른 접속으로 세지 않음. 패드가 빠져도 남은 패드는 번호 · 자리를 그대로 가짐
        br.on_message({"slots": [slot(claimers=2, you=True), slot(claimers=1, you=True)]})
        gone = inputs.pop(0)
        await br.scan()
        assert [(p.num, p.seat) for p in br.pads.values()] == [(1, 0), (2, None)]
        # 다시 붙은 패드는 비어 있던 번호 1번(Moonlight 와 같은 규칙)과 남은 자리를 받음
        inputs.append(("/dev/input/event20", XBOX_NAME, ""))
        br.devs["/dev/input/event20"] = (FakeDev(), XBOX, [])
        await br.scan()
        assert [(p.num, p.seat) for p in br.pads.values()] == [(1, 0), (2, None), (0, 1)]
        for p in list(br.pads):
            await br.detach(p)

    asyncio.run(run())


def test_reconnected_pad_returns_to_its_seat():
    """컨트롤러 번호로 자리 고정: 2번 패드가 빠졌다 다른 장치 경로로 다시 붙어도 2P, 그동안 3번 패드는 3P 그대로."""
    async def run():
        inputs = [(f"/dev/input/event{n}", DS_NAME, f"mac{n}") for n in (7, 8, 9)]
        devs = {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}
        br = make_bridge(inputs, devs, seats=3)
        await br.scan()
        assert [p.seat for p in br.pads.values()] == [0, 1, 2]
        del inputs[1]
        await br.scan()
        inputs.append(("/dev/input/event30", DS_NAME, "other-mac"))
        devs["/dev/input/event30"] = (FakeDev(), XBOX, [])
        await br.scan()
        assert {path: p.seat for path, p in br.pads.items()} == {
            "/dev/input/event7": 0, "/dev/input/event9": 2, "/dev/input/event30": 1}
        for p in list(br.pads):
            await br.detach(p)

    asyncio.run(run())


def test_restarted_bridge_keeps_controller_numbers(tmp_path):
    """브리지가 다시 떠도 패드는 같은 번호 · 자리. 기록이 없거나 깨졌거나 다른 부팅 때 것이면 장치 순서대로."""
    state = tmp_path / "pads.json"

    async def start(inputs, ids, boot="boot-1"):
        devs = {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}
        br = B.Bridge("ws://x", lambda: list(inputs), lambda path: devs.setdefault(path, (FakeDev(), XBOX, [])),
                      state=str(state), dev_id=lambda path: ids[path], boot=boot)
        br.ws = FakeWs()
        br.on_message({"slots": [slot() for _ in range(3)]})
        await br.scan()
        return br

    async def seats(br):
        await br.scan()
        out = {path: (p.num, p.seat) for path, p in br.pads.items()}
        return dict(sorted(out.items()))

    async def stop(br):  # 브리지만 죽음: 패드는 그대로라 기록을 고치지 않음
        for p in br.pads.values():
            p.task.cancel()

    async def run():
        e7, e8, e9, e30 = (f"/dev/input/event{n}" for n in (7, 8, 9, 30))
        ids = {e7: "input70", e8: "input71", e9: "input72", e30: "input90"}
        mk = lambda *paths: [(p, DS_NAME, "aa:bb") for p in paths]

        # 1번 패드가 빠진 채 다시 뜸: 2번 · 3번은 2P · 3P 그대로, 돌아온 1번은 1P
        inputs = mk(e7, e8, e9)
        br = await start(inputs, ids)
        del inputs[0]
        assert await seats(br) == {e8: (1, 1), e9: (2, 2)}
        await stop(br)
        br = await start(inputs, ids)
        assert await seats(br) == {e8: (1, 1), e9: (2, 2)}
        inputs.append((e7, DS_NAME, "aa:bb"))
        ids[e7] = "input91"  # 다시 붙은 패드는 새 장치
        assert await seats(br) == {e7: (0, 0), e8: (1, 1), e9: (2, 2)}
        await stop(br)

        # 2번 패드가 더 큰 장치 번호로 다시 붙은 뒤 다시 뜸: 2번 · 3번이 서로 바뀌지 않음
        del inputs[:]
        inputs += mk(e7, e9, e30)
        ids.update({e7: "input70", e9: "input72", e30: "input90"})
        state.write_text(json.dumps({"boot": "boot-1", "nums": {"input70": 0, "input72": 2, "input90": 1}}))
        br = await start(inputs, ids)
        assert await seats(br) == {e30: (1, 1), e7: (0, 0), e9: (2, 2)}
        await stop(br)
        saved = json.loads(state.read_text())
        assert saved == {"boot": "boot-1", "nums": {"input70": 0, "input72": 2, "input90": 1}}  # 주소(uniq)는 적지 않음

        # 기록을 못 쓰면 지금까지처럼 장치 순서대로: 다른 부팅 · 깨진 파일 · 모양이 틀린 값 · 파일 없음
        for text, boot in ((None, "boot-2"), ("{", "boot-1"), ('{"boot": "boot-1", "nums": {"input72": "x", "input90": -1}}', "boot-1")):
            if text is not None:
                state.write_text(text)
            br = await start(inputs, ids, boot)
            assert await seats(br) == {e30: (2, 2), e7: (0, 0), e9: (1, 1)}
            await stop(br)
        state.unlink()
        br = await start(inputs, ids)
        assert await seats(br) == {e30: (2, 2), e7: (0, 0), e9: (1, 1)}
        # 같은 번호가 두 번 적혀 있으면 뒤 패드는 빈 번호를 받음(둘이 한 자리에 앉지 않음)
        await stop(br)
        state.write_text(json.dumps({"boot": "boot-1", "nums": {"input70": 1, "input72": 1}}))
        br = await start(inputs, ids)
        assert sorted(n for n, _ in (await seats(br)).values()) == [0, 1, 2]
        await stop(br)

    asyncio.run(run())


def test_manual_combo_switches_seat_and_is_not_sent():
    async def run():
        dev = FakeDev()
        br = make_bridge([("/dev/input/event7", XBOX_NAME, "")], {"/dev/input/event7": (dev, XBOX, [])}, seats=3)
        await br.scan()
        dev.put((B.EV_KEY, 0x13A, 1), (B.EV_KEY, 0x13D, 1))  # − + L스틱
        await asyncio.sleep(0.03)
        dev.put((B.EV_KEY, 0x137, 1))                         # R: 다음 자리
        await asyncio.sleep(0.03)
        pad = br.pads["/dev/input/event7"]
        assert pad.seat == 1 and br.ws.sent[-1]["s"] == 1 and br.ws.sent[-1]["b"] == []
        assert {"seat": [1]} in br.ws.sent
        assert [m for m in br.ws.sent if m.get("s") == 0][-1]["b"] == []  # 떠난 자리는 중립
        dev.put((B.EV_KEY, 0x137, 0), (B.EV_KEY, 0x13D, 0))  # − 만 남음: 다 뗄 때까지 안 보냄
        await asyncio.sleep(0.03)
        assert br.ws.sent[-1]["b"] == []
        dev.put((B.EV_KEY, 0x13A, 0))
        await asyncio.sleep(0.03)
        dev.put((B.EV_KEY, 0x137, 1))
        await asyncio.sleep(0.03)
        assert pad.seat == 1 and br.ws.sent[-1]["b"] == ["R"]
        dev.put((B.EV_KEY, 0x13A, 1), (B.EV_KEY, 0x13D, 1))  # R 을 누른 채 조합을 잡으면 안 넘어감
        dev.put((B.EV_KEY, 0x137, 0), (B.EV_KEY, 0x136, 1))  # L: 이전 자리
        await asyncio.sleep(0.03)
        assert pad.seat == 0
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_minus_waits_only_while_it_may_be_the_combo():
    """스위치로 가는 버튼을 시간을 정해 넣고 봄(브라우저의 seatComboStep 과 같은 규칙)."""
    def sent(*steps, seats=3):
        p = pad(name=XBOX_NAME)
        br = make_bridge([], {}, seats=seats)
        br.pads["x"], p.seat = p, 0
        out = []
        for now, keys in steps:
            p.keys = set(keys.split())
            seat = br.next_seat(p, now)
            p.seat = p.seat if seat is None else seat
            out.append(" ".join(p.snapshot()["b"]))
        return out, p.seat

    # 짧게 누름: 뗄 때 한 번. 떼는 것을 늦게 봐도 사라지지 않음
    assert sent((1, "MINUS"), (1.79, "MINUS"), (1.8, ""), (1.87, ""), (1.89, "")) == (["", "", "MINUS", "MINUS", ""], 0)
    assert sent((1, "MINUS"), (9, ""), (9.1, "")) == (["", "MINUS", ""], 0)
    # 뗀 − 를 아직 보내는 중에 다시 누름: 두 번은 두 번으로, 조합이면 더 보내지 않음
    assert sent((1, "MINUS"), (1.03, ""), (1.05, "MINUS"), (1.07, ""), (1.14, ""), (1.16, "")) == (["", "MINUS", "", "MINUS", "MINUS", ""], 0)
    assert sent((1, "MINUS"), (1.03, ""), (1.04, "MINUS R"), (1.06, "")) == (["", "MINUS", "", ""], 1)
    # 길게 누름: 0.8초부터 뗄 때까지. 그 뒤에 R 을 눌러도 자리가 바뀜
    assert sent((1, "MINUS"), (1.75, "MINUS"), (1.85, "MINUS"), (3, "MINUS"), (3.1, "")) == (["", "", "MINUS", "MINUS", ""], 0)
    assert sent((1, "MINUS"), (1.85, "MINUS"), (1.9, "MINUS R"), (2, "")) == (["", "MINUS", "", ""], 1)
    # 조합: 다 뗄 때까지 안 보냄. 다른 버튼(A)은 그대로 가고, 누른 채 여러 번 옮길 수 있음
    assert sent((1, "MINUS"), (1.1, "MINUS A"), (1.2, "MINUS"), (1.3, "MINUS R"), (1.4, "MINUS"), (1.5, "MINUS R"), (1.6, "R"),
                (1.7, ""), (1.8, "R")) == (["", "A", "", "", "", "", "", "", "R"], 2)
    # L / R 을 먼저 누르고 있었거나 + 와 함께 누름: 게임 조작이라 바로 감
    assert sent((1, "L"), (1.1, "L MINUS"), (1.2, "L MINUS R")) == (["L", "L MINUS", "L MINUS R"], 0)
    assert sent((1, "MINUS"), (1.1, "MINUS PLUS"), (1.2, "MINUS PLUS R")) == (["", "MINUS PLUS", "MINUS PLUS R"], 0)
    # 자리가 하나면 조합이 없으므로 미루지 않음
    assert sent((1, "MINUS"), (1.1, "MINUS R"), (1.2, ""), seats=1) == (["MINUS", "MINUS R", ""], 0)
    # 그때부터 누르고 있던 L 은 자리가 늘어난 뒤에도 새로 누른 것이 아님
    p, br = pad(name=XBOX_NAME), make_bridge([], {}, seats=1)
    br.pads["x"], p.seat, p.keys = p, 0, {"L"}
    br.next_seat(p, 1)
    br.slots = br.slots * 2
    p.keys = {"L", "MINUS"}
    assert br.next_seat(p, 2) is None and p.snapshot()["b"] == ["L", "MINUS"]


def test_held_minus_is_sent_without_new_events_and_a_tap_ends_by_itself():
    async def run():
        dev = FakeDev()
        br = make_bridge([("/dev/input/event7", XBOX_NAME, "")], {"/dev/input/event7": (dev, XBOX, [])}, seats=2)
        await br.scan()
        for down, wait in ((1, 1.2), (0, 0.2), (1, 0.15), (0, 0.4)):  # 길게, 짧게: 그사이 장치 이벤트는 없음
            dev.put((B.EV_KEY, 0x13A, down))
            await asyncio.sleep(wait)
        sent = ["MINUS" in m["b"] for m in br.ws.sent if "b" in m]
        assert [on for i, on in enumerate(sent) if i == 0 or on != sent[i - 1]] == [False, True, False, True, False]
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_pad_unplugged_right_after_a_short_press(monkeypatch):
    """뗀 − 를 아직 보내는 중에 빠져도 눌린 채로 남지 않음."""
    monkeypatch.setattr(B, "SELECT_TAP_SEC", 60)
    async def run():
        dev = FakeDev()
        br = make_bridge([("/dev/input/event7", XBOX_NAME, "")], {"/dev/input/event7": (dev, XBOX, [])}, seats=2)
        await br.scan()
        for down in (1, 0):
            dev.put((B.EV_KEY, 0x13A, down))
            await asyncio.sleep(0.05)
        await br.detach("/dev/input/event7")
        assert [m["b"] for m in br.ws.sent if "b" in m][-2:] == [["MINUS"], []]

    asyncio.run(run())


def test_combo_picks_a_free_seat_then_our_other_pad_then_someone_elses():
    """자리 넷 중 1P 에서 L / R. 같은 종류끼리는 가는 방향으로 가까운 자리."""
    for ours, others, want in (({1}, {2}, "33"), ({2}, {1, 3}, "22"), (set(), {1, 2, 3}, "31"), (set(), set(), "31")):
        for shoulder, seat in zip("LR", want):
            br = make_bridge([], {}, seats=4)
            br.on_message({"slots": [slot(claimers=i in others) for i in range(4)]})
            for i in {0} | ours:
                br.pads[i] = pad(name=XBOX_NAME)
                br.pads[i].seat = i
            for keys in ({"MINUS"}, {"MINUS", shoulder}):
                br.pads[0].keys = keys
                got = br.next_seat(br.pads[0], 1)
            assert got == int(seat), (ours, others, shoulder)


def test_swapped_pad_moves_at_once(monkeypatch):
    """맞바꾼 상대 패드: 누르고 있던 버튼은 바로 새 자리로 가고, 옛 자리의 진동은 멈춤."""
    monkeypatch.setattr(B, "KEEPALIVE_SEC", 60)  # 유지 신호가 대신 보내 주지 않게
    async def run():
        inputs = [(f"/dev/input/event{n}", XBOX_NAME, "") for n in (7, 8)]
        br = make_bridge(inputs, {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}, seats=2)
        await br.scan()
        first, second = br.pads.values()
        await asyncio.sleep(0.05)  # 붙을 때 보내는 것까지
        br.on_message({"lh": [1, 1], "s": 1})
        second.keys = {"A"}
        await br.move(first, 1)
        assert second.seat == 0 and second.want == (0, 0)
        await asyncio.sleep(0.05)
        assert [(m["b"], m["s"]) for m in br.ws.sent if m.get("b")] == [(["A"], 0)]
        for p in list(br.pads):
            await br.detach(p)

    asyncio.run(run())


def test_combo_skips_or_swaps_with_our_other_pad():
    """패드 둘로 자리 넷: 우리 다른 패드와 브라우저가 맡은 자리는 건너뜀. 자리가 둘뿐이면 맞바꿈."""
    async def run():
        paths = ["/dev/input/event7", "/dev/input/event8"]
        for seats, want in ((4, [3, 1]), (2, [1, 0])):
            devs = {p: (FakeDev(), XBOX, []) for p in paths}
            br = make_bridge([(p, XBOX_NAME, p) for p in paths], devs, seats=seats)
            await br.scan()
            assert [br.pads[p].seat for p in paths] == [0, 1]
            br.on_message({"slots": [slot(claimers=i == 2) for i in range(seats)]})
            for code, down in ((0x13A, 1), (0x137, 1), (0x137, 0), (0x13A, 0)):  # − + R
                devs[paths[0]][0].put((B.EV_KEY, code, down))
                await asyncio.sleep(0.03)
            await br.scan()
            assert [br.pads[p].seat for p in paths] == want
            assert not any(m.get("b") for m in br.ws.sent)
            for p, s in zip(paths, want):  # 입력도 진동도 바뀐 자리로. 두 패드가 유지 신호를 따로 보내므로 눌린 것만 골라 봄
                br.ws.sent.clear()
                for down in (1, 0):
                    devs[p][0].put((B.EV_KEY, 0x131, down))
                    await asyncio.sleep(0.05)
                assert {(*m["b"], m["s"]) for m in br.ws.sent if m.get("b")} == {("A", s)}
            br.on_message({"lh": [1, 1], "s": want[1]})
            assert [any(br.pads[p].want) for p in paths] == [False, True]
            for p in paths:
                await br.detach(p)

    asyncio.run(run())


def test_turn_target_rules():
    T = B.turn_target
    assert T(0, 10, 5, {1: (9.8, 10)}) == 1                    # 쉬는 중 + 다른 자리 하나만 울림
    assert T(0, 10, 0.2, {1: (9.8, 10)}) is None               # 조작 중
    assert T(0, 10, 5, {1: (9.95, 10)}) is None                # 아직 확인 시간 전(내 자리도 곧 울릴 수 있음)
    assert T(0, 10, 5, {0: (9.8, 10), 1: (9.8, 10)}) is None   # 내 자리도 울림: 모두에게 가는 연출
    assert T(0, 10, 5, {1: (9.8, 10), 2: (9.8, 10)}) is None   # 두 자리가 같이 울림
    assert T(1, 10, 5, {1: (9.8, 10)}) is None                 # 이미 그 자리
    assert T(0, 10, 5, {0: (1, 9), 1: (9.8, 10)}) == 1         # 내 자리 진동은 한참 전에 끝남
    assert T(0, 10, 5, {1: (5, 9)}) is None                    # 다른 자리 진동도 이미 끝남
    assert T(0, 10, 5, {0: (9.8, 9.9), 1: (9.8, 10)}) is None  # 같이 울리다 내 자리가 먼저 멈춤


def test_turn_follow_moves_the_only_idle_pad():
    async def run():
        dev = FakeDev()
        inputs = [("/dev/input/event7", XBOX_NAME, "")]
        devs = {"/dev/input/event7": (dev, XBOX, []), "/dev/input/event8": (FakeDev(), XBOX, [])}
        br = make_bridge(inputs, devs, seats=3, follow=True)
        await br.scan()
        pad = br.pads["/dev/input/event7"]
        br.on_message({"lh": [0.5, 0], "s": 2})  # 방금 붙은(조작한) 패드는 안 넘어감
        await asyncio.sleep(B.KEEPALIVE_SEC * 2.5)
        assert pad.seat == 0
        pad.active_at -= 10
        br.on_message({"lh": [0.5, 0], "s": 2})
        await asyncio.sleep(B.KEEPALIVE_SEC * 1.5)
        assert pad.seat == 2 and br.ws.sent[-1]["s"] == 2 and {"seat": [2]} in br.ws.sent
        br.on_message({"lh": [0.5, 0], "s": 2})  # 옮긴 자리의 진동은 이 패드로 옴
        await asyncio.sleep(0.05)
        assert dev.calls[-1] == ("write", B.EV_FF, 7, 1)

        br.on_message({"slots": [slot(claimers=1), slot(), slot(claimers=1, you=True)]})  # 자리 1 은 브라우저가 맡음
        br.rumbles.clear()
        pad.active_at -= 10
        br.on_message({"lh": [0.5, 0], "s": 0})
        await asyncio.sleep(B.KEEPALIVE_SEC * 3.5)
        assert pad.seat == 2, "다른 접속이 맡은 자리로는 안 넘어감"
        br.on_message({"slots": [slot(), slot(), slot()]})

        inputs.append(("/dev/input/event8", XBOX_NAME, ""))  # 패드가 둘이면 각자 자리: 따라가지 않음
        await br.scan()
        br.rumbles.clear()
        for p in br.pads.values():
            p.active_at -= 10
        br.on_message({"lh": [0.5, 0], "s": 1})
        await asyncio.sleep(B.KEEPALIVE_SEC * 3.5)
        assert sorted(p.seat for p in br.pads.values()) == [1, 2]
        for p in list(br.pads):
            await br.detach(p)

    asyncio.run(run())


def test_turn_follow_is_off_by_default():
    async def run():
        br = make_bridge([("/dev/input/event7", XBOX_NAME, "")], {"/dev/input/event7": (FakeDev(), XBOX, [])}, seats=2)
        await br.scan()
        br.pads["/dev/input/event7"].active_at -= 10
        br.on_message({"lh": [0.5, 0], "s": 1})
        await asyncio.sleep(B.KEEPALIVE_SEC * 3.5)
        assert br.pads["/dev/input/event7"].seat == 0
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_seat_is_given_again_when_nxbt_comes_back_with_fewer_seats():
    async def run():
        inputs = [(f"/dev/input/event{n}", XBOX_NAME, "") for n in (7, 8)]
        br = make_bridge(inputs, {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}, seats=2)
        await br.scan()
        br.on_message({"slots": [slot()]})
        await br.scan()
        assert [p.seat for p in br.pads.values()] == [0, None] and br.ws.sent[-1] == {"seat": [0]}

        br.on_message({"slots": [slot(), slot()]})  # 자리를 바꿔 앉아 있던 중에 줄어도 한 자리에 둘이 앉지 않음
        await br.scan()
        first, second = br.pads.values()
        await br.move(first, 1)
        await br.move(second, 0)
        br.on_message({"slots": [slot()]})
        await br.scan()
        assert [p.seat for p in br.pads.values()] == [0, None] and br.ws.sent[-1] == {"seat": [0]}
        for p in list(br.pads):
            await br.detach(p)

    asyncio.run(run())


def test_button_held_when_the_pad_appears_is_sent_at_once():
    """Wolf 는 첫 입력 때 패드를 만듦: 그 버튼을 바로 떼도(다음 유지 전송 전) 눌림이 스위치에 감."""
    async def run():
        dev = FakeDev()
        inputs = [("/dev/input/event7", XBOX_NAME, "")]
        br = make_bridge(inputs, {"/dev/input/event7": (dev, XBOX, [0x131])})
        await br.scan()
        await asyncio.sleep(B.KEEPALIVE_SEC / 4)
        dev.put((B.EV_KEY, 0x131, 0))
        await asyncio.sleep(B.KEEPALIVE_SEC / 4)
        assert [m["b"] for m in br.ws.sent if "b" in m] == [["A"], []]
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_turn_follow_setting():
    assert [B.follow_on({"TURN_FOLLOW": v}) for v in ("1", "true", "ON", "", "0", "off", "false")] == [True] * 3 + [False] * 4
    assert not B.follow_on({})


def test_pad_waits_for_nxbt_seats():
    async def run():
        inputs = [("/dev/input/event7", XBOX_NAME, "")]
        br = make_bridge(inputs, {"/dev/input/event7": (FakeDev(), XBOX, [])}, seats=0)  # 아직 nxbt 상태를 못 받음
        await br.scan()
        await asyncio.sleep(B.KEEPALIVE_SEC * 1.5)
        assert not [m for m in br.ws.sent if "s" in m]
        br.on_message({"slots": [slot()]})
        await br.scan()
        assert br.ws.sent[-1] == {"seat": [0]}
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_joycon_seat_gets_the_same_layout_a_browser_pad_sends():
    """조이콘(옆으로 잡기) 자리: 브리지는 Pro 배치 그대로 보내고 nxbt 가 조이콘 버튼 · 스틱으로 바꿈."""
    from test_slots import server
    p = pad()
    p.seat = 0
    p.feed(B.EV_KEY, 0x131, 1)   # 오른쪽 버튼(A)
    p.feed(B.EV_KEY, 0x136, 1)   # L
    p.feed(B.EV_ABS, B.ABS_Y, -32768)  # 왼쪽 스틱 위
    p.motion_path, p.motion_res, p.motion_val = "m", {c: a[2] for c, a in DS_MOTION.items()}, {B.ABS_Y: 8192}
    msg = p.message(1)
    assert server.LINK_KEYS.issuperset(msg) and server.parse_imu(msg["m"]) == list(server.IMU_REST)
    pkt = server.to_packet(msg, "joycon_r")
    assert pkt["X"] and pkt["JCR_SL"] and not pkt["A"]
    assert (pkt["R_STICK"]["X_VALUE"], pkt["R_STICK"]["Y_VALUE"]) == (-100, 0)
    pkt = server.to_packet(msg, "joycon_l")
    assert pkt["DPAD_DOWN"] and pkt["JCL_SL"] and (pkt["L_STICK"]["X_VALUE"], pkt["L_STICK"]["Y_VALUE"]) == (100, 0)


def test_rumble_plays_updates_and_stops():
    async def run():
        dev = FakeDev()
        inputs = [("/dev/input/event7", XBOX_NAME, "")]
        br = make_bridge(inputs, {"/dev/input/event7": (dev, XBOX, [])})
        await br.scan()
        assert br.on_message({"rumble": [0.5, 0.5], "lh": [1, 0.5], "s": 1}) is True  # 다른 자리
        br.on_message({"rumble": [0.5, 0.5], "lh": [1, 0.5], "s": 0})
        await asyncio.sleep(0.05)
        assert dev.calls == [("upload", (65535, 32767)), ("write", B.EV_FF, 7, 1)]
        br.on_message({"rumble": [0.5, 0.5], "lh": [1, 0.5], "s": 0})  # 같은 값 유지 전송: 다시 올리지 않음
        await asyncio.sleep(0.05)
        assert len(dev.calls) == 2
        br.on_message({"rumble": [0, 0], "lh": [0, 0], "s": 0})
        await asyncio.sleep(0.05)
        assert dev.calls[2:] == [("erase", 7)]

        br.on_message({"lh": [0.2, 0], "s": 0})  # nxbt 가 멈춤을 못 보내고 끊겨도 스스로 멈춤
        await asyncio.sleep(B.RUMBLE_HOLD_SEC + B.KEEPALIVE_SEC * 2.5)
        assert dev.calls[3:] == [("upload", (13107, 0)), ("write", B.EV_FF, 7, 1), ("erase", 7)]

        dev.erase_effect = lambda fx: (_ for _ in ()).throw(OSError(5, "I/O error"))  # 멈춤이 실패하면
        br.on_message({"lh": [0.2, 0], "s": 0})
        await asyncio.sleep(0.05)
        br.on_message({"lh": [0, 0], "s": 0})  # nxbt 는 멈춤을 한 번만 보냄
        await asyncio.sleep(0.05)
        assert br.pads["/dev/input/event7"].fx == 7
        del dev.erase_effect
        await asyncio.sleep(B.KEEPALIVE_SEC * 2.5)  # 될 때까지 스스로 다시 지움(길게 올린 효과가 계속 울리지 않게)
        assert dev.calls[-1] == ("erase", 7) and br.pads["/dev/input/event7"].fx is None
        await br.detach("/dev/input/event7")

    asyncio.run(run())


def test_denied_connection_is_reported():
    assert make_bridge([], {}).on_message({"denied": True}) is False
