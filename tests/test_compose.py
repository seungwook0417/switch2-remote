"""compose.image.yml(배포 이미지용)이 compose.yml(소스 빌드용)과 어긋나지 않는지, 이미지 태그가 최신 릴리즈 버전인지."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _services(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    return text[text.index("services:"):]


def test_image_compose_matches_source_compose():
    version = re.search(r"^## v(\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    expected = re.sub(
        r"build: \./([\w-]+)",
        rf"image: ghcr.io/seungwook0417/switch2-remote/\1:{version}",
        _services("compose.yml"),
    )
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


def test_wolf_init_fixes_the_hevc_encoder_on_every_start():
    """Wolf 기본 HEVC 설정은 일부 Intel GPU 에서 검은 화면: 설정 파일이 이미 있어도(if 블록 밖) 고쳐야 함."""
    init = _services("compose.yml").split("wolf-init:")[-1]
    fix = "sed -i '/vah265enc /s/target-usage=6/target-usage=7/' \"$$WOLF_CFG_FILE\""
    assert fix in init.split("\n      fi\n")[-1]
