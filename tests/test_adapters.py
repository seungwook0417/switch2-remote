"""어댑터가 여러 개일 때: hci 번호가 바뀌어도 같은 자리, 빠졌다 돌아오기, 깨우기 어댑터 고르기, 빠른 재연결 횟수."""
import asyncio
import json
import random
import shutil
import subprocess
import threading
import time
import types

import pytest

from test_device_quality import _Sock
from test_slots import FakeNxbt, _pump_clock, _req, _setup_env, server

A, B, C, D, E = (f"AA:BB:CC:DD:EE:0{i}" for i in range(5))
SWITCH = "11:22:33:44:55:66"


@pytest.fixture
def host(tmp_path, monkeypatch):
    """plug(A, B): hci0 = A, hci1 = B 로 꽂힌 상태 (None 은 빈 번호). boot(): 그 상태로 서버를 시작."""
    _, sys_bt = _setup_env(tmp_path)
    monkeypatch.setattr(server.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=""))  # hciconfig 없는 환경
    fake = FakeNxbt()

    def plug(*macs):
        shutil.rmtree(sys_bt)
        sys_bt.mkdir()
        fake._adapters = []
        for i, mac in enumerate(macs):
            if mac:
                (sys_bt / f"hci{i}").mkdir()
                (sys_bt / f"hci{i}" / "address").write_text(mac.lower() + "\n")
                fake._adapters.append(f"/org/bluez/hci{i}")

    def create(controller_type, adapter_path=None, reconnect_address=None):  # 진짜 nxbt 처럼 없는 어댑터는 거절
        if adapter_path not in fake._adapters:
            raise ValueError("Specified adapter is unavailable")
        return FakeNxbt.create_controller(fake, controller_type, adapter_path, reconnect_address)

    fake.create_controller = create

    def boot(*macs):
        plug(*macs)
        server.init(nx_inst=fake)
        return seats()

    def seats():  # 자리 순서대로 (어댑터, hci, 종류). 빠진 자리는 hci 가 None
        return [(s.mac, None if s.failed else s.hci, s.mode) for s in server.slots]

    return types.SimpleNamespace(fake=fake, plug=plug, boot=boot, seats=seats)


def test_reboot_that_renumbers_adapters_keeps_seats_and_settings(host):
    host.boot(A, B, C, D)
    server.switch_mode("joycon_l", 0)
    server.switch_mode("joycon_r", 2)
    want = [(A, "hci3", "joycon_l"), (B, "hci0", "pro"), (C, "hci1", "joycon_r"), (D, "hci2", "pro")]
    assert host.boot(B, C, D, A) == want
    assert [s.pair for s in server.slots] == [True, False, True, False], "페어링 대기 표시도 어댑터를 따라감"


def test_missing_adapter_keeps_its_seat_and_the_numbers_behind_it(host):
    host.boot(A, B, C)
    server.switch_mode("joycon_l", 1)
    assert host.boot(A, C) == [(A, "hci0", "pro"), (B, None, "joycon_l"), (C, "hci1", "pro")]
    assert server.slot_state(server.slots[1]) == "crashed"
    # 재시작 없이 다시 꽂으면 (번호가 달라도) 그 자리로 돌아오고 다른 자리는 그대로
    idx = [s.idx for s in server.slots]
    host.plug(A, C, None, B)
    server.recreate_slot(server.slots[1], reason="retry")
    assert host.seats() == [(A, "hci0", "pro"), (B, "hci3", "joycon_l"), (C, "hci1", "pro")]
    assert [server.slots[0].idx, server.slots[2].idx] == [idx[0], idx[2]] and host.fake.removed[1:] == []
    # 맨 뒤 자리는 밀릴 자리가 없으므로 만들지 않되, 돌아오면 같은 자리와 설정
    server.switch_mode("joycon_r", 2)
    assert len(host.boot(B, A)) == 2
    assert host.boot(C, B, A) == [(A, "hci2", "pro"), (B, "hci1", "joycon_l"), (C, "hci0", "joycon_r")]


def test_new_adapter_goes_behind_and_replaces_only_when_needed(host, monkeypatch):
    host.boot(A, B)
    assert [s[0] for s in host.boot(C, A, B)] == [A, B, C], "처음 보는 어댑터는 번호가 앞이어도 뒤에"
    assert [s[0] for s in host.boot(A, C, D)] == [A, B, C, D], "빠진 B 의 자리를 차지하지 않음"
    assert [s[0] for s in host.boot(E, A, C, D)] == [A, E, C, D], "남은 자리가 없으면 빠진 어댑터의 자리를 물려받음"
    monkeypatch.setenv("SLOTS", "1")
    assert [s[0] for s in host.boot(None, E)] == [E], "SLOTS 를 줄이면 남은 어댑터가 1P 부터"
    monkeypatch.delenv("SLOTS")
    assert E not in [e.get("adapter") for e in server.cfg["slots"][1:]], "옮긴 어댑터의 옛 자리는 남지 않음"
    assert [s[0] for s in host.boot(E, C, D)] == [E, C, D]


def test_lowering_slots_after_removing_an_adapter_keeps_the_types(host, monkeypatch):
    """docs/usage.md 가 안내하는 절차: 어댑터를 아주 뺐으면 SLOTS 를 남은 수로 줄임. 앞자리로 옮겨도 종류와 페어링 대기는 어댑터를 따라감."""
    host.boot(A, B, C)
    server.switch_mode("joycon_r", 2)
    monkeypatch.setenv("SLOTS", "2")
    assert host.boot(None, B, C) == [(C, "hci2", "joycon_r"), (B, "hci1", "pro")]
    assert [s.pair for s in server.slots] == [True, False]


def test_single_adapter_and_old_settings_file(host):
    server.CFG.write_text(json.dumps({"mode": "joycon_l", "pair": True}))
    assert host.boot(A) == [(A, "hci0", "joycon_l")]
    assert host.boot(None, B) == [(B, "hci1", "joycon_l")], "하나뿐인 동글을 바꾸면 그대로 1P"
    # 주소가 없는 옛 여러 자리 설정: 번호 순서대로 물려받고, 그때부터 주소로 기억
    server.CFG.write_text(json.dumps({"slots": [{"mode": "joycon_l", "pair": False}, {"mode": "joycon_r", "pair": False}]}))
    assert host.boot(A, B) == [(A, "hci0", "joycon_l"), (B, "hci1", "joycon_r")]
    assert host.boot(B, A) == [(A, "hci1", "joycon_l"), (B, "hci0", "joycon_r")]
    assert server.normalize_cfg({"slots": [{"mode": "pro", "adapter": "x"}]}) == {"slots": [{"mode": "pro", "pair": False}]}


def test_adapter_addresses_stay_in_the_settings_file(host, capsys):
    host.boot(A, B, C)
    host.boot(A, C)
    out = capsys.readouterr().out + server.status_msg() + json.dumps(server.diag_report(None))
    assert not any(mac in out.upper() for mac in (A, B, C))


SCAN_PAIRING, SCAN_DEFAULT = ("18:512", "18:256"), ("18:4096", "18:2048")  # inquiry · page (창:간격)


@pytest.fixture
def radio(host, monkeypatch):
    """어댑터를 끄고 켠 것과 자리를 지우고 만든 것을 순서대로 기록. scan: 어댑터마다 지금 스캔 간격. fail: 실패할 전원 명령의 차례 (0 은 D-Bus 연결)."""
    r = types.SimpleNamespace(log=[], scan={}, fail=(), calls=0, buses=0)

    class BlueZ:
        def __init__(self, path):
            if 0 in r.fail:
                raise RuntimeError("org.freedesktop.DBus.Error.NoReply")
            r.buses += 1
            self.hci, self.bus = path.rsplit("/", 1)[-1], self

        def close(self):
            r.buses -= 1

        def set_powered(self, on):
            r.log.append(f"{self.hci} {'on' if on else 'off'}")
            r.scan[self.hci] = SCAN_DEFAULT  # 껐다 켜면 기본값으로 돌아감
            r.calls += 1
            if r.calls in r.fail:
                raise RuntimeError("org.bluez.Error.Failed")

    def take():
        out, r.log = r.log, []
        return out

    r.take, create, remove = take, host.fake.create_controller, host.fake.remove_controller
    monkeypatch.setattr(server.time, "sleep", lambda sec: r.log.append("wait"))
    monkeypatch.setattr(server.nxbt, "BlueZ", BlueZ)
    host.fake.create_controller = lambda *a, **kw: (r.log.append(kw["adapter_path"].rsplit("/", 1)[-1] + " create"), create(*a, **kw))[1]
    host.fake.remove_controller = lambda idx: (r.log.append("remove"), remove(idx))
    return r


