"""USB 자리(PICO_SERIAL): 프레임 바이트, 블루투스 자리와 섞었을 때의 서버 동작, 가짜 직렬 포트(pty)로 전송 · 재연결 · 중립 복귀."""
import asyncio
import json
import os
import re
import select
import sys
import time

import pytest

from test_slots import FakeNxbt, _req, _run_ws, _setup_env, server

pico_usb = server.pico_usb
PicoPads = pico_usb.PicoPads
linux = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="리눅스 전용 (termios, pty)")
PRESS = {"b": ["A"], "l": [0, 0], "r": [0, 0]}
REST = "0000000080808080"  # 중립 패드 하나
# 손으로 계산한 기준값: 1번 패드가 A(0x0004) + 위(0x4000), 왼쪽 스틱 오른쪽 위 끝, 오른쪽 스틱 왼쪽 아래 끝. CRC 는 앞 68바이트의 CRC-16/CCITT-FALSE
PRESSED_FRAME = bytes.fromhex("32530100" + "04400000ff0000ff" + REST * 7 + "f8e6" + "00" * 14)
NEUTRAL_FRAME = bytes.fromhex("32530100" + REST * 8 + "e759" + "00" * 14)


def _pads(frame):
    """프레임에서 패드별 8바이트(hex)."""
    return [frame[i:i + 8].hex() for i in range(4, 68, 8)]


# --- 프레임 ---

def test_frame_bytes():
    pressed = pico_usb.pad_bytes({"b": ["A", "DPAD_UP", "A"], "l": [100, 100], "r": [-100, -100]})
    assert pico_usb.frame([pressed] + [pico_usb.NEUTRAL] * 7) == PRESSED_FRAME
    assert pico_usb.frame([pico_usb.pad_bytes(None)] * 8) == NEUTRAL_FRAME


def test_buttons_and_sticks():
    """버튼 비트 순서와 스틱 방향은 s2pipe v0.1.6 펌웨어 기준: 가운데 128, 왼쪽 · 위가 0."""
    order = "Y B A X L R ZL ZR MINUS PLUS LS RS HOME CAPTURE DPAD_UP DPAD_DOWN DPAD_LEFT DPAD_RIGHT".split()
    assert set(order) == server.VALID_BUTTONS == set(pico_usb.BUTTON_BITS)
    for bit, name in enumerate(order):
        assert pico_usb.pad_bytes({**PRESS, "b": [name]}) == (1 << bit).to_bytes(4, "little") + b"\x80" * 4
    for stick, want in (([0, 0], [128, 128]), ([-100, 100], [0, 0]), ([100, -100], [255, 255]), ([50, 50], [191, 64])):
        assert list(pico_usb.pad_bytes({"b": [], "l": stick, "r": [0, 0]})[4:]) == want + [128, 128]
        assert list(pico_usb.pad_bytes({"b": [], "l": [0, 0], "r": stick})[4:]) == [128, 128] + want


def test_device_path_uses_the_mounted_host_dev(monkeypatch):
    """compose 가 호스트의 /dev 를 /host/dev 에 붙였으면 거기서 엶. 안 붙은 곳(직접 실행 등)에서는 그대로."""
    for name in ("compose.yml", "compose.image.yml"):
        assert "\n      - /dev:/host/dev:ro " in (server.WEB.parent.parent / name).read_text(encoding="utf-8")
    path = "/dev/serial/by-id/usb-x"
    monkeypatch.setattr(pico_usb.os.path, "isdir", lambda p: p == "/host/dev")
    assert pico_usb.host_path(path) == "/host/dev/serial/by-id/usb-x" and pico_usb.host_path("/tmp/x") == "/tmp/x"
    monkeypatch.setattr(pico_usb.os.path, "isdir", lambda p: False)
    assert pico_usb.host_path(path) == path


# --- 서버: 블루투스 자리와 섞기 (가짜 Pico) ---

class FakePico:
    def __init__(self, path):
        self.path, self.opened, self.calls = path, True, []

    def set(self, i, inp):
        self.calls.append((i, inp))

    def close(self):
        self.opened = False


