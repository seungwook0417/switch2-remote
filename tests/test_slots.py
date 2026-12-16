"""하드웨어 없이 가짜 nx 객체로 server.py 의 멀티 슬롯 동작을 검증하는 자기완결 테스트."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types


def _install_stubs():
    """로컬 개발 환경에 nxbt/aiohttp 가 없어도 server.py 를 안전하게 import 하도록 최소 스텁 주입."""
    fake_nxbt = types.ModuleType("nxbt")
    fake_nxbt.PRO_CONTROLLER = "PRO_CONTROLLER"
    fake_nxbt.JOYCON_L = "JOYCON_L"
    fake_nxbt.JOYCON_R = "JOYCON_R"
    fake_nxbt.Nxbt = FakeNxbt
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
            fake_web.Application = _Dummy
            fake_web.WebSocketResponse = _Dummy
            fake_web.Response = _Dummy
            fake_web.FileResponse = _Dummy
            fake_web.HTTPNotFound = Exception
            fake_web.run_app = lambda *a, **kw: None
            fake_aio.web = fake_web
            sys.modules["aiohttp"] = fake_aio
            sys.modules["aiohttp.web"] = fake_web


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
        self.state[idx] = {"state": "connected", "errors": None}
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
        assert fake.created[1][2:] == ("/org/bluez/hci1", ["77:77:77:77:77:77"])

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

        # 재생성 실패 시 최후 수단으로 os._exit(1) 호출
        exits = []
        orig_exit = server.os._exit
        server.os._exit = lambda code: exits.append(code)
        try:
            fake.fail_create = True
            server.recreate_slot(slots[1], reason="test_fail")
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


def test_ws_handler_immediate_and_lowlat():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0"])
        slots = server.init(nx_inst=fake)

        incoming = [
            json.dumps({"lowlat": "off"}),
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
            asyncio.run(server.ws_handler(None))
        finally:
            server.web.WebSocketResponse = orig_ws

        # lowlat=off 가 파일과 상태 회신에 반영됨
        assert server.read_lowlat() == "off"
        assert any(m.get("lowlat") == "off" for m in outgoing)
        assert any(m.get("pong") == 12.5 for m in outgoing)
        # WS 입력 1회 즉시 반영 + 연결 종료 시 중립 1회 즉시 반영 (중복 seq=1 은 무시 → 총 2회)
        assert len(fake.sent) == 2
        assert fake.sent[0][0] == slots[0].idx and fake.sent[0][1]["A"] is True and fake.sent[0][1]["B"] is False
        assert fake.sent[1][0] == slots[0].idx and fake.sent[1][1]["A"] is False


def test_rumble_pipeline_and_transport():
    with tempfile.TemporaryDirectory() as d:
        _setup_env(Path(d))
        fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
        slots = server.init(nx_inst=fake)
        # FakeNxbt 는 rumble_pipe 미지원 → 파이프 없이 폴링 폴백
        assert slots[0].rumble_conn is None and slots[0].rumble_fd is None
        assert server.hd_rumble is not None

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

            # 6) 디코더 폴백(rumble_dec=None) 도 기존 단순 파서로 동작
            s0.rumble_dec = None
            peak_fb, tail_fb = server.decode_rumble_packets(s0, [strong_l])
            assert peak_fb == [1.0, 0.0, 1.0, 1.0] and tail_fb is None

        try:
            asyncio.run(_scenario())
        finally:
            server.clients.clear()
            server.client_dcs.clear()


TESTS = [
    test_two_slots_and_adapter_addresses,
    test_mode_switch_preserves_other_slot,
    test_config_migration,
    test_input_merge_and_status,
    test_seat_claims_and_validation,
    test_immediate_input_and_seq,
    test_lowlat_setting_and_dc_fallback,
    test_ws_handler_immediate_and_lowlat,
    test_rumble_pipeline_and_transport,
]


if __name__ == "__main__":
    for fn in TESTS:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"ALL PASS ({len(TESTS)}/{len(TESTS)})")