def test_only_a_seat_waiting_for_pairing_restarts_its_adapter(host, radio):
    """실기에서 본 일: 어댑터가 스위치의 연결 요청을 모두 거절하는 상태로 남으면, 껐다 켜기 전에는 다시 페어링해도 붙지 않음."""
    waiting = lambda hci: [f"{hci} off", f"{hci} on", f"{hci} create"]
    host.boot(A, B)
    assert radio.take() == waiting("hci0") + waiting("hci1"), "서버 시작"
    server.request_pair(1)
    assert radio.take() == ["remove", *waiting("hci1")], "그 자리의 어댑터만, 이전 프로세스를 지운 뒤에"
    server.switch_mode("joycon_l", 0)
    assert radio.take() == ["remove", *waiting("hci0")], "종류 변경"
    host.plug(A, None, B)
    server.recreate_slot(server.slots[1], reason="adapter-gone")
    assert radio.take() == ["remove", *waiting("hci2")], "다시 꽂아 번호가 바뀐 어댑터"
    server.slots[1].addrs = [SWITCH]
    server.recreate_slot(server.slots[1], pair=False, reason="retry")
    assert radio.take() == ["remove", "hci2 create"], "재연결은 그대로"
    assert radio.buses == 0, "D-Bus 연결을 닫음"


def test_an_adapter_another_seat_uses_is_not_restarted(host, radio):
    """주소를 못 읽은 1P 의 어댑터는 번호로만 찾음: 모두 빠졌다 돌아오면서 2P 의 어댑터가 그 번호를 받은 경우."""
    host.boot("unreadable", B)
    first, second = server.slots
    host.plug()
    server.recreate_slot(first, reason="adapter-gone")
    host.plug(B)
    server.recreate_slot(second, reason="adapter-gone")
    radio.take()
    server.recreate_slot(first, reason="retry")
    assert radio.take() == ["hci0 create"], "게임 중인 2P 의 어댑터를 끄지 않음 (진짜 nxbt 는 이 생성을 거절)"


@pytest.mark.parametrize("fail, power, lines", [
    ({0}, [], 1),  # D-Bus 에 붙지 못함
    ({1}, ["off"], 1),
    ({2}, ["off", "on", "wait", "on"], 0),  # 켜기만 실패: 꺼진 채로 두지 않게 잠깐 뒤에 한 번 더
    ({2, 3}, ["off", "on", "wait", "on"], 1),
])
def test_pairing_goes_on_when_the_adapter_does_not_restart(host, radio, capsys, fail, power, lines):
    host.boot(A, B)
    radio.take(), capsys.readouterr()
    radio.fail, radio.calls = fail, 0
    server.request_pair(0)
    assert radio.take() == ["remove", *(p if p == "wait" else f"hci0 {p}" for p in power), "hci0 create"]
    assert server.slot_state(server.slots[0]) == "connected" and radio.buses == 0
    out = capsys.readouterr().out
    assert out.count("어댑터를 껐다 켜지 못함(hci0)") == lines and len(out.splitlines()) == lines + 1


def test_scan_interval_is_short_only_while_waiting_for_pairing(host, radio, monkeypatch):
    """기다리는 동안은 스위치의 호출을 더 자주 듣고, 붙은 뒤에는 남기지 않음 (게임 중에 전파 시간을 뺏음)."""
    sent, busy = [], []

    async def spawn(*cmd, **kw):
        sent.append(cmd[1])
        if cmd[2] == "inqparms" and not busy:
            radio.scan[cmd[1]] = cmd[3], cmd[cmd.index("pageparms") + 1]

        async def wait():
            return len(busy)

        async def communicate():
            return b"Class: 0x002508", None

        return types.SimpleNamespace(wait=wait, communicate=communicate)

    monkeypatch.setattr(server.asyncio, "create_subprocess_exec", spawn)
    monkeypatch.setattr(server.asyncio, "sleep", types.coroutine(lambda sec: (yield)))
    host.boot(A, B)
    first, second = server.slots
    second.addrs = [SWITCH]
    radio.scan["hci1"] = SCAN_PAIRING  # 2P 가 등록을 기다리던 중에 서버가 다시 시작해 남은 값
    guard = server.class_guard()

    def tick(state):  # 1P 가 이 상태일 때 class_guard 한 바퀴
        host.fake.state[first.idx]["state"] = state
        sent.clear()
        guard.send(None)
        return radio.scan["hci0"]

    assert tick("connecting") == SCAN_PAIRING
    assert radio.scan["hci1"] == SCAN_DEFAULT, "등록된 자리는 서버가 시작할 때 기본값으로"
    assert tick("connecting") == SCAN_PAIRING and "hci1" not in sent, "붙어 있는 자리에는 더 보내지 않음"
    server.request_pair(0)
    assert radio.scan["hci0"] == SCAN_DEFAULT and tick("connecting") == SCAN_PAIRING, "껐다 켜졌으므로 다시"
    busy.append("hciconfig 실패")
    assert tick("connected") == SCAN_PAIRING
    busy.clear()
    assert tick("connected") == SCAN_DEFAULT, "되돌리지 못했으면 다음 바퀴에 다시"
    server.request_pair(0)
    assert tick("connecting") == SCAN_PAIRING
    first.prev_addrs = [SWITCH]
    server.recreate_slot(first, pair=False, reason="pair-cancel")
    assert tick("connecting") == SCAN_DEFAULT, "페어링을 취소하고 재연결"
    guard.close()


def _run_pump(monkeypatch, steps):
    """가짜 시계로 pump 를 돌리며 steps(advance) 실행. advance 는 모든 자리의 재생성이 끝날 때까지 기다림."""
    clock, fake_time, advance_one, _ = _pump_clock(server.slots[0])
    monkeypatch.setattr(server, "time", fake_time)
    monkeypatch.setattr(server, "HZ", float("inf"))  # 실제로 기다리지 않음
    for s in server.slots:
        s.last_seen = clock[0]
        s.due = s.due and (clock[0], s.due[1])  # init() 은 진짜 시계로 기록함

    async def advance(sec):
        await advance_one(sec)
        while any(s.recreating for s in server.slots):
            time.sleep(0.0005)  # _pump_clock 의 설명 참고
            await asyncio.sleep(0)

    async def _run():
        task = asyncio.create_task(server.pump())
        try:
            await steps(advance)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(_run())


def test_unplugged_adapter_only_affects_its_seat(host, monkeypatch, capsys):
    host.boot(A, B)
    first, second = server.slots
    second.addrs = [SWITCH]
    keep = first.idx

    async def steps(advance):
        await advance(0)  # 붙어 있다가
        host.plug(A)
        host.fake.state[second.idx].update(state="crashed", errors="OSError: [Errno 19] No such device")
        await advance(0)
        await advance(1)
        assert second.gone and not server.wake_status()["asleep"], "빠진 어댑터를 절전으로 보지 않음"
        for _ in range(5):
            await advance(server.RETRY_SEC + 1)
        assert second.turns == 0, "빠져 있던 동안의 확인은 차례로 세지 않음"
        assert second.gone and second.retry_after <= server.RETRY_SEC * 2
        host.plug(A, None, B)
        await advance(server.RETRY_SEC * 2 + 1)
        assert (second.hci, second.gone, server.slot_state(second)) == ("hci2", False, "connected")
        assert first.idx == keep and server.slot_state(first) == "connected"

    _run_pump(monkeypatch, steps)
    out = capsys.readouterr().out
    assert out.count("어댑터가 빠짐") == 1 and "동안 연결 안 됨" not in out


