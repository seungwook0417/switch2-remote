"""기기별 자동 화질: 인코더가 모든 화질을 함께 내보낼 때(ladder)는 네트워크가 나쁜 기기만 낮아지고, 아닐 때는 예전처럼 서버 전체가 함께 움직임.
실제 ws_handler 에 가짜 WebSocket 을 붙이고 가짜 시계로 돌림(기다리지 않음)."""
import asyncio
import json
from pathlib import Path
import re
import time
import types

import pytest

from test_slots import FakeNxbt, _req, _setup_env, server

GOOD, LOSSY, FAR = (0.0, 30), (0.05, 30), (0.0, 200)  # (손실 비율, 왕복 시간 ms)
LADDER, SINGLE = "1080p60 nv12 on vaapi(iHD) ladder", "1080p60 nv12 on x264 single"
PHONE, LAPTOP, TV = "a" * 16, "b" * 16, "c" * 16
ROOT = Path(__file__).resolve().parent.parent


class _Sock:
    """ws_handler 가 쓰는 WebSocketResponse 흉내."""
    last = None

    def __init__(self, *a, **kw):
        self.closed, self.sent, self.inbox = False, [], asyncio.Queue()
        _Sock.last = self

    async def prepare(self, req):
        return self

    async def send_str(self, data):
        self.sent.append(json.loads(data))

    async def close(self, **kw):
        self.closed = True

    def __aiter__(self):
        return self

    async def __anext__(self):
        msg = await self.inbox.get()
        if msg is None:
            self.closed = True
            raise StopAsyncIteration
        return types.SimpleNamespace(type=server.aiohttp.WSMsgType.TEXT, data=json.dumps(msg))


class Browser:
    """기기 하나. dev 는 페이지가 /ws?d= 로 보내는 값(None: 그런 값이 없는 예전 페이지)."""

    def __init__(self, dev, k="s3cret"):
        self.dev, self.k = dev, k

    async def connect(self):
        """붙고 나서 처음 받은 상태를 돌려줌."""
        req = _req(k=self.k)
        if self.dev is not None:
            req.query["d"] = self.dev
        self.task = asyncio.create_task(server.ws_handler(req))
        await _settle()
        self.sock = _Sock.last
        self.id = self.sock.sent[0]["you"]
        return self.sock.sent[0]

    async def send(self, msg):
        self.sock.inbox.put_nowait(msg)
        await _settle()

    async def drop(self):
        await self.send(None)
        await self.task

    @property
    def now(self):
        return json.loads(server.status_msg(self.id))["qualityNow"]


async def _settle():
    for _ in range(6):
        await asyncio.sleep(0)


class Env:
    def __init__(self, tmp_path, watch):
        self.state_file, self.watch, self.clock = tmp_path / "encoder_state", watch, 1000.0

    def encoder(self, state):
        self.state_file.write_text(state + "\n")

    async def run(self, sec, nets=None):
        """sec 초를 흘려보냄: 서버는 1초마다 조절하고, 기기는 5초마다 자기 네트워크를 보고. nets: {기기: (손실, 왕복)}"""
        for i in range(sec):
            if i % 5 == 4:
                for b, (loss, rtt) in (nets or {}).items():
                    await b.send({"net": {"loss": loss, "rtt": rtt}})
            server.autoq_tick(self.clock)
            self.clock += 1


@pytest.fixture
def env(tmp_path, monkeypatch):
    _setup_env(tmp_path)
    server.init(nx_inst=FakeNxbt(["/org/bluez/hci0"]))
    monkeypatch.setattr(server, "TOKEN", "s3cret")
    e = Env(tmp_path, server.add_link("watch")["k"])
    monkeypatch.setattr(server, "ENCODER_STATE_FILE", e.state_file)
    monkeypatch.setattr(server, "time", types.SimpleNamespace(monotonic=lambda: e.clock, time=time.time, strftime=time.strftime))
    monkeypatch.setattr(server.web, "WebSocketResponse", _Sock)
    e.encoder(LADDER)
    server.autoq_reset()
    yield e
    monkeypatch.undo()
    server.autoq_reset()


