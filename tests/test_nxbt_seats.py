"""어댑터가 여러 개일 때 자리끼리 서로 막지 않는지 확인 (Dockerfile 의 락 · D-Bus · 어댑터 지정 sed 패치).

설치된 nxbt 0.1.4 복사본에 패치를 적용하고, 블루투스 소켓과 BlueZ 만 가짜로 바꿔 진짜 Nxbt(관리 · 자리 프로세스)와
server.py 의 init() · recreate_slot() 을 함께 돌린다. 리눅스 전용.
"""
import os
import signal
import subprocess
import sys

import pytest

from test_nxbt_fd_leak import ROOT, STUBS, _patched_nxbt

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="리눅스 전용 (fork, sed)")

SCRIPT = STUBS + r"""
import asyncio, errno, gc, importlib.util, itertools, pathlib, socket, tempfile, threading, traceback, weakref
import nxbt.nxbt as N
import nxbt.controller.server as S

SCENARIO, SERVER_PY = sys.argv[1:]
MAC = {f"hci{i}": f"AA:BB:CC:00:00:0{i}" for i in range(4)}
SWITCH = "AA:BB:CC:00:00:99"
shared = mp.Manager()
log = shared.list()        # (무엇, 어댑터, ...) 을 일어난 순서대로
lamps = shared.dict()       # 어댑터 → 스위치가 그 자리에 보낼 플레이어 등 (한 번 보내면 지움)
flags = shared.dict(awake=True, refuse=False, drop="", gone="", busy=False, deaf=False, link=0)  # link: 스위치와의 링크를 만든 프로세스
go = mp.Event(); go.set()  # 꺼 두면 재접속 시도가 끝나지 않음 (답 없는 스위치를 부르는 중)
events = lambda kind: [e[1:] for e in list(log) if e[0] == kind]

def wait(cond, what, sec=8):
    end = time.monotonic() + sec
    while not cond():
        assert time.monotonic() < end, what
        time.sleep(0.02)

class Bus:  # 만든 프로세스를 기억
    def __init__(self): self.pid = os.getpid()
    def close(self): pass

_shared_bus, sdp_bus = [], []
def system_bus(private=False):  # dbus-python 과 같음: private 이 아니면 프로세스 안에서 하나를 나눠 쓰고, fork 해도 이어짐
    if private: return Bus()
    if not _shared_bus: _shared_bus.append(Bus())
    return _shared_bus[0]

class BlueZ:
    def __init__(self, adapter_path="/org/bluez/hci0"):
        self.bus, self.device_path, self.hci = N.dbus.SystemBus(**PRIVATE), adapter_path, adapter_path[-4:]
        if flags["gone"] == self.hci: raise RuntimeError("UnknownObject")
        self.address = MAC[self.hci]
    def register_profile(self, *a):
        sdp_bus.append(weakref.ref(self.bus)); log.append(("sdp", self.hci, self.bus.pid, os.getpid()))
        if flags["deaf"]:  # 실제 D-Bus 라이브러리처럼, 이 안에서 받은 종료 신호(처리기의 예외)를 삼킴
            try: time.sleep(1)
            except Exception: pass
    def find_connected_devices(self, alias_filter=None): return []
    def __getattr__(self, n): return lambda *a, **k: None  # set_powered · set_discoverable 등

class Sock:
    src = port = None
    def bind(self, addr):
        if flags["busy"] and addr[1]: flags["busy"] = False; raise OSError(errno.EADDRINUSE, "in use")
        self.src = next((h for h, m in MAC.items() if m == addr[0]), addr[0])
        if addr[1]:  # 커널처럼 같은 주소 · PSM 은 한 소켓만 (EADDRINUSE), 프로세스가 끝나면 풀림
            self.port = socket.socket(socket.AF_UNIX); self.port.bind(f"\0{tmp}/{self.src}/{addr[1]}")
            log.append(("port", self.src, os.getpid()))
    def connect(self, addr):
        if addr[1] == 19: flags["link"] = os.getpid()
        else:
            if flags["link"]: log.append(("stale", self.src))
            log.append(("call", self.src)); time.sleep(0.1); go.wait(); log.append(("done", self.src))
        if not flags["awake"]: raise OSError(errno.EHOSTDOWN, "Host is down")
        if flags["refuse"]: flags["refuse"] = False; raise OSError(errno.ECONNRESET, "reset")
    def accept(self): log.append(("accept", self.src)); time.sleep(600)
    def recv(self, n):
        if flags["drop"] == "recv:" + str(self.src): raise ConnectionResetError(errno.ECONNRESET, "reset")
        if (bits := lamps.pop(self.src, None)) is not None: return bytes([0xA2, 1] + [0] * 9 + [0x30, bits]).ljust(50, b"\0")
        raise BlockingIOError
    def sendall(self, msg):
        if flags["drop"] == "send:" + str(self.src): raise OSError(errno.ECONNRESET, "reset")
    def getpeername(self): return (SWITCH, 19)
    getsockname = getpeername
    def listen(self, n): pass
    def close(self): self.port and self.port.close()

# 실제 bluez.py 가 SystemBus 를 부르는 방식 그대로
PRIVATE = {"private": True} if "self.bus = dbus.SystemBus(private=True)" in (pathlib.Path(N.__file__).parent / "bluez.py").read_text() else {}
N.dbus = types.SimpleNamespace(SystemBus=system_bus)
N.BlueZ = S.BlueZ = BlueZ
N.toggle_clean_bluez = lambda on: None
sys.modules["nxbt"].BlueZ.set_powered = lambda self, on: log.append(("power", self.device_id, on))  # server.py 가 쓰는 진짜 클래스
S.socket = types.SimpleNamespace(socket=lambda **k: Sock(), AF_BLUETOOTH=31, SOCK_SEQPACKET=5, BTPROTO_L2CAP=0, BDADDR_ANY="ANY")
S.fcntl = types.SimpleNamespace(fcntl=lambda *a: 0, F_SETFL=4)
import nxbt.controller.controller as C
C.dbus = types.SimpleNamespace(exceptions=types.SimpleNamespace(DBusException=RuntimeError))

spec = importlib.util.spec_from_file_location("seat_server", SERVER_PY)
srv = importlib.util.module_from_spec(spec); sys.modules["seat_server"] = srv; spec.loader.exec_module(srv)
tmp = pathlib.Path(tempfile.mkdtemp())
srv.CFG, srv.LINKS_FILE = tmp / "cfg.json", tmp / "links"

def start(paired, pump=False):  # paired: 자리마다 등록돼 있으면 "1", 등록 대기면 "0"
    nx = N.Nxbt(disable_logging=True)
    nx.get_available_adapters = lambda: [f"/org/bluez/hci{i}" for i in range(len(paired))]
    srv.known_addresses = lambda hci, mac=None: [SWITCH] if paired[int(hci[-1])] == "1" else []
    srv.init(nx, max_slots=4)
    if pump:
        threading.Thread(target=lambda: asyncio.run(srv.pump()), daemon=True).start()
    else:  # pump 없이: 차례를 기다리는 자리도 바로 만듦
        for slot in srv.slots:
            if slot.due: srv.recreate_slot(slot, reason="start")
    return nx

state = lambda i: srv.slot_state(srv.slots[i])
def wait_states(*want): wait(lambda: [state(i) for i in range(len(want))] == list(want), f"자리 상태 {want}")

def init():
    go.clear()  # 1P 의 재접속이 끝나지 않는 동안에도 모든 자리가 만들어져야 함
    start("1001")
    assert len(srv.slots) == 4 and events("done") == []
    wait(lambda: events("call"), "첫 재접속")
    flags["awake"] = False
    go.set()
    wait_states(*["connecting"] * 4)
    # 재접속은 자리 번호 순서대로 하나씩, 자기 어댑터로. 접속 대기도 자기 어댑터로
    assert [e for e in list(log) if e[0] in ("call", "done")] == [(k, h) for h in ("hci0", "hci3") for k in ("call", "done")], list(log)
    wait(lambda: sorted(events("accept")) == [(h,) for h in MAC], "자리마다 자기 어댑터로 접속 대기")

def drop():  # 1P 가 끊김(수신 오류 → crashed) → 재생성하면 다시 붙음. 2P 는 내내 등록 대기
    start("10")
    wait_states("connected", "connecting")
    flags["drop"] = "recv:hci0"
    wait_states("crashed", "connecting")
    flags["drop"] = ""
    srv.recreate_slot(srv.slots[0], reason="link-lost")
    wait_states("connected", "connecting")

def lost():  # 1P 가 보내다 끊김: 라이브러리 안에서 락을 쥐고 기다리지 않고 crashed 로 → 스위치가 답이 없어도 2P 는 다시 붙음
    start("11")
    wait_states("connected", "connected")
    flags["awake"], flags["drop"] = False, "send:hci0"
    wait_states("crashed", "connected")
    flags["drop"] = ""
    srv.recreate_slot(srv.slots[0], reason="link-lost")
    wait_states("connecting", "connected")
    flags["awake"] = True
    srv.recreate_slot(srv.slots[1], reason="retry")
    wait_states("connecting", "connected")

def order():  # 스위치가 첫 재접속만 거절 → 1P 가 다시 붙은 뒤에 2P, 3P (스위치는 붙은 순서로 플레이어 번호를 줌)
    flags["refuse"] = True
    start("111", pump=True)
    wait_states("connected", "connected", "connected")
    assert events("call") == [("hci0",), ("hci0",), ("hci1",), ("hci2",)], events("call")

def dbus():
    start("10")
    wait(lambda: len(events("sdp")) >= 2 + bool(PRIVATE), "SDP 등록")
    seats = [(bus, pid) for _, bus, pid in events("sdp") if pid != os.getpid()]
    assert len(seats) == 2 and all(bus == pid for bus, pid in seats), f"자리 프로세스가 만든 연결이 아님: {seats}"
    assert len({bus for bus, _ in seats}) == 2
    # 자리가 사라져도 SDP 레코드가 남게, 메인 프로세스가 자기 연결로 가장 먼저 등록하고 그 연결을 계속 들고 있음
    assert events("sdp")[0][1:] == (os.getpid(), os.getpid())
    gc.collect()
    assert sdp_bus[0]() is not None

def gone():  # 2P 어댑터를 못 엶 → 2P 만 crashed, 돌아오면 재생성으로 붙음
    flags["gone"] = "hci1"
    nx = start("111")
    wait_states("connected", "crashed", "connected")
    assert "UnknownObject" in nx.state[srv.slots[1].idx]["errors"] and nx.controllers.is_alive()
    flags["gone"] = ""
    srv.recreate_slot(srv.slots[1], reason="crashed")
    wait_states("connected", "connected", "connected")

def kill():  # 재접속하며 락을 쥔 1P 를 도중에 제거해도 락이 풀려 2P 차례가 옴
    go.clear()
    start("11")
    wait(lambda: events("call") == [("hci0",)], "1P 재접속")
    srv.nx.remove_controller(srv.slots[0].idx)
    wait(lambda: events("call") == [("hci0",), ("hci1",)], "2P 재접속")

def busy():  # 접속 대기 주소가 아직 쓰이고 있음 (이전 프로세스가 덜 끝남) → 아무 어댑터로나 받지 않고 1초 뒤 자기 어댑터로 다시
    flags["busy"], begin = True, time.monotonic()
    start("0")
    wait(lambda: events("accept"), "접속 대기")
    assert events("accept") == [("hci0",)] and time.monotonic() - begin > 0.9

def repair():  # 재페어링에 이어 곧바로 종류 바꾸기: 막 시작한 프로세스가 종료 신호를 삼켜도 끝나야 새 프로세스가 그 어댑터의 접속 대기 포트를 씀
    start("0")
    wait(lambda: events("port"), "접속 대기")
    flags["deaf"] = True
    srv.request_pair(0)
    wait(lambda: len(events("sdp")) == 3, "새 프로세스의 시작")  # 메인, 첫 자리, 재페어링한 자리
    flags["deaf"] = False
    srv.switch_mode("joycon_l", 0)
    wait(lambda: len(events("sdp")) == 4 and events("port")[-1] == ("hci0", events("sdp")[3][2]), "새 프로세스가 포트를 잡음")

def power():  # 등록을 기다릴 2P 의 어댑터만, 자리 프로세스를 띄우기 전에 껐다 켬
    start("10")
    wait(lambda: events("port"), "접속 대기")
    assert [e[:3] if e[0] == "power" else e[:2] for e in list(log) if e[0] in ("power", "port")][:3] == [("power", "hci1", False), ("power", "hci1", True), ("port", "hci1")]

def relink():  # 붙어 있는 자리를 다시 연결: 이전 프로세스가 늦게 끝나도(제거는 비동기) 그 링크까지 사라진 뒤에 걺
    remove, ended = N._ControllerManager.remove_controller, []
    N._ControllerManager.remove_controller = lambda self, i: (time.sleep(0.5), remove(self, i))
    def con(cmd, **kw):  # hcitool con: 링크는 프로세스가 끝나고 0.5초 뒤에 사라짐
        try: os.kill(flags["link"], 0)
        except ProcessLookupError: ended.append(time.monotonic())
        if ended and time.monotonic() - ended[0] > 0.5: flags["link"] = 0
        return types.SimpleNamespace(stdout=f"< ACL {SWITCH} handle 1" if flags["link"] else "")
    start("1")
    wait_states("connected")
    srv.subprocess.run = con
    srv.recreate_slot(srv.slots[0], reason="manual")
    wait_states("connected")
    assert len(events("call")) == 2 and ended and not events("stale"), list(log)

def number():  # 스위치가 준 번호가 자리 상태에 실려 server.py 까지 옴. 게임 중에 바뀌어도
    start("11")
    wait_states("connected", "connected")
    clock = itertools.count(0, srv.PLAYER_HOLD_SEC)
    players = lambda: [s.get("player") for s in srv.json.loads(srv.status_msg(now=next(clock)))["slots"]]
    assert players() == [None, None]
    lamps.update(hci0=0x01, hci1=0x0F)
    wait(lambda: players() == [1, 4], "번호")
    lamps.update(hci0=0x0F, hci1=0x01)
    wait(lambda: players() == [4, 1], "바뀐 번호")
    time.sleep(0.2)
    assert players() == [4, 1], "명령이 없는 동안에도 그대로"

def lights():  # 플레이어 등: 5P 부터는 켜진 개수가 번호가 아님. 옆으로 잡은 조이콘 R 은 거꾸로 옴. 0x10~ 은 깜빡임
    p = S.ControllerProtocol(S.ControllerTypes.JOYCON_R, MAC["hci0"])
    for bits, n in {0x01: 1, 0x03: 2, 0x07: 3, 0x0F: 4, 0x10: 1, 0x30: 2, 0x70: 3, 0xF0: 4, 0x08: 1, 0x0C: 2, 0x0E: 3,
                    0x09: 5, 0x05: 6, 0x0D: 7, 0x06: 8, 0x0A: 6, 0x0B: 7}.items():
        p.player_number = None
        p.set_player_lights(types.SimpleNamespace(subcommand=[0x30, bits]))
        assert p.player_number == n, hex(bits)

def sideways():  # 옆으로 잡은 조이콘의 L · R 은 그 조이콘의 SL(0x20) · SR(0x10): 오른쪽 버튼은 report[4], 왼쪽 버튼은 report[6]
    for mode, kind, name, own, other in (("joycon_r", S.ControllerTypes.JOYCON_R, "JCR", 4, 6), ("joycon_l", S.ControllerTypes.JOYCON_L, "JCL", 6, 4)):
        p = S.ControllerProtocol(kind, MAC["hci0"])
        buttons = S.InputParser(p)
        for held, bits in {("L",): 0x20, ("R",): 0x10, ("L", "R"): 0x30}.items():
            buttons.parse_controller_input(srv.to_packet({"b": held, "l": [0, 0], "r": [0, 0]}, mode))
            assert (p.report[own], p.report[other]) == (bits, 0), (mode, held, bytes(p.report[4:7]).hex())
        p.set_button_inputs(0, 0, 0)
        buttons.set_macro_input([f"{name}_SL", f"{name}_SR", "0.0s"])  # 라이브러리의 매크로도
        assert (p.report[own], p.report[other]) == (0x30, 0), (name, bytes(p.report[4:7]).hex())

def watchdog():  # 접속 감시: 두 번 붙었다 끊긴 스위치를 지우되, 다른 어댑터의 것은 건드리지 않음
    own, other = "/org/bluez/hci1/dev_1", "/org/bluez/hci0/dev_2"
    seen, removed = [[own, other], [], [own, other], []], []
    s = S.ControllerServer(S.ControllerTypes.PRO_CONTROLLER, adapter_path="/org/bluez/hci1", state={"state": ""}, lock=mp.Lock())
    def find(alias_filter=None):
        s._crw_running = len(seen) > 1
        return seen.pop(0)
    s.bt.find_connected_devices, s.bt.remove_device, s._crw_running = find, removed.append, True
    s.connection_reset_watchdog()
    assert removed == [own], removed

code = 1
try:
    globals()[SCENARIO](); code = 0
except BaseException:
    traceback.print_exc()
sys.stderr.flush()
os._exit(code)  # 남은 프로세스는 테스트가 그룹째 정리
"""


@pytest.mark.parametrize("scenario", ["init", "drop", "lost", "order", "dbus", "gone", "kill", "busy", "repair", "power", "relink", "number", "lights", "sideways", "watchdog"])
def test_seats_do_not_block_each_other(tmp_path, scenario):
    pytest.importorskip("aiohttp")
    pkg = _patched_nxbt(tmp_path)
    err = tmp_path / "err"
    with err.open("w") as f:
        p = subprocess.Popen([sys.executable, "-c", SCRIPT, scenario, str(ROOT / "nxbt" / "server.py")], cwd=pkg, stdout=f, stderr=f,
                             env={"PYTHONPATH": str(pkg), "PATH": "/usr/bin:/bin"}, start_new_session=True)
    try:
        code = p.wait(20)
    except subprocess.TimeoutExpired:
        code = "시간 초과 (자리가 서로 막힘)"
    finally:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
    assert code == 0, f"{code}\n{err.read_text()}"