def test_pairing_seat_starts_over_after_its_adapter_was_unplugged(host):
    """접속 대기 중인 nxbt 는 어댑터가 빠져도 상태가 그대로라 class_guard 가 알아챔."""
    host.boot(A, B)
    second = server.slots[1]
    host.fake.state[second.idx]["state"] = "connecting"
    host.plug(A)

    async def run():
        task = asyncio.create_task(server.class_guard())
        for _ in range(500):
            if second.gone:
                break
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
    assert second.gone and not server.slots[0].gone


@pytest.mark.parametrize("errno, quick", [("ECONNRESET", 3), ("ECONNABORTED", 3), ("EBADE", 3), ("EHOSTDOWN", 0)])
def test_quick_retries_are_limited_and_only_after_an_answer(host, monkeypatch, capsys, errno, quick):
    host.boot(A, B, C, D)
    running, most = 0, 0
    recreate = server.recreate_slot

    def fail(slot):
        host.fake.state[slot.idx].update(state="connecting", reconnect_errors=[errno])

    def _recreate(slot, **kw):
        nonlocal running, most
        running += 1
        most = max(most, running)
        try:
            return recreate(slot, **kw)
        finally:
            fail(slot)
            running -= 1

    monkeypatch.setattr(server, "recreate_slot", _recreate)
    for s in server.slots:
        s.addrs = [SWITCH]
        fail(s)

    async def steps(advance):
        made = len(host.fake.created)
        for _ in range(44):
            await advance(1)
        assert len(host.fake.created) - made == quick * 4, "자리마다 정한 횟수까지만"
        assert most <= 1, "한 번에 한 자리씩"
        for _ in range(20 + server.QUICK_RETRY_GAPS[-1] * 4):  # 다 쓴 뒤에는 평소 간격(45초)으로 한 번
            await advance(1)
        assert len(host.fake.created) - made == quick * 4 + 4
        # 연결됐다가 다시 끊기면 처음부터
        slot = server.slots[0]
        host.fake.state[slot.idx]["state"] = "connected"
        await advance(1)
        fail(slot)
        made = len(host.fake.created)
        await advance(server.QUICK_RETRY_GAPS[0] + 1)
        assert len(host.fake.created) - made == (1 if quick else 0)

    _run_pump(monkeypatch, steps)
    assert capsys.readouterr().out.count("재생성(quick-retry)") == quick * 4 + (1 if quick else 0)


class Switch:
    """붙은 순서대로 플레이어 번호를 주는 스위치. 재연결 하나에 1.5초, 답이 없으면 5초. 끊은 뒤 처음 거는 자리는 거절(실기에서 본 동작).
    깨어 있는 스위치를 부르던 호출을 서버가 끊으면 연결이 스위치 쪽에 남아, 그 어댑터의 다음 호출이 24초 동안 바로 실패함(실기에서 본 동작)."""

    def __init__(self, host, monkeypatch):
        self.host, self.players, self.calls, self.refuse, self.silent, self.overlap = host, [], {}, 1, set(), 0
        self.now, self.took, create, remove = 0.0, 1.5, host.fake.create_controller, host.fake.remove_controller
        self.path, self.stuck = {}, {}  # 컨트롤러 → 어댑터, 어댑터 → 이때까지 EALREADY

        def _create(*a, **kw):
            idx = create(*a, **kw)
            self.path[idx] = a[1] if len(a) > 1 else kw["adapter_path"]
            if a[2] if len(a) > 2 else kw.get("reconnect_address"):
                host.fake.state[idx]["state"] = "reconnecting"
                self.overlap = max(self.overlap, sum(i in host.fake.state for i in self.calls) + 1)
                self.calls[idx] = self.now
            else:
                host.fake.state[idx]["state"] = "connecting"
            return idx

        def _remove(idx):
            remove(idx)
            if self.calls.pop(idx, self.now) < self.now and not any(s.adapter_path == self.path[idx] and s.slot_id in self.silent for s in server.slots):
                self.stuck[self.path[idx]] = self.now + 24  # 막 만든 것은 아직 걸기 전이라 괜찮음

        host.fake.create_controller, host.fake.remove_controller = _create, _remove
        monkeypatch.setattr(server, "known_addresses", lambda hci, mac=None: [SWITCH])

    async def play(self, advance, sec):
        for _ in range(int(sec * 4)):
            await advance(0.25)
            self.now += 0.25
            for idx, at in list(self.calls.items()):
                seat = next((s.slot_id for s in server.slots if s.idx == idx), None)
                silent = seat in self.silent
                if seat is not None and self.now < self.stuck.get(self.path[idx], 0):
                    del self.calls[idx]
                    self.host.fake.state[idx].update(state="connecting", reconnect_errors=["EALREADY"])
                    continue
                if seat is None or self.now - at < (5 if silent else self.took):
                    continue
                del self.calls[idx]
                if silent or self.refuse:
                    self.refuse -= not silent
                    self.host.fake.state[idx].update(state="connecting", reconnect_errors=["EHOSTDOWN" if silent else "ECONNRESET"])
                else:
                    self.host.fake.state[idx]["state"] = "connected"
                    self.players.append(seat)


def test_seats_reconnect_in_order_after_restart_and_mass_disconnect(host, monkeypatch):
    switch = Switch(host, monkeypatch)
    host.boot(A, B, C, D)

    async def steps(advance):
        await switch.play(advance, 13)
        assert switch.players == [0, 1, 2, 3], "재시작: 거절당한 첫 자리가 다시 붙은 뒤에 다음 자리"
        # 스위치가 한꺼번에 끊음: 알아채는 순서가 뒤죽박죽이어도 낮은 자리부터
        switch.players, switch.refuse = [], 1
        for sid in (1, 2, 3, 0):
            host.fake.state[server.slots[sid].idx].update(state="crashed", errors="ConnectionResetError: [Errno 104]")
            await advance(0.05)
        await switch.play(advance, 13)
        assert switch.players == [0, 1, 2, 3] and switch.overlap == 1

    _run_pump(monkeypatch, steps)