def test_every_layer_knows_the_same_presets():
    """프리셋은 인코더 · 서버 · 웹(선택 목록 · 두 언어 문구)에 같은 순서로 있어야 함: 하나라도 빠지면 그 화질에서 1080p60 으로 되돌아가거나 이름이 깨짐."""
    read = lambda name: (ROOT / name).read_text(encoding="utf-8")  # noqa: E731
    assert tuple(re.search(r'^ALL_PRESETS="(.+)"$', read("encoder/run.sh"), re.M)[1].split()) == server.QUALITIES
    assert tuple(re.findall(r'<option value="([^"]+)" data-i18n="qualityOpt_', read("nxbt/web/index.html"))) == server.QUALITIES
    for lang in read("nxbt/web/i18n.js").split("qualityPreset:")[1:]:
        assert tuple(q.replace("_", "-") for q in re.findall(r"qualityOpt_(\w+):", lang)) == server.QUALITIES
    assert server.QUALITIES[-1] == "540p30"


def test_only_the_device_with_the_bad_network_goes_down(env):
    async def go():
        phone, laptop, far = Browser(PHONE), Browser(LAPTOP), Browser(TV)
        for b in (phone, laptop, far):
            assert (await b.connect())["qualityNow"] == "1080p60"
        nets = {phone: LOSSY, laptop: GOOD, far: FAR}
        await env.run(14, nets)  # 15초를 못 채움
        assert phone.now == "1080p60"
        await env.run(11, nets)
        assert (phone.now, laptop.now, far.now) == ("1080p60-low", "1080p60", "1080p60-low")
        # 손실이 이어지는 기기는 540p30 까지, 왕복 시간만 긴 기기는 한 단계까지만, 멀쩡한 기기는 그대로
        await env.run(200, nets)
        assert (phone.now, laptop.now, far.now) == ("540p30", "1080p60", "1080p60-low")
        # 고른 화질과 인코더가 읽는 값은 바뀌지 않음 (다른 기기 · Moonlight 에 영향 없음)
        assert server.read_quality() == server.read_user_quality() == "1080p60"
        # 60초 좋으면 그 기기만 한 단계 올라감
        await env.run(70, {phone: GOOD, laptop: GOOD, far: FAR})
        assert (phone.now, laptop.now, far.now) == ("720p30", "1080p60", "1080p60-low")
    asyncio.run(go())


def test_watching_device_lowers_only_itself(env):
    async def go():
        player, viewer = Browser(PHONE), Browser(TV, k=env.watch)
        await player.connect()
        assert (await viewer.connect())["role"] == "watch"
        await env.run(25, {player: GOOD, viewer: LOSSY})
        assert (player.now, viewer.now) == ("1080p60", "1080p60-low")
        # 화질 하나만 내보내는 인코더: 관전의 보고는 예전처럼 버리고, 조작하는 기기의 보고로 모두가 함께 내려감
        env.encoder(SINGLE)
        await env.run(60, {player: GOOD, viewer: LOSSY})
        assert (player.now, viewer.now, server.read_quality()) == ("1080p60",) * 3
        await env.run(25, {player: LOSSY, viewer: GOOD})
        assert (player.now, viewer.now, server.read_quality()) == ("1080p60-low",) * 3
    asyncio.run(go())


