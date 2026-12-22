"""진단 화면(/diag) 서버 쪽: 가짜 sysfs · 인코더 상태 파일 · mediamtx 응답으로 상태 수집을 검증. 장치는 열지 않는다."""
import asyncio
import json
from pathlib import Path
import re

from test_slots import FakeNxbt, _req, _setup_env, server

MAC, SWITCH = "AA:BB:CC:DD:EE:00", "11:22:33:44:55:66"
MTX = {"name": "switch", "ready": True, "tracks": ["H264", "Opus"], "bytesReceived": 0,
       "source": {"type": "rtspSession", "id": "x"}, "readers": [{"type": "webRTCSession", "id": "y"}]}


def _env(tmp, monkeypatch):
    _, sys_bt = _setup_env(tmp)
    for name in ("SYS_V4L", "SYS_RFKILL"):
        monkeypatch.setattr(server, name, tmp / name)
    monkeypatch.setattr(server, "ENCODER_STATE_FILE", tmp / "encoder_state")
    monkeypatch.setattr(server, "enc_progress", server.EncoderProgress())
    monkeypatch.setattr(server, "_mtx_rate", [None, 0, None])
    return sys_bt


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n")


def test_report_from_running_services(tmp_path, monkeypatch):
    sys_bt = _env(tmp_path, monkeypatch)
    _write(sys_bt / "hci0" / "address", MAC.lower())
    (sys_bt / "hci0_11").mkdir()  # 연결 항목(실제 이름은 hci0:11, 윈도우에서 ':' 를 못 써서): 어댑터로 세지 않음
    for node in ("video0", "video1"):  # 캡처 장치 하나가 노드 두 개를 만듦
        _write(tmp_path / "SYS_V4L" / node / "name", "ShadowCast 3 Pro")
    _write(tmp_path / "SYS_RFKILL" / "rfkill0" / "type", "bluetooth")
    _write(tmp_path / "SYS_RFKILL" / "rfkill0" / "soft", "0")
    _write(tmp_path / "SYS_RFKILL" / "rfkill0" / "hard", "0")
    _write(tmp_path / "encoder_state", "1080p60 nv12 on vaapi(iHD)")
    monkeypatch.setattr(server, "TOKEN", "s3cret-token")
    monkeypatch.setattr(server, "ICE_SERVERS", [{"urls": "turn:turn.example.net:3478", "username": "u", "credential": "p4ss"}])
    slots = server.init(nx_inst=FakeNxbt(["/org/bluez/hci0"]))
    slots[0].addrs = [SWITCH]
    server.enc_progress.datagram_received(b"frame=600\nfps=59.1\ntotal_size=N/A\nprogress=continue\n", None)
    t0 = server.enc_progress.samples[-1][0]
    server.enc_progress.feed(720, t0 + 2)
    server.diag_report(MTX, now=t0)
    rep = server.diag_report({**MTX, "bytesReceived": 2_500_000}, now=t0 + 2)

    assert rep["version"] == server.VERSION
    assert rep["capture"] == {"devices": ["ShadowCast 3 Pro"], "format": "nv12"}
    assert rep["bluetooth"] == {"adapters": 1, "blocked": False}
    assert rep["slots"] == [{"state": "connected", "mode": "pro", "pairing": False, "fail": None}]
    assert rep["encoder"] == {"running": True, "fps": 60.0, "preset": "1080p60", "lowlat": "on", "backend": "vaapi(iHD)"}
    assert rep["stream"] == {"api": True, "ready": True, "codecs": ["H264", "Opus"], "kbps": 10000, "viewers": 1}
    assert rep["token"] is True and rep["ice"] == "turn"
    assert rep["autoq"] == {"on": True, "quality": "1080p60", "picked": "1080p60"}
    # 버그 신고에 그대로 붙이는 내용: 주소 · MAC · 토큰이 없어야 함
    text = json.dumps(rep)
    assert "s3cret" not in text and "example.net" not in text and "p4ss" not in text and MAC.lower() not in text.lower() and SWITCH not in text
    assert not re.search(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}|\d+\.\d+\.\d+\.\d+", text, re.I)


def test_report_when_nothing_is_there(tmp_path, monkeypatch):
    """캡처 · 어댑터 · 인코더 · mediamtx API 가 모두 없을 때도 오류 없이 '없음' 을 돌려줌."""
    _env(tmp_path, monkeypatch)
    server.init(nx_inst=FakeNxbt(["/org/bluez/hci0"]))
    rep = server.diag_report(None, now=1000.0)
    assert rep["capture"] == {"devices": [], "format": None}
    assert rep["bluetooth"] == {"adapters": 0, "blocked": False}
    assert rep["encoder"] == {"running": False, "fps": None, "preset": None, "lowlat": None, "backend": None}
    assert rep["stream"] == {"api": False} and rep["token"] is False and rep["ice"] is None
    # API 는 살아 있는데 경로가 없음(인코더가 아직 안 붙음)
    server.diag_stream({**MTX, "bytesReceived": 10}, 990.0)
    server.diag_stream({**MTX, "bytesReceived": 5010}, 991.0)
    assert server._mtx_rate[2] == 40  # 송출이 끊기면 아래에서 지워짐
    assert server.diag_stream({"ready": True, "tracks": 7, "readers": None}, 992.0)["codecs"] == []
    assert server.diag_stream({}, 1000.0) == {"api": True, "ready": False, "codecs": [], "kbps": None, "viewers": 0}