def test_restart_over_a_stale_link_keeps_the_order(host, monkeypatch):
    """실기에서 본 일: 재시작 직후 1P 가 이전 프로세스의 링크로 바로 붙었다가 0.5초 뒤 끊김. 마지막에 붙은 순서가 1, 2, 3, 4."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)

    async def steps(advance):
        first = server.slots[0]
        switch.calls.clear()
        host.fake.state[first.idx]["state"] = "connected"
        for _ in range(5):
            await advance(0.1)
        host.fake.state[first.idx].update(state="crashed", errors="ConnectionResetError: [Errno 104]")
        await switch.play(advance, 16)
        assert switch.players == [0, 1, 2, 3]

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("before, after", [
    ("connected", {"state": "crashed", "errors": "ConnectionResetError: [Errno 104]"}),  # 이전 링크로 붙었다가 끊김
    ("reconnecting", {"state": "connecting", "reconnect_errors": ["ECONNRESET"]}),  # 거절당함
])
def test_change_in_the_middle_of_a_round_keeps_the_order(host, monkeypatch, before, after):
    """실기에서 본 일: pump 이 1P 를 처리하고 나서 같은 바퀴에서 2P 의 차례를 판단하기 전에 1P 의 상태가 바뀜."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)
    first, my_turn, changes = server.slots[0].idx, server.my_turn, [after]

    def _my_turn(slot, now):
        if changes:
            host.fake.state[first].update(changes.pop())
        return my_turn(slot, now)

    async def steps(advance):
        switch.calls.clear()
        host.fake.state[first]["state"] = before
        await advance(0.5)
        monkeypatch.setattr(server, "my_turn", _my_turn)
        await switch.play(advance, 16)
        assert not changes and switch.players == [0, 1, 2, 3]

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("missed, linked, order", [
    (0, True, [0, 1, 2, 3]),  # 재시작 직전까지 붙어 있던 링크가 남아 있음
    (0, False, [1, 2, 3, 0]),
    (1, False, [0, 1, 2, 3]),
    (3, False, [0, 1, 2, 3]),
])
def test_awake_switch_that_misses_one_call_after_a_restart(host, monkeypatch, missed, linked, order):
    """이전 링크가 남아 있었거나 다른 자리가 붙어 있으면 스위치는 깨어 있음: 첫 호출만 놓친 자리는 45초를 기다리지 않음. 그것을 바로 알면 순서도 그대로."""
    links = [SWITCH] * linked
    monkeypatch.setattr(server.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(stdout=links.pop() if cmd[0] == "hcitool" and links else ""))
    switch = Switch(host, monkeypatch)
    switch.refuse, switch.silent = 0, {missed}
    host.boot(A, B, C, D)

    async def steps(advance):
        while not server.slots[missed].fail:
            await switch.play(advance, 0.25)
        switch.silent = set()
        await switch.play(advance, 16)
        assert switch.players == order

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("kicked", [False, True])
def test_seat_that_never_answers_delays_the_others_by_one_call(host, monkeypatch, kicked):
    """kicked: 4P 는 붙자마자 끊기는 일이 이어져 뒤로 미뤄져 있음. 줄 선 자리가 아니므로 2P 의 빠른 재시도를 막지 않음."""
    switch = Switch(host, monkeypatch)
    switch.refuse, switch.silent = 0, {1}
    host.boot(A, B, C, D)

    def calls():
        return sum(c[2] == "/org/bluez/hci1" for c in host.fake.created)

    async def steps(advance):
        if kicked:
            server.slots[3].due = (server.time.monotonic() + server.RETRY_MAX_SEC, "link-lost")
        await switch.play(advance, 13)
        assert calls() == 2 and switch.players == [0]
        await switch.play(advance, 5)
        assert calls() == 2 and switch.players == ([0, 2] if kicked else [0, 2, 3]), "두 번 답이 없으면 뒤 자리가 먼저"
        await switch.play(advance, 45)
        assert calls() == 1 + len(server.QUICK_RETRY_GAPS), "빠른 재시도는 정한 횟수까지만"
        await switch.play(advance, 20)
        assert calls() == 2 + len(server.QUICK_RETRY_GAPS), "그 뒤에는 45초"

    _run_pump(monkeypatch, steps)


def test_restart_beside_a_sleeping_switch_keeps_the_long_waits(host, monkeypatch):
    switch = Switch(host, monkeypatch)
    switch.silent = {0, 1, 2, 3}
    host.boot(A, B, C, D)

    async def steps(advance):
        for sec, calls in ((44, 4), (86, 8), (30, 12)):  # 0초, 45초, 135초부터 자리마다 한 번씩
            await switch.play(advance, sec)
            assert len(host.fake.created) == calls

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("took, opened", [(11.5, (16, 32, 48)), (21.5, (16, 32, 48))])
def test_long_calls_do_not_pile_up(host, monkeypatch, took, opened):
    """답 없는 예전 스위치의 주소가 섞여 호출이 길 때: 앞 자리가 거는 동안 다음 자리를 만들면 nxbt 의 락을 기다리는 사이 재시도 시계가 끝나
    (45초, 웹을 열거나 버튼을 누르면 10초) 또 만들어지고 뒤로 밀림."""
    switch = Switch(host, monkeypatch)
    switch.refuse, switch.took = 0, took
    host.boot(A, B, C, D)

    async def steps(advance):
        for sec in range(1, 100):
            await switch.play(advance, 1)
            if sec in opened:
                for slot in server.slots:
                    server.retry_now(slot)
        assert switch.players == [0, 1, 2, 3] and switch.overlap == 1
        assert len(host.fake.created) == 4

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("adapters", [(A,), (A, B)])
def test_adapter_that_does_not_open_is_not_retried_without_a_pause(host, monkeypatch, capsys, adapters):
    """켜지지 않는 어댑터의 자리는 만들 때마다 곧바로 crashed: 붙은 적이 없으면 평소 간격(45초부터 두 배씩)으로만 다시 만듦."""
    create = host.fake.create_controller

    def _create(*a, **kw):
        idx = create(*a, **kw)
        if kw["adapter_path"] == "/org/bluez/hci0":
            host.fake.state[idx].update(state="crashed", errors="DBusException: org.bluez.Error.Failed")
        return idx

    host.fake.create_controller = _create
    host.boot(*adapters)

    async def steps(advance):
        for _ in range(600):
            await advance(1)
        assert sum(c[2] == "/org/bluez/hci0" for c in host.fake.created) == 4, "0초, 45초, 135초, 315초"
        assert [server.slot_state(s) for s in server.slots] == ["crashed", "connected"][:len(adapters)]

    _run_pump(monkeypatch, steps)
    assert capsys.readouterr().out.count("org.bluez.Error.Failed") == 4


@pytest.mark.parametrize("links, waited", [
    ([SWITCH] * 22 + [None], 2.2),  # 남은 링크를 커널이 끊을 때까지
    ([None], 0),
    ([E], 0),  # 같은 어댑터에 붙은 다른 기기
    ([SWITCH] * 99, 5),  # 끝내 남아 있어도 멈추지 않음
    ([OSError("hcitool 없음")], 0),
    ([subprocess.TimeoutExpired("hcitool", 5)], 0),
])
def test_reconnect_waits_until_the_old_link_is_gone(host, monkeypatch, links, waited):
    """실기에서 본 일: 연결된 자리를 다시 연결하면 남은 링크로 바로 붙어, 연결됨인데 스위치가 입력을 받지 않음."""
    host.boot(A, B)
    slot, clock, made = server.slots[1], [0.0], []
    slot.addrs = [SWITCH]
    create = host.fake.create_controller

    def _create(*a, **kw):
        made.append(clock[0])
        return create(*a, **kw)

    def _run(cmd, **kw):
        assert cmd == ["hcitool", "-i", "hci1", "con"] and host.fake.removed, "이전 컨트롤러를 먼저 제거"
        link = links.pop(0)
        if isinstance(link, Exception):
            raise link
        return types.SimpleNamespace(stdout="Connections:\n" + (f"\t< ACL {link} handle 11 state 1 lm MASTER \n" if link else ""))

    host.fake.create_controller = _create
    monkeypatch.setattr(server.subprocess, "run", _run)
    monkeypatch.setattr(server, "time", types.SimpleNamespace(
        monotonic=lambda: clock[0], sleep=lambda sec: clock.__setitem__(0, clock[0] + sec)))
    server.recreate_slot(slot, reason="manual")
    assert made == [pytest.approx(waited, abs=0.11)] and server.slot_state(slot) == "connected"
    assert slot.awake == (waited > 0), "링크가 남아 있었으면 스위치는 방금까지 깨어 있었음"
    server.request_pair(1)  # 페어링 대기는 스위치가 거는 것이라 확인하지 않음 (links 가 비어도 그대로)
    assert len(made) == 2 and clock[0] == pytest.approx(waited, abs=0.11)


def _drop(host, sids=range(4)):
    for sid in sids:
        host.fake.state[server.slots[sid].idx].update(state="crashed", errors="ConnectionResetError: [Errno 104]")


