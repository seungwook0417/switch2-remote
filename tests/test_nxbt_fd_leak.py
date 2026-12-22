"""자리 재생성(컨트롤러 제거 → 생성)을 반복해도 nxbt 관리 프로세스의 FD 가 늘지 않는지 확인.

Dockerfile 의 sed 패치를 설치된 nxbt 0.1.4 복사본에 그대로 적용하고, 블루투스 없이
ControllerServer 만 잠자는 가짜로 바꿔 _ControllerManager 를 직접 돌린다. 리눅스 전용(/proc, sed).
"""
import importlib.metadata
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="리눅스 전용 (/proc/self/fd, sed)")

STUBS = r"""
import importlib.abc, importlib.machinery, os, sys, time, types, multiprocessing as mp

class _Any:
    def __getattr__(self, n): return _Any()
    def __call__(self, *a, **k): return _Any()
    def __mro_entries__(self, b): return (object,)

class _Stubs(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    # nxbt 가 import 하는 dbus·flask 등은 이 테스트에 필요 없음
    ROOTS = {"dbus", "blessed", "psutil", "flask", "flask_socketio", "eventlet", "cryptography"}
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in self.ROOTS:
            return importlib.machinery.ModuleSpec(name, self, is_package=True)
    def create_module(self, spec):
        m = types.ModuleType(spec.name); m.__getattr__ = lambda n: _Any(); m.__path__ = []; return m
    def exec_module(self, m): pass

sys.meta_path.insert(0, _Stubs())
"""

SCRIPT = STUBS + r"""
import nxbt.nxbt as N

class FakeServer:
    def __init__(self, *a, **k): pass
    def run(self, addr): time.sleep(600)

N.ControllerServer = FakeServer
fds = lambda: len(os.listdir("/proc/self/fd"))
cm = N._ControllerManager(mp.Manager().dict(), mp.Lock())

def cycle(i):
    rumble_r, rumble_w = mp.Pipe(duplex=False)
    imu_r, imu_w = mp.Pipe(duplex=False)
    cm.create_controller(i, "pro", "/org/bluez/hci0", None, None, None, rumble_w, imu_r)
    for c in (rumble_r, imu_w):  # server.py 쪽 끝 (재생성 때 detach_* 로 닫음)
        c.close()
    cm.clear_macros(i)
    cm.remove_controller(i)

cycle(0)  # 첫 회차의 1회성 할당(feeder 스레드 등)은 기준에서 뺌
base = fds()
for i in range(1, 21):
    cycle(i)
print(base, fds())
"""


def _patched_nxbt(tmp_path):
    try:
        src = Path(importlib.metadata.distribution("nxbt").locate_file("nxbt"))
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("nxbt 0.1.4 미설치 (pip install --no-deps nxbt==0.1.4)")
    shutil.copytree(src, tmp_path / "nxbt")
    target = None
    for line in (ROOT / "nxbt" / "Dockerfile").read_text(encoding="utf-8").splitlines():
        if m := re.search(r"f=\S+/site-packages/(\S+)", line):
            target = tmp_path / m.group(1)
        if target and "sed -i" in line:
            cmd = line.strip().removeprefix("&&").removesuffix("\\").strip()
            subprocess.run(["sh", "-c", cmd], env={"f": str(target)}, check=True)
    assert "_controller_queues.pop(index).close()" in (tmp_path / "nxbt" / "nxbt.py").read_text()
    return tmp_path


def test_recreate_does_not_leak_fds(tmp_path):
    pkg = _patched_nxbt(tmp_path)
    out = subprocess.run(
        [sys.executable, "-c", SCRIPT], cwd=pkg, capture_output=True, text=True, timeout=120,
        env={"PYTHONPATH": str(pkg), "PATH": "/usr/bin:/bin"},
    )
    assert out.returncode == 0, out.stderr
    base, after = map(int, out.stdout.split())
    assert after - base <= 2, f"재생성 20번 뒤 FD {base} → {after}"
