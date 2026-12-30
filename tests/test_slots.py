"""하드웨어 없이 가짜 nx 객체로 server.py 의 멀티 슬롯 동작을 검증하는 자기완결 테스트."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
import types


def _install_stubs():
    """로컬 개발 환경에 nxbt/aiohttp 가 없어도 server.py 를 안전하게 import 하도록 최소 스텁 주입."""
    fake_nxbt = types.ModuleType("nxbt")
    fake_nxbt.PRO_CONTROLLER = "PRO_CONTROLLER"
    fake_nxbt.JOYCON_L = "JOYCON_L"
    fake_nxbt.JOYCON_R = "JOYCON_R"
    fake_nxbt.Nxbt = FakeNxbt
    fake_nxbt.BlueZ = lambda path: types.SimpleNamespace(set_powered=lambda on: None, bus=types.SimpleNamespace(close=lambda: None))
    # 실제 하드웨어 nxbt 가 설치돼 있더라도 테스트는 항상 가짜 모듈 사용
    sys.modules["nxbt"] = fake_nxbt

    if "aiohttp" not in sys.modules:
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            fake_aio = types.ModuleType("aiohttp")
            fake_web = types.ModuleType("aiohttp.web")

            class _WSMsgType:
                TEXT = 1

            class _Dummy:
                def __init__(self, *a, **kw):
                    self.router = types.SimpleNamespace(add_get=lambda *x, **y: None, add_post=lambda *x, **y: None)
                    self.on_startup = []
                    self.on_shutdown = []

            fake_aio.WSMsgType = _WSMsgType
            fake_aio.ClientSession = _Dummy
            fake_aio.ClientTimeout = _Dummy
            fake_aio.ClientError = type("ClientError", (Exception,), {})
            fake_web.Application = _Dummy
            fake_web.WebSocketResponse = _Dummy
            fake_web.Response = _Dummy
            fake_web.FileResponse = _Dummy
            fake_web.HTTPNotFound = Exception
            fake_web.run_app = lambda *a, **kw: None
            fake_aio.web = fake_web
            sys.modules["aiohttp"] = fake_aio
            sys.modules["aiohttp.web"] = fake_web


class _SeatState(dict):
    """자리 하나의 상태: 서버가 direct_input 에 쓰는 값이 스위치로 나가는 입력."""

    def __init__(self, fake, idx):
        super().__init__(state="connected", errors=None)
        self.fake, self.idx = fake, idx

    def __setitem__(self, key, val):
        if key == "direct_input":
            self.fake.set_controller_input(self.idx, val)
        super().__setitem__(key, val)


class FakeNxbt:
    """실제 블루투스 없이 멀티 어댑터 create/remove/set_controller_input 을 흉내 내는 가짜 Nxbt."""

    def __init__(self, adapters=None, debug=False):
        self._adapters = list(adapters or ["/org/bluez/hci1", "/org/bluez/hci0"])
        self._next_idx = 0
        self.state = {}
        self.created = []
        self.removed = []
        self.sent = []
        self.fail_create = False

    def get_available_adapters(self):
        return list(self._adapters)

    def create_controller(self, controller_type, adapter_path=None, reconnect_address=None):
        if self.fail_create:
            raise RuntimeError("simulated create failure")
        idx = self._next_idx
        self._next_idx += 1
        self.state[idx] = _SeatState(self, idx)
        self.created.append((idx, controller_type, adapter_path, reconnect_address))
        return idx

    def remove_controller(self, idx):
        self.removed.append(idx)
        self.state.pop(idx, None)

    def create_input_packet(self):
        btns = {"A", "B", "X", "Y", "L", "R", "ZL", "ZR", "PLUS", "MINUS", "HOME", "CAPTURE",
                "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "JCL_SL", "JCL_SR", "JCR_SL", "JCR_SR"}
        p = {b: False for b in btns}
        p["L_STICK"] = {"PRESSED": False, "X_VALUE": 0, "Y_VALUE": 0}
        p["R_STICK"] = {"PRESSED": False, "X_VALUE": 0, "Y_VALUE": 0}
        return p

    def set_controller_input(self, idx, pkt):
        self.sent.append((idx, pkt))


_install_stubs()
_SERVER_PATH = Path(__file__).resolve().parent.parent / "nxbt" / "server.py"
_SPEC = importlib.util.spec_from_file_location("nxbt_server", _SERVER_PATH)
server = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(server)


class _MemNode:
    """Windows 는 파일명에 ':' 를 못 쓰므로 BlueZ MAC 경로 테스트용 메모리 트리 노드."""

    def __init__(self, name, parent=None, text=None):
        self.name = name
        self.parent = parent
        self._text = text
        self._children = {}

    def add_file(self, *parts, text=""):
        cur = self
        for part in parts[:-1]:
            cur = cur._children.setdefault(part, _MemNode(part, parent=cur))
        cur._children[parts[-1]] = _MemNode(parts[-1], parent=cur, text=text)

    def __truediv__(self, other):
        return self._children.get(other, _MissingNode())

    def is_dir(self):
        return self._text is None

    def is_file(self):
        return self._text is not None

    def iterdir(self):
        return list(self._children.values())

    def glob(self, pattern):
        # "*/info" 형태만 지원
        parts = pattern.split("/")
        if len(parts) == 2 and parts[0] == "*":
            return [c._children[parts[1]] for c in self._children.values()
                    if c.is_dir() and parts[1] in c._children]
        return []

    def read_text(self, errors="strict"):
        return self._text or ""

    def __lt__(self, other):
        return self.name < other.name


class _MissingNode:
    def is_dir(self):
        return False

    def is_file(self):
        return False


def _req(origin=None, host="192.0.2.10:8080", forwarded=None, k=None):
    headers = {}
    if origin:
        headers["Origin"] = origin
    if forwarded:
        headers["X-Forwarded-Host"] = forwarded
    return types.SimpleNamespace(headers=headers, host=host, query={"k": k} if k is not None else {})


def _setup_env(tmp):
    bt_dir = tmp / "bluetooth"
    sys_bt = tmp / "sys_bt"
    bt_dir.mkdir()
    sys_bt.mkdir()
    server.BT_DIR = bt_dir
    server.SYS_BT = sys_bt
    server.CFG = bt_dir / "switch2-remote.json"
    server.QUALITY_FILE = tmp / "quality"
    server.LOWLAT_FILE = tmp / "lowlat"
    server.QUALITY_USER_FILE = tmp / "quality-user"
    server.AUTOQ_FILE = tmp / "autoq"
    server.LINKS_FILE = tmp / "links"
    server.autoq_reset()
    os.environ.pop("PAIR", None)
    os.environ.pop("SLOTS", None)
    return bt_dir, sys_bt


def test_two_slots_and_adapter_addresses():
    with tempfile.TemporaryDirectory() as d:
        _, sys_bt = _setup_env(Path(d))
        mac0, mac1 = "AA:BB:CC:DD:EE:00", "AA:BB:CC:DD:EE:01"
        (sys_bt / "hci0").mkdir()
        (sys_bt / "hci0" / "address").write_text(mac0.lower() + "\n")
        (sys_bt / "hci1").mkdir()
        (sys_bt / "hci1" / "address").write_text(mac1.lower() + "\n")

        # 메모리 BlueZ 트리로 콜론 포함 MAC 디렉터리 구성 (Windows/Linux 공통 동작)
        mem_bt = _MemNode("bluetooth")
        # 어댑터 0: Switch 캐시 1개 + 미페어링 info 1개(무시돼야 함)
        mem_bt.add_file(mac0, "cache", "11:22:33:44:55:66", text="[General]\nName=Nintendo Switch\n")
        mem_bt.add_file(mac0, "99:99:99:99:99:99", "info", text="[General]\nName=Other\n")
        # 어댑터 1: Paired([LinkKey]) 기기 1개 + 다른 기기 캐시(무시돼야 함)
        mem_bt.add_file(mac1, "77:77:77:77:77:77", "info", text="[General]\nName=Switch\n[LinkKey]\nKey=00\n")
        mem_bt.add_file(mac1, "cache", "66:66:66:66:66:66", text="[General]\nName=Headset\n")
        server.BT_DIR = mem_bt

        fake = FakeNxbt(["/org/bluez/hci1", "/org/bluez/hci0"])
        slots = server.init(nx_inst=fake)
        assert len(slots) == 2
        # 정렬 확인: hci0 → 자리 0, hci1 → 자리 1
        assert [s.hci for s in slots] == ["hci0", "hci1"]
        assert slots[0].addrs == ["11:22:33:44:55:66"]
        assert slots[1].addrs == ["77:77:77:77:77:77"]
        assert fake.created[0][2:] == ("/org/bluez/hci0", ["11:22:33:44:55:66"])
        # 두 번째 자리의 재연결은 pump 가 차례가 되면 시작 (tests/test_adapters.py)
        assert len(fake.created) == 1 and slots[1].due and server.slot_state(slots[1]) == "initializing"

        # SLOTS 환경변수 상한 확인
        os.environ["SLOTS"] = "1"
        fake_limit = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1", "/org/bluez/hci2"])
        assert len(server.init(nx_inst=fake_limit)) == 1
        os.environ.pop("SLOTS", None)

        # PAIR=1 은 모든 자리를 페어링 대기(reconnect_address=None)로 시작
        os.environ["PAIR"] = "1"
        fake_pair = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        pslots = server.init(nx_inst=fake_pair)
        assert pslots[0].addrs == [] and pslots[1].addrs == []
        assert fake_pair.created[0][3] is None and fake_pair.created[1][3] is None
        os.environ.pop("PAIR", None)


def test_mode_switch_preserves_other_slot():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        idx0_before = slots[0].idx
        idx1_before = slots[1].idx

        # 자리 1 만 조이콘 R 로 변경: 자리 0 의 idx 와 상태는 유지돼야 함
        new_idx1 = server.switch_mode("joycon_r", slot_id=1)
        assert new_idx1 != idx1_before
        assert slots[0].idx == idx0_before
        assert slots[0].mode == "pro"
        assert idx0_before in fake.state
        assert idx1_before in fake.removed and idx0_before not in fake.removed
        assert slots[1].idx == new_idx1 and slots[1].mode == "joycon_r" and slots[1].pair is True
        saved = json.loads(server.CFG.read_text())
        assert saved == {"slots": [{"mode": "pro", "pair": False}, {"mode": "joycon_r", "pair": True}]}

        # 자리 0 다시 페어링: 자리 1 은 유지
        idx1_keep = slots[1].idx
        new_idx0 = server.request_pair(0)
        assert new_idx0 != idx0_before
        assert slots[1].idx == idx1_keep
        assert slots[0].mode == "pro" and slots[0].pair is True

        # 다중 자리(2개 이상) 재생성 실패 시 프로세스를 죽이지 않고 해당 자리만 crashed 유지, 다음 재시도에서 복구
        exits = []
        orig_exit = server.os._exit
        server.os._exit = lambda code: exits.append(code)
        try:
            fake.fail_create = True
            assert server.recreate_slot(slots[1], reason="test_fail") is None
            assert exits == []
            assert slots[1].failed is True and server.slot_state(slots[1]) == "crashed"
            assert server.slot_state(slots[0]) == "connected"
            fake.fail_create = False
            assert server.recreate_slot(slots[1], reason="retry") is not None
            assert slots[1].failed is False and server.slot_state(slots[1]) == "connected"

            # 단일 자리는 컨테이너 재시작(restart: unless-stopped) 의도를 유지해 os._exit(1) 호출
            single_fake = FakeNxbt(["/org/bluez/hci0"])
            single_slots = server.init(nx_inst=single_fake)
            single_fake.fail_create = True
            server.recreate_slot(single_slots[0], reason="test_fail")
        finally:
            server.os._exit = orig_exit
            fake.fail_create = False
        assert exits == [1]


def test_config_migration():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        # 구 단일 형식 {"mode","pair"} → slots[0] 으로 자동 이전
        server.CFG.write_text(json.dumps({"mode": "joycon_l", "pair": True}))
        migrated = server.load_cfg()
        assert migrated == {"slots": [{"mode": "joycon_l", "pair": True}]}

        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        assert slots[0].mode == "joycon_l" and slots[0].pair is True and slots[0].addrs == []
        assert slots[1].mode == "pro" and slots[1].pair is False


def test_input_merge_and_status():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        server.init(nx_inst=fake)

        now = 100.0
        # 클라이언트 1 이 버튼 A + 왼쪽 스틱 (80, -20), 클라이언트 2 가 중립을 보내도 덮이지 않음
        entries = [
            ({"b": ["A"], "l": [80, -20], "r": [0, 0]}, now - 0.05),
            ({"b": [], "l": [0, 0], "r": [0, 0]}, now - 0.01),
            ({"b": ["B"], "l": [-30, 95], "r": [-60, 10]}, now - 0.1),
            ({"b": ["Y"], "l": [-100, -100], "r": [100, 100]}, now - 0.5),  # STALE_SEC 초과
        ]
        merged = server.merge_inputs(entries, now)
        assert set(merged["b"]) == {"A", "B"}
        assert merged["l"] == [80, 95]
        assert merged["r"] == [-60, 10]

        # 자리별 사용자 수 집계 (3초 윈도우) + 하위호환 필드 + you
        server.inputs.clear()
        server.inputs[(1, 0)] = ({"b": ["A"], "l": [0, 0], "r": [0, 0]}, now - 1.0)
        server.inputs[(2, 0)] = ({"b": [], "l": [0, 0], "r": [0, 0]}, now - 2.5)
        server.inputs[(3, 0)] = ({"b": [], "l": [0, 0], "r": [0, 0]}, now - 4.0)  # 3초 경과
        server.inputs[(2, 1)] = ({"b": ["X"], "l": [0, 0], "r": [0, 0]}, now - 0.2)
        st = json.loads(server.status_msg(client_id=2, now=now))
        assert st["you"] == 2
        assert st["state"] == "connected" and st["mode"] == "pro"
        assert len(st["slots"]) == 2
        assert st["slots"][0]["users"] == 2
        assert st["slots"][1]["users"] == 1

        # s 범위·타입 검증
        assert server.parse_slot({}) == 0
        assert server.parse_slot({"s": 1}) == 1
        for bad in (-1, 2, True, False, 1.0, "1", None):
            try:
                server.parse_slot({"s": bad})
                assert False, f"예외가 발생해야 함: {bad!r}"
            except ValueError:
                pass


def test_seat_claims_and_validation():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1", "/org/bluez/hci2"])
        server.init(nx_inst=fake)

        # seat 형식·타입·범위 검증
        assert server.parse_seat({"seat": []}) == set()
        assert server.parse_seat({"seat": [1]}) == {1}
        assert server.parse_seat({"seat": [2, 0, 2]}) == {0, 2}
        for bad in (None, 0, "1", {"s": 0}, [True], [False], [1.0], ["1"], [-1], [3], [0] * 17):
            try:
                server.parse_seat({"seat": bad})
                assert False, f"예외가 발생해야 함: {bad!r}"
            except ValueError:
                pass

        # 최근 입력(inputs)이 전혀 없어도 seat 선택만으로 claimed 가 보고돼야 함
        server.inputs.clear()
        server.seats.clear()
        server.seats[1] = server.parse_seat({"seat": [1]})
        server.seats[2] = server.parse_seat({"seat": [0, 1]})

        st1 = json.loads(server.status_msg(client_id=1, now=10.0))
        assert st1["slots"][0]["users"] == 0
        assert st1["slots"][0]["claimed"] == {"claimers": 1, "you": False}
        assert st1["slots"][1]["claimed"] == {"claimers": 2, "you": True}
        assert st1["slots"][2]["claimed"] == {"claimers": 0, "you": False}

        st2 = json.loads(server.status_msg(client_id=2, now=10.0))
        assert st2["slots"][0]["claimed"] == {"claimers": 1, "you": True}
        assert st2["slots"][1]["claimed"] == {"claimers": 2, "you": True}

        st3 = json.loads(server.status_msg(client_id=3, now=10.0))
        assert st3["slots"][1]["claimed"] == {"claimers": 2, "you": False}

        # client_id 없이 호출해도 하위 호환 유지 (you=False)
        st_anon = json.loads(server.status_msg(now=10.0))
        assert st_anon["slots"][1]["claimed"] == {"claimers": 2, "you": False}

        # 클라이언트 이탈/해제 시 즉시 감소
        server.seats.pop(1, None)
        st2_after = json.loads(server.status_msg(client_id=2, now=10.0))
        assert st2_after["slots"][1]["claimed"] == {"claimers": 1, "you": True}


def test_immediate_input_and_seq():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        assert fake.sent == []

        # 1) pump() 없이도 입력 도착 시 즉시 nx.set_controller_input 호출
        assert server.apply_client_input(1, {"b": ["A"], "l": [80, 0], "r": [0, 0], "seq": 1}, now=100.0) is True
        assert len(fake.sent) == 1
        idx, pkt = fake.sent[-1]
        assert idx == slots[0].idx and pkt["A"] is True and pkt["L_STICK"]["X_VALUE"] == 80

        # 2) 다른 클라이언트 입력과 즉시 병합 반영
        assert server.apply_client_input(2, {"b": ["B"], "l": [-20, 90], "r": [0, 0], "seq": 1}, now=100.01) is True
        assert len(fake.sent) == 2
        _, pkt2 = fake.sent[-1]
        assert pkt2["A"] is True and pkt2["B"] is True
        assert pkt2["L_STICK"]["X_VALUE"] == 80 and pkt2["L_STICK"]["Y_VALUE"] == 90

        # 3) 버튼 해제(seq=3) 즉시 반영 후, 뒤늦게 도착한 오래된/중복 seq(2, 3) 무시
        assert server.apply_client_input(1, {"b": [], "l": [0, 0], "r": [0, 0], "seq": 3}, now=100.02) is True
        assert len(fake.sent) == 3
        assert fake.sent[-1][1]["A"] is False and fake.sent[-1][1]["B"] is True

        assert server.apply_client_input(1, {"b": ["A"], "l": [100, 0], "r": [0, 0], "seq": 2}, now=100.03) is False
        assert server.apply_client_input(1, {"b": ["A"], "l": [100, 0], "r": [0, 0], "seq": 3}, now=100.04) is False
        assert len(fake.sent) == 3  # 오래된/중복 seq 는 set_controller_input 호출 안 함

        # 더 큰 seq=4 는 다시 반영
        assert server.apply_client_input(1, {"b": ["X"], "l": [0, 0], "r": [0, 0], "seq": 4}, now=100.05) is True
        assert len(fake.sent) == 4 and fake.sent[-1][1]["X"] is True

        # 잘못된 seq 타입·범위 거부
        for bad in (-1, True, False, 1.5, "1", None):
            try:
                server.parse_seq({"seq": bad})
                assert False, f"잘못된 seq 허용됨: {bad!r}"
            except ValueError:
                pass

        # 미연결 슬롯은 에러 없이 저장만 하고 set_controller_input 미호출
        fake.state[slots[1].idx]["state"] = "connecting"
        before = len(fake.sent)
        assert server.apply_client_input(1, {"b": ["Y"], "l": [0, 0], "r": [0, 0], "s": 1, "seq": 1}, now=100.06) is True
        assert len(fake.sent) == before


def test_lowlat_setting_and_dc_fallback():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        server.init(nx_inst=fake)

        # 기본값 on 및 status 포함 확인
        assert server.read_lowlat() == "on"
        st = json.loads(server.status_msg(client_id=1, now=10.0))
        assert st["lowlat"] == "on"

        # off 저장·읽기·status 반영
        server.set_lowlat("off")
        assert server.LOWLAT_FILE.read_text().strip() == "off"
        assert server.read_lowlat() == "off"
        assert json.loads(server.status_msg(client_id=1, now=10.0))["lowlat"] == "off"

        # on 복구 및 잘못된 값 거부
        server.set_lowlat("on")
        assert server.read_lowlat() == "on"
        for bad in ("yes", "true", True, False, 1, None):
            try:
                server.set_lowlat(bad)
                assert False, f"잘못된 lowlat 허용됨: {bad!r}"
            except ValueError:
                pass

        # aiortc 미설치/비활성 환경에서도 WS 폴백 응답 정상 동작
        sent_msgs = []

        class _FakeSock:
            closed = False

            async def send_str(self, s):
                sent_msgs.append(json.loads(s))

        orig_has = server.HAS_AIORTC
        server.HAS_AIORTC = False
        try:
            asyncio.run(server.handle_dc_offer(1, {"type": "offer", "sdp": "v=0\r\n"}, _FakeSock()))
        finally:
            server.HAS_AIORTC = orig_has
        assert sent_msgs == [{"dc_unavailable": True}]


def _run_autoq(t0, sec, reports):
    """가짜 통계로 sec 초 동안 1초마다 자동 조절을 돌림. reports: {client_id: (손실 비율, 왕복 시간 ms)} — 5초마다 보고."""
    for i in range(int(sec)):
        now = t0 + i
        if i % 5 == 0:
            for cid, (loss, rtt) in reports.items():
                server.net_reports[cid] = (*server.parse_net({"net": {"loss": loss, "rtt": rtt}}), now)
        server.autoq_tick(now)
    return t0 + sec


def test_auto_quality_steps():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        GOOD, LOSSY, FAR = (0.0, 30), (0.05, 30), (0.0, 200)
        server.set_quality("1080p60-low")
        status = lambda: json.loads(server.status_msg())  # noqa: E731

        # 좋으면 그대로, 손실이 15초 못 미치게 이어지면 그대로
        t = _run_autoq(0.0, 120, {1: GOOD})
        t = _run_autoq(t, 14, {1: LOSSY})
        assert server.read_quality() == "1080p60-low"
        t = _run_autoq(t, 30, {1: GOOD})  # 잠깐 나빴다 좋아지면 처음부터 다시 잼
        t = _run_autoq(t, 14, {1: LOSSY})
        assert server.read_quality() == "1080p60-low"

        # 손실이 이어지면 한 단계씩 내림. 고른 프리셋(quality)은 그대로, 지금 프리셋(qualityNow)만 바뀜
        t = _run_autoq(t, 5, {1: LOSSY})
        assert server.read_quality() == "720p60"
        assert (status()["quality"], status()["qualityNow"], status()["autoq"]) == ("1080p60-low", "720p60", "on")
        t = _run_autoq(t, 20, {1: LOSSY})
        assert server.read_quality() == "720p30"
        t = _run_autoq(t, 20, {1: LOSSY})
        assert server.read_quality() == "540p30"
        t = _run_autoq(t, 60, {1: LOSSY})  # 가장 낮은 프리셋 아래로는 안 내려감
        assert server.read_quality() == "540p30"

        # 60초 좋으면 한 단계씩 올리되 고른 프리셋보다 높이지 않음
        t = _run_autoq(t, 55, {1: GOOD})
        assert server.read_quality() == "540p30"
        t = _run_autoq(t, 10, {1: GOOD})
        assert server.read_quality() == "720p30"
        t = _run_autoq(t, 65, {1: GOOD})
        assert server.read_quality() == "720p60"
        t = _run_autoq(t, 65, {1: GOOD})
        assert server.read_quality() == "1080p60-low"
        t = _run_autoq(t, 600, {1: GOOD})
        assert server.read_quality() == "1080p60-low"

        # 반복 방지: 올린 직후 다시 내려가면 다음 올림은 두 배(120초) 기다림
        t = _run_autoq(t, 20, {1: LOSSY})
        assert server.read_quality() == "720p60"
        t = _run_autoq(t, 65, {1: GOOD})
        assert server.read_quality() == "1080p60-low"
        t = _run_autoq(t, 20, {1: LOSSY})
        assert server.read_quality() == "720p60" and server._autoq["up_wait"] == 120
        t = _run_autoq(t, 100, {1: GOOD})
        assert server.read_quality() == "720p60"
        t = _run_autoq(t, 30, {1: GOOD})
        assert server.read_quality() == "1080p60-low"

        # 왕복 시간만 길면(손실 없음) 고른 프리셋에서 한 단계까지만 내리고, 긴 동안은 올리지 않음
        t = _run_autoq(t, 300, {1: FAR})
        assert server.read_quality() == "720p60"
        # 그 뒤 손실이 생겨도 15초 이어져야 더 내림 (왕복 시간이 길었던 시간을 손실 시간으로 치지 않음)
        t = _run_autoq(t, 10, {1: LOSSY})
        assert server.read_quality() == "720p60"
        # 올린 뒤 한 번에 여러 단계 내려가도 올림 대기는 한 번만 늘림
        server.set_quality("1080p60")
        t = _run_autoq(t, 20, {1: LOSSY})
        t = _run_autoq(t, 65, {1: GOOD})
        assert server.read_quality() == "1080p60"
        t = _run_autoq(t, 60, {1: LOSSY})
        assert server.read_quality() == "720p30" and server._autoq["up_wait"] == 120

        # 직접 프리셋을 고르면 바로 그 프리셋으로, 잘못된 보고는 거부
        server.set_quality("1080p60")
        assert server.read_quality() == "1080p60" and server._autoq["up_wait"] == server.AUTOQ_UP_SEC
        for bad in ({"net": 1}, {"net": {"loss": 2}}, {"net": {"loss": True}}, {"net": {"loss": 0.1, "rtt": "x"}}, {"net": {"rtt": 5}}):
            try:
                server.parse_net(bad)
                assert False, f"잘못된 net 허용됨: {bad!r}"
            except (ValueError, TypeError, KeyError):
                pass


def test_auto_quality_viewers_and_switch():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        GOOD, LOSSY = (0.0, 30), (0.05, 30)
        assert server.read_autoq() == "on"  # 기본값 켬

        # 여러 명이 보면 가장 나쁜 기기 기준: 한 명만 나빠도 내리고, 그 기기가 좋아져야 올림
        t = _run_autoq(0.0, 20, {1: GOOD, 2: LOSSY, 3: GOOD})
        assert server.read_quality() == "1080p60-low"
        t = _run_autoq(t, 30, {1: GOOD, 2: LOSSY, 3: GOOD})
        assert server.read_quality() == "720p60"
        # 나쁜 기기가 나가면(보고가 끊기면) 남은 기기 기준으로 되돌림. 아무도 안 봐도 고른 프리셋까지 돌아감
        server.net_reports.pop(2)
        t = _run_autoq(t, 70, {1: GOOD, 3: GOOD})
        assert server.read_quality() == "1080p60-low"
        t = _run_autoq(t, 70, {})
        assert server.read_quality() == "1080p60"

        # 끄면 나빠도 그대로. 내려가 있을 때 끄면 고른 프리셋으로 바로 돌아감
        t = _run_autoq(t, 20, {1: LOSSY})
        assert server.read_quality() == "1080p60-low"
        server.set_autoq("off")
        assert server.read_quality() == "1080p60" and json.loads(server.status_msg())["autoq"] == "off"
        t = _run_autoq(t, 120, {1: LOSSY})
        assert server.read_quality() == "1080p60"

        # 이전 버전이 남긴 설정(quality 파일만 있음)은 그 프리셋을 고른 것으로 봄
        server.QUALITY_USER_FILE.unlink()
        server.QUALITY_FILE.write_text("720p60\n")
        assert server.read_user_quality() == "720p60"


def test_ws_handler_immediate_and_lowlat():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        slots = server.init(nx_inst=fake)

        incoming = [
            json.dumps({"lowlat": "off"}),
            json.dumps({"autoq": "off"}),
            json.dumps({"net": {"loss": 0.5, "rtt": None}}),
            json.dumps({"b": ["A"], "l": [50, -50], "r": [0, 0], "seq": 1}),
            json.dumps({"b": ["B"], "l": [0, 0], "r": [0, 0], "seq": 1}),  # 중복 seq 무시
            json.dumps({"ping": 12.5}),
        ]
        outgoing = []

        class _FakeWS:
            def __init__(self, *a, **kw):
                self.closed = False

            async def prepare(self, req):
                return self

            async def send_str(self, data):
                outgoing.append(json.loads(data))

            def __aiter__(self):
                self._it = iter(incoming)
                return self

            async def __anext__(self):
                try:
                    raw = next(self._it)
                except StopIteration:
                    self.closed = True
                    raise StopAsyncIteration
                return types.SimpleNamespace(type=server.aiohttp.WSMsgType.TEXT, data=raw)

        orig_ws = server.web.WebSocketResponse
        server.web.WebSocketResponse = _FakeWS
        try:
            asyncio.run(server.ws_handler(_req()))
        finally:
            server.web.WebSocketResponse = orig_ws

        # lowlat=off 가 파일과 상태 회신에 반영됨
        assert server.read_lowlat() == "off"
        assert any(m.get("lowlat") == "off" for m in outgoing)
        # autoq=off 저장, net 보고는 입력으로 처리되지 않고 연결이 끝나면 지워짐
        assert server.read_autoq() == "off" and server.net_reports == {}
        assert any(m.get("pong") == 12.5 for m in outgoing)
        # WS 입력 1회 즉시 반영 + 연결 종료 시 중립 1회 즉시 반영 (중복 seq=1 은 무시 → 총 2회)
        assert len(fake.sent) == 2
        assert fake.sent[0][0] == slots[0].idx and fake.sent[0][1]["A"] is True and fake.sent[0][1]["B"] is False
        assert fake.sent[1][0] == slots[0].idx and fake.sent[1][1]["A"] is False


def test_cross_origin_refused():
    """다른 사이트의 페이지가 /ws 로 pair 를 보내도 자리가 페어링 대기로 바뀌지 않아야 함."""
    assert server.same_origin(_req())  # Origin 없는 클라이언트
    assert server.same_origin(_req("http://192.0.2.10:8080"))
    assert server.same_origin(_req("https://box.example.ts.net", host="127.0.0.1:8080", forwarded="box.example.ts.net"))
    assert not server.same_origin(_req("http://evil.example"))
    assert not server.same_origin(_req("http://192.0.2.10:9999"))
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        slots[0].addrs = ["AA:BB:CC:DD:EE:FF"]
        opened = []
        refused = []

        class _WS:
            def __init__(self, *a, **kw):
                opened.append(self)

        orig_ws, orig_resp = server.web.WebSocketResponse, server.web.Response
        server.web.WebSocketResponse = _WS
        server.web.Response = lambda **kw: refused.append(kw) or kw
        try:
            asyncio.run(server.ws_handler(_req("http://evil.example")))
            asyncio.run(server.whep(_req("http://evil.example")))
        finally:
            server.web.WebSocketResponse, server.web.Response = orig_ws, orig_resp
        assert not opened and [r["status"] for r in refused] == [403, 403]
        assert slots[0].addrs == ["AA:BB:CC:DD:EE:FF"] and not slots[0].pair and len(fake.created) == 2


def _run_ws(messages, req=None):
    """가짜 WebSocket 으로 메시지를 넣고, 백그라운드 재생성이 끝날 시간을 준 뒤 보낸 응답을 돌려줌."""
    sent = []

    class _WS:
        def __init__(self, *a, **kw):
            self.closed = False

        async def prepare(self, req):
            return self

        async def send_str(self, data):
            sent.append(json.loads(data))

        async def close(self, **kw):
            self.closed = True

        def __aiter__(self):
            self._it = iter(messages)
            return self

        async def __anext__(self):
            try:
                raw = next(self._it)
            except StopIteration:
                await asyncio.sleep(0.2)
                self.closed = True
                raise StopAsyncIteration
            await asyncio.sleep(0.1)
            return types.SimpleNamespace(type=server.aiohttp.WSMsgType.TEXT, data=json.dumps(raw))

    orig = server.web.WebSocketResponse
    server.web.WebSocketResponse = _WS
    try:
        asyncio.run(server.ws_handler(req or _req()))
    finally:
        server.web.WebSocketResponse = orig
    return sent


def test_pair_cancel_and_manual_reconnect():
    """다시 페어링을 눌러도 이전 재접속 주소를 보관했다가 취소하면 그 주소로 다시 연결. reconnect 는 지금 재시도."""
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        slots[0].addrs = ["AA:BB:CC:DD:EE:FF"]
        _run_ws([{"pair": True, "s": 0}])
        assert slots[0].pair and slots[0].addrs == [] and fake.created[-1][3] is None
        _run_ws([{"pair": False, "s": 0}])
        assert not slots[0].pair and slots[0].addrs == ["AA:BB:CC:DD:EE:FF"]
        assert fake.created[-1][3] == ["AA:BB:CC:DD:EE:FF"]
        assert json.loads(server.CFG.read_text())["slots"][0]["pair"] is False
        before = len(fake.created)
        _run_ws([{"reconnect": True, "s": 0}, {"reconnect": "yes", "s": 1}, {"reconnect": True, "s": 9}])
        assert len(fake.created) == before + 1 and fake.created[-1][3] == ["AA:BB:CC:DD:EE:FF"]


def test_concurrent_recreate_is_serial_and_cfg_saves(capsys):
    """스위치가 네 자리를 한꺼번에 끊은 경우: 재생성은 한 번에 하나씩, 설정 저장은 서로 부딪치지 않음."""
    from concurrent.futures import ThreadPoolExecutor
    import time

    with tempfile.TemporaryDirectory() as d:
        old_cfg, server.CFG = server.CFG, Path(d) / "cfg.json"
        try:
            nx = FakeNxbt(adapters=[f"/org/bluez/hci{i}" for i in range(4)])
            server.init(nx, max_slots=4)
            create, busy, most = nx.create_controller, [], []

            def slow_create(*a, **k):
                busy.append(1)
                most.append(len(busy))
                time.sleep(0.02)
                busy.pop()
                return create(*a, **k)

            nx.create_controller = slow_create
            with ThreadPoolExecutor(8) as ex:
                list(ex.map(server.recreate_slot, server.slots))
                list(ex.map(lambda _: server.save_cfg(), range(300)))
            assert most == [1, 1, 1, 1] and not any(s.failed for s in server.slots)
            assert "설정 저장 실패" not in capsys.readouterr().out
        finally:
            server.CFG = old_cfg


def test_access_token():
    """TOKEN 을 켜면 ?k= 가 맞는 요청만 받음: 틀리면 WS 는 denied 를 알리고 닫고 입력을 무시, /whep 는 401."""
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        server.init(nx_inst=fake)
        press = {"b": ["A"], "l": [0, 0], "r": [0, 0]}
        statuses = []
        orig_resp, orig_token = server.web.Response, server.TOKEN
        server.web.Response = lambda **kw: statuses.append(kw["status"]) or kw
        server.TOKEN = "s3cret"
        try:
            for k in (None, "", "wrong", "s3cre"):
                assert _run_ws([press], _req(k=k)) == [{"denied": True}]
                asyncio.run(server.whep(_req(k=k)))
            assert statuses == [401] * 4 and fake.sent == [] and not server.clients
            assert any("slots" in m for m in _run_ws([press], _req(k="s3cret")))
            assert fake.sent and fake.sent[0][1]["A"] is True
            server.TOKEN = ""  # 기본(꺼짐): k 없이도 통과
            assert server.token_ok(_req())
        finally:
            server.web.Response, server.TOKEN = orig_resp, orig_token


def test_rumble_pipeline_and_transport():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        # FakeNxbt 는 rumble_pipe 미지원 → 파이프 없이 폴링 폴백
        assert slots[0].rumble_conn is None and slots[0].rumble_fd is None
        assert not hasattr(server, "hd_rumble")  # GPL 파일이라 불러오지 않고 별도 프로그램으로 띄움

        dc_msgs = []
        ws1_msgs = []
        ws2_msgs = []

        class _FakeDC:
            readyState = "open"

            def send(self, s):
                dc_msgs.append(json.loads(s))

        class _FakeSock:
            def __init__(self, sink):
                self.closed = False
                self._sink = sink

            async def send_str(self, s):
                self._sink.append(json.loads(s))

        sock1 = _FakeSock(ws1_msgs)
        sock2 = _FakeSock(ws2_msgs)
        server.clients.clear()
        server.client_dcs.clear()
        server.clients[sock1] = 1
        server.clients[sock2] = 2
        server.client_dcs[1] = _FakeDC()  # client 1: DC 열림, client 2: WS 전용

        async def _scenario():
            s0, s1 = slots[0], slots[1]

            # 1) 중립 패킷만 반복 도착 시 전송 없음
            neutral = bytes.fromhex("0001404000014040")
            assert server.process_rumble_packets(s0, [neutral], now=10.0) is None
            assert dc_msgs == [] and ws1_msgs == [] and ws2_msgs == []

            # 2) 1샘플 강진동(좌 안전최대 0xC8 @ 160/320Hz, 우 중립) → client 1 은 DC 만, client 2 는 WS
            strong_l = bytes.fromhex("00c9407200014040")
            server.process_rumble_packets(s0, [strong_l], now=10.1)
            await asyncio.sleep(0)
            assert len(dc_msgs) == 1 and len(ws1_msgs) == 0 and len(ws2_msgs) == 1
            m1 = dc_msgs[-1]
            assert m1["s"] == 0 and m1["rseq"] == 1
            assert m1["rumble"] == [1.0, 0.0]
            # Eden 감쇠: low 160Hz → 0.95, high 320Hz → 0.83
            assert m1["lh"] == [0.95, 0.83]
            assert ws2_msgs[-1] == m1

            # 3) 같은 값 60ms 미만 재전송 억제, 60ms 경과 시 유지 재전송
            assert server.dispatch_rumble(s0, s0.last_rumble, now=10.14) is None
            server.dispatch_rumble(s0, s0.last_rumble, now=10.17)
            await asyncio.sleep(0)
            assert len(dc_msgs) == 2 and dc_msgs[-1]["rseq"] == 2
            assert len(ws1_msgs) == 0  # 유지 전송도 DC 열렸으면 WS 생략

            # 4) 0 정지는 즉시 + DC 와 WS 모두 동일 rseq 로 전송
            server.process_rumble_packets(s0, [neutral], now=10.18)
            await asyncio.sleep(0)
            assert len(dc_msgs) == 3 and len(ws1_msgs) == 1 and len(ws2_msgs) == 3
            assert dc_msgs[-1]["rumble"] == [0.0, 0.0] and dc_msgs[-1]["lh"] == [0.0, 0.0]
            assert dc_msgs[-1]["rseq"] == 3 and ws1_msgs[-1]["rseq"] == 3

            # 5) 3샘플 transient [Sub 1.0 → Ignore → Default 0.0]: 피크 즉시 전송 + 15ms 후 0 꼬리 정착
            # three5bit: lo0=1(Sub 0.0→1.0), hi0=24, lo1=24, hi1=24, lo2=0(Default→0.0), hi2=0
            u3 = (3 << 30) | (1 << 25) | (24 << 20) | (24 << 15) | (24 << 10) | (0 << 5) | 0
            pkt3 = u3.to_bytes(4, "little") + bytes.fromhex("00000000")
            server.process_rumble_packets(s1, [pkt3], now=10.2)
            await asyncio.sleep(0)
            assert dc_msgs[-1]["s"] == 1 and dc_msgs[-1]["rumble"] == [1.0, 0.0]
            assert s1.rumble_tail is not None and s1.rumble_tail[0] == [0.0, 0.0, 0.0, 0.0]
            # 꼬리 정착 실행 → 0 정지(DC + WS)
            server._settle_rumble_tail(s1)
            await asyncio.sleep(0)
            assert dc_msgs[-1]["s"] == 1 and dc_msgs[-1]["rumble"] == [0.0, 0.0]
            assert ws1_msgs[-1]["s"] == 1 and ws1_msgs[-1]["rumble"] == [0.0, 0.0]

        try:
            asyncio.run(_scenario())
        finally:
            server.clients.clear()
            server.client_dcs.clear()


def test_rumble_decoder_program_answers_like_the_module_and_comes_back(monkeypatch):
    """별도 프로그램의 답 = hd_rumble 을 직접 부른 값(자리마다 상태 따로, new 면 처음부터). 죽으면 진동만 비우고 쉬었다 다시 띄움."""
    import random
    monkeypatch.syspath_prepend(str(Path(server.__file__).parent))
    import hd_rumble
    rnd = random.Random(7)
    dec, want = server.RumbleDecoder(), {0: hd_rumble.DualHdRumbleDecoder(), 1: hd_rumble.DualHdRumbleDecoder()}
    try:
        for n in range(200):
            seat, fresh = rnd.randrange(2), n < 2 or rnd.random() < 0.1
            packets = [rnd.randbytes(8) for _ in range(rnd.randint(1, 4))]
            if fresh:
                want[seat].reset()
            assert dec.decode(seat, fresh, packets) == [[hd_rumble.levels(*p) for p in want[seat].decode(raw)] for raw in packets]
        first = dec.proc
        first.kill()
        first.wait()
        monkeypatch.setattr(server, "rumble_decoder", dec)
        seat = types.SimpleNamespace(slot_id=0, rumble_fresh=False, last_rumble=[1.0, 0.0, 0.95, 0.83])
        assert server.decode_rumble_packets(seat, [bytes(8)]) == ([0.0] * 4, None) and dec.proc is None, "떨던 패드는 멈춤"
        assert dec.decode(0, True, [bytes(8)]) is None and dec.proc is None, "바로 다시 띄우지 않음"
        dec.retry_at = 0.0
        assert dec.decode(0, True, [bytes.fromhex("00c9407200014040")])[0][0][:2] == [1.0, 0.0] and dec.proc is not first
    finally:
        dec.stop()


def test_imu_parse_clamp_and_pack():
    # 정상 파싱 및 센서 범위(±8G, ±2000dps) 클램프
    assert server.parse_imu([0, -0.5, 1.0, 10.5, -20, 0]) == [0.0, -0.5, 1.0, 10.5, -20.0, 0.0]
    assert server.parse_imu([12.5, -9.0, 8.0, 2500.0, -3000, 100]) == [8.0, -8.0, 8.0, 2000.0, -2000.0, 100.0]

    # 잘못된 m 타입·길이·비유한값 거부
    for bad in (
        None, 123, "0,0,1,0,0,0", {}, [], [0, 0, 1], [0] * 7,
        [True, 0, 1, 0, 0, 0], [0, False, 1, 0, 0, 0],
        [float("nan"), 0, 1, 0, 0, 0], [0, float("inf"), 1, 0, 0, 0],
        [0, 0, 1, 0, float("-inf"), 0], [0, 0, "1", 0, 0, 0],
    ):
        try:
            server.parse_imu(bad)
            assert False, f"잘못된 m 허용됨: {bad!r}"
        except ValueError:
            pass

    # shake 불리언 검증
    assert server.parse_shake(True) is True and server.parse_shake(False) is False
    for bad in (1, 0, "true", None, []):
        try:
            server.parse_shake(bad)
            assert False, f"잘못된 shake 허용됨: {bad!r}"
        except ValueError:
            pass

    # 정지 기본값 패킹: 평평히 놓인 Pro 컨트롤러(az=+1G → 4096, 나머지 0) × 3프레임 = 36바이트
    assert len(server.IMU_REST_BYTES) == 36
    assert struct.unpack("<18h", server.IMU_REST_BYTES) == (0, 0, 4096, 0, 0, 0) * 3

    # 스케일·클램프·리틀엔디안 패킹 검증: 가속 4096/G, 자이로 13371/936 LSB/dps
    f0 = (1.0, -1.0, 8.0, 936.0, -936.0, 0.0)
    f1 = (-8.0, 0.5, 0.0, 2000.0, -2000.0, 93.6)
    f2 = (0.0, 0.0, 1.0, 0.0, 0.0, 0.0)
    raw = server.pack_imu_frames((f0, f1, f2))
    assert len(raw) == 36
    u = struct.unpack("<18h", raw)
    assert u[0:6] == (4096, -4096, 32767, 13371, -13371, 0)
    g2000 = int(round(2000.0 * 13371.0 / 936.0))
    assert u[6:12] == (-32768, 2048, 0, g2000, -g2000, int(round(93.6 * 13371.0 / 936.0)))
    assert u[12:18] == (0, 0, 4096, 0, 0, 0)


def test_imu_merge_timeout_and_shake_waveform():
    # 합성 흔들기 파형: 5ms 간격 3프레임, X ±2.5G 6Hz 사인 + 자이로 소량, 센서 범위 내
    max_ax = -99.0
    min_ax = 99.0
    max_abs_gyro = 0.0
    for i in range(24):
        t = i / (server.SHAKE_HZ * 24)
        frames = server.synth_shake_frames(t)
        assert len(frames) == 3
        assert frames[0] != frames[1] and frames[1] != frames[2]
        packed = server.pack_imu_frames(frames)
        assert len(packed) == 36
        for ax, ay, az, gx, gy, gz in frames:
            assert -server.SHAKE_ACCEL_G - 1e-9 <= ax <= server.SHAKE_ACCEL_G + 1e-9
            assert ay == 0.0 and az == 1.0
            assert abs(gx) <= server.IMU_GYRO_MAX_DPS and abs(gy) <= server.SHAKE_GYRO_DPS + 1e-9 and gz == 0.0
            max_ax = max(max_ax, ax)
            min_ax = min(min_ax, ax)
            max_abs_gyro = max(max_abs_gyro, abs(gy))
    assert max_ax > 2.4 and min_ax < -2.4 and max_abs_gyro > 100.0

    # 병합 규칙: shake 하나라도 유효하면 shake 우선, 아니면 가장 최근 m, 300ms 만료 시 정지
    now = 50.0
    s_old = [0.1, 0.0, 1.0, 0.0, 0.0, 0.0]
    s_new = [0.5, -0.2, 0.9, 10.0, 0.0, 0.0]
    assert server.merge_imu([], [], now) == ("rest", server.IMU_REST)
    assert server.merge_imu([(s_old, now - 0.1), (s_new, now - 0.02)], [], now) == ("m", s_new)
    assert server.merge_imu([(s_old, now - 0.31), (s_new, now - 0.301)], [], now) == ("rest", server.IMU_REST)
    # shake 가 하나라도 유효하면 더 최근 m 보다 우선
    assert server.merge_imu([(s_new, now - 0.01)], [now - 0.2], now) == ("shake", None)
    # shake 만료(300ms) 시 유효한 최신 m 으로 복귀
    assert server.merge_imu([(s_new, now - 0.05)], [now - 0.31], now) == ("m", s_new)


def test_imu_slot_apply_and_pipe():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        assert slots[0].last_imu_bytes is None and slots[0].imu_fd is None

        # os.pipe 로 non-blocking 36바이트 쓰기 경로 검증 (Windows/Linux 공통)
        r_fd, w_fd = os.pipe()
        slots[0].imu_fd = w_fd
        try:
            # 1) m 전용 메시지는 버튼 입력·seq 를 건드리지 않고 즉시 36바이트 기록
            assert server.apply_client_input(1, {"m": [0.5, -0.25, 1.0, 936.0, 0.0, 0.0]}, now=10.0) is True
            assert fake.sent == [] and server.input_seqs == {}
            assert slots[0].last_imu_kind == "m" and slots[1].last_imu_bytes is None
            got1 = os.read(r_fd, 36)
            assert len(got1) == 36
            assert struct.unpack("<18h", got1)[0:6] == (2048, -1024, 4096, 13371, 0, 0)

            # 2) 다른 클라이언트가 shake:true 전송 → 버튼과 흔들기 모두 즉시 반영(기존 m 보다 우선)
            assert server.apply_client_input(
                2, {"b": ["A"], "l": [0, 0], "r": [0, 0], "shake": True, "seq": 1}, now=10.05
            ) is True
            assert len(fake.sent) == 1 and fake.sent[-1][1]["A"] is True
            assert slots[0].last_imu_kind == "shake"
            got2 = os.read(r_fd, 36)
            assert len(got2) == 36 and got2 != got1

            # 오래된 seq=1 패킷은 shake 도 해제하지 않음
            assert server.apply_client_input(
                2, {"b": [], "l": [0, 0], "r": [0, 0], "seq": 1}, now=10.06
            ) is False
            assert slots[0].last_imu_kind == "shake"

            # 3) 새 seq=2 중립 스냅샷(shake 없음) → 즉시 흔들기 해제 후 클라이언트 1의 유효 m 복귀
            assert server.apply_client_input(
                2, {"b": [], "l": [0, 0], "r": [0, 0], "seq": 2}, now=10.08
            ) is True
            assert slots[0].last_imu_kind == "m"
            got3 = os.read(r_fd, 36)
            assert got3 == got1

            # 4) 300ms 경과 후 pump(push_slot_imu) 호출 → 정지값(IMU_REST_BYTES)으로 복귀
            assert server.push_slot_imu(slots[0], now=10.35) is True
            assert slots[0].last_imu_kind == "rest" and slots[0].last_imu_bytes == server.IMU_REST_BYTES
            got4 = os.read(r_fd, 36)
            assert got4 == server.IMU_REST_BYTES
            # 정지 상태 반복 호출은 중복 쓰기 억제
            assert server.push_slot_imu(slots[0], now=10.40) is False

            # 5) 미연결 슬롯은 저장만 하고 패킹/전송하지 않음
            fake.state[slots[1].idx]["state"] = "connecting"
            assert server.apply_client_input(1, {"m": [1.0, 0, 0, 0, 0, 0], "s": 1}, now=10.5) is True
            assert slots[1].last_imu_bytes is None
        finally:
            slots[0].imu_fd = None
            os.close(r_fd)
            os.close(w_fd)


def _pump_clock(slot, start=1000.0):
    """가짜 시계. advance 는 시각을 올린 뒤 고정 시간 대신 pump 가 그 시각으로 두 바퀴 돌고 예약된 재생성이 끝날 때까지 기다림."""
    clock, ticks, loop_thread = [start], [0], threading.get_ident()

    def monotonic():
        if threading.get_ident() == loop_thread:  # pump 가 한 바퀴마다 한 번 읽음 (재생성 스레드가 읽는 것은 세지 않음)
            ticks[0] += 1
        return clock[0] + ticks[0] * 1e-6  # 진짜 시계처럼 읽을 때마다 조금씩 감: pump 의 now 보다 그 바퀴에서 나중에 읽은 시각이 늦음

    async def settle():
        seen = ticks[0]

        async def _wait():
            while ticks[0] < seen + 2 or slot.recreating:
                if slot.recreating:
                    time.sleep(0.0005)  # 재생성 스레드가 돌게 GIL 을 놓음: 쉬지 않고 돌면 CPU 에 따라 0.6ms 짜리 일이 수백 ms 걸림
                await asyncio.sleep(0)

        await asyncio.wait_for(_wait(), 10)

    async def advance(sec):
        clock[0] += sec
        await settle()

    return clock, types.SimpleNamespace(monotonic=monotonic), advance, settle


def test_retry_backoff_and_retry_now():
    """끊긴 동안 재시도 간격이 45초에서 두 배씩 300초까지 늘고 연결되면 45초로 돌아옴. retry_now 는 끊긴 자리만 즉시 재시도."""
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        slot = server.init(nx_inst=fake)[0]
        slot.addrs = ["AA:BB:CC:DD:EE:FF"]
        down = True
        orig_create = fake.create_controller

        def _create(*a, **kw):
            idx = orig_create(*a, **kw)
            if down:
                fake.state[idx]["state"] = "connecting"
            return idx

        fake.create_controller = _create
        fake.state[slot.idx]["state"] = "connecting"
        clock, fake_time, _advance, _settle = _pump_clock(slot)
        orig_time, orig_hz = server.time, server.HZ
        server.time = fake_time
        server.HZ = 200
        slot.last_seen = clock[0]

        async def _run():
            nonlocal down
            task = asyncio.create_task(server.pump())

            try:
                for wait, nxt in ((46, 90), (91, 180), (181, 300), (301, 300)):
                    n = len(fake.created)
                    await _advance(wait - 2)
                    assert len(fake.created) == n, "간격이 차기 전에는 재생성하지 않음"
                    await _advance(2)
                    assert len(fake.created) == n + 1 and slot.retry_after == nxt
                # 즉시 재시도: 앞선 시도 직후·페어링 대기 중에는 건너뜀
                n = len(fake.created)
                assert not server.retry_now(slot)
                clock[0] += server.RETRY_NOW_GAP_SEC + 1
                slot.pair = True
                assert not server.retry_now(slot)
                slot.pair = False
                assert server.retry_now(slot)
                assert not server.retry_now(slot), "동시에 여러 접속이 와도 재생성은 한 번만 예약"
                await _settle()
                assert len(fake.created) == n + 1 and slot.retry_after == 300
                # 연결되면 간격 초기화, 연결된 자리는 즉시 재시도 대상 아님
                down = False
                fake.state[slot.idx]["state"] = "connected"
                await _advance(server.RETRY_NOW_GAP_SEC + 1)
                assert slot.retry_after == server.RETRY_SEC and not server.retry_now(slot)
                assert len(fake.created) == n + 1
            finally:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        try:
            asyncio.run(_run())
        finally:
            server.time, server.HZ = orig_time, orig_hz


def test_wake_fast_retry_and_connection_log(capsys):
    """깨운 뒤 기한 안에는 재접속이 실패해 접속 대기(connecting)로 넘어가는 대로 다시 시도. 연결·끊김은 로그에 한 번씩."""
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        slot = server.init(nx_inst=fake)[0]
        slot.addrs = ["AA:BB:CC:DD:EE:FF"]
        made = "reconnecting"
        orig_create = fake.create_controller

        def _create(*a, **kw):
            idx = orig_create(*a, **kw)
            fake.state[idx]["state"] = made
            return idx

        fake.create_controller = _create
        fake.state[slot.idx]["state"] = "reconnecting"
        clock, fake_time, _advance, _settle = _pump_clock(slot)
        orig_time, orig_hz = server.time, server.HZ
        server.time = fake_time
        server.HZ = 200
        slot.last_seen = clock[0]
        slot.wake_until = clock[0] + server.WAKE_RETRY_SEC
        gap = server.WAKE_RETRY_GAP_SEC

        async def _run():
            nonlocal made
            task = asyncio.create_task(server.pump())

            try:
                n = len(fake.created)
                await _advance(gap + 1)
                assert len(fake.created) == n, "재접속을 시도하는 중(reconnecting)에는 건드리지 않음"
                fake.state[slot.idx]["state"] = "connecting"
                await _advance(0)
                assert len(fake.created) == n + 1, "시도가 실패하면 곧바로 다시"
                fake.state[slot.idx]["state"] = "connecting"
                await _advance(gap - 1)
                assert len(fake.created) == n + 1, "재시도 사이 최소 간격"
                await _advance(1)
                assert len(fake.created) == n + 2
                fake.state[slot.idx]["state"] = "connected"
                await _advance(gap)
                fake.state[slot.idx]["state"] = "connecting"
                await _advance(gap)
                assert len(fake.created) == n + 3, "기한 안에 다시 끊기면 또 시도"
                made = "connecting"
                slot.wake_until = clock[0]
                await _advance(gap)
                assert len(fake.created) == n + 3, "기한이 지나면 평소 간격(45초)으로"
                await _advance(server.RETRY_SEC)
                assert len(fake.created) == n + 4
            finally:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        try:
            asyncio.run(_run())
        finally:
            server.time, server.HZ = orig_time, orig_hz
        out = capsys.readouterr().out
        assert out.count("slot 0 (hci0) 연결됨") == 1 and out.count("slot 0 (hci0) 연결 끊김") == 1
        assert out.count("재생성(wake-retry)") == 3


_WAKE_ADDR = "AA:BB:CC:11:22:33"
_WAKE_DATA = "0100037e056620000181665544332211" + "0f00000000000000"
_BTMON_WAKE = [
    "> HCI Event: LE Meta Event (0x3e) plen 57                  #99 [hci0] 37.252517\n",
    "      LE Extended Advertising Report (0x0d)\n",
    "            Data status: \x1b[0;32mComplete\x1b[0m\n",
    "          Address type: Public (0x00)\n",
    f"          Address: {_WAKE_ADDR} (Nintendo Co.,Ltd)\n",
    "          Direct address: 00:00:00:00:00:00 (OUI 00-00-00)\n",
    "        Flags: 0x06\n",
    "        Company: Nintendo Co., Ltd. (1363)\n",
    f"          Data: {_WAKE_DATA}\n",
]


def test_wake_adv_and_commands():
    """btmon 출력에서 깨우기 광고만 골라내고, 보낼 HCI 명령 바이트가 실기에서 통한 것과 같음."""
    finder = server.WakeAdvFinder()
    assert [finder.feed(x) for x in _BTMON_WAKE][-1] == (_WAKE_ADDR, _WAKE_DATA)
    # wake 플래그(0x81)가 없는 재연결 광고, Nintendo 가 아닌 광고는 무시
    reconnect = [x.replace("000181", "000100") for x in _BTMON_WAKE]
    other = [x.replace("Nintendo Co., Ltd. (1363)", "Apple, Inc. (76)") for x in _BTMON_WAKE]
    for lines in (reconnect, other):
        finder = server.WakeAdvFinder()
        assert not any(finder.feed(x) for x in lines)

    start, stop = server.wake_cmds(_WAKE_ADDR, _WAKE_DATA)
    assert [" ".join(c) for c in start] == [
        "0x08 0x0036 01 13 00 20 00 00 40 00 00 07 01 00 00 00 00 00 00 00 00 7F 01 00 01 00 00",
        "0x08 0x0035 01 33 22 11 CC BB AA",
        "0x08 0x0037 01 03 01 1F 02 01 06 1B FF 53 05 01 00 03 7E 05 66 20 00 01 81 66 55 44 33 22 11"
        " 0F 00 00 00 00 00 00 00",
        "0x08 0x0039 01 01 01 00 00 00",
    ]
    assert [" ".join(c) for c in stop] == ["0x08 0x0039 00 01 01 00 00 00", "0x08 0x003C 01"]

    # 응답 상태가 00 이 아니면 실패로 처리 (레거시 명령을 거부하는 어댑터의 0x0C 등)
    orig_run = server.subprocess.run
    try:
        for status, ok in (("00", True), ("0C", False)):
            server.subprocess.run = lambda *a, **kw: types.SimpleNamespace(
                stdout=f"< HCI Command: ogf 0x08, ocf 0x0039, plen 6\n  01 01 01 00 00 00 \n"
                       f"> HCI Event: 0x0e plen 4\n  02 39 20 {status} \n")
            try:
                server._hci("hci0", stop[0])
                assert ok
            except OSError:
                assert not ok
    finally:
        server.subprocess.run = orig_run

    # 시작 명령이 실패해도 광고 끄기·세트 삭제는 반드시 실행
    calls = []

    def _fail_enable(hci, args):
        calls.append(args[1] + (":on" if args[1] == "0x0039" and args[2] == "01" else ""))
        if calls[-1] == "0x0037":
            raise OSError("simulated")

    orig_hci, orig_time = server._hci, server.time
    server._hci = _fail_enable
    server.time = types.SimpleNamespace(sleep=lambda s: calls.append("sleep"), monotonic=orig_time.monotonic)
    try:
        try:
            server.send_wake("hci0", _WAKE_ADDR, _WAKE_DATA)
            assert False, "실패가 전파돼야 함"
        except OSError:
            pass
        assert calls == ["0x0039", "0x003C", "0x0036", "0x0035", "0x0037", "0x0039", "0x003C"]
    finally:
        server._hci, server.time = orig_hci, orig_time


def test_wake_register_status_and_rate_limit():
    """등록 저장/불러오기, 절전 추정 상태, 깨우기 뒤 즉시 재접속, 10초 제한. 주소는 상태 보고에 싣지 않음."""
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        slot = server.init(nx_inst=fake)[0]
        slot.addrs = ["AA:BB:CC:DD:EE:FF"]
        assert server.wake_status() == {"reg": False, "scan": False, "asleep": False}
        fake.state[slot.idx]["state"] = "connecting"
        assert server.wake_status()["asleep"]
        slot.pair = True  # 페어링 대기는 절전으로 보지 않음
        assert not server.wake_status()["asleep"]
        slot.pair = False
        assert asyncio.run(server.wake_switch()) == "unregistered"

        hci_calls = []

        class _Mon:
            def __init__(self, lines, hang=False):
                self.killed = False

                async def _gen():
                    for x in lines:
                        yield x.encode()
                    if hang:
                        await asyncio.sleep(5)

                self.stdout = _gen()

            def kill(self):
                self.killed = True

            async def wait(self):
                return 0

        mons = []

        async def _spawn(*a, **kw):
            mons.append(_Mon(*spawn_args))
            return mons[-1]

        orig = (server.asyncio.create_subprocess_exec, server._hci, server.send_wake, server.WAKE_SCAN_SEC)
        server.asyncio.create_subprocess_exec = _spawn
        server._hci = lambda hci, args: hci_calls.append(":".join(args[1:3])) or ["FF"] * 8  # 응답: 모든 LE 기능 지원
        try:
            # 광고가 안 오면 시간 초과: 검색을 끄고 아무것도 저장하지 않음
            server.WAKE_SCAN_SEC = 0.05
            spawn_args = ([], True)
            assert asyncio.run(server.register_wake()) == "timeout"
            assert hci_calls[-1] == "0x0042:00" and mons[-1].killed and "wake" not in server.cfg
            assert not server.wake_status()["scan"]
            server.WAKE_SCAN_SEC = 5
            spawn_args = (_BTMON_WAKE, True)
            assert asyncio.run(server.register_wake()) == "ok"
            assert hci_calls[-3:] == ["0x0041:00", "0x0042:01", "0x0042:00"] and mons[-1].killed
            saved = json.loads(server.CFG.read_text())
            assert saved["wake"] == {"addr": _WAKE_ADDR, "data": _WAKE_DATA}
            assert server.load_cfg()["wake"] == saved["wake"]
            assert "wake" not in server.normalize_cfg({"slots": saved["slots"], "wake": {"addr": "x", "data": "y"}})
            status = server.status_msg()
            assert json.loads(status)["wake"] == {"reg": True, "scan": False, "asleep": True}
            assert _WAKE_ADDR not in status and _WAKE_DATA not in status

            sent = []
            server.send_wake = lambda hci, addr, data: sent.append((hci, addr, data))

            async def _wake(now):
                res = await server.wake_switch(now=now)
                while slot.recreating:  # 예약된 재생성이 끝날 때까지 (고정 시간 대신)
                    await asyncio.sleep(0.002)
                return res

            n = len(fake.created)
            assert asyncio.run(_wake(100.0)) == "sent" and sent == [("hci0", _WAKE_ADDR, _WAKE_DATA)]
            assert len(fake.created) == n + 1, "깨운 직후 간격 제한 없이 재접속"
            assert slot.retry_after == server.RETRY_SEC and slot.wake_until == 100.0 + server.WAKE_RETRY_SEC
            assert asyncio.run(_wake(105.0)) == "busy" and len(sent) == 1
            server.send_wake = lambda *a: (_ for _ in ()).throw(OSError("no ext adv"))
            assert asyncio.run(_wake(111.0)) == "failed"
            # WebSocket 으로 요청하면 결과를 그 접속에 돌려줌
            server._wake_at = float("-inf")
            server.send_wake = lambda hci, addr, data: sent.append((hci, addr, data))
            assert {"wake": "sent"} in _run_ws([{"wake": True}, {"wake": "yes"}]) and len(sent) == 2
        finally:
            (server.asyncio.create_subprocess_exec, server._hci, server.send_wake, server.WAKE_SCAN_SEC) = orig
            server._wake_at = float("-inf")


def test_pump_survives_exception():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        server.init(nx_inst=fake)
        calls = 0
        orig_set = fake.set_controller_input

        def _flaky_set(idx, pkt):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("simulated pump error")
            orig_set(idx, pkt)

        fake.set_controller_input = _flaky_set
        orig_hz = server.HZ
        server.HZ = 200

        async def _run():
            task = asyncio.create_task(server.pump())
            for _ in range(50):
                if calls >= 2:
                    break
                await asyncio.sleep(0.01)
            assert calls >= 2 and not task.done()
            task.cancel()
            try:
                await task
                assert False, "CancelledError 가 전파돼야 함"
            except asyncio.CancelledError:
                pass

        try:
            asyncio.run(_run())
        finally:
            server.HZ = orig_hz


def test_pump_exits_after_persistent_failure():
    """예외가 계속되면 traceback 은 한 번만 찍고 PUMP_FAIL_LIMIT 회에서 프로세스를 끝냄."""
    import contextlib
    import io

    class _Exit(BaseException):
        pass

    def _exit(code):
        raise _Exit(code)

    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        server.init(nx_inst=fake)

        class _Dead(dict):
            def get(self, *a, **kw):
                raise EOFError("manager died")

            __contains__ = get

        fake.state = _Dead()
        orig = (server.HZ, server.PUMP_FAIL_LIMIT, server.os._exit)
        server.HZ, server.PUMP_FAIL_LIMIT, server.os._exit = 1000, 5, _exit
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                asyncio.run(server.pump())
            assert False, "os._exit 가 불려야 함"
        except _Exit as e:
            assert e.args == (1,)
        finally:
            server.HZ, server.PUMP_FAIL_LIMIT, server.os._exit = orig
        assert err.getvalue().count("Traceback") == 1


def test_ice_servers_setting():
    """ICE_URL·ICE_USERNAME·ICE_PASSWORD → 브라우저 RTCIceServer 목록. 비어 있으면 [] (호스트 후보만, 기존 동작)."""
    assert server.ICE_SERVERS == [] and server.ice_servers({}) == [] and server.ice_servers({"ICE_URL": " "}) == []
    assert server.ice_servers({"ICE_URL": "stun:stun.example.org:3478"}) == [{"urls": "stun:stun.example.org:3478"}]
    assert server.ice_servers({"ICE_URL": "turn:turn.example.org:3478", "ICE_USERNAME": "u", "ICE_PASSWORD": "p"}) == [
        {"urls": "turn:turn.example.org:3478", "username": "u", "credential": "p"}]
    # 주소 형식이 아니거나 TURN 인데 자격 증명이 빠지면 무시, STUN 에는 자격 증명을 붙이지 않음
    assert server.ice_servers({"ICE_URL": "turn.example.org"}) == []
    assert server.ice_servers({"ICE_URL": "turns:t.example.org", "ICE_PASSWORD": "p"}) == []
    assert server.ice_servers({"ICE_URL": "turn:t.example.org", "ICE_USERNAME": "u"}) == []
    assert server.ice_servers({"ICE_URL": "stun:s.example.org", "ICE_USERNAME": "u", "ICE_PASSWORD": "p"}) == [{"urls": "stun:s.example.org"}]


def test_ice_endpoint_needs_token_and_same_origin():
    """/ice 는 TURN 자격 증명을 담으므로 토큰·Origin 검사를 통과한 요청에만 목록을 내려줌."""
    turn = [{"urls": "turn:turn.example.org:3478", "username": "u", "credential": "p"}]
    sent = []
    orig = server.web.Response, getattr(server.web, "json_response", None), server.TOKEN, server.ICE_SERVERS
    server.web.Response = lambda **kw: sent.append(kw["status"]) or kw
    server.web.json_response = lambda data, **kw: sent.append(data) or data
    try:
        asyncio.run(server.ice(_req()))  # 기본: 설정 없음 → 빈 목록
        server.TOKEN, server.ICE_SERVERS = "s3cret", turn
        for req in (_req(), _req(k="wrong"), _req("http://evil.example", k="s3cret"),
                    _req("http://192.0.2.10:8080", k="s3cret")):
            asyncio.run(server.ice(req))
        assert sent == [[], 401, 401, 403, turn]
    finally:
        server.web.Response, server.web.json_response, server.TOKEN, server.ICE_SERVERS = orig


TESTS = [
    test_two_slots_and_adapter_addresses,
    test_mode_switch_preserves_other_slot,
    test_config_migration,
    test_input_merge_and_status,
    test_seat_claims_and_validation,
    test_immediate_input_and_seq,
    test_lowlat_setting_and_dc_fallback,
    test_auto_quality_steps,
    test_auto_quality_viewers_and_switch,
    test_ws_handler_immediate_and_lowlat,
    test_cross_origin_refused,
    test_pair_cancel_and_manual_reconnect,
    test_access_token,
    test_ice_servers_setting,
    test_ice_endpoint_needs_token_and_same_origin,
    test_rumble_pipeline_and_transport,
    test_imu_parse_clamp_and_pack,
    test_imu_merge_timeout_and_shake_waveform,
    test_imu_slot_apply_and_pipe,
    test_retry_backoff_and_retry_now,
    test_wake_adv_and_commands,
    test_wake_register_status_and_rate_limit,
    test_pump_survives_exception,
    test_pump_exits_after_persistent_failure,
]


if __name__ == "__main__":
    for fn in TESTS:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"ALL PASS ({len(TESTS)}/{len(TESTS)})")
