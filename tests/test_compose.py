"""compose.image.yml(배포 이미지용)이 compose.yml(소스 빌드용)과 어긋나지 않는지, 이미지 태그가 최신 릴리즈 버전인지."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _services(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    return text[text.index("services:"):]


def test_image_compose_matches_source_compose():
    version = re.search(r"^## v(\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    # 인코더는 배포하지 않고 호스트에서 빌드: 태그에 버전이 있어야 업데이트 때 새로 빌드되고, never 라야 Docker Hub 에서 찾지 않음
    source = _services("compose.yml").replace("    build: ./encoder\n", f"""    # ffmpeg 이미지(LinuxServer)는 다시 배포할 수 없어 이 호스트에서 빌드함: 처음 실행할 때 한 번, 호스트에 git 필요
    image: switch2-remote-encoder:{version}
    build: https://github.com/seungwook0417/switch2-remote.git#v{version}:encoder
    pull_policy: never
""")
    expected = re.sub(r"build: \./([\w-]+)", rf"image: ghcr.io/seungwook0417/switch2-remote/\1:{version}", source)
    assert _services("compose.image.yml") == expected


def test_ice_settings_reach_both_webrtc_servers():
    """ICE_URL·ICE_USERNAME·ICE_PASSWORD 가 nxbt(입력 채널)와 mediamtx(영상) 양쪽에 같은 값으로 들어가야 함.
    mediamtx 의 목록 키는 ICE_URL 이 없으면 빈 값 = 빈 목록(기본 동작)이어야 함."""
    text = _services("compose.yml")
    assert "environment: [PAIR, SLOTS, HOST, PORT, TOKEN, ICE_URL, ICE_USERNAME, ICE_PASSWORD]" in text
    for line in ("MTX_WEBRTCICESERVERS2: ${ICE_URL:+on}", "MTX_WEBRTCICESERVERS2_0_URL: ${ICE_URL:-}",
                 "MTX_WEBRTCICESERVERS2_0_USERNAME: ${ICE_USERNAME:-}", "MTX_WEBRTCICESERVERS2_0_PASSWORD: ${ICE_PASSWORD:-}",
                 "MTX_WEBRTCADDITIONALHOSTS: ${PUBLIC_HOST:-}"):
        assert line in text


def test_env_example_lists_exactly_the_variables_compose_reads():
    """.env.example 의 변수 = compose 가 읽는 변수 + COMPOSE_PROFILES. 값은 모두 주석(기본 동작 유지), 비밀값 없음."""
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert not [l for l in env.splitlines() if l and not l.startswith("#")]
    listed = re.findall(r"^#([A-Z_]+)=(.*)$", env, re.M)
    assert not [k for k, v in listed if k in ("TOKEN", "ICE_PASSWORD") and v]
    for name in ("compose.yml", "compose.image.yml"):
        text = re.sub(r"#.*", "", _services(name)).replace("$$", "")
        read = set(re.findall(r"\$\{([A-Z_]+)", text))
        for group in re.findall(r"environment: \[([^\]]+)\]", text):
            read |= {v.strip() for v in group.split(",")}
        assert sorted(k for k, _ in listed) == sorted(read | {"COMPOSE_PROFILES"})


def test_wolf_api_socket_is_shared_with_nxbt_only():
    """Wolf 는 링크 토큰이 든 config 볼륨을 못 보고, 페어링 API 소켓은 nxbt 와만 나눔."""
    for name in ("compose.yml", "compose.image.yml"):
        blocks = re.split(r"\n  (?=[\w-]+:\n)", _services(name).split("\nvolumes:")[0])
        mounts = {b.split(":")[0]: re.findall(r"^      - ([\w-]+):/", b, re.M) for b in blocks}
        assert "config" not in mounts["wolf"] and "wolf-api" in mounts["wolf"]
        assert [s for s, m in mounts.items() if "wolf-api" in m] == ["nxbt", "wolf"]


# Wolf 설정의 두 모양: 처음 만든 파일(Wolf 기본값)과, 페어링 뒤 Wolf 가 다시 쓴 파일(들여쓰기 · 작은따옴표 · 키 순서가 다름)
WOLF_FRESH = '''hostname = "Switch 2"
[gstreamer.video.defaults.va]
video_params = """
vapostproc add-borders=true !
video/x-raw, width={width}\
"""

video_params_zero_copy = """
vapostproc add-borders=true !
video/x-raw(memory:VAMemory)\
"""

[[gstreamer.video.hevc_encoders]]
plugin_name = "va"
check_elements = ["vah265enc", "vapostproc"]
encoder_pipeline = """
vah265enc aud=false target-usage=7 !
h265parse\
"""

[[gstreamer.video.h264_encoders]]
plugin_name = "va"
check_elements = ["vah264enc", "vapostproc"]
encoder_pipeline = """
vah264enc aud=false !
h264parse\
"""

[profiles.apps.video]
source = "rtspsrc location=rtsp://127.0.0.1:8554/switch latency=0 protocols=tcp ! rtph264depay ! h264parse ! vah264dec"
'''
WOLF_REWRITTEN = """hostname = 'Switch 2'
paired_clients = [ { app_state_folder = '1', client_cert = 'CERT' } ]

    [gstreamer.video.defaults.va]
    video_params = '''vapostproc add-borders=true !
video/x-raw, width={width}'''
    video_params_zero_copy = '''vapostproc add-borders=true !
video/x-raw(memory:VAMemory)'''

    [[gstreamer.video.h264_encoders]]
    check_elements = [ 'vah264enc', 'vapostproc' ]
    encoder_pipeline = '''vah264enc aud=false !
h264parse'''
    plugin_name = 'va'

    [[gstreamer.video.hevc_encoders]]
    check_elements = [ 'x265enc' ]
    encoder_pipeline = 'x265enc'
    plugin_name = 'x265'
    video_params = 'videoconvertscale'