@pytest.mark.parametrize("refuse", [0, 1])
def test_first_seat_keeps_its_turn_when_an_awake_switch_misses_one_call(host, monkeypatch, refuse):
    """실기에서 본 일: 넷을 한꺼번에 끊은 직후 1P 의 첫 시도만 EHOSTDOWN. 첫 시도는 거절하고 그다음을 놓쳐도 같음."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)

    async def steps(advance):
        await switch.play(advance, 12)
        switch.players, switch.refuse = [], refuse
        _drop(host)
        while switch.refuse:
            await switch.play(advance, 0.25)
        switch.silent = {0}
        while (server.slots[0].fail or {}).get("errno") != "EHOSTDOWN":
            await switch.play(advance, 0.25)
        switch.silent = set()
        await switch.play(advance, 13)
        assert switch.players == [0, 1, 2, 3]

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("retrying, by_hand, flaps, dropped, first", [
    (3, False, 0, [0, 1], [0, 1, 3]),  # 4P 가 먼저 붙으면 번호가 뒤바뀜
    (3, True, 0, [0, 1], [0, 1, 3]),  # 4P 에서 지금 다시 연결을 누름
    (0, False, 9, [2], [2]),  # 게임이 받지 않는 자리는 앞 번호여도 기다려 주지 않음
])
def test_seat_about_to_retry_does_not_hold_the_others(host, monkeypatch, retrying, by_hand, flaps, dropped, first):
    """거절당해 몇 초 뒤 다시 걸 자리가 있을 때 다른 자리가 끊기면 곧바로 다시 붙음."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)

    async def steps(advance):
        await switch.play(advance, 12)
        switch.players, switch.refuse = [], 1
        if by_hand:
            server.recreate_slot(server.slots[retrying], pair=False, reason="manual")
        else:
            _drop(host, [retrying])
        while switch.refuse:
            await switch.play(advance, 0.25)
        server.slots[retrying].flaps = flaps
        _drop(host, dropped)
        await switch.play(advance, 2.25)  # 모으는 0.3초 + 호출 1.5초
        assert switch.players == first[:1]
        await switch.play(advance, 11)
        assert switch.players[:len(first)] == first and all(s.was_connected for s in server.slots)

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("seed", range(5))
def test_only_one_seat_calls_at_a_time(host, monkeypatch, seed):
    """답 없음 · 거절 · 끊김이 뒤섞여도 두 자리가 함께 부르지 않고(붙는 순서가 운에 맡겨짐), 스위치가 제대로 답하면 모두 붙음."""
    rnd = random.Random(seed)
    switch = Switch(host, monkeypatch)
    host.boot(A, B, C, D)

    async def steps(advance):
        for _ in range(60):
            switch.silent, switch.refuse = {sid for sid in range(4) if rnd.random() < 0.4}, rnd.randrange(2)
            _drop(host, [s.slot_id for s in server.slots if s.was_connected and rnd.random() < 0.2])
            await switch.play(advance, rnd.randint(1, 9))
        assert switch.overlap == 1
        switch.silent, switch.refuse = set(), 0
        await switch.play(advance, server.RETRY_MAX_SEC + 30)
        assert all(s.was_connected for s in server.slots)

    _run_pump(monkeypatch, steps)


def test_sleeping_switch_gets_one_extra_call_per_seat(host, monkeypatch):
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)

    async def steps(advance):
        await switch.play(advance, 12)
        assert switch.players == [0, 1, 2, 3]
        switch.silent = {0, 1, 2, 3}
        made = len(host.fake.created)
        _drop(host)
        await switch.play(advance, 44)
        assert len(host.fake.created) - made == 8, "끊긴 뒤 첫 시도와 한 번 더"
        await switch.play(advance, 45)
        assert len(host.fake.created) - made == 12, "그 뒤 45초 재시도에는 붙지 않음"

    _run_pump(monkeypatch, steps)


def test_seat_dropped_right_after_connecting_backs_off(host, monkeypatch):
    """조이콘만 받는 화면 등: 스위치가 받자마자 끊는 자리는 점점 드물게 다시 걸고, 그동안 다른 자리를 막지 않음."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B)
    first, second = server.slots

    def drop(slot):
        host.fake.state[slot.idx].update(state="crashed", errors="ConnectionResetError: [Errno 104]")

    async def steps(advance):
        await switch.play(advance, 5)
        gaps = []
        for _ in range(5):  # 붙은 지 2초 만에 끊김
            drop(first)
            before = len(switch.players)
            for i in range(200):
                await switch.play(advance, 0.5)
                if len(switch.players) > before:
                    break
            gaps.append(i / 2)
            await switch.play(advance, 2)
        assert max(gaps[:2]) < 4 and 14 < gaps[2] < 20 and 29 < gaps[3] < 35 and 59 < gaps[4] < 65
        drop(first)
        await advance(0)
        drop(second)
        before = len(switch.players)
        await switch.play(advance, 4)
        assert switch.players[before:] == [1], "기다리는 앞 자리는 차례를 막지 않음"
        await switch.play(advance, server.RETRY_NOW_GAP_SEC)
        assert server.retry_now(first), "웹을 열거나 깨우면 기다리지 않음"
        await switch.play(advance, 3)
        assert switch.players[-1] == 0
        await switch.play(advance, server.STABLE_SEC)
        drop(first)
        await advance(0)
        assert first.flaps == 0, "오래 붙어 있었으면 처음부터"

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("how, least, most", [("page", 0, 5), ("button", 0, 5), ("press", 0, 5), (None, server.RETRY_MAX_SEC - 1, server.RETRY_MAX_SEC + 5)])
def test_seat_the_game_does_not_use_says_so_and_comes_back(host, monkeypatch, how, least, most):
    """실기에서 본 일: 2인 게임 30분 동안 3P·4P 는 붙은 지 0.5초 만에 끊기거나 거절당함. 페어링 문제로 보이지 않아야 하고,
    게임이 끝나면 페이지를 새로 열거나 지금 다시 연결을 누르거나 그 자리의 컨트롤러 버튼을 누르는 즉시, 아무것도 안 하면 최대 5분 뒤 다시 붙음."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)
    monkeypatch.setattr(server.web, "WebSocketResponse", _Sock)
    third, extra = server.slots[2], server.slots[2:]

    async def steps(advance):
        page = asyncio.create_task(server.ws_handler(_req()))  # 게임 내내 열어 둔 페이지
        await switch.play(advance, 12)
        assert switch.players == [0, 1, 2, 3]
        start, dropped = switch.now, []
        while switch.now - start < 1800 or third not in dropped:
            assert switch.now - start < 2400, "3P 를 부르지 않음"
            dropped = [s for s in extra if s.was_connected]
            for slot in dropped:
                host.fake.state[slot.idx].update(state="crashed", errors="ConnectionResetError: [Errno 104]")
                switch.refuse = 1  # 끊긴 뒤의 첫 시도는 거절
            await switch.play(advance, 0.5)
            if all(s.flaps > server.FLAP_FREE for s in extra):
                shown = json.loads(server.status_msg())
                assert all(s["state"] == "connected" or s["fail"] == {"why": "kicked"} for s in shown["slots"][2:])
                assert not shown["wake"]["asleep"], "깨어 있는 스위치"
        switch.refuse = 0
        start = switch.now
        await switch.play(advance, server.RETRY_NOW_GAP_SEC)
        if how == "page":
            page.cancel()
            page = asyncio.create_task(server.ws_handler(_req()))
        elif how == "button":
            _Sock.last.inbox.put_nowait({"reconnect": True, "s": 2})
        elif how == "press":
            _Sock.last.inbox.put_nowait({"b": ["A"], "l": [0, 0], "r": [0, 0], "s": 2})
        if how:
            start = switch.now
        while server.slot_state(third) != "connected" and switch.now - start < 1000:
            await switch.play(advance, 0.5)
        assert least <= switch.now - start <= most
        await switch.play(advance, server.STABLE_SEC)
        assert json.loads(server.status_msg())["slots"][2]["fail"] is None and third.fail is None
        page.cancel()
        await asyncio.gather(page, return_exceptions=True)

    _run_pump(monkeypatch, steps)


