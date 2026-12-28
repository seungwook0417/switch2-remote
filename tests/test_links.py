"""관전 · 자리별 링크: 역할마다 서버가 허용·거부하는 것(입력 · 설정 · /whep · /ice · /diag)과 링크 만들기·지우기."""
import asyncio
import json

import pytest

from test_slots import FakeNxbt, _req, _run_ws, _setup_env, server

PRESS = {"b": ["A"], "l": [0, 0], "r": [0, 0]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    _setup_env(tmp_path)
    fake = FakeNxbt(["/org/bluez/hci0", "/org/bluez/hci1"])
    server.init(nx_inst=fake)
    monkeypatch.setattr(server, "TOKEN", "s3cret")
    monkeypatch.setattr(server.web, "Response", lambda **kw: kw)
    watch, seat1 = server.add_link("watch"), server.add_link(1)
    return fake, watch["k"], seat1["k"]


def _status(sent):
    return [m for m in sent if "slots" in m][-1]


def test_links_need_admin_token_and_persist(env, monkeypatch):
    _, watch, seat1 = env
    assert len({watch, seat1}) == 2 and len(watch) >= 20
    assert server.load_links() == server.links == [{"k": watch, "role": "watch"}, {"k": seat1, "role": "seat", "slot": 1}]
    for bad in (2, -1, True, "seat", None):
        with pytest.raises(ValueError):
            server.add_link(bad)
    # 관리자만 목록을 받고 만들 수 있음
    st = _status(_run_ws([{"link_add": 0}], _req(k="s3cret")))
    assert st["role"] == "admin" and [ln.get("slot") for ln in st["links"]] == [None, 1, 0]
    for k in (watch, seat1):
        st = _status(_run_ws([{"link_add": "watch"}, {"link_del": watch}], _req(k=k)))
        assert "links" not in st and len(server.links) == 3
    assert _status(_run_ws([], _req(k=seat1)))["own"] == 1
    # TOKEN 이 없으면 모두 관리자이고 링크 기능은 꺼짐 (저장된 링크의 토큰도 뜻이 없음)
    monkeypatch.setattr(server, "TOKEN", "")
    st = _status(_run_ws([{"link_add": "watch"}], _req()))
    assert st["role"] == "admin" and "links" not in st and len(server.links) == 3
    assert server.auth(_req(k=watch)) == server.ADMIN


def test_watch_link_has_no_input_no_seat_no_settings(env, monkeypatch):
    fake, watch, seat1 = env
    nets = []
    monkeypatch.setattr(server, "parse_net", lambda data: nets.append(data) or (True, True))
    server.slots[0].addrs = ["AA:BB:CC:DD:EE:FF"]
    created = len(fake.created)
    sent = _run_ws([PRESS, {**PRESS, "s": 1}, {"m": [0, 0, 1, 0, 0, 0]}, {"seat": [0, 1]}, {"net": {"loss": 0.5, "rtt": 900}}, {"dc_offer": {"type": "offer", "sdp": "v=0"}},
                    {"quality": "720p30"}, {"lowlat": "off"}, {"autoq": "off"}, {"mode": "joycon_l"},
                    {"pair": True}, {"reconnect": True}, {"wake": True}, {"wake_reg": True}], _req(k=watch))
    st = _status(sent)
    assert st["role"] == "watch" and "own" not in st
    assert fake.sent == [] and not server.inputs and not server.imu_samples
    assert nets == []  # 관전의 네트워크 보고는 자동 화질에 안 들어감 (자리 링크는 들어감)
    _run_ws([{"net": {"loss": 0.5, "rtt": 900}}], _req(k=seat1))
    assert len(nets) == 1
    assert all(s["claimed"]["claimers"] == 0 and s["users"] == 0 for s in st["slots"])
    assert (st["quality"], st["lowlat"], st["autoq"]) == ("1080p60", "on", "on")
    assert len(fake.created) == created and not server.slots[0].pair and server.slots[0].mode == "pro"
    assert {"dc_unavailable": True} in sent  # 입력 채널은 열어 주지 않음
    assert not any(isinstance(m.get("wake"), str) or "wake_reg" in m or "dc_answer" in m for m in sent)


def test_seat_link_plays_only_its_seat(env):
    fake, _, seat1 = env
    created = len(fake.created)
    sent = _run_ws([PRESS, {"seat": [0, 1]}, {"quality": "720p30"}, {"pair": True, "s": 1}, {"mode": "joycon_r", "s": 1}], _req(k=seat1))
    assert fake.sent == [] and not server.inputs  # s 없음 = 자리 0: 남의 자리
    assert _status(sent)["quality"] == "1080p60" and len(fake.created) == created
    claimed = [m["slots"] for m in sent if "slots" in m and m["slots"][1]["claimed"]["you"]]
    assert claimed and not claimed[-1][0]["claimed"]["you"]
    _run_ws([{**PRESS, "s": 1}], _req(k=seat1))
    assert {i for i, _ in fake.sent} == {server.slots[1].idx} and fake.sent[0][1]["A"] is True
    # 허용 목록: 모르는 키나 관리자 키가 하나라도 섞인 메시지는 통째로 버림 (입력 키가 같이 있어도)
    before = (len(fake.sent), len(fake.created), dict(server.inputs))
    sent = _run_ws([{"future_admin_key": True}, {**PRESS, "s": 1, "future_admin_key": 1}, {**PRESS, "s": 1, "quality": "720p30"},
                    {"seat": [1], "pair": True}, {"ping": 1, "lowlat": "off"}], _req(k=seat1))
    st = _status(sent)
    assert (len(fake.sent), len(fake.created), dict(server.inputs)) == before and not any("pong" in m for m in sent)
    assert (st["quality"], st["lowlat"]) == ("1080p60", "on") and not st["slots"][1]["claimed"]["you"]
    # 입력 스냅샷 키(b · l · r · m · shake · held · s · seq)와 ping 은 그대로 통과
    n = len(fake.sent)
    sent = _run_ws([{**PRESS, "s": 1, "seq": 5, "shake": False, "held": True, "m": [0, 0, 1, 0, 0, 0]}, {"ping": 7}], _req(k=seat1))
    assert len(fake.sent) > n and fake.sent[n][1]["A"] is True and {"pong": 7} in sent
    # DataChannel 로 온 입력도 같은 검사를 거침
    assert server.apply_client_input(9, {**PRESS, "s": 0}, who=("seat", 1, seat1)) is False
    assert server.apply_client_input(9, {**PRESS, "s": 1}, who=("seat", 1, seat1)) is True
    assert server.apply_client_input(9, {**PRESS, "s": 1}, who=("watch", None, "x")) is False
    assert server.apply_client_input(9, {**PRESS, "s": 1}, who=("seat", 1, "deleted-link-token")) is False


def test_seat_link_cannot_press_home_or_capture(env):
    """자리 링크의 입력에서 HOME · CAPTURE 만 빠지고(같이 누른 버튼은 그대로), 관리자는 그대로."""
    fake, _, seat1 = env
    both = {"b": ["A", "HOME", "CAPTURE"], "l": [0, 0], "r": [0, 0], "s": 1}
    _run_ws([both], _req(k=seat1))  # WebSocket
    pkt = fake.sent[0][1]  # 그 뒤 패킷은 접속이 끊길 때의 중립 입력
    assert pkt["A"] is True and not pkt["HOME"] and not pkt["CAPTURE"]
    assert server.apply_client_input(9, {**both, "b": ["HOME"]}, who=("seat", 1, seat1)) is True  # DataChannel
    assert not any(b in inp["b"] for inp, _ in server.inputs.values() for b in server.ADMIN_BUTTONS)
    n = len(fake.sent)
    _run_ws([both], _req(k="s3cret"))
    pkt = fake.sent[n][1]
    assert pkt["A"] is True and pkt["HOME"] is True and pkt["CAPTURE"] is True


def test_whep_ice_for_any_link_diag_admin_only(env, monkeypatch):
    _, watch, seat1 = env
    deleted = []

    class _Resp:
        status, content_type, headers = 201, "application/sdp", {"Location": "/switch/whep/sess-1"}

        async def read(self):
            return b"v=0"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class _Sess:
        def post(self, *a, **kw):
            return _Resp()

        def delete(self, url):
            deleted.append(url)
            return _Resp()

    async def fake_fetch():
        return {}

    async def _body():
        return b"v=0"

    monkeypatch.setattr(server, "_get_whep_session", lambda: _Sess())
    monkeypatch.setattr(server, "fetch_mtx_path", fake_fetch)
    monkeypatch.setattr(server.web, "json_response", lambda data, **kw: {"status": 200}, raising=False)

    def req(k):
        r = _req(k=k)
        r.read = _body
        return r

    for k, diag in ((watch, 403), (seat1, 403), ("s3cret", 200), ("wrong", 401)):
        ok = 401 if k == "wrong" else 201
        assert asyncio.run(server.whep(req(k)))["status"] == ok
        assert asyncio.run(server.ice(req(k)))["status"] == (401 if k == "wrong" else 200)
        assert asyncio.run(server.diag(req(k))).get("status", 200) == diag
    assert server.link_whep == {watch: ["http://127.0.0.1:8889/switch/whep/sess-1"], seat1: ["http://127.0.0.1:8889/switch/whep/sess-1"]}

    # 링크를 지우면: 그 링크의 영상 세션을 끊고, 토큰은 더는 통하지 않음
    asyncio.run(server.del_link(watch))
    assert deleted == ["http://127.0.0.1:8889/switch/whep/sess-1"] and watch not in server.link_whep
    # 한 링크로 영상을 계속 새로 열면 오래된 세션부터 끊음 (기억 못 하는 세션이 남지 않게)
    del deleted[:]
    for _ in range(server.MAX_LINK_VIDEO):
        asyncio.run(server.whep(req(seat1)))
    assert len(server.link_whep[seat1]) == server.MAX_LINK_VIDEO and len(deleted) == 1
    assert asyncio.run(server.whep(req(watch)))["status"] == 401
    assert _run_ws([PRESS], _req(k=watch)) == [{"denied": True}]
    assert server.load_links() == [{"k": seat1, "role": "seat", "slot": 1}]
    with pytest.raises(ValueError):
        asyncio.run(server.del_link(watch))


def test_deleting_a_link_drops_its_connections(env, monkeypatch):
    """붙어 있는 관전 접속은 denied 를 받고 닫힘. 다른 링크·관리자 접속은 그대로."""
    _, watch, seat1 = env
    got = {}

    class _WS:
        def __init__(self):
            self.closed, self.sent = False, []

        async def send_str(self, data):
            self.sent.append(json.loads(data))

        async def close(self, **kw):
            self.closed = True

    for cid, who in ((1, ("watch", None, watch)), (2, ("seat", 1, seat1)), (3, server.ADMIN)):
        got[cid] = _WS()
        server.clients[got[cid]] = cid
        server.client_auth[cid] = who
    try:
        asyncio.run(server.del_link(watch))
        assert got[1].closed and got[1].sent == [{"denied": True}]
        assert not got[2].closed and not got[3].closed and not got[2].sent

        async def slow_kick(urls):  # 영상 서버가 느려도 그 링크의 접속은 바로 끊김
            await asyncio.sleep(0.05)
            got["closed_before_kick_ended"] = got[2].closed

        monkeypatch.setattr(server, "_kick_whep", slow_kick)
        asyncio.run(server.del_link(seat1))
        assert got["closed_before_kick_ended"] is True

        async def rumble():  # 자리 링크에는 그 자리의 진동만 감 (관리자 · 관전은 모든 자리)
            server.clients[got[2]] = 2
            server.client_auth[2] = ("seat", 1, "k")
            for sock in got.values():
                sock.sent = []
            for slot in server.slots:
                server.dispatch_rumble(slot, [0.5, 0.5, 0.5, 0.5], force=True)
            await asyncio.sleep(0.01)
            return {cid: [m["s"] for m in got[cid].sent if "lh" in m] for cid in (2, 3)}

        got.pop("closed_before_kick_ended")
        assert asyncio.run(rumble()) == {2: [1], 3: [0, 1]}
    finally:
        server.clients.clear()
        server.client_auth.clear()


def test_moonlight_pairing_is_admin_only_and_goes_to_wolf(env, monkeypatch, tmp_path):
    """Moonlight 페어링: 관리자의 요청만 Wolf API 로 가고, Wolf 소켓이 있을 때만 화면에 보이게 알림."""
    _, watch, seat1 = env
    calls = []

    async def fake_wolf(path, body=None):
        calls.append((path, body))
        return {"success": True, "requests": [{"pair_secret": "AB12", "client_ip": "192.0.2.7"}],
                "clients": [{"client_id": "123", "settings": {}}], "sessions": [{"client_id": "123", "client_ip": "192.0.2.7"}]}

    monkeypatch.setattr(server, "wolf_api", fake_wolf)
    monkeypatch.setattr(server, "WOLF_SOCK", str(tmp_path / "wolf.sock"))
    assert "moonlight" not in _status(_run_ws([], _req(k="s3cret")))
    (tmp_path / "wolf.sock").touch()
    for k in (watch, seat1):  # 링크로 들어온 사람은 볼 수도 부를 수도 없음
        sent = _run_ws([{"ml": "list"}, {"ml": "pair", "secret": "AB12", "pin": "1234"}, {"ml": "unpair", "id": "123"}], _req(k=k))
        assert calls == [] and "moonlight" not in _status(sent) and not [m for m in sent if "ml" in m]

    sent = _run_ws([{"ml": "pair", "secret": "AB12", "pin": "1234"}, {"ml": "unpair", "id": "123"}], _req(k="s3cret"))
    assert _status(sent)["moonlight"] is True
    assert ("pair/client", {"pair_secret": "AB12", "pin": "1234"}) in calls and ("unpair/client", {"client_id": "123"}) in calls
    assert [m["ml"] for m in sent if "ml" in m][-1] == {
        "ok": True, "pending": [{"secret": "AB12", "ip": "192.0.2.7"}], "clients": [{"id": "123", "ip": "192.0.2.7"}]}

    calls.clear()  # 형식이 틀린 요청은 Wolf 로 가지 않음
    _run_ws([{"ml": "pair", "secret": "../x", "pin": "1234"}, {"ml": "pair", "secret": "AB12", "pin": "12a4"},
             {"ml": "pair", "secret": "AB12", "pin": 1234}, {"ml": "unpair", "id": "1/../2"}, {"ml": "apps/add"}], _req(k="s3cret"))
    assert calls == []


def test_moonlight_reply_survives_an_unexpected_wolf_answer(monkeypatch):
    """Wolf 가 다른 모양으로 답해도 예외로 끊지 않고 실패로 알림."""
    class Sock:
        closed, sent = False, None

        async def send_str(self, s):
            self.sent = json.loads(s)

    async def odd_wolf(path, body=None):
        return {"success": True, "requests": [{}], "clients": ["x"], "sessions": None}

    monkeypatch.setattr(server, "wolf_api", odd_wolf)
    sock = Sock()
    asyncio.run(server.moonlight_reply(sock, None))
    assert sock.sent == {"ml": {"ok": False, "pending": [], "clients": []}}


def test_link_expiry_refuses_and_disconnects(env, monkeypatch):
    """만료 전에는 통과, 만료 뒤에는 /ws·/whep·/ice 모두 거부, 붙어 있던 접속은 끊김. 만료 없는 옛 링크는 그대로."""
    _, watch, seat1 = env  # exp 없이 저장된 링크 = 만료 기능 이전의 링크
    now = [1_000_000.0]
    monkeypatch.setattr(server.time, "time", lambda: now[0])
    monkeypatch.setattr(server.web, "json_response", lambda data, **kw: {"status": 200}, raising=False)
    for bad in (60, True, "3600", 3600.5, -1):  # 정해진 값만: 기기가 보낸 임의의 시간은 받지 않음
        with pytest.raises(ValueError):
            server.add_link("watch", bad)
    st = _status(_run_ws([{"link_add": 1, "ttl": 3600}], _req(k="s3cret")))
    assert [ln.get("left") for ln in st["links"]] == [None, None, 3600]
    timed = server.links[-1]
    assert timed == {"k": timed["k"], "role": "seat", "slot": 1, "exp": 1_003_600}
    assert server.load_links() == server.links  # exp 는 저장되고, 없는 링크는 없는 채로 읽힘
    broken = server.LINKS_FILE.with_name("broken")  # 만료 값이 깨진 링크는 만료 없는 링크로 살아나지 않음
    broken.write_text(json.dumps([{"k": "x" * 20, "role": "watch", "exp": None}, {"k": "y" * 20, "role": "watch", "exp": "soon"}, {"k": "z" * 20, "role": "watch"}]))
    assert server.load_links(broken) == [{"k": "z" * 20, "role": "watch"}]

    class _WS:
        closed, sent = False, None

        async def send_str(self, data):
            self.sent = json.loads(data)

        async def close(self, **kw):
            self.closed = True

    sock = _WS()
    server.clients[sock] = 7
    server.client_auth[7] = ("seat", 1, timed["k"])
    kicked = []

    async def kick(urls):
        kicked.extend(urls)

    monkeypatch.setattr(server, "_kick_whep", kick)
    server.link_whep[timed["k"]] = ["http://mtx/sess-9"]
    try:
        now[0] += 3599
        asyncio.run(server.expire_links())
        assert server.auth(_req(k=timed["k"])) == ("seat", 1, timed["k"]) and not sock.closed
        assert server.apply_client_input(7, {**PRESS, "s": 1}, who=("seat", 1, timed["k"])) is True
        now[0] += 1  # 만료 시각: 정리 주기가 돌기 전에도 거부
        assert server.auth(_req(k=timed["k"])) is None
        assert server.apply_client_input(7, {**PRESS, "s": 1}, who=("seat", 1, timed["k"])) is False
        assert asyncio.run(server.whep(_req(k=timed["k"])))["status"] == 401
        assert asyncio.run(server.ice(_req(k=timed["k"])))["status"] == 401
        assert _run_ws([PRESS], _req(k=timed["k"])) == [{"denied": True}]
        asyncio.run(server.expire_links())
        assert sock.closed and sock.sent == {"denied": True} and kicked == ["http://mtx/sess-9"]
    finally:
        server.clients.clear()
        server.client_auth.clear()
        server.link_whep.clear()
    now[0] += 10 * 365 * 86400
    asyncio.run(server.expire_links())
    assert [ln["k"] for ln in server.links] == [watch, seat1] == [ln["k"] for ln in server.load_links()]
    assert server.auth(_req(k=watch)) == ("watch", None, watch)


def test_moonlight_remap_is_saved_by_admin_only_and_old_config_still_loads(env):
    """Moonlight 버튼 재지정: 관리자만 바꾸고, 설정 파일에 남고, 상태(브리지 · 설정 화면이 읽음)에 실림. 옛 설정 파일은 그대로 읽힘."""
    _, watch, seat1 = env
    old = {"slots": [{"mode": "pro", "pair": False}]}
    assert server.normalize_cfg(old) == old  # mlmap 이 없는 v0.6.1 파일
    swap = ["A", "B", "X", "Y", *server.ML_MAP[4:]]
    st = _status(_run_ws([{"mlmap": swap, "n": 1}], _req(k="s3cret")))
    assert st["mlmap"] == {"1": swap} and server.load_cfg()["mlmap"] == {"1": swap}
    assert server.load_cfg()["slots"] == server.cfg["slots"]
    for k in (watch, seat1):  # 링크는 못 바꾸고 표도 받지 않음
        st = _status(_run_ws([{"mlmap": None, "n": 1}], _req(k=k)))
        assert "mlmap" not in st and server.cfg["mlmap"] == {"1": swap}
    for bad in ({"mlmap": swap, "n": 4}, {"mlmap": swap, "n": True}, {"mlmap": swap}, {"mlmap": swap[:-1], "n": 0},
                {"mlmap": ["NOPE", *swap[1:]], "n": 0}, {"mlmap": "A", "n": 0},
                {"mlmap": ["A", "A", *swap[2:]], "n": 0}, {"mlmap": [None, *swap[1:]], "n": 0}, {"mlmap": None, "n": 9}):
        _run_ws([bad], _req(k="s3cret"))
        assert server.load_cfg()["mlmap"] == {"1": swap}
    # 손으로 고친 파일의 틀린 항목은 버리고 나머지는 살림
    assert server.normalize_cfg({**old, "mlmap": {"1": swap, "9": swap, "0": ["A"]}}) == {**old, "mlmap": {"1": swap}}
    assert server.normalize_cfg({**old, "mlmap": [swap]}) == old
    st = _status(_run_ws([{"mlmap": None, "n": 1}], _req(k="s3cret")))  # 기본값으로: 항목이 사라짐
    assert "mlmap" not in st and "mlmap" not in server.load_cfg()