def test_lowered_quality_survives_reconnects(env):
    async def go():
        phone = Browser(PHONE)
        await phone.connect()
        await env.run(10, {phone: LOSSY})
        await phone.drop()
        await env.run(15)  # 끊긴 동안은 내리지도 않음
        assert (await phone.connect())["qualityNow"] == "1080p60"
        await phone.send({"net": {"loss": 0.05, "rtt": 30}})  # 붙자마자 온 나쁜 보고 하나로 내려가지도 않음: 15초는 새로 잼
        await env.run(1)
        assert phone.now == "1080p60"
        await env.run(45, {phone: LOSSY})
        assert phone.now == "720p60"
        for gone in (3, 100):  # 끊긴 동안은 좋았던 시간으로 치지 않으므로 다시 붙자마자 올라가지도 않음
            await env.run(40, {phone: GOOD})
            await phone.drop()
            await env.run(gone)
            assert (await phone.connect())["qualityNow"] == "720p60"  # 첫 상태부터: 맨 위로 튀었다 내려오지 않음
            await env.run(10, {phone: GOOD})
            assert phone.now == "720p60"

        # 오르내림 반복 방지(올림 대기 두 배)도 이어짐
        await env.run(60, {phone: GOOD})
        assert phone.now == "1080p60-low"
        await env.run(25, {phone: LOSSY})
        assert phone.now == "720p60"
        await phone.drop()
        await env.run(5)
        await phone.connect()
        await env.run(100, {phone: GOOD})
        assert phone.now == "720p60"
        await env.run(30, {phone: GOOD})
        assert phone.now == "1080p60-low"

        # 오래 떠나 있던 기기는 잊고 고른 화질부터
        await phone.drop()
        await env.run(500)
        assert (await phone.connect())["qualityNow"] == "1080p60"
    asyncio.run(go())


def test_short_drops_do_not_hide_a_bad_network(env):
    """WebSocket 이 10초마다 끊겼다 붙어도 나쁨이 이어진 것으로 봄: 15초를 못 채워 영영 안 내려가지 않게."""
    async def go():
        phone = Browser(PHONE)
        await phone.connect()
        for _ in range(3):
            await env.run(8, {phone: LOSSY})
            await phone.drop()
            await env.run(2)
            await phone.connect()
        assert phone.now == "1080p60-low"
    asyncio.run(go())


def test_the_worst_tab_decides_for_its_device(env):
    """같은 브라우저의 탭 두 개는 한 기기: 서버 전체로 조절할 때처럼 더 나쁜 보고가 기준. 나쁘던 탭을 닫으면 남은 탭의 보고만 봄."""
    async def go():
        bad, good = Browser(PHONE), Browser(PHONE)
        await bad.connect()
        await good.connect()
        await env.run(25, {bad: LOSSY, good: GOOD})
        assert (bad.now, good.now) == ("1080p60-low", "1080p60-low")
        await bad.drop()
        await env.run(70, {good: GOOD})
        assert good.now == "1080p60"
    asyncio.run(go())


def test_picked_quality_moves_every_device_and_is_the_ceiling(env):
    async def go():
        phone, laptop, tv = Browser(PHONE), Browser(LAPTOP), Browser(TV)
        for b in (phone, laptop, tv):
            await b.connect()
        nets = {phone: LOSSY, laptop: GOOD, tv: LOSSY}
        await env.run(65, nets)
        assert (phone.now, laptop.now, tv.now) == ("720p30", "1080p60", "720p30")
        await tv.drop()
        await laptop.send({"quality": "720p60"})  # 올라가는 기기도 내려가는 기기도 모두 고른 화질로
        assert (phone.now, laptop.now) == ("720p60", "720p60")
        assert (await tv.connect())["qualityNow"] == "720p60"  # 끊겨 있던 기기도
        await env.run(25, nets)
        assert (phone.now, laptop.now, tv.now) == ("720p30", "720p60", "720p30")
        await env.run(300, {phone: GOOD, laptop: GOOD, tv: GOOD})
        assert (phone.now, laptop.now, tv.now) == ("720p60",) * 3  # 고른 화질 위로는 안 올라감
    asyncio.run(go())