def test_button_on_a_waiting_seat_calls_once(host, monkeypatch):
    """스위치가 자는 동안의 입력: 버튼을 새로 누를 때마다 한 번 걺. 스틱 · 누르고 있는 버튼 · 앞 시도에서 10초 안 · 등록 대기는 아님."""
    switch = Switch(host, monkeypatch)
    switch.silent = {0, 1}
    host.boot(A, B)
    first, second = server.slots

    async def steps(advance):
        def send(sid, *buttons, x=0):
            server.apply_client_input(7, {"b": list(buttons), "l": [x, 0], "r": [0, 0], "s": sid})

        async def calls(sec, *buttons, x=0):
            """2P 에 sec 초 동안 같은 입력을 거듭 보냄 (페이지와 브리지가 하는 대로) → 그동안 2P 가 건 횟수."""
            before = len(host.fake.created)
            for _ in range(sec * 4):
                send(1, *buttons, x=x)
                await switch.play(advance, 0.25)
            return sum(c[2] == "/org/bluez/hci1" for c in host.fake.created[before:])

        assert await calls(12) == 1
        assert await calls(5, x=1) == 0
        assert await calls(20, "A") == 1
        assert await calls(1) == 0
        assert await calls(9, "A") == 1
        assert await calls(1) == await calls(2, "B") == 0, "거는 중이거나 막 끝났으면 다음에 누를 때"
        assert await calls(1) == 0 and await calls(1, "B") == 1
        assert await calls(20) == 0
        for sid in (1, 0):
            send(sid, "X")
            await switch.play(advance, 0.25)
        await switch.play(advance, 8)
        assert [c[2] for c in host.fake.created[-2:]] == ["/org/bluez/hci0", "/org/bluez/hci1"], "2P 가 먼저 눌러도 1P 부터"
        await asyncio.to_thread(server.request_pair, 1)
        assert await calls(12) == await calls(2, "A") == 0
        host.fake.state[first.idx]["state"] = "connected"
        monkeypatch.setattr(server, "retry_now", None)  # 연결된 자리에서는 부르지도 않음
        send(0, "A")

    _run_pump(monkeypatch, steps)


def test_button_carried_past_a_lost_seat_does_not_call_it(host, monkeypatch):
    """버튼을 누른 채 자리를 옮기며 끊긴 자리를 지나감: 들고 온 버튼(held)은 새로 누른 것이 아님. 패드가 둘이면 서버는 구별할 수 없으므로 보낸 쪽이 알림.
    held 를 모르는 예전 페이지(client 8)는 전처럼 부름."""
    host.boot(A, B)
    host.fake.state[server.slots[1].idx]["state"] = "connecting"
    called = []
    monkeypatch.setattr(server, "retry_now", lambda slot, now: called.append(slot.slot_id))

    def send(now, sid, *buttons, client=7, **more):
        server.apply_client_input(client, {"b": list(buttons), "l": [0, 0], "r": [0, 0], "s": sid, **more}, now=now)
        return len(called)

    assert send(0.0, 0, "A") == send(0.1, 1, "A", held=True) == send(0.2, 1, "A", held=True) == 0, "지나가기만 함"
    assert send(0.3, 1, "A", "X") == 1, "든 채로 거기서 새로 누름"
    assert send(0.4, 1, "A") == send(0.5, 1) == 1 and send(0.6, 1, "A") == 2, "놓았다가 다시 누름"
    assert send(0.6, 1) == 2
    for i in range(5):  # 다른 패드가 같은 버튼을 1P 에서 연타하고 있어도 빠짐없이
        send(1 + i / 5, 0, *["A"] * (i % 2))
        assert send(1.05 + i / 5, 1, "A") == 3 + i
        send(1.1 + i / 5, 1)
    assert send(3.0, 0, "B", client=8) == 7 and send(3.1, 1, "B", client=8) == 8
    assert send(4.0, 1, "A", held=True) == 8 and send(4.1, 1, "A") == 9, "떼는 패킷이 유실된 채 다시 누름, 같은 자리의 다른 패드가 같은 버튼을 누름"


@pytest.mark.parametrize("calling", [False, True])
def test_reconnecting_all_seats_by_hand_keeps_the_order(host, monkeypatch, calling):
    """첫 화면의 "끊긴 자리 4개 다시 연결": 명령 넷이 한꺼번에 오고 스위치가 첫 호출을 거절해도 1P 부터 하나씩 부름.
    calling: 2P 가 자는 스위치를 부르는 중에 누르고 1초 뒤 스위치가 켜짐. 그 호출을 두면 1P 와 함께 걸어 2P 가 먼저 붙음."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)
    monkeypatch.setattr(server.web, "WebSocketResponse", _Sock)

    async def steps(advance):
        page = asyncio.create_task(server.ws_handler(_req()))
        await switch.play(advance, 12)
        switch.silent = {0, 1, 2, 3}  # 스위치가 잠듦
        _drop(host)
        await switch.play(advance, 120)
        busy = [server.slots[1]] if calling else []  # 나머지는 다음 시도를 기다리는 때
        while [s for s in server.slots if server.slot_state(s) != "connecting"] != busy:
            await switch.play(advance, 0.25)
        switch.refuse, switch.players, switch.overlap = int(not calling), [], 0
        for sid in range(4):
            _Sock.last.inbox.put_nowait({"reconnect": True, "s": sid})
        await switch.play(advance, 1 if calling else 0)
        switch.silent = set()
        await switch.play(advance, 20)
        assert switch.players == [0, 1, 2, 3] and switch.overlap == 1
        page.cancel()
        await asyncio.gather(page, return_exceptions=True)

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("command", [None, "pair", "mode", "linked"])
def test_reconnecting_all_while_a_seat_is_being_made_again(host, monkeypatch, command):
    """2P 를 다시 만드는 몇 초 사이에 "모두 다시 연결": 2P 도 줄을 서서 1P 부터 붙음.
    command: 2P 는 페어링 · 종류 변경 중인데 페이지가 아직 모르고 함께 보냄. 등록이 풀리지 않게 그대로 둠.
    linked: 2P 는 만들자마자 붙음. 붙어 있는 자리를 끊으면 등록 화면을 띄운 스위치가 오류로 멈출 수 있으므로 그대로 둠."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C)
    monkeypatch.setattr(server.web, "WebSocketResponse", _Sock)
    second, made, create, linking = server.slots[1], threading.Event(), host.fake.create_controller, []

    def _create(*a, **kw):
        made.wait(5)
        idx = create(*a, **kw)
        if linking:
            linking.pop()
            del switch.calls[idx]
            host.fake.state[idx]["state"] = "connected"
        return idx

    async def steps(advance):
        page = asyncio.create_task(server.ws_handler(_req()))
        made.set()
        await switch.play(advance, 9)
        switch.players, switch.silent = [], {0, 1, 2}  # 스위치가 잠듦
        _drop(host, range(3))
        await switch.play(advance, 44)
        switch.silent = set()
        made.clear()
        if command == "mode":
            server.schedule_recreate(second, server.switch_mode, "joycon_l", 1)
        elif command == "pair":
            server.schedule_recreate(second, server.request_pair, 1)
        else:
            linking.extend([1] * (command == "linked"))
            server.schedule_recreate(second, server.recreate_slot, second, reason="retry")
        for sid in range(3):
            _Sock.last.inbox.put_nowait({"reconnect": True, "s": sid})
        while not _Sock.last.inbox.empty():
            await asyncio.sleep(0)
        made.set()
        await switch.play(advance, 9)
        assert switch.players == ([0, 2] if command else [0, 1, 2]) and switch.overlap == 1
        if command == "linked":
            assert server.slot_state(second) == "connected"
        else:
            _Sock.last.inbox.put_nowait({"reconnect": True, "s": 1})
            await switch.play(advance, 3)
        assert (second.pair, second.mode) == (command in ("pair", "mode"), "joycon_l" if command == "mode" else "pro")
        page.cancel()
        await asyncio.gather(page, return_exceptions=True)

    host.fake.create_controller = _create
    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("command", ["pair", "mode"])
