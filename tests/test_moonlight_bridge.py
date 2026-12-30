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


def make_bridge(inputs, devs, seats=1, follow=True):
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


def test_button_carried_to_another_seat_says_it_was_not_pressed_there():
    """누른 채 옮겨 온 버튼뿐이면(맞바꿔 옮겨진 패드도) held 로 알림: nxbt 는 끊긴 자리에서 새로 누른 때만 스위치를 부름."""
    async def run():
        br = make_bridge([], {}, seats=3)
        for i in range(2):
            br.pads[i] = pad(name=XBOX_NAME)
            br.pads[i].num = br.pads[i].seat = i

        async def sent(i, *keys):
            br.pads[i].keys = set(keys)
            await br.send(br.pads[i])
            msg = [m for m in br.ws.sent if "b" in m][-1]
            return msg["s"], msg["b"], msg.get("held")

        assert await sent(0, "A") == (0, ["A"], None) and await sent(1, "B") == (1, ["B"], None)
        await br.move(br.pads[0], 1)
        assert await sent(0, "A") == (1, ["A"], True) and await sent(1, "B") == (0, ["B"], True)
        await br.move(br.pads[0], 2)
        assert await sent(0, "A") == await sent(0, "A") == (2, ["A"], True)
        assert await sent(0, "A", "X") == (2, ["A", "X"], None) and await sent(0, "A") == (2, ["A"], None)
        await br.move(br.pads[0], 0)
        await br.move(br.pads[0], 2)
        assert await sent(0) == (2, [], None) and await sent(0, "A") == (2, ["A"], None), "놓았다가 다시 누름"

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


# 스위치 실기에서 받은 진동 [ms, 자리, 세기]: 인생게임(4인), 요트 · 만칼라(게임전집51, 2인).
# start: 패드가 앉아 있던 자리, turns: 차례가 온 [ms, 자리], press: 누른 [ms, 자리]
TURN_RUNS = json.loads(Path(__file__).with_name("turn_rumble.json").read_text(encoding="utf-8"))


def check_turn_rules(signal):
    """차례 판단 규칙. 브라우저(test_web_seats)도 같은 표로 봄. signal([[ms, 자리, 세기]], [[자리, 조작한 ms]], 지금 ms) → 자리 | None."""
    def T(*spans, used=()):  # (자리, 시작, 끝, 세기): 서버처럼 떨리는 동안 되풀이하고 끝에 0
        return signal(sorted([t, s, v if t < end else 0] for s, start, end, v in spans for t in (*range(start, end, 50), end)), list(used), 10000)

    assert T((1, 9800, 10000, .1)) == 1                           # 다른 자리 하나만 울림
    assert T((1, 9900, 10000, .1)) is None                        # 아직 지켜보는 중(다른 자리도 곧 울릴 수 있음)
    assert T((1, 9000, 9400, .1)) is None                         # 이미 끝난 진동
    assert T((0, 9800, 10000, .1), (1, 9800, 10000, .1)) is None  # 두 자리가 같이 울림: 모두에게 가는 연출
    assert T((0, 9800, 9900, .1), (1, 9800, 10000, .1)) is None   # 같이 울리다 한 자리가 먼저 멈춤
    assert T((0, 1000, 9000, .1), (1, 9800, 10000, .1)) == 1      # 다른 자리 진동은 한참 전에 끝남
    assert T((1, 9800, 10000, .02)) is None                       # 앞 진동의 꼬리
    assert T((1, 9700, 9850, .9)) is None                         # 짧고 셈
    assert T((1, 9700, 9950, .9)) == 1                            # 세고 김
    assert T((1, 9500, 9600, .9), (1, 9700, 9850, .9)) == 1       # 잠깐 끊긴 것은 이어서 셈
    assert T((1, 8900, 9100, .9), (1, 9700, 9850, .9)) is None    # 오래 끊긴 것은 따로 셈
    assert T((1, 9700, 9950, .9), used=[[1, 8000]]) is None       # 방금 조작한 자리가 울림: 그 조작에 대한 반응
    assert T((1, 9700, 9950, .9), used=[[1, 7000], [0, 9600]]) == 1