def test_turning_auto_quality_off_brings_every_device_back(env):
    async def go():
        phone, laptop = Browser(PHONE), Browser(LAPTOP)
        await phone.connect()
        await laptop.connect()
        await env.run(45, {phone: LOSSY, laptop: GOOD})
        assert (phone.now, laptop.now) == ("720p60", "1080p60")
        await laptop.send({"autoq": "off"})
        assert (phone.now, laptop.now) == ("1080p60", "1080p60")
        await env.run(60, {phone: LOSSY, laptop: LOSSY})
        assert (phone.now, laptop.now) == ("1080p60", "1080p60")
        await laptop.send({"autoq": "on"})
        await env.run(25, {phone: LOSSY, laptop: GOOD})
        assert (phone.now, laptop.now) == ("1080p60-low", "1080p60")
        server.AUTOQ_FILE.write_text("off\n")  # 설정 파일을 직접 고친 경우도 같음
        await env.run(1)
        assert (phone.now, laptop.now) == ("1080p60", "1080p60")
    asyncio.run(go())


def test_encoder_mode_change_starts_over(env):
    """실행 중에 ladder 가 켜지고 꺼져도 서버 전체 값과 기기별 값이 서로 남지 않음."""
    async def go():
        phone, laptop = Browser(PHONE), Browser(LAPTOP)
        env.encoder(SINGLE)
        await phone.connect()
        await laptop.connect()
        await env.run(45, {phone: LOSSY, laptop: GOOD})
        assert (phone.now, laptop.now, server.read_quality()) == ("720p60",) * 3
        env.encoder(LADDER)  # 서버 전체를 낮춰 둔 채 바뀜: 모두 고른 화질에서 시작하고, 나쁜 기기만 다시 내려감
        await env.run(1)
        assert (phone.now, laptop.now, server.read_quality()) == ("1080p60",) * 3
        await env.run(45, {phone: LOSSY, laptop: GOOD})
        assert (phone.now, laptop.now, server.read_quality()) == ("720p60", "1080p60", "1080p60")
        env.encoder(SINGLE)  # 화질 하나만: 모두 인코더가 내보내는 그 화질. 방금까지의 기기별 보고로 서버 전체가 내려가지도 않음
        await env.run(20)
        assert (phone.now, laptop.now, server.read_quality()) == ("1080p60",) * 3
        env.encoder(LADDER)
        await env.run(1)
        assert (phone.now, laptop.now) == ("1080p60", "1080p60")  # 예전 단계가 되살아나지 않음
    asyncio.run(go())


def test_page_without_a_device_id_stays_on_the_picked_quality(env):
    """업데이트 전에 열어 둔 페이지는 /whep 에 화질을 안 붙임: 화면과 다른 화질을 알리지 않게 고른 화질 그대로. 이상한 값도 같음."""
    async def go():
        for dev in (None, "", "A" * 16, "a" * 17, "../../etc/passwd"):
            page = Browser(dev)
            await page.connect()
            await env.run(60, {page: LOSSY})
            assert page.now == "1080p60"
            await page.drop()
        assert not server.dev_autoq and not server.client_dev
    asyncio.run(go())


def test_devices_with_nothing_to_remember_are_forgotten(env):
    async def go():
        phone, laptop = Browser(PHONE), Browser(LAPTOP)
        await phone.connect()
        await laptop.connect()
        await env.run(25, {phone: LOSSY, laptop: GOOD})
        await phone.drop()
        await laptop.drop()
        await env.run(1)
        assert set(server.dev_autoq) == {PHONE} and not server.client_dev  # 낮춰 둔 기기만 기억
        await env.run(480)
        assert not server.dev_autoq
    asyncio.run(go())


