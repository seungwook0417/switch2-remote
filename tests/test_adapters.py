"""어댑터가 여러 개일 때: hci 번호가 바뀌어도 같은 자리, 빠졌다 돌아오기, 깨우기 어댑터 고르기, 빠른 재연결 횟수."""
import asyncio
import json
import shutil
import threading
import types

import pytest

from test_slots import FakeNxbt, _pump_clock, _setup_env, server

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
    """붙은 순서대로 플레이어 번호를 주는 스위치. 재연결 하나에 1.5초, 답이 없으면 5초. 끊은 뒤 처음 거는 자리는 거절(실기에서 본 동작)."""

    def __init__(self, host, monkeypatch):
        self.host, self.players, self.calls, self.refuse, self.silent, self.overlap = host, [], {}, 1, set(), 0
        self.now, create = 0.0, host.fake.create_controller

        def _create(*a, **kw):
            idx = create(*a, **kw)
            if a[2] if len(a) > 2 else kw.get("reconnect_address"):
                host.fake.state[idx]["state"] = "reconnecting"
                self.overlap = max(self.overlap, sum(i in host.fake.state for i in self.calls) + 1)
                self.calls[idx] = self.now
            else:
                host.fake.state[idx]["state"] = "connecting"
            return idx

        host.fake.create_controller = _create
        monkeypatch.setattr(server, "known_addresses", lambda hci, mac=None: [SWITCH])

    async def play(self, advance, sec):
        for _ in range(int(sec * 4)):
            await advance(0.25)
            self.now += 0.25
            for idx, at in list(self.calls.items()):
                seat = next((s.slot_id for s in server.slots if s.idx == idx), None)
                silent = seat in self.silent
                if seat is None or self.now - at < (5 if silent else 1.5):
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


def _drop_all(host):
    for slot in server.slots:
        host.fake.state[slot.idx].update(state="crashed", errors="ConnectionResetError: [Errno 104]")


def test_first_seat_keeps_its_turn_when_an_awake_switch_misses_one_call(host, monkeypatch):
    """실기에서 본 일: 넷을 한꺼번에 끊은 직후 1P 의 첫 시도만 EHOSTDOWN."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    host.boot(A, B, C, D)

    async def steps(advance):
        await switch.play(advance, 12)
        switch.players, switch.silent = [], {0}
        first = server.slots[0].idx
        _drop_all(host)
        while server.slots[0].idx in (first, None) or server.slots[0].idx in switch.calls:
            await switch.play(advance, 0.25)
        await advance(0)
        assert server.slots[0].fail["errno"] == "EHOSTDOWN"
        switch.silent = set()
        await switch.play(advance, 13)
        assert switch.players == [0, 1, 2, 3]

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
        _drop_all(host)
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


def test_user_commands_during_a_reconnect_are_kept(host, monkeypatch):
    host.boot(A, B)
    slot, gate = server.slots[1], threading.Event()
    create = host.fake.create_controller

    def _create(*a, **kw):
        gate.wait(5)
        return create(*a, **kw)

    host.fake.create_controller = _create

    async def run():
        server.schedule_recreate(slot, server.recreate_slot, slot, reason="retry")
        for _ in range(3):  # 같은 명령을 여러 번 눌러도 한 번만
            server.schedule_recreate(slot, server.switch_mode, "joycon_l", 1)
        server.schedule_recreate(slot, server.recreate_slot, slot, pair=False, reason="manual")
        made = len(host.fake.created)
        gate.set()
        while slot.recreating:
            await asyncio.sleep(0.002)
        assert len(host.fake.created) - made == 3

    asyncio.run(run())
    assert (slot.mode, slot.pair, slot.queued) == ("joycon_l", False, [])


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


def test_after_wake_the_first_seat_connects_first(host, monkeypatch):
    """깨우는 동안 첫 시도는 답이 없음: 그 사이 뒤 자리가 먼저 붙지 않게 기다리되, 1P 가 끝내 답이 없으면 넘어감."""
    switch = Switch(host, monkeypatch)
    switch.refuse = 0
    monkeypatch.setattr(server, "wake_hci", lambda: "hci0")
    monkeypatch.setattr(server, "send_wake", lambda *a: None)
    monkeypatch.setattr(server, "_wake_at", float("-inf"))
    host.boot(A, B)
    server.cfg["wake"] = {"addr": SWITCH, "data": "00"}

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