def test_reconnecting_a_seat_whose_registration_could_not_start(host, monkeypatch, command):
    """페어링 · 종류 변경 중에 컨트롤러를 만들지 못함: 화면에는 "취소" 대신 "다시 연결"이 보이고, 누르면 등록을 그만두고 전처럼 다시 연결."""
    monkeypatch.setattr(server, "known_addresses", lambda hci, mac=None: [SWITCH])
    monkeypatch.setattr(server.web, "WebSocketResponse", _Sock)
    host.boot(A, B)
    second = server.slots[1]

    async def run():
        page = asyncio.create_task(server.ws_handler(_req()))
        host.fake.fail_create = True
        await asyncio.to_thread(*(server.request_pair, 1) if command == "pair" else (server.switch_mode, "joycon_l", 1))
        host.fake.fail_create = False
        assert second.pair and json.loads(server.status_msg())["slots"][1]["pairing"] is False
        _Sock.last.inbox.put_nowait({"reconnect": True, "s": 1})
        for _ in range(500):
            await asyncio.sleep(0.002)
            if not second.failed and not second.recreating:
                break
        page.cancel()
        await asyncio.gather(page, return_exceptions=True)

    asyncio.run(run())
    assert host.fake.created[-1][2:] == ("/org/bluez/hci1", [SWITCH]) and not second.pair and not second.failed


@pytest.mark.parametrize("pressed, mode, pair", [
    (["joycon_l", "joycon_l", "joycon_l", None], "joycon_l", False),  # 같은 명령을 여러 번 눌러도 한 번만 (None: 지금 다시 연결)
    (["joycon_l", "joycon_r", "joycon_l"], "joycon_l", True),  # 마지막에 고른 종류로 끝남
])
def test_user_commands_during_a_reconnect_are_kept(host, monkeypatch, pressed, mode, pair):
    host.boot(A, B)
    slot, gate = server.slots[1], threading.Event()
    create = host.fake.create_controller

    def _create(*a, **kw):
        gate.wait(5)
        return create(*a, **kw)

    host.fake.create_controller = _create

    async def run():
        server.schedule_recreate(slot, server.recreate_slot, slot, reason="retry")
        for new in pressed:
            if new:
                server.schedule_recreate(slot, server.switch_mode, new, 1)
            else:
                server.schedule_recreate(slot, server.recreate_slot, slot, pair=False, reason="manual")
        made = len(host.fake.created)
        gate.set()
        while slot.recreating:
            await asyncio.sleep(0.002)
        assert len(host.fake.created) - made == 3

    asyncio.run(run())
    assert (slot.mode, slot.pair, slot.queued) == (mode, pair, [])


def test_player_number_the_switch_gave_is_reported_once_it_settles(host):
    """붙는 도중 스치는 번호는 알리지 않고, 모르거나 끊겨 있으면 항목 자체가 없음."""
    host.boot(A, B, C)
    state = [host.fake.state[s.idx] for s in server.slots]
    shown = lambda now: [s.get("player", "없음") for s in json.loads(server.status_msg(now=now))["slots"]]
    assert shown(0) == shown(9) == ["없음"] * 3
    state[0]["player"], state[2]["player"] = 1, 2
    assert shown(10) == ["없음"] * 3
    state[2]["player"] = 4
    assert shown(11) == ["없음"] * 3 and shown(12) == [1, "없음", "없음"] and shown(13) == [1, "없음", 4]
    state[2]["state"] = "crashed"
    assert shown(14) == [1, "없음", "없음"]
    state[2]["state"] = "connected"
    assert shown(15) == [1, "없음", "없음"] and shown(17) == [1, "없음", 4]


def test_silent_or_missing_seat_does_not_block_the_others(host, monkeypatch):
    switch = Switch(host, monkeypatch)
    host.boot(A, B, C, D)
    host.boot(B, C, D)  # 1P 의 어댑터가 빠져 있음
    switch.silent, switch.refuse = {1}, 0

    async def steps(advance):
        await switch.play(advance, 12)
        assert switch.players == [2, 3]
        assert server.slots[0].gone and server.slot_state(server.slots[1]) == "connecting"

    _run_pump(monkeypatch, steps)


@pytest.fixture
def asleep(host, monkeypatch):
    """1P · 2P 가 등록된 스위치가 자고 있고, 깨우기도 등록돼 있음."""
    switch = Switch(host, monkeypatch)
    switch.refuse, switch.silent = 0, {0, 1}
    monkeypatch.setattr(server, "wake_hci", lambda: "hci0")
    monkeypatch.setattr(server, "send_wake", lambda *a: None)
    monkeypatch.setattr(server, "_wake_at", float("-inf"))
    host.boot(A, B)
    server.cfg["wake"] = {"addr": SWITCH, "data": "00"}
    return switch


def test_wake_during_a_call_starts_over_from_the_first_seat(asleep, monkeypatch):
    """2P 가 자는 스위치를 부르는 중에 깨우기를 누름: 그 호출을 두면 1P 와 함께 걸고, 깨어난 스위치에 2P 가 먼저 붙음."""
    async def steps(advance):
        await asleep.play(advance, 7)
        assert server.slot_state(server.slots[1]) == "reconnecting"
        assert await server.wake_switch() == "sent"
        await asleep.play(advance, 1)
        asleep.silent = set()
        await asleep.play(advance, 8)
        assert asleep.players == [0, 1] and asleep.overlap == 1

    _run_pump(monkeypatch, steps)


