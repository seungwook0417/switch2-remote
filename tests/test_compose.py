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
