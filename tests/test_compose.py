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
        r"build: \./(\w+)",
        rf"image: ghcr.io/seungwook0417/switch2-remote/\1:{version}",
        _services("compose.yml"),
    )
    assert _services("compose.image.yml") == expected