def check_turn_replay(replay):
    """실기 기록을 그대로 흘려 넣음. replay(기록, 손으로 옮기는 [[ms, 자리]]) → 차례 따라가기가 옮긴 [[ms, 자리]]."""
    for name, run in TURN_RUNS.items():
        if name == "mancala":
            continue
        moves = replay(run, [])
        assert [s for _, s in moves] == [s for _, s in run["turns"]], (name, moves)
        assert all(0 <= at - turn <= 200 for (at, _), (turn, _) in zip(moves, run["turns"])), (name, moves)
    run = TURN_RUNS["mancala"]  # 차례 알림이 늘 상대 자리의 센 진동과 겹쳐 가려낼 수 없음: 손으로 옮긴 자리를 되돌리지만 않으면 됨
    for late in (0, 300, 800):
        assert replay(run, [[t + late, s] for t, s in run["turns"]]) == [], late


def test_turn_signal_rules():
    def signal(events, used, now):
        rumbles = {}
        for t, s, v in events:
            B.note_turn_rumble(rumbles, s, v, t / 1000)
        return B.turn_signal(rumbles, {s: t / 1000 for s, t in used}, now / 1000)

    check_turn_rules(signal)


def test_turn_follow_replays_real_games(monkeypatch):
    clock = Ev(ms=0)
    monkeypatch.setattr(B, "time", Ev(monotonic=lambda: clock.ms / 1000))

    async def run_one(run, hands):
        clock.ms = 0
        br = make_bridge([], {}, seats=4)
        p = br.pads["pad"] = pad()
        p.num, br.owners = 0, dict.fromkeys(range(4), 0)  # 패드 하나가 네 자리를 다 맡음
        p.seat, moves = run["start"], []
        hands, press, rumble = list(hands), list(run["press"]), list(run["rumble"])
        due = lambda q: [q.pop(0) for _ in range(sum(e[0] <= clock.ms for e in q))]
        for clock.ms in range(0, rumble[-1][0] + 1500, 10):
            for _, s in due(hands):
                await br.move(p, s)
            p.feed(B.EV_KEY, 0x131, any(s == p.seat for _, s in due(press)))
            for _, s, v in due(rumble):
                br.on_message({"rumble": [v, v], "lh": [v, v], "s": s})
            seat = br.next_seat(p, clock.ms / 1000)
            if seat is not None:
                await br.move(p, seat)
                moves.append([clock.ms, seat])
        return moves

    check_turn_replay(lambda run, hands: asyncio.run(run_one(run, hands)))


class Couch:
    """패드 여럿이 자리를 나눠 앉아 노는 것을 10ms 씩 돌림. 시계가 가짜라 기다리지 않음."""

    def __init__(self, monkeypatch, pads=2, seats=4, follow=True):
        self.ms, self.moves = 0, []
        monkeypatch.setattr(B, "time", Ev(monotonic=lambda: self.ms / 1000))
        self.br = make_bridge([], {}, seats=seats, follow=follow)
        for i in range(pads):
            self.plug(i)

    def plug(self, i):
        p = self.br.pads[i] = pad(name=XBOX_NAME)
        p.num, p.seat = i, self.br.seat_for(i)

    async def run(self, ms):
        for _ in range(0, ms, 10):
            self.ms += 10
            for i, p in self.br.pads.items():
                seat = self.br.next_seat(p, self.ms / 1000)
                if seat is not None:
                    await self.br.move(p, seat)
                    self.moves.append((i, seat))
                await self.br.send(p)

    async def keys(self, i, *names):
        self.br.pads[i].keys = set(names)
        await self.run(50)

    async def tap(self, i, *names):
        await self.keys(i, *names)
        await self.keys(i)

    async def go(self, i, *shoulders, hold=()):
        """− 를 누른 채 L / R 을 차례로."""
        for s in shoulders:
            await self.keys(i, "MINUS", *hold)
            await self.keys(i, "MINUS", s, *hold)
        await self.keys(i, *hold)

    def rumble(self, seat, amp):
        self.br.on_message({"rumble": [amp, amp], "lh": [amp / 5, 0], "s": seat})  # lh(패드에 줄 세기)는 주파수에 따라 약해짐: 차례는 원래 세기로 봄

    async def turn(self, seat, idle=3000, amp=.1):
        """idle 만큼 쉰 뒤 그 자리만 울림(인생게임의 차례 알림처럼). 반환값: 그동안 저절로 옮긴 [(패드, 자리)]."""
        await self.run(idle)
        self.moves.clear()
        for t in range(0, 400, 50):
            self.rumble(seat, amp)
            await self.run(50)
        self.rumble(seat, 0)
        await self.run(600)
        return self.moves[:]

    def status(self, *off, seats=4):
        """nxbt 가 1초마다 보내는 상태. off: 스위치에 안 붙어 있는 자리들."""
        self.br.on_message({"slots": [{**slot(), "state": "connecting" if s in off else "connected"} for s in range(seats)]})

    async def share(self):
        """게임이 자리마다 "L + R 을 누르세요"라고 물을 때: 1P · 3P 는 A, 2P · 4P 는 B 가 가서 누름."""
        for i, go in ((0, ""), (1, ""), (0, "R"), (1, "R")):
            await self.go(i, *go)
            await self.tap(i, "L", "R")

    @property
    def seats(self):
        return [p.seat for p in self.br.pads.values()]

    @property
    def claimed(self):
        return [m["seat"] for m in self.br.ws.sent if "seat" in m][-1]


