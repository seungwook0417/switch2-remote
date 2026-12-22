"""자리가 스위치에 다시 못 붙는 이유(응답 없음 · 거절 · 기타): 분류, 재시도 중 유지, 지우기, 로그 줄 수, 절전 추정."""
import asyncio
import io
import json
import types
import zipfile

import pytest

from test_slots import FakeNxbt, _pump_clock, _setup_env, server

SWITCH = "11:22:33:44:55:66"
SILENT = {"why": "silent", "errno": "EHOSTDOWN"}
REFUSED = {"why": "refused", "errno": "EBADE"}
KICKED = {"why": "kicked"}


@pytest.fixture
def seat(tmp_path, monkeypatch):
    """재접속 주소가 있는 자리 하나. run(steps) 는 가짜 시계로 pump 를 돌리며 steps 를 실행."""
    _setup_env(tmp_path)
    fake = FakeNxbt(["/org/bluez/hci0"])
    slot = server.init(nx_inst=fake)[0]
    slot.addrs = [SWITCH]
    clock, fake_time, advance, _ = _pump_clock(slot)
    monkeypatch.setattr(server, "time", fake_time)
    monkeypatch.setattr(server, "HZ", 200)
    slot.last_seen = clock[0]

    def run(steps):
        async def _run():
            task = asyncio.create_task(server.pump())
            try:
                await steps()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        asyncio.run(_run())

    def state(name, **more):  # nxbt 의 컨트롤러 프로세스가 자기 상태를 바꿈
        fake.state[slot.idx].update(state=name, **more)

    return types.SimpleNamespace(fake=fake, slot=slot, advance=advance, run=run, state=state)


def _shown():
    return json.loads(server.status_msg())["slots"][0]["fail"]


@pytest.mark.parametrize("names, why, errno", [
    (["EHOSTDOWN"], "silent", "EHOSTDOWN"),
    (["ETIMEDOUT"], "silent", "ETIMEDOUT"),
    (["ECONNREFUSED"], "refused", "ECONNREFUSED"),
    (["EACCES"], "refused", "EACCES"),
    (["EBADE"], "refused", "EBADE"),
    (["ECONNRESET"], "other", "ECONNRESET"),
    (["EHOSTUNREACH"], "other", "EHOSTUNREACH"),
    (["EHOSTDOWN", "EBADE"], "refused", "EBADE"),  # 주소가 여럿: 꺼 둔 스위치보다 답이 온 스위치의 이유
    (["EHOSTDOWN", "EIO"], "other", "EIO"),
])
def test_errno_is_sorted_into_reasons(seat, names, why, errno):
    seat.state("connecting", reconnect_errors=names)
    server.note_fail(seat.slot, "connecting")
    assert _shown() == {"why": why, "errno": errno}


@pytest.mark.parametrize("flaps, names, want", [
    (3, ["ECONNREFUSED"], KICKED),
    (3, ["EHOSTDOWN", "ECONNRESET"], KICKED),
    (3, ["EBADE"], REFUSED),  # 그사이 본체에서 등록을 지움
    (3, ["EHOSTDOWN"], SILENT),  # 그사이 절전
    (2, ["ECONNREFUSED"], {"why": "refused", "errno": "ECONNREFUSED"}),
])
def test_refusal_between_quick_disconnects_is_not_a_pairing_problem(seat, flaps, names, want):
    seat.slot.flaps = flaps
    seat.state("connecting", reconnect_errors=names)
    server.note_fail(seat.slot, "connecting")
    assert _shown() == want


@pytest.mark.parametrize("last, want", [
    ("ConnectionResetError: [Errno 104] Connection reset by peer", KICKED),
    ("TimeoutError: [Errno 110] Connection timed out", None),  # 전파가 약해 끊긴 것
])
def test_weak_signal_is_not_a_game_that_does_not_accept(seat, last, want):
    seat.slot.flaps = 3
    seat.state("crashed", errors=f"Traceback (most recent call last):\n{last}\n")
    server.note_fail(seat.slot, "crashed")
    assert seat.slot.fail == want


def test_reconnecting_by_hand_does_not_bring_the_pairing_hint_back(seat):
    """게임이 받지 않는 자리에서 지금 다시 연결을 눌러도 이유는 그대로. 새로 페어링하면 처음부터."""
    seat.slot.flaps = 9
    for pair, want in ((False, KICKED), (True, {"why": "refused", "errno": "ECONNREFUSED"})):
        server.recreate_slot(seat.slot, pair=pair, reason="manual")
        seat.state("connecting", reconnect_errors=["ECONNREFUSED"])
        server.note_fail(seat.slot, "connecting")
        assert _shown() == want
        assert seat.slot.flaps == (0 if pair else server.FLAP_FREE + 1), "다음 간격은 처음에 가깝게"