@pytest.fixture
def env(tmp_path, monkeypatch):
    """init(어댑터 수, 환경 변수) → (가짜 nxbt, 자리 목록). 끝나면 서버 전역을 되돌림."""
    _setup_env(tmp_path)
    monkeypatch.setattr(pico_usb, "PicoPads", FakePico)
    monkeypatch.setattr(server, "slots", [])
    monkeypatch.setattr(server, "pico", None)

    def init(adapters=1, **envs):
        for k in ("SLOTS", "PICO_SERIAL", "PICO_SLOTS"):
            monkeypatch.delenv(k, raising=False)
        for k, v in envs.items():
            monkeypatch.setenv(k, v)
        fake = FakeNxbt([f"/org/bluez/hci{i}" for i in range(adapters)])
        return fake, server.init(nx_inst=fake)

    return init


def _slot_status():
    return json.loads(server.status_msg())["slots"]


def test_off_by_default(env):
    """PICO_SERIAL 이 없거나 비어 있으면 자리도 상태 보고도 예전 그대로이고 직렬 포트 코드는 시작하지 않음."""
    for envs in ({}, {"PICO_SERIAL": ""}, {"PICO_SERIAL": "", "PICO_SLOTS": "3"}):
        _, slots = env(2, **envs)
        assert server.pico is None and [(s.hci, s.mode) for s in slots] == [("hci0", "pro"), ("hci1", "pro")]
        assert _slot_status() == [{"state": "connected", "mode": "pro", "users": 0, "pairing": False,
                                   "claimed": {"claimers": 0, "you": False}}] * 2


def test_usb_seats_follow_bluetooth_seats(env):
    serial = {"PICO_SERIAL": "/dev/serial/by-id/usb-x"}
    _, slots = env(1, **serial, PICO_SLOTS="2")
    assert [(s.slot_id, s.hci, s.mode, s.usb_pad) for s in slots] == [(0, "hci0", "pro", None), (1, "usb", "usb", 0), (2, "usb", "usb", 1)]
    assert server.pico.path == serial["PICO_SERIAL"]
    first = server.pico
    for adapters, envs, want in (
        (1, {}, (1, 3)),  # 기본 3개: 2P~4P
        (2, {"SLOTS": "1", "PICO_SLOTS": "2"}, (1, 2)),  # SLOTS 는 블루투스 자리만 셈
        (4, {"PICO_SLOTS": "7"}, (4, 4)),  # 합쳐서 8개까지
        (1, {"PICO_SLOTS": "x"}, (1, 3)),
        (1, {"PICO_SLOTS": "0"}, (1, 1)),
    ):
        _, slots = env(adapters, **serial, **envs)
        usb = [s.usb_pad for s in slots if s.usb_pad is not None]
        assert (len(slots) - len(usb), len(usb)) == want and usb == list(range(want[1]))
    assert not first.opened, "다시 시작하면 앞의 포트를 닫음"


def test_usb_seat_status_never_says_connected(env):
    """펌웨어가 답을 보내지 않으므로 포트가 열렸는지만 알림. 진단 보고도 같음."""
    env(1, PICO_SERIAL="/dev/x", PICO_SLOTS="1")
    assert [(s["state"], s["mode"], s["pairing"]) for s in _slot_status()] == [("connected", "pro", False), ("open", "usb", False)]
    server.pico.opened = False
    assert server.diag_report({})["slots"] == [{"state": "connected", "mode": "pro", "pairing": False},
                                               {"state": "closed", "mode": "usb", "pairing": False}]
    assert server.wake_status()["asleep"] is False


def test_usb_seat_input_release_and_link_rights(env, monkeypatch):
    """입력은 그 자리의 패드로만 가고, 기기가 나가면 바로 중립. 자리 링크는 자기 자리에만, HOME · 캡처는 막힘."""
    fake, _ = env(1, PICO_SERIAL="/dev/x", PICO_SLOTS="2")
    pico = server.pico
    _run_ws([{**PRESS, "s": 2, "m": [0, 0, 1, 0, 0, 0], "shake": True}])
    assert pico.calls == [(1, PRESS), (1, None)] and fake.sent == []

    monkeypatch.setattr(server, "TOKEN", "s3cret")
    key = server.add_link(1)["k"]
    pico.calls.clear()
    _run_ws([{**PRESS, "s": 2}, {**PRESS, "b": ["HOME", "A", "CAPTURE"], "s": 1}], _req(k=key))
    assert pico.calls == [(0, PRESS), (0, None)]
    pico.calls.clear()
    _run_ws([{**PRESS, "s": 1}], _req(k=server.add_link("watch")["k"]))
    assert pico.calls == []