def test_two_pads_take_turns_for_four_players(monkeypatch):
    async def run():
        c = Couch(monkeypatch)
        await c.share()
        assert c.br.owners == {0: 0, 1: 1, 2: 0, 3: 1} and c.seats == [2, 3] and c.claimed == [0, 1, 2, 3]
        # 차례가 오면 맡은 패드만 감. 이미 앉아 있으면 그대로
        assert [await c.turn(s) for s in (0, 1, 2, 3, 0)] == [[(0, 0)], [(1, 1)], [(0, 2)], [(1, 3)], [(0, 0)]]
        assert await c.turn(1, idle=0) == [(1, 1)]
        await c.tap(1, "A")
        assert await c.turn(3, idle=0) == [], "조작한 지 1초가 안 된 패드는 안 넘어감"
        assert c.claimed == [0, 1, 2, 3]
        taken = [slot(claimers=2 if s == 2 else 1, you=True) for s in range(4)]
        c.br.on_message({"slots": taken})  # 3P 를 다른 접속도 쓰는 동안은 안 가고, 나가면 감
        assert await c.turn(2) == []
        c.br.on_message({"slots": [slot(claimers=1, you=True)] * 4})
        assert await c.turn(2) == [(0, 2)]
        await c.run(3000)
        c.moves.clear()
        for s in (0, 2):  # 옮긴 지 1초가 안 되면 또 옮기지 않음
            c.rumble(s, .1)
            await c.run(200)
            c.rumble(s, 0)
            await c.run(200)
        assert c.moves == [(0, 0)]

    asyncio.run(run())


def test_rumble_while_a_seat_connects_is_not_a_turn(monkeypatch):
    """스위치는 붙은 자리를 등록하며 한 번 세게 떪. 서버가 바빠 멈춤이 늦게 오면 차례만큼 길어 보임(브라우저도 같은 규칙: test_web_seats)."""
    async def run():
        c = Couch(monkeypatch)
        await c.share()  # 패드 둘이 1P · 3P 와 2P · 4P 를 맡고 지금은 3P 와 4P 에 앉음
        c.status(0)  # 1P 가 끊겼다가 다시 붙음
        assert await c.turn(0, amp=1) == [], "붙었다는 상태보다 진동이 먼저 옴"
        c.status()
        assert await c.turn(0, idle=0, amp=1) == []
        c.status()  # 상태는 1초마다 되풀이됨: 그때마다 새로 붙은 것으로 보지 않음
        assert await c.turn(1, idle=0) == [(1, 1)], "다른 자리의 차례는 가리지 않음"
        assert await c.turn(0, idle=2500, amp=1) == [], "붙은 지 4.5초"
        assert await c.turn(0, idle=0) == [(0, 0)], "붙은 지 5.5초: 차례를 따라감"

        c.status(0, 1, 2, 3)  # 스위치가 자다 깨어 네 자리가 한꺼번에 붙음
        await c.run(3000)
        c.status()
        assert [await c.turn(s, idle=0, amp=1) for s in (2, 3, 0, 1)] == [[]] * 4
        await c.run(1000)
        assert [await c.turn(s, idle=0) for s in (2, 3, 0, 1)] == [[(0, 2)], [(1, 3)], [(0, 0)], [(1, 1)]]

    asyncio.run(run())