@pytest.mark.parametrize("by_hand", [False, True])
def test_only_disconnects_by_the_switch_count_as_quick(seat, capsys, by_hand):
    async def steps():
        for _ in range(server.FLAP_FREE + 1):
            seat.state("connected")
            await seat.advance(1)
            if by_hand:  # 서버가 끊음
                server.recreate_slot(seat.slot, pair=False, reason="manual")
                seat.state("reconnecting")
            else:
                seat.state("crashed", errors="ConnectionResetError: [Errno 104]")
            await seat.advance(0)
        assert seat.slot.flaps == (0 if by_hand else server.FLAP_FREE + 1)

    seat.run(steps)
    assert capsys.readouterr().out.count("붙자마자 끊기는 일이 이어짐") == (not by_hand), "자리가 하나여도 로그에 남음"


def test_reason_stays_through_retries_and_is_logged_only_when_it_changes(seat, capsys):
    """자는 동안 재시도를 되풀이해도 웹에 알리는 이유는 그대로이고 로그는 한 줄. 이유가 바뀌면 한 줄 더, 연결되면 지움."""
    during = []
    create = seat.fake.create_controller

    def _create(*a, **kw):
        during.append(_shown())  # 자리를 다시 만드는 중 (상태 initializing)
        idx = create(*a, **kw)
        seat.fake.state[idx]["state"] = "reconnecting"
        return idx

    seat.fake.create_controller = _create

    async def fail(names):
        seat.state("connecting", reconnect_errors=names)
        await seat.advance(0)

    async def steps():
        seat.state("reconnecting")
        await seat.advance(0)
        assert _shown() is None, "첫 시도의 결과가 나오기 전에는 이유를 모름"
        await fail(["EHOSTDOWN"])
        for _ in range(12):
            await seat.advance(server.RETRY_MAX_SEC + 1)
            assert _shown() == SILENT, "다시 시도하는 중(reconnecting)"
            await fail(["EHOSTDOWN"])
            assert _shown() == SILENT
        assert during == [SILENT] * 12
        await seat.advance(server.RETRY_MAX_SEC + 1)
        await fail(["EBADE"])
        assert _shown() == REFUSED
        seat.state("connected")
        await seat.advance(0)
        assert _shown() is None and seat.slot.fail is None

    seat.run(steps)
    lines = [line for line in capsys.readouterr().out.splitlines() if "재연결 실패" in line]
    assert lines == ["slot 0 (hci0) 재연결 실패: 스위치 응답 없음, 절전·꺼짐 (EHOSTDOWN)",
                     "slot 0 (hci0) 재연결 실패: 스위치가 연결을 거절함, 페어링 문제 (EBADE)"]


def test_pairing_again_clears_the_reason(seat):
    seat.slot.fail = dict(REFUSED)
    server.recreate_slot(seat.slot, reason="retry")
    assert seat.slot.fail == REFUSED, "재시도는 이유를 지우지 않음"
    server.request_pair(0)
    seat.state("connecting")
    server.note_fail(seat.slot, "connecting")
    assert _shown() is None


def test_refused_switch_is_not_counted_as_asleep(seat):
    seat.state("connecting")
    for fail, asleep in ((None, True), (SILENT, True), ({"why": "other", "errno": "EIO"}, True), (REFUSED, False), (KICKED, False)):
        seat.slot.fail = fail
        assert server.wake_status()["asleep"] is asleep, fail


@pytest.mark.parametrize("last, one_line", [
    ("ConnectionResetError: [Errno 104] Connection reset by peer", True),
    ("TimeoutError: [Errno 110] Connection timed out", True),
    ("OSError: [Errno 107] Transport endpoint is not connected", True),
    ("KeyError: 'direct_input'", False),
])
def test_disconnect_by_the_switch_is_one_log_line(seat, capsys, last, one_line):
    """스위치가 절전에 들어가며 끊은 것은 한 줄로, 그 밖의 예외는 트레이스백 전체. 어느 쪽이든 자리는 곧바로 다시 만듦."""
    trace = f'Traceback (most recent call last):\n  File "server.py", line 125, in mainloop\n{last}\n'

    async def steps():
        await seat.advance(0)  # 붙어 있다가
        seat.state("crashed", errors=trace)
        await seat.advance(0)
        assert len(seat.fake.created) == 2

    seat.run(steps)
    out = capsys.readouterr().out
    assert last in out and ("Traceback" in out) is not one_line
    assert f"재생성({'link-lost' if one_line else 'crashed'})" in out


def test_diagnostics_carry_the_reason_without_an_address(seat, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ENCODER_STATE_FILE", tmp_path / "encoder_state")
    seat.state("connecting", reconnect_errors=["EHOSTDOWN"], last_connection=SWITCH)
    server.note_fail(seat.slot, "connecting")
    want = [{"state": "connecting", "mode": "pro", "pairing": False, "fail": SILENT}]
    rep = server.diag_report(None, now=1000.0)
    assert rep["slots"] == want and SWITCH not in json.dumps(rep)
    with zipfile.ZipFile(io.BytesIO(server.bundle_zip(None))) as z:  # 로그 묶음
        assert json.loads(z.read("diag.json"))["slots"] == want