def test_bluetooth_only_actions_skip_usb_seats(env, monkeypatch):
    """페어링 · 취소 · 재연결 · 종류 변경 · 깨우기 재시도 · 어댑터 Class 설정은 USB 자리를 건드리지 않음."""
    fake, slots = env(1, PICO_SERIAL="/dev/x", PICO_SLOTS="1")
    usb = slots[1]
    _run_ws([{"pair": True, "s": 1}, {"pair": False, "s": 1}, {"reconnect": True, "s": 1}, {"mode": "joycon_l", "s": 1}])
    assert not server.retry_now(usb, force=True)
    assert len(fake.created) == 1 and not fake.removed and (usb.mode, usb.pair, usb.recreating, usb.failed) == ("usb", False, False, False)
    assert not server.CFG.exists()  # 설정 파일에도 적지 않음

    async def no_exec(*args, **kw):
        raise AssertionError(args)

    async def background():
        monkeypatch.setattr(asyncio, "create_subprocess_exec", no_exec)
        tasks = [asyncio.create_task(c()) for c in (server.pump, server.class_guard, server.rumble_watch)]
        await asyncio.sleep(0.1)
        assert not any(t.done() for t in tasks)
        for t in tasks:
            t.cancel()

    server.pico.calls.clear()
    asyncio.run(background())
    assert len(server.pico.calls) > 1 and set(map(str, server.pico.calls)) == {"(0, None)"}, "pump 가 유지 전송을 계속 부름"
    assert len(fake.created) == 1


def test_bluetooth_failure_keeps_usb_seats(env, monkeypatch):
    """블루투스 자리가 하나뿐이어도 USB 자리가 있으면 재생성 실패가 서버를 끝내지 않음: 그 자리만 나중에 다시 시도."""
    fake, slots = env(1, PICO_SERIAL="/dev/x", PICO_SLOTS="1")
    monkeypatch.setattr(server.os, "_exit", lambda code: pytest.fail("서버가 끝남"))
    fake.fail_create = True
    server.recreate_slot(slots[0], reason="retry")
    assert slots[0].failed and server.slot_state(slots[1]) == "open"


def test_server_stop_closes_the_port(env):
    env(1, PICO_SERIAL="/dev/x")
    asyncio.run(server.stop_pcs({}))
    assert not server.pico.opened


def test_image_contains_the_modules_server_imports():
    """server.py 옆에서 불러오는 모듈이 이미지에 빠지면 컨테이너가 뜨지 않음."""
    nxbt = server.WEB.parent
    copied = re.search(r"^COPY (.*server\.py) /app/$", (nxbt / "Dockerfile").read_text(encoding="utf-8"), re.M).group(1).split()
    imports = re.findall(r"^import (\w+)", (nxbt / "server.py").read_text(encoding="utf-8"), re.M)
    assert {f"{m}.py" for m in imports if (nxbt / f"{m}.py").exists()} == {"hd_rumble.py", "pico_usb.py"} <= set(copied)


# --- 가짜 직렬 포트 ---

class Port:
    """pty 한 쌍. 링크(장치 경로)를 서버가 열고, 시험은 반대쪽에서 프레임을 읽음."""

    def __init__(self, link):
        self.link = link
        self.fd, self.slave = os.openpty()
        link.symlink_to(os.ttyname(self.slave))
        self.buf = b""

    def frame(self, sec=5.0):
        """다음 프레임. sec 안에 안 오면 None."""
        end = time.monotonic() + sec
        while len(self.buf) < 84:
            if not select.select([self.fd], [], [], max(0, end - time.monotonic()))[0]:
                return None
            self.buf += os.read(self.fd, 4096)
        out, self.buf = self.buf[:84], self.buf[84:]
        return out

    def unplug(self):
        self.link.unlink()
        os.close(self.fd)
        os.close(self.slave)


@pytest.fixture
def port(tmp_path, monkeypatch):
    monkeypatch.setattr(pico_usb, "RETRY_SEC", 0.05)
    return Port(tmp_path / "usb-serial-number")


@pytest.fixture
def pads(port):
    p = PicoPads(str(port.link))
    yield p
    p.close()
    assert not p._thread.is_alive()


def _until(cond, sec=10.0):
    end = time.monotonic() + sec
    while not cond():
        assert time.monotonic() < end, "시간 초과"
        time.sleep(0.005)