def test_restarted_bridge_does_not_take_connected_seats_for_new_ones(monkeypatch):
    async def run():
        c = Couch(monkeypatch)  # 막 뜬 브리지가 처음 받은 상태에 네 자리가 이미 붙어 있음
        c.br.owners = {0: 0, 1: 1, 2: 0, 3: 1}
        assert await c.turn(2, idle=500) == [(0, 2)], "차례를 바로 따라감"

    asyncio.run(run())


def test_two_players_are_never_moved(monkeypatch):
    """1P 와 2P 에서만 누르면 맡은 자리가 하나씩이라 실기 기록 8개 어느 것에도 안 옮겨 감."""
    async def run():
        for name, rec in TURN_RUNS.items():
            c = Couch(monkeypatch)
            await c.tap(0, "A")
            await c.tap(1, "A")
            assert c.claimed == [0, 1]
            await c.run(3000)
            c.moves.clear()
            start, press = c.ms, [t for t, _ in rec["press"]]
            for t, s, v in rec["rumble"]:
                await c.run(start + t - c.ms)
                c.rumble(s, v)
                for p, seat in ((0, 0), (1, 1)):
                    c.br.pads[p].keys = {"A"} if [seat for at, x in rec["press"] if x == seat and 0 <= t - at < 80] else set()
            await c.run(1000)
            assert c.moves == [] and c.seats == [0, 1] and c.br.owners == {0: 0, 1: 1}, name

    asyncio.run(run())


def test_only_the_pad_that_pressed_last_owns_a_seat(monkeypatch):
    async def run():
        c = Couch(monkeypatch)
        await c.tap(0, "A")
        await c.tap(1, "A")
        await c.go(1, "R")  # B 가 3P 로 비켜 있는 동안
        await c.go(0, "R")
        assert c.seats == [1, 2]
        c.br.pads[0].abs[B.ABS_X] = 32767  # 스틱만 기울였거나, 다른 데서 누르던 버튼을 누른 채 지나감
        await c.run(100)
        c.br.pads[0].abs[B.ABS_X] = 0
        await c.go(0, "L")
        await c.keys(0, "ZR")
        await c.go(0, "R", hold=("ZR",))
        await c.go(0, "L", hold=("ZR",))
        await c.keys(0)
        assert c.br.owners == {0: 0, 1: 1} and c.seats == [0, 2], "지나가기만 한 자리는 맡지 않음"
        await c.go(0, "R")
        await c.tap(0, "A")
        await c.go(0, "L")
        assert c.br.owners == {0: 0, 1: 0} and await c.turn(1) == [(0, 1)], "마지막에 누른 패드가 이김"
        c.plug(2)  # 셋째 패드도 같음
        c.br.pads[2].seat = 3
        await c.tap(2, "A")
        await c.go(0, "L")
        await c.go(2, "L")  # 3P 에는 B 가 있으므로 2P 로
        await c.tap(2, "A")
        await c.go(2, "R")
        assert c.br.owners == {0: 0, 1: 2, 3: 2} and await c.turn(1) == [(2, 1)]

    asyncio.run(run())


def test_turn_follow_leaves_swapped_pads_where_they_are(monkeypatch):
    async def run():
        c = Couch(monkeypatch, seats=2)
        await c.tap(0, "A")
        await c.tap(1, "A")
        await c.go(0, "R")
        assert c.seats == [1, 0] and [await c.turn(s) for s in (0, 1)] == [[], []]

    asyncio.run(run())


def test_one_pad_follows_only_the_seats_it_pressed_on(monkeypatch):
    async def run():
        for follow, want in ((True, [(0, 0)]), (False, [])):
            c = Couch(monkeypatch, pads=1, seats=3, follow=follow)
            await c.tap(0, "A")
            assert await c.turn(1) == []
            await c.go(0, "R")
            await c.tap(0, "A")
            assert c.claimed == [1], "혼자 다녀온 1P 에는 새로 온 브라우저 패드가 앉을 수 있어야 함"
            assert await c.turn(2) == [] and await c.turn(0) == want
        await c.go(0, "L")
        assert c.seats == [0], "꺼도 단축키는 됨"

    asyncio.run(run())