[[profiles]]

    [[profiles.apps]]

        [profiles.apps.video]
        source = 'rtspsrc location=rtsp://127.0.0.1:8554/switch latency=0 protocols=tcp ! rtph264depay ! h264parse ! vah264dec'
"""


def test_wolf_init_passes_h264_through_and_keeps_paired_devices(tmp_path):
    """Moonlight 가 H.264 를 고르면 다시 인코딩하지 않음: v0.6.1 이 만든 설정도(Wolf 가 다시 쓴 모양 포함) 시작할 때 고치고,
    HEVC · AV1 은 디코드 후 다시 인코딩하며, 페어링한 기기는 남고, 다시 돌려도 같은 파일."""
    import subprocess
    import sys
    import tomllib
    init = _services("compose.yml").split("wolf-init:")[-1]
    assert init == _services("compose.image.yml").split("wolf-init:")[-1]
    lines = init.splitlines()
    fi = lines.index("      fi")  # 그 아래는 설정 파일이 이미 있어도 도는 부분
    start = next(i for i in range(fi, len(lines)) if lines[i].endswith("<<'EOF'"))
    script = "".join(ln[6:] + chr(10) for ln in lines[start + 1:lines.index("      EOF", start)])
    assert any(ln.endswith('rtph264depay"') for ln in lines[:fi])  # 새로 만드는 설정의 앱 입력도 H.264 그대로
    for name, text in (("fresh", WOLF_FRESH), ("rewritten", WOLF_REWRITTEN)):
        path = tmp_path / f"{name}.toml"
        path.write_text(text, encoding="utf-8")
        for _ in range(2):
            subprocess.run([sys.executable, "-", str(path)], input=script, text=True, encoding="utf-8", check=True)
            cfg = tomllib.loads(path.read_text(encoding="utf-8"))
            video = cfg["gstreamer"]["video"]
            first, old = video["h264_encoders"]
            assert first["check_elements"] == ["h264parse"] and "enc" not in first["encoder_pipeline"] + first["video_params"]
            assert first["video_params"] == first["video_params_zero_copy"] and old["encoder_pipeline"].startswith("vah264enc")
            for params in video["defaults"]["va"].values():  # 다시 인코딩하는 코덱은 크기 맞춤 앞에서 디코드
                assert params.startswith("h264parse ! vah264dec ! vapostproc") and params.count("vah264dec") == 1
            assert path.read_text(encoding="utf-8").count("vah264dec") == (2 if name == "fresh" else 3)
        assert not [ln for ln in path.read_text(encoding="utf-8").splitlines() if "rtsp://" in ln and "vah264dec" in ln]
    assert cfg["paired_clients"] == [{"app_state_folder": "1", "client_cert": "CERT"}]
    assert cfg["gstreamer"]["video"]["hevc_encoders"][0]["video_params"] == "h264parse ! vah264dec ! videoconvertscale"


def test_wolf_init_fixes_the_hevc_encoder_on_every_start():
    """Wolf 기본 HEVC 설정은 일부 Intel GPU 에서 검은 화면: 설정 파일이 이미 있어도(if 블록 밖) 고쳐야 함."""
    init = _services("compose.yml").split("wolf-init:")[-1]
    fix = "sed -i '/vah265enc /s/target-usage=6/target-usage=7/' \"$$WOLF_CFG_FILE\""
    assert fix in init.split("\n      fi\n")[-1]