def test_after_wake_the_first_seat_connects_first(host, asleep, monkeypatch):
    """깨우는 동안 첫 시도는 답이 없음: 그 사이 뒤 자리가 먼저 붙지 않게 기다리되, 1P 가 끝내 답이 없으면 넘어감."""
    switch = asleep

    async def steps(advance):
        for never in (False, True):
            switch.players, switch.silent = [], {0, 1}
            for s in server.slots:
                host.fake.state.get(s.idx, {}).update(state="connecting")
            await switch.play(advance, 11)
            assert await server.wake_switch() == "sent"
            await switch.play(advance, 6)
            switch.silent = {0} if never else set()
            await switch.play(advance, 24)
            assert switch.players == ([1] if never else [0, 1])

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("by_hand", [False, True])
@pytest.mark.parametrize("macs, doing", [
    ([A, B, C, D], "calling"),
    ([A, B, C, D], "making"),  # 다 만들면 부르기 시작함
    ([A], "calling"),
    ([A], "waiting"),
])
def test_wake_right_after_sleep_does_not_cut_an_answered_call(host, monkeypatch, macs, doing, by_hand):
    """실기에서 본 일: 재운 지 20초 안에 깨우자 신호를 다 보낸 뒤 3P 의 호출을 끊는 순간 스위치가 막 답해, 3P 가 EALREADY 로 7번 실패하고 4P 가 3번이 됨.
    스위치가 자는 동안 끊고, 신호를 보내는 동안은 버튼이나 "다시 연결"(by_hand)을 눌러도 걸지 않음."""
    switch = Switch(host, monkeypatch)
    switch.refuse, everyone = 0, set(range(len(macs)))
    host.boot(*macs)
    slot, awake, made, create = server.slots[len(macs) // 2], threading.Event(), threading.Event(), host.fake.create_controller
    monkeypatch.setattr(server, "wake_hci", lambda: "hci0")
    monkeypatch.setattr(server, "send_wake", lambda *a: awake.wait(5))
    monkeypatch.setattr(server, "_wake_at", float("-inf"))
    monkeypatch.setattr(server.web, "WebSocketResponse", _Sock)
    server.cfg["wake"] = {"addr": SWITCH, "data": "00"}

    def _create(*a, **kw):
        made.wait(5)
        return create(*a, **kw)

    async def steps(advance):
        page = asyncio.create_task(server.ws_handler(_req()))
        made.set()
        await switch.play(advance, 12)
        assert switch.players == sorted(everyone)
        switch.players, switch.silent = [], set(everyone)
        _drop(host, everyone)
        await switch.play(advance, 20 if doing == "calling" else 44)
        while doing == "calling" and server.slot_state(slot) != "reconnecting":
            await switch.play(advance, 0.25)
        if doing == "making":
            made.clear()
            server.schedule_recreate(slot, server.recreate_slot, slot, reason="retry")
        waking = asyncio.create_task(server.wake_switch())
        await asyncio.sleep(0)
        made.set()
        await switch.play(advance, 1)
        server.apply_client_input(7, {"b": ["A"], "l": [0, 0], "r": [0, 0]})
        if by_hand:
            _Sock.last.inbox.put_nowait({"reconnect": True, "s": 0})
        await switch.play(advance, 1)
        assert not switch.calls, "신호를 보내는 동안에는 아무도 걸지 않음"
        switch.silent = set()
        awake.set()
        assert await waking == "sent"
        await switch.play(advance, 13)
        assert switch.players == sorted(everyone) and not switch.stuck
        page.cancel()
        await asyncio.gather(page, return_exceptions=True)

    host.fake.create_controller = _create
    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("refuse, order", [
    (1, [0, 1, 2, 3]),
    (3, [0, 1, 2, 3]),
    (4, [1, 2, 3, 0]),  # 평소의 빠른 재시도만큼 해도 거절당하면 뒤 자리가 먼저
    (0, [1, 2, 3]),  # 거절이 아니라 답이 없음: 기다려 주지 않음
])
def test_refused_seat_keeps_its_turn_after_the_wake_hold(host, monkeypatch, refuse, order):
    """실기에서 본 일: 깨운 지 20초가 지나 넷이 한꺼번에 끊기고 1P 의 첫 시도가 거절당하자, 깨운 뒤의 재시도가 1P 를 줄 뒤로 보내 2P 가 먼저 붙음."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)

    async def steps(advance):
        await switch.play(advance, 12)
        for slot in server.slots:
            slot.wake_until = server.time.monotonic() + server.WAKE_RETRY_SEC - server.WAKE_HOLD_SEC
        switch.players, switch.refuse, switch.silent = [], refuse, set() if refuse else {0}
        _drop(host)
        await switch.play(advance, 24)
        assert switch.players == order

    _run_pump(monkeypatch, steps)


@pytest.mark.parametrize("macs, refuse, later", [([A], 2, []), ([A, B], 4, []), ([A], 22, [4, 5, 45])])
def test_refused_seat_is_called_every_3_seconds_for_a_minute_after_a_wake(host, asleep, monkeypatch, macs, refuse, later):
    """깨어나는 스위치가 1P 를 거듭 거절함: 1분은 3초마다 걸고, 그 뒤는 깨우기 전에 하던 간격(later)을 이어 감. 그동안 2P 가 먼저 붙지 않음."""
    host.boot(*macs)
    server.cfg["wake"] = {"addr": SWITCH, "data": "00"}

    async def steps(advance):
        await asleep.play(advance, 11)
        server.slots[0].quick = 1  # 깨우기 전에 빠른 재시도를 한 번 함
        assert await server.wake_switch() == "sent"
        asleep.silent, asleep.refuse, calls = set(), refuse, []
        while not asleep.players:
            made = len(host.fake.created)
            await asleep.play(advance, 0.25)
            calls += [asleep.now] * (len(host.fake.created) - made)
        gaps = [b - a for a, b in zip(calls, calls[1:])]
        assert len(gaps) == refuse and gaps[refuse - len(later):] == later
        assert set(gaps[:refuse - len(later)]) <= {3, 3.5}, "3.5: 자리가 여럿이면 함께 줄을 설 자리를 0.3초 기다림"
        await asleep.play(advance, 9)
        assert asleep.players == list(range(len(macs)))

    _run_pump(monkeypatch, steps)


def test_wake_uses_an_adapter_with_extended_advertising(host, monkeypatch):
    host.boot(A, B, C)
    # LE 기능 비트: 블루투스 4.0 동글 · 5.2 어댑터 (비트 12 = 확장 광고)
    old, new = ["01"] + ["00"] * 7, ["FF", "59", "01"] + ["00"] * 5
    feats, sent = {"hci0": old, "hci2": new}, []

    def _hci(hci, args):
        assert args == ["0x08", "0x0003"]
        if hci not in feats:
            raise OSError("no answer")
        return feats[hci]

    monkeypatch.setattr(server, "_hci", _hci)
    monkeypatch.setattr(server, "send_wake", lambda hci, addr, data: sent.append(hci))
    monkeypatch.setitem(server.cfg, "wake", {"addr": SWITCH, "data": "00"})
    monkeypatch.setattr(server, "_wake_at", float("-inf"))
    assert asyncio.run(server.wake_switch(now=100.0)) == "sent" and sent == ["hci2"]
    feats["hci2"] = old
    assert asyncio.run(server.wake_switch(now=200.0)) == "failed" and len(sent) == 1
    assert asyncio.run(server.register_wake()) == "failed" and not server.wake_status()["scan"]


def test_hci_answer_bytes(monkeypatch):
    out = "< HCI Command: ogf 0x08, ocf 0x0003, plen 0\n> HCI Event: 0x0e plen 12\n  02 03 20 00 FF 59 01 00 00 00 00 00 \n"
    monkeypatch.setattr(server.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=out))
    assert server._hci("hci0", ["0x08", "0x0003"]) == ["FF", "59", "01", "00", "00", "00", "00", "00"]


class _Hcitool:
    """hcitool cmd 와 그 어댑터: 명령마다 응답이 쌓이고, 찍는 것은 맨 앞 이벤트 하나. events 가 먼저 와 있으면 응답이 그만큼 밀림."""

    def __init__(self, monkeypatch, events=(), adv=None):
        self.events, self.adv, self.sent = list(events), adv, []  # adv: 광고 세트가 없음 None, 꺼짐 False, 켜짐 True
        monkeypatch.setattr(server.subprocess, "run", self.run)

    def run(self, cmd, **kw):
        ocf, params = cmd[5], cmd[6:]
        self.sent.append(ocf)
        if self.adv is None and ocf != "0x0036":
            status = "42"  # 없는 세트
        elif self.adv and ocf in ("0x0035", "0x0036", "0x003C"):
            status = "0C"  # 광고가 켜져 있으면 거절
        else:
            status = "00"
            self.adv = {"0x0036": False, "0x0039": params[0] == "01", "0x003C": None}.get(ocf, self.adv)
        self.events.append(f"0x0e plen 4\n  01 {ocf[4:]} 20 {status} \n")
        return types.SimpleNamespace(stdout=f"< HCI Command: ogf 0x08, ocf {ocf}, plen {len(params)}\n  {' '.join(params)} \n"
                                            f"> HCI Event: {self.events.pop(0)}")


@pytest.mark.parametrize("late", [1, 2, 3])
def test_wake_signal_goes_out_when_answers_come_late(monkeypatch, late):
    """신호 직전에 끊은 호출의 이벤트(Connection Complete)가 끼어듦. 실기에서는 둘 밀려 0x0036 에 01 39 20 42 가 찍힘."""
    tool, on_air = _Hcitool(monkeypatch, ["0x03 plen 11\n  02 00 00 66 55 44 33 22 11 01 00 \n"] * late), []
    monkeypatch.setattr(server.time, "sleep", lambda sec: on_air.append(tool.adv))
    server.send_wake("hci0", SWITCH, "00" * 24)
    assert on_air == [True] and tool.adv is None, "광고가 켜진 채로 기다리고, 끝나면 세트를 지움"


def test_hci_refusal_is_not_sent_again(monkeypatch):
    tool = _Hcitool(monkeypatch, adv=True)
    with pytest.raises(OSError, match="0x0036 .*01 36 20 0C"):
        server._hci("hci0", ["0x08", "0x0036", "01"])
    assert tool.sent == ["0x0036"]


def test_hci_gives_up_when_only_other_answers_come(monkeypatch):
    tool = _Hcitool(monkeypatch, ["0x0e plen 4\n  01 39 20 00 \n"] * 9)  # 다른 명령의 성공을 자기 것으로 믿지 않음
    with pytest.raises(OSError, match="0x0036 .*01 39 20 00"):
        server._hci("hci0", ["0x08", "0x0036", "01"])
    assert tool.sent == ["0x0036"] * 4