@pytest.mark.parametrize("state, picked, q, path", [
    (LADDER, "1080p60", "720p30", "switch-720p30"),
    (LADDER, "1080p60", "540p30", "switch-540p30"),
    (LADDER, "1080p60", "1080p60", "switch"),
    (LADDER, "720p60", "720p30", "switch-720p30"),
    (LADDER, "720p60", "1080p60", "switch-720p60"),  # 고른 화질보다 높음
    (LADDER, "720p60", "1080p60-low", "switch-720p60"),
    (LADDER, "720p60", None, "switch-720p60"),  # 예전 페이지
    (LADDER, "720p60", "", "switch-720p60"),
    (LADDER, "720p60", "4k", "switch-720p60"),
    (LADDER, "720p60", "../../v3/paths", "switch-720p60"),
    (SINGLE, "1080p60", "720p30", "switch"),  # 인코더가 화질 하나만: 주소도 하나
    (SINGLE, "720p60", None, "switch"),
])
def test_whep_opens_only_a_listed_quality_up_to_the_picked_one(env, monkeypatch, state, picked, q, path):
    asked = []

    class _Resp:
        status, content_type, headers = 201, "application/sdp", {}

        async def read(self):
            return b"v=0"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(server, "_get_whep_session", lambda: types.SimpleNamespace(post=lambda url, **kw: asked.append(url) or _Resp()))
    monkeypatch.setattr(server.web, "Response", lambda **kw: kw)
    env.encoder(state)
    server.set_quality(picked)
    for k in ("s3cret", env.watch):  # 관전 링크도 같음
        req = _req(k=k)
        if q is not None:
            req.query["q"] = q

        async def read():
            return b"v=0"
        req.read = read
        assert asyncio.run(server.whep(req))["status"] == 201
    assert asked == [f"http://127.0.0.1:8889/{path}/whep"] * 2


def test_diagnostics_count_devices_per_level(env, monkeypatch):
    """기기마다 다를 때는 단계별 기기 수만 보임(기기 값 · 이름 · 주소 없음). 시청자 수는 모든 화질의 것을 합침."""
    paths = [{"name": "switch", "ready": True, "bytesReceived": 1, "tracks": ["H264"], "readers": [{"type": "rtspSession"}, {"type": "webRTCSession"}]},
             {"name": "switch-720p60", "ready": True, "bytesReceived": 1, "tracks": ["H264"], "readers": [{"type": "webRTCSession"}]},
             {"name": "switch-540p30", "ready": True, "bytesReceived": 1, "tracks": ["H264"], "readers": None}]
    reply = types.SimpleNamespace(status=200, body={"items": paths})

    class _Get:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            async def body():
                return reply.body
            return types.SimpleNamespace(status=reply.status, json=body)

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(server, "_get_whep_session", lambda: types.SimpleNamespace(get=_Get))

    async def go():
        phone, laptop, laptop_tab, viewer, old = Browser(PHONE), Browser(LAPTOP), Browser(LAPTOP), Browser(TV, k=env.watch), Browser(None)
        for b in (phone, laptop, laptop_tab, viewer, old):
            await b.connect()
        await env.run(45, {phone: LOSSY, laptop: GOOD, viewer: GOOD})
        rep = server.diag_report(await server.fetch_mtx_path())
        assert rep["autoq"] == {"on": True, "quality": "1080p60", "picked": "1080p60", "levels": {"1080p60": 2, "720p60": 1}}
        assert rep["stream"]["ready"] and rep["stream"]["viewers"] == 3
        assert not any(dev in json.dumps(rep) for dev in (PHONE, LAPTOP, TV))
        # 경로가 아직 없음(인코더가 안 붙음) · API 가 거부하거나 모르는 모양
        reply.body = {"items": []}
        assert server.diag_stream(await server.fetch_mtx_path(), env.clock) == {"api": True, "ready": False, "codecs": [], "kbps": None, "viewers": 0}
        for reply.status, reply.body in ((401, {}), (200, {}), (200, {"items": None})):
            assert await server.fetch_mtx_path() is None
        env.encoder(SINGLE)
        await env.run(1)
        assert server.diag_report(None)["autoq"] == {"on": True, "quality": "1080p60", "picked": "1080p60"}
    asyncio.run(go())