def test_owned_seats_are_forgotten_after_everyone_leaves(monkeypatch):
    clock = Ev(sec=1000)
    monkeypatch.setattr(B, "time", Ev(monotonic=lambda: clock.sec))

    async def run():
        both = [(f"/dev/input/event{n}", XBOX_NAME, "") for n in (7, 8)]
        inputs = both[:]
        br = make_bridge(inputs, {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}, seats=4)

        async def plug(*ins):
            inputs[:] = ins
            await br.scan()

        await br.scan()
        own = {0: 0, 1: 1, 2: 0, 3: 1}
        br.owners = dict(own)
        await plug(both[1])  # A 만 빠졌다 붙음
        assert br.claimed == [1, 3]
        clock.sec += 700
        await plug(*both)
        assert br.owners == own and br.claimed == [0, 1, 2, 3]
        for away, want in ((599, own), (600, {})):  # 둘 다 빠짐
            await plug()
            clock.sec += away
            await plug(both[0])
            await plug(*both)
            assert br.owners == want
        assert br.claimed == [0, 1]
        br.owners = {0: 0, 2: 0}
        br.on_message({"slots": [slot()] * 3})  # 자리 수가 바뀜
        await br.scan()
        assert br.owners == {} and br.claimed == [0, 1]
        await plug()

    asyncio.run(run())


def test_moved_pads_buzz_their_new_seat_number(monkeypatch):
    """옮겨 앉은 자리 번호만큼 떨고, 그동안 온 게임 진동은 끝난 뒤에 이어 줌."""
    monkeypatch.setattr(B, "BUZZ_SEC", 0.02)
    monkeypatch.setattr(B, "BUZZ_GAP_SEC", 0.02)
    monkeypatch.setattr(B, "BUZZ_PAUSE_SEC", 0.1)
    pulse = [("upload", B.BUZZ), ("write", B.EV_FF, 7, 1), ("erase", 7)]

    async def calls(pad, n, each=lambda: None):
        """진동 명령이 n 개가 될 때까지 기다린 뒤(바쁜 PC), 더 오는 것이 없는지 0.3초 더 봄."""
        more = 30
        for _ in range(300):
            each()
            await asyncio.sleep(0.01)
            more -= len(pad.dev.calls) >= n
            if more == 0:
                break
        return pad.dev.calls

    async def run():
        inputs = [(f"/dev/input/event{n}", XBOX_NAME, "") for n in (7, 8)]
        devs = {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}
        br = make_bridge(inputs, devs, seats=3)
        await br.scan()
        await asyncio.sleep(0.1)
        a, b = br.pads.values()
        assert a.dev.calls == b.dev.calls == [], "처음 붙을 때는 떨지 않음"
        await br.move(a, 2)
        game = await calls(a, 11, lambda: br.on_message({"lh": [1, .5], "s": 2}))
        assert game == pulse * 3 + [("upload", (65535, 32767)), ("write", B.EV_FF, 7, 1)] and b.dev.calls == []
        a.dev.calls.clear()
        await br.move(a, 1)  # 맞바꾸면 둘 다
        assert await calls(a, 7) == [("erase", 7)] + pulse * 2 and await calls(b, 9) == pulse * 3
        a.dev.calls.clear()
        await br.move(a, 2)
        while not a.dev.calls:
            await asyncio.sleep(0)
        await br.move(a, 1)  # 알리는 중에 또 옮김: 쉬었다가 새 번호만
        clock = asyncio.get_running_loop().time
        since = clock()
        while len(a.dev.calls) < 4:
            await asyncio.sleep(0.005)
        assert clock() - since >= B.BUZZ_PAUSE_SEC
        assert await calls(a, 9) == pulse * 3
        for p in list(br.pads):
            await br.detach(p)

    asyncio.run(run())


def test_swap_while_a_move_is_being_sent_buzzes_the_final_seat(monkeypatch):
    """보내기가 밀린 사이 다른 패드가 맞바꿔 가면, 떨리는 번호도 마지막에 앉은 자리."""
    async def run():
        br = Couch(monkeypatch, seats=3).br
        a, b = br.pads.values()
        br.ws.send_str = lambda _: asyncio.sleep(0)
        await asyncio.gather(br.move(a, 2), br.move(b, 2))
        assert [(p.seat, p.buzz) for p in (a, b)] == [(1, 2), (2, 3)]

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
    assert [B.follow_on({"TURN_FOLLOW": v}) for v in ("1", "true", "", "0", "off", "False", "no")] == [True] * 3 + [False] * 4
    assert B.follow_on({})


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
