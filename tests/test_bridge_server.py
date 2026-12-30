"""moonlight-bridge 를 실제 server.py(가짜 nxbt, 자리 3개)에 실제 WebSocket 으로 붙여 봄: 패드는 가짜 evdev 장치.
aiohttp 가 없으면 건너뜀."""
import asyncio
import os
import signal
import subprocess
import sys

import pytest

if not hasattr(pytest.importorskip("aiohttp"), "__version__"):  # test_slots 가 끼운 가짜 aiohttp 는 서버를 못 띄움
    pytest.skip("aiohttp 없음", allow_module_level=True)
from test_moonlight_bridge import B, XBOX, XBOX_NAME, FakeDev  # noqa: E402
from test_web_multi import Server  # noqa: E402

A = 0x131


async def _until(cond, timeout=5.0):
    """cond(동기 함수, 서버를 물어볼 수 있음)가 참이 될 때까지 기다림."""
    end = asyncio.get_running_loop().time() + timeout
    while not await asyncio.to_thread(cond):
        assert asyncio.get_running_loop().time() < end, "기다리던 상태가 오지 않음"
        await asyncio.sleep(0.03)


def _bridge(srv, n, **kw):
    inputs = [(f"/dev/input/event{7 + i}", XBOX_NAME, "") for i in range(n)]
    devs = {p: (FakeDev(), XBOX, []) for p, _, _ in inputs}
    br = B.Bridge(B.nxbt_url({"HOST": "127.0.0.1", "PORT": str(srv.port), "TOKEN": "adm"}), lambda: list(inputs), lambda p: devs[p], **kw)
    return br, inputs, [devs[p][0] for p, _, _ in inputs]


def test_bridge_plays_three_seats_on_the_real_server(tmp_path):
    srv = Server(tmp_path)
    srv.start()

    async def run():
        br, inputs, devs = _bridge(srv, 3)
        task = asyncio.create_task(br.run())
        try:
            await _until(lambda: [p.seat for p in br.pads.values()] == [0, 1, 2])
            for i, dev in enumerate(devs):  # 패드마다 자기 자리만 누름
                dev.put((B.EV_KEY, A, 1))
                await _until(lambda: srv.pressed() == [j == i for j in range(3)])
                dev.put((B.EV_KEY, A, 0))
                await _until(lambda: not any(srv.pressed()))
            await asyncio.to_thread(srv.get, "__t/rumble?s=1")  # 진동은 그 자리의 패드만
            await _until(lambda: devs[1].calls)
            assert not devs[0].calls and not devs[2].calls

            devs[1].put((B.EV_KEY, A, 1))  # 누른 채 빠지면 눌림이 풀리고, 다시 붙으면(다른 경로) 같은 자리
            await _until(lambda: srv.pressed() == [False, True, False])
            devs[1].q.put_nowait(None)
            gone = inputs.pop(1)
            await _until(lambda: not any(srv.pressed()) and len(br.pads) == 2)
            back = FakeDev()
            br.open_dev = lambda p, old=br.open_dev: (back, XBOX, []) if p == "/dev/input/event30" else old(p)
            inputs.append(("/dev/input/event30", gone[1], ""))
            await _until(lambda: len(br.pads) == 3)
            back.put((B.EV_KEY, A, 1))
            await _until(lambda: srv.pressed() == [False, True, False])
            back.put((B.EV_KEY, A, 0))

            await asyncio.to_thread(srv.stop)  # nxbt 가 자리 하나로 다시 뜸: 1번 컨트롤러만 자리를 가짐
            await asyncio.to_thread(srv.start, 1)
            await _until(lambda: sorted((p.num, p.seat) for p in br.pads.values()) == [(0, 0), (1, None), (2, None)], timeout=10)
            devs[2].put((B.EV_KEY, A, 1))
            await asyncio.sleep(0.3)
            assert srv.pressed() == [False]
            devs[0].put((B.EV_KEY, A, 1))
            await _until(lambda: srv.pressed() == [True])
        finally:
            task.cancel()
            for p in list(br.pads):
                await br.detach(p)

    try:
        asyncio.run(run())
    finally:
        srv.stop()


def test_bridge_follows_the_turn_on_the_real_server(tmp_path):
    srv = Server(tmp_path)
    srv.start()

    async def run():
        br, _, (dev,) = _bridge(srv, 1)
        task = asyncio.create_task(br.run())
        try:
            await _until(lambda: [p.seat for p in br.pads.values()] == [0])
            br.owners = {0: 0, 2: 0}  # 1P 와 3P 에서 누른 적이 있음
            pad = next(iter(br.pads.values()))
            br.used_at.clear()
            await asyncio.to_thread(srv.rumble, [0, 1, 2])  # 모든 자리가 같이 울림: 안 넘어감
            assert pad.seat == 0
            await asyncio.sleep(B.TURN_QUIET_SEC + 0.1)
            br.used_at.clear()
            await asyncio.to_thread(srv.rumble, [2])  # 차례 진동: 넘어가고, 누르면 그 자리로 감
            await _until(lambda: pad.seat == 2)
            dev.put((B.EV_KEY, A, 1))
            await _until(lambda: srv.pressed() == [False, False, True])
        finally:
            task.cancel()
            for p in list(br.pads):
                await br.detach(p)

    try:
        asyncio.run(run())
    finally:
        srv.stop()