@linux
def test_serial_sends_changes_and_keepalive(port, pads):
    """바뀌면 바로 보내고, 그대로여도 set 이 불리는 동안은 펌웨어의 0.25초 제한보다 자주 보냄. set 이 멈추면 보내지 않음."""
    pads.set(0, {"b": ["A", "DPAD_UP"], "l": [100, 100], "r": [-100, -100]})
    assert port.frame() == PRESSED_FRAME
    _until(lambda: pads.opened)
    pads.set(0, None)
    assert port.frame() == NEUTRAL_FRAME
    sent, start = 0, time.monotonic()
    while sent < 4:
        pads.set(1, None)  # 서버의 pump 처럼 같은 값을 계속 넣음
        sent += port.frame(0.008) == NEUTRAL_FRAME
        assert time.monotonic() - start < 10
    assert time.monotonic() - start >= 0.1, "유지 전송이 너무 잦음"
    while port.frame(0.2):  # 남은 프레임을 비움: 0.2초 동안 조용해야 끝남
        assert time.monotonic() - start < 10


@linux
def test_replug_reconnects_with_the_current_state(port, pads, tmp_path, capsys):
    """누른 채 뽑고, 뽑힌 동안 그 기기가 나가면 다시 꽂았을 때 중립으로 시작. 실패 기록은 이유마다 한 번, 장치 경로는 없이."""
    pads.set(0, PRESS)
    assert _pads(port.frame())[0] == "0400000080808080"
    _until(lambda: pads.opened)
    port.unplug()

    def unplugged():
        pads.set(0, PRESS)
        return not pads.opened

    _until(unplugged)
    time.sleep(0.3)  # 다시 열기를 여러 번 실패할 시간
    pads.set(0, None)
    pads.set(1, PRESS)
    new = Port(port.link)
    assert _pads(new.frame())[:2] == [REST, "0400000080808080"]
    _until(lambda: pads.opened)
    out = capsys.readouterr().out
    assert [line.split(":")[1].strip().split(" ")[2] for line in out.splitlines()] == ["열림", "끊김", "열기", "열림"], out
    assert "usb-serial-number" not in out


@linux
def test_device_that_is_not_a_serial_port():
    """PICO_SERIAL 을 잘못 적어도 직렬 스레드가 죽지 않고 이유를 남기며 다시 시도해야 함: termios.error 는 OSError 가 아님."""
    with pytest.raises(OSError, match="Inappropriate ioctl"):
        pico_usb.open_serial("/dev/null")


@linux
def test_blocked_port_never_blocks_the_input_loop(port, pads, monkeypatch):
    """아무도 읽지 않아 쓰기가 막혀도 set 은 바로 돌아오고, 시간 초과로 포트를 닫았다가 다시 엶."""
    monkeypatch.setattr(pico_usb, "WRITE_TIMEOUT_SEC", 1.0)
    pads.set(0, PRESS)
    _until(lambda: pads.opened)
    longest, n = 0.0, 0

    def blocked():
        nonlocal longest, n
        n += 1
        t = time.monotonic()
        pads.set(0, PRESS if n % 2 else None)
        longest = max(longest, time.monotonic() - t)
        return not pads.opened

    _until(blocked, 30)
    assert longest < 0.5

    def drained():
        pads.set(0, None)
        if select.select([port.fd], [], [], 0)[0]:
            os.read(port.fd, 65536)
        return pads.opened

    _until(drained)


@linux
def test_server_input_reaches_the_port_and_goes_neutral(port, env, monkeypatch):
    """pump 와 진짜 직렬 스레드까지: 2P 의 입력이 1번 패드로 나가고, 입력이 끊기면(STALE_SEC) 중립 프레임이 나감."""
    monkeypatch.setattr(pico_usb, "PicoPads", PicoPads)  # env 가 끼운 가짜 대신 진짜
    _, slots = env(1, PICO_SERIAL=str(port.link), PICO_SLOTS="2")

    def next_change(prev):
        end = time.monotonic() + 5
        while (cur := _pads(port.frame())) == prev:
            assert time.monotonic() < end, "패드가 바뀌지 않음"
        return cur

    async def play():
        pump = asyncio.create_task(server.pump())
        try:
            idle = _pads(await asyncio.to_thread(port.frame))
            t = time.monotonic()
            server.apply_client_input(7, {**PRESS, "s": 1})
            down = await asyncio.to_thread(next_change, idle)
            up = await asyncio.to_thread(next_change, down)
            return idle, down, up, time.monotonic() - t, server.slot_state(slots[1])
        finally:
            pump.cancel()

    try:
        idle, down, up, held, state = asyncio.run(play())
    finally:
        server.pico.close()
        server.inputs.clear()
    assert idle == up == [REST] * 8 and down == ["0400000080808080"] + [REST] * 7
    assert held >= server.STALE_SEC and state == "open"
