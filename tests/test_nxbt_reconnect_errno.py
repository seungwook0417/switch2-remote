"""재접속이 실패한 errno 이름이 컨트롤러 상태에 남는지 확인 (Dockerfile 의 controller/server.py sed 패치).

설치된 nxbt 0.1.4 복사본에 패치를 적용하고, 소켓의 connect 만 정해 둔 errno 로 실패시켜 ControllerServer 를 직접 돌린다. 리눅스 전용.
"""
import json
import subprocess
import sys

import pytest

from test_nxbt_fd_leak import STUBS, _patched_nxbt

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="리눅스 전용 (fcntl, sed)")

SCRIPT = STUBS + r"""
import errno, json
import nxbt.controller.server as S

A, B = "AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02"
plan, tried, slept = [], [], []  # plan: 다음 connect · sendall 이 낼 errno (0 = 성공)

def step():
    if code := plan.pop(0):
        raise OSError(code, os.strerror(code))

class Sock:
    src = None
    def bind(self, addr): self.src = addr
    def connect(self, addr): assert self.src == ("AA:BB:CC:00:00:00", 0), "자기 어댑터로 나가야 함"; tried.append(addr); step()
    def sendall(self, msg): step()
    def close(self): pass
    def getpeername(self): return (A, 19)
    getsockname = getpeername

class State(dict):
    def __init__(self): super().__init__(state="", errors=None, direct_input=None); self.log = []
    def __setitem__(self, k, v): self.log.append((k, json.dumps(v))); super().__setitem__(k, v)

S.socket = types.SimpleNamespace(socket=lambda **k: Sock(), AF_BLUETOOTH=31, SOCK_SEQPACKET=5, BTPROTO_L2CAP=0)
S.fcntl = types.SimpleNamespace(fcntl=lambda *a: 0, F_SETFL=4)
S.time = types.SimpleNamespace(sleep=slept.append)
S.BlueZ = lambda **k: types.SimpleNamespace(address="AA:BB:CC:00:00:00", reset_address=lambda: None)
S.Controller = lambda *a: _Any()

class Server(S.ControllerServer):
    def connect(self):  # 아무 스위치나 기다리는 접속 대기: 상태만 바꾸고 바로 붙은 것으로
        self.state["state"] = "connecting"
        self.waited = dict(self.state)
        return Sock(), Sock()
    def mainloop(self, itr, ctrl):
        if plan: step()  # 붙은 뒤에 끊김

def run(addr, codes):
    plan[:], tried[:], slept[:] = codes, [], []
    s = Server(S.ControllerTypes.PRO_CONTROLLER, state=State(), lock=mp.Lock())
    s.waited = {}
    s.run(addr)
    return s

def result(s):
    return {"waited": s.waited.get("reconnect_errors"), "state": s.state["state"], "log": [v for k, v in s.state.log if k == "state"],
            "left": plan[:], "tried": tried[:], "slept": slept[:], "leak": [x for x in s.state.log if x[0] != "last_connection" and "AA:BB" in x[1]]}

E = errno
out = {"list": result(run([A, B], [E.EHOSTDOWN, E.ECONNREFUSED])),
       "second": result(run([A, B], [E.EHOSTDOWN, 0, 0, 0])),
       "refused_late": result(run([A], [0, 0, E.ECONNRESET])),
       "pairing": result(run(None, []))}
s = run([A], [0, 0, 0, E.ECONNRESET])
out["crash"] = {"order": [k for k, v in s.state.log if k in ("state", "errors")][-2:], "state": s.state["state"], "errors": s.state["errors"]}
s = run([A], [0, 0, 0])
s.state.log.clear()
plan[:], tried[:], slept[:] = [E.ETIMEDOUT, E.EHOSTDOWN], [], []
s.save_connection(OSError(E.ECONNRESET, "x"))  # 보내다 끊김 → 붙어 있던 스위치에 두 번 다시 시도
out["lost"] = result(s)
print(json.dumps(out))
"""


def test_reconnect_errno_is_kept_without_the_address(tmp_path):
    pkg = _patched_nxbt(tmp_path)
    res = subprocess.run(
        [sys.executable, "-c", SCRIPT], cwd=pkg, capture_output=True, text=True, timeout=60,
        env={"PYTHONPATH": str(pkg), "PATH": "/usr/bin:/bin"},
    )
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.splitlines()[-1])
    a, b = "AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02"
    # 주소마다 하나씩 남기고, 흐름은 그대로: 모두 실패하면 접속 대기(connecting)로 넘어감
    assert out["list"]["waited"] == ["EHOSTDOWN", "ECONNREFUSED"]
    assert out["list"]["log"] == ["\"initializing\"", "\"reconnecting\"", "\"connecting\"", "\"connected\""]
    assert out["list"]["tried"] == [[a, 17], [b, 17]]
    # 한 주소라도 붙으면 접속 대기로 가지 않음
    assert out["second"]["waited"] is None and out["second"]["state"] == "connected" and out["second"]["tried"] == [[a, 17], [b, 17], [b, 19]]
    assert out["refused_late"]["waited"] == ["ECONNRESET"], "붙자마자 끊긴 경우"
    assert out["pairing"]["waited"] is None and out["pairing"]["tried"] == [], "페어링 대기는 재접속이 아님"
    # 붙어 있다가 끊기면 이유를 먼저 쓰고 crashed 로 (server.py 는 crashed 를 보는 즉시 이유를 읽음)
    crash = out.pop("crash")
    assert crash["state"] == "crashed" and "ConnectionResetError" in crash["errors"] and crash["order"] == ["errors", "state"]
    # 붙어 있다가 끊기면 두 번 다시 시도(사이 0.5초)하고, 마지막 시도의 이유만 남음
    assert out["lost"]["waited"] == ["EHOSTDOWN"] and out["lost"]["slept"] == [0.5, 0.5] and out["lost"]["tried"] == [[a, 17], [a, 17]]
    assert all(r["leak"] == [] and r["left"] == [] for r in out.values()), "주소는 상태에 남기지 않음"