def test_bridge_ignores_the_rumble_of_a_seat_that_just_connected(tmp_path, monkeypatch):
    """자리가 스위치에 붙은 때는 서버가 1초마다 보내는 상태로 앎. nxbt 에 다시 붙어도 전부터 붙어 있던 자리는 새로 붙은 것이 아님."""
    monkeypatch.setattr(B, "RETRY_SEC", 0.1)
    monkeypatch.setattr(B, "TURN_JOIN_SEC", 60)  # 느린 PC 에서도 시험하는 동안 지나가 버리지 않게(5초는 test_moonlight_bridge 가 봄)
    srv = Server(tmp_path)
    srv.start()

    async def run():
        br, _, _ = _bridge(srv, 1)
        task = asyncio.create_task(br.run())

        async def seat_after_rumble(s):
            br.used_at.clear()
            await asyncio.to_thread(srv.rumble, [s])
            await asyncio.sleep(B.TURN_QUIET_SEC + 0.1)
            return pad.seat

        try:
            await _until(lambda: [p.seat for p in br.pads.values()] == [0])
            br.owners = {0: 0, 1: 0, 2: 0}  # 세 자리에서 모두 누른 적이 있음
            pad = next(iter(br.pads.values()))
            for v in ("connecting", "connected"):  # 3P 가 스위치에서 끊겼다 다시 붙음
                await asyncio.to_thread(srv.get, f"__t/state?s=2&v={v}")
                await _until(lambda: br.slots[2]["state"] == v)
            assert await seat_after_rumble(2) == 0
            await br.ws.close()  # nxbt 와 끊겼다 다시 붙음
            old = br.slots
            await _until(lambda: br.slots is not old)
            assert await seat_after_rumble(2) == 0, "3P 는 아직 막 붙은 자리"
            assert await seat_after_rumble(1) == 1, "2P 는 전부터 붙어 있던 자리"
            br.joined_at[2] -= B.TURN_JOIN_SEC  # 그만큼 시간이 지남
            assert await seat_after_rumble(2) == 2
        finally:
            task.cancel()
            for p in list(br.pads):
                await br.detach(p)

    try:
        asyncio.run(run())
    finally:
        srv.stop()


# bridge.py 를 컨테이너처럼 통째로 띄움. 장치만 가짜: A 를 계속 누르고 있는 패드 하나.
# 셋째 인자의 파일이 생기면, 패드 태스크의 sleep 이 깨어나는 바로 그 순간에 신호를 받음
HELD_PAD = """
import asyncio, glob, os, runpy, signal, sys, types
class Dev:
    def __init__(self, path): pass
    def capabilities(self, absinfo): return {}
    def active_keys(self): return [0x131]
    async def async_read_loop(self):
        await asyncio.Event().wait()
        yield
    def close(self): pass
def wake(handle, run=asyncio.Handle._run):
    task = getattr(handle._callback, "__self__", None)
    if isinstance(task, asyncio.Task) and task.get_coro().__name__ == "run_pad" and os.path.exists(sys.argv[3]):
        os.remove(sys.argv[3])
        os.kill(os.getpid(), signal.SIGTERM)
    run(handle)
asyncio.Handle._run = wake
sys.modules["evdev"] = types.SimpleNamespace(InputDevice=Dev)
glob.glob = lambda pattern: [sys.argv[2]]
runpy.run_path(sys.argv[1], run_name="__main__")
"""


@pytest.mark.skipif(os.name == "nt", reason="TERM 신호가 필요함 (CI 에서 실행)")
@pytest.mark.parametrize("waking", [False, True])
def test_bridge_stops_on_sigterm_and_lets_go_of_held_buttons(tmp_path, waking):
    """컨테이너의 1번 프로세스는 스스로 처리하지 않는 SIGTERM 을 무시해 강제 종료까지 10초를 끎: 신호에 죽는 것(-15)이 아니라 스스로 끝나야 함(0).
    waking: 패드 태스크가 깨어나는 순간에 신호가 와도 그 태스크가 멈춘 채 남지 않음."""
    srv = Server(tmp_path)
    srv.start()
    name = tmp_path / "event7" / "device" / "name"
    name.parent.mkdir(parents=True)
    name.write_text(XBOX_NAME)
    name.with_name("uniq").write_text("")
    now = tmp_path / "now"
    proc = subprocess.Popen([sys.executable, "-c", HELD_PAD, B.__file__, str(name), str(now)], stdout=subprocess.DEVNULL,
                            env={**os.environ, "HOST": "127.0.0.1", "PORT": str(srv.port), "TOKEN": "adm"})
    try:
        asyncio.run(_until(lambda: srv.pressed() == [True, False, False], timeout=10))
        if waking:
            now.touch()
        else:
            proc.send_signal(signal.SIGTERM)
        assert proc.wait(8) == 0
        asyncio.run(_until(lambda: not any(srv.pressed())))
    finally:
        proc.kill()
        srv.stop()