def test_rfkill_block_and_stale_encoder(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    _write(tmp_path / "SYS_RFKILL" / "rfkill1" / "type", "bluetooth")
    _write(tmp_path / "SYS_RFKILL" / "rfkill1" / "soft", "1")
    assert server.diag_bluetooth()["blocked"] is True
    enc = server.enc_progress
    enc.feed(100, 10.0)
    enc.feed(160, 11.0)
    assert enc.status(11.0) == {"running": True, "fps": 60.0}
    enc.feed(5, 12.0)  # ffmpeg 가 다시 떠서 0 부터: 음수 fps 가 나오면 안 됨
    assert enc.status(12.0) == {"running": True, "fps": None}
    assert enc.status(12.0 + server.ENC_FRESH_SEC + 0.1) == {"running": False, "fps": None}


def test_endpoint_checks_origin_and_token_first(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    server.init(nx_inst=FakeNxbt(["/org/bluez/hci0"]))
    fetched = []

    async def fake_fetch():
        fetched.append(1)
        return MTX

    monkeypatch.setattr(server, "fetch_mtx_path", fake_fetch)
    monkeypatch.setattr(server.web, "Response", lambda **kw: kw)
    monkeypatch.setattr(server, "TOKEN", "s3cret")
    assert asyncio.run(server.diag(_req("http://evil.example", k="s3cret")))["status"] == 403
    assert asyncio.run(server.diag(_req(k="wrong")))["status"] == 401
    assert not fetched  # 거절한 요청은 상태를 읽지도 않음
    ok = asyncio.run(server.diag(_req(k="s3cret")))
    assert json.loads(ok["text"])["stream"]["ready"] is True and ok["content_type"] == "application/json"


def test_version_matches_changelog():
    root = Path(__file__).resolve().parent.parent
    latest = re.search(r"^## v(\S+)", (root / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    assert server.VERSION == latest


def test_log_bundle_is_redacted_capped_and_admin_only(tmp_path, monkeypatch):
    """로그 묶음: 토큰 · 링크 토큰 · TURN 자격 · MAC · 공인 IP · 접속 주소가 남지 않고, 크기에 상한이 있고, 관리자만 받음."""
    import io
    import zipfile

    _env(tmp_path, monkeypatch)
    server.init(nx_inst=FakeNxbt(["/org/bluez/hci0"]))
    monkeypatch.setattr(server, "TOKEN", "s3cret-token")
    monkeypatch.setattr(server, "ICE_SERVERS", [{"urls": "turn:turn.example.net:3478", "username": "turnuser", "credential": "p4ss"}])
    monkeypatch.setattr(server.web, "Response", lambda **kw: kw)
    monkeypatch.setattr(server, "LOG_RING", server.collections.deque(maxlen=50))
    link = server.add_link("watch")["k"]
    _write(tmp_path / "encoder_state", "1080p60 nv12 on")

    async def fake_fetch():
        return {**MTX, "source": {"type": "rtspSession", "remoteAddr": "93.184.216.34:51234"}}

    monkeypatch.setattr(server, "fetch_mtx_path", fake_fetch)
    tee = server._LogTee(io.StringIO())
    tee.write(f"연결됨 {SWITCH} adapter {MAC.lower()} /org/bluez/hci0/dev_{SWITCH.replace(':', '_')}\nGET /ws?k=s3cret-token&x=1 from 8.8.8.8")
    tee.write(f" via [2606:4700::1111]:443 lan 192.168.0.7 lo ::1\nlink ?k={link} other ?k=unknown-old-token turn:turn.example.net:3478 turnuser p4ss\n")
    tee.write("ICE turn.example.net failed, host play.example.org at 12:34:56\n" + "x" * 2000 + "\nno newline yet")
    assert len(server.LOG_RING) == 5 and len(server.LOG_RING[4]) <= server.LOG_LINE_MAX + 20

    res = asyncio.run(server.diag_bundle(_req(k="s3cret-token", host="play.example.org:8443")))
    assert res.get("status", 200) == 200 and res["content_type"] == "application/zip" and "attachment" in res["headers"]["Content-Disposition"]
    with zipfile.ZipFile(io.BytesIO(res["body"])) as z:
        files = {n: z.read(n).decode() for n in z.namelist()}
    assert sorted(files) == ["diag.json", "nxbt.log", "services.json"]
    assert server._is_mac(MAC) and not server._is_mac(MAC + ";bad") and not server._is_mac(MAC.replace(":", "-"))  # 가림용 정규식이 검증용을 덮어쓰지 않음
    assert json.loads(files["diag.json"])["version"] == server.VERSION
    svc = json.loads(files["services.json"])
    assert svc["encoder"]["state"] == "1080p60 nv12 on" and svc["mediamtx"]["ready"] is True and svc["moonlight"] == {"wolf_socket": False}
    text = "\n".join(files.values())
    for secret in ("s3cret", link, "unknown-old-token", "example.net", "turnuser", "p4ss", "example.org", "8.8.8.8", "2606:4700", "93.184.216.34",
                   MAC.lower(), SWITCH, SWITCH.replace(":", "_")):
        assert secret not in text, secret
    assert not re.search(r"(?:[0-9a-f]{2}[:_-]){5}[0-9a-f]{2}", text, re.I)
    for kept in ("192.168.0.7", "12:34:56", "::1", "연결됨 [mac] adapter [mac]", "k=[hidden]&x=1 from [ip] via [[ip]]:443"):
        assert kept in files["nxbt.log"], kept

    # 놓치기 쉬운 꼴: IPv4 를 품은 IPv6, 콜론이 붙은 IPv6, MAC 처럼 보이는 IPv6 꼬리, 포트, 대소문자가 다른 호스트, 인코딩된 토큰
    monkeypatch.setattr(server, "TOKEN", 'p+w/"q=')
    monkeypatch.setattr(server, "ICE_SERVERS", [{"urls": "turn://[2606:4700::9]:3478?transport=udp", "username": "u1", "credential": "c1"}])
    raw = ("a ::ffff:93.184.216.34 b 2606:4700::1111: refused peer:2606:4700::1111 c 2606:4700:4700::1111:51234 d 2606:4700:00:11:22:33:44:55 "
           "e 93.184.216.34:443 f PLAY.Example.ORG g ?t=p%2Bw%2F%22q%3D h " + json.dumps('p+w/"q=') + " i [2606:4700::9] j fe80::1 k 10.0.0.5:80 l 2026-12-19T12:34:56")
    out = server.redact(raw, ["play.example.org"])
    for secret in ("93.184", "2606", "4700", "example", "p+w", "p%2Bw", "11:22:33"):
        assert secret.lower() not in out.lower(), (secret, out)
    assert "fe80::1" in out and "10.0.0.5:80" in out and "2026-12-19T12:34:56" in out and "[ip]:443" in out
    req = _req(k='p+w/"q=', forwarded="pub.example.com, [")  # 프록시가 여럿이거나 값이 깨져도 500 이 아님
    assert asyncio.run(server.diag_bundle(req)).get("status", 200) == 200

    monkeypatch.setattr(server, "TOKEN", "s3cret-token")
    # 관리자 토큰이 없으면(토큰 없음 · 틀림 · 링크 토큰) 403
    for k in (None, "wrong", link):
        assert asyncio.run(server.diag_bundle(_req(k=k)))["status"] == 403
    assert asyncio.run(server.diag_bundle(_req(k="s3cret-token", origin="https://evil.example")))["status"] == 403
    # 상한: 파일마다 끝쪽(최근)만 남김
    monkeypatch.setattr(server, "BUNDLE_FILE_MAX", 64)
    with zipfile.ZipFile(io.BytesIO(server.bundle_zip(None))) as z:
        assert all(i.file_size <= 64 * 4 for i in z.infolist()) and z.read("nxbt.log").decode().endswith("x\n")


def test_video_path_follows_the_quality_only_when_all_presets_are_encoded(tmp_path, monkeypatch):
    """인코더가 모든 화질을 함께 내보낼 때(ladder)만 화질별 주소를 씀. 1080p60 과 화질 하나만 내보낼 때는 switch(Moonlight 가 읽는 주소)."""
    _env(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "QUALITY_FILE", tmp_path / "quality")
    cases = (("1080p60 nv12 on vaapi(iHD) ladder", "720p30", "switch-720p30", True),
             ("1080p60 nv12 on vaapi(iHD) ladder", "1080p60", "switch", True),
             ("720p30 nv12 on x264 single", "720p30", "switch", False),
             ("720p30 nv12 on", "720p30", "switch", False),  # 예전 인코더 이미지가 쓴 상태 파일
             ("", "720p60", "switch", False))
    for state, quality, path, ladder in cases:
        _write(tmp_path / "encoder_state", state)
        _write(tmp_path / "quality", quality)
        assert (server.mtx_path(), server.encoder_ladder()) == (path, ladder)
