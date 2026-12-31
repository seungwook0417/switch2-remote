"""GitHub Actions 워크플로 보안 · 필수 체크 호환 · 경로 감지 로직 회귀 테스트."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import textwrap

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def _wf(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def _extract_changes_script(name):
    lines = _wf(name).splitlines()
    for i, line in enumerate(lines):
        if line.strip() == "- id: changes":
            for j in range(i + 1, len(lines)):
                m = re.match(r"^(\s+)run:\s*\|\s*$", lines[j])
                if m:
                    base = len(m.group(1))
                    body = []
                    for k in range(j + 1, len(lines)):
                        if lines[k].strip() == "" or (len(lines[k]) - len(lines[k].lstrip(" ")) > base):
                            body.append(lines[k])
                        else:
                            break
                    return textwrap.dedent("\n".join(body))
    raise AssertionError(f"{name} 에서 changes 스텝 스크립트를 찾을 수 없음")


def _iter_run_blocks(text):
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s+)(?:-\s+)?run:\s*(.*)$", lines[i])
        if m:
            base = len(m.group(1))
            rest = m.group(2).strip()
            if rest and rest[0] in "|>":
                body = []
                j = i + 1
                while j < len(lines):
                    if lines[j].strip() == "" or (len(lines[j]) - len(lines[j].lstrip(" ")) > base):
                        body.append(lines[j])
                        j += 1
                    else:
                        break
                yield "\n".join(body)
                i = j
                continue
            yield rest
        i += 1


def test_required_check_workflows_have_no_trigger_path_filters():
    """main 필수 체크 워크플로는 on.pull_request.paths 를 두면 문서 PR 에서 영원히 대기한다."""
    for name in ("test.yml", "docker.yml", "gitleaks.yml"):
        text = _wf(name)
        on_block = text.split("\npermissions:")[0]
        assert not re.search(r"^\s+paths(?:-ignore)?:", on_block, re.M), f"{name} 에 트리거 경로 필터가 있음"
    assert re.search(r"^  test:$", _wf("test.yml"), re.M)
    assert re.search(r"^  gitleaks:$", _wf("gitleaks.yml"), re.M)
    docker = _wf("docker.yml")
    assert re.search(r"^  build:$", docker, re.M)
    assert "image: [nxbt, encoder, moonlight-bridge]" in docker


def test_all_workflows_follow_security_invariants():
    files = sorted(WORKFLOWS.glob("*.yml"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert re.search(r"^permissions:", text, re.M), f"{path.name}: permissions 없음"
        assert re.search(r"^concurrency:", text, re.M), f"{path.name}: concurrency 없음"
        assert re.search(r"^\s+timeout-minutes:\s*\d+", text, re.M), f"{path.name}: timeout-minutes 없음"
        uses = re.findall(r"uses:\s*(\S+)(.*)", text)
        assert uses, f"{path.name}: uses 없음"
        for ref, comment in uses:
            assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", ref), f"{path.name}: SHA 미고정 액션 {ref}"
            assert re.search(r"#\s*v\d", comment), f"{path.name}: 버전 주석 없음 {ref}{comment}"
        for m in re.finditer(r"uses:\s*actions/checkout@[0-9a-f]{40}.*", text):
            step = text[m.start():m.start() + 400].split("\n      - ")[0]
            assert "persist-credentials: false" in step, f"{path.name}: checkout 에 persist-credentials: false 없음"
        for block in _iter_run_blocks(text):
            assert "${{" not in block, f"{path.name}: run 블록에 직접 ${{ }} 보간 있음"

    labeler = _wf("labeler.yml")
    assert "actions/checkout" not in labeler and not re.search(r"^\s+run:", labeler, re.M)


def test_docker_push_and_login_only_on_version_tags():
    """main 푸시는 캐시 워밍만 수행하고 GHCR 로그인·푸시는 v* 태그에서만 실행한다."""
    docker = _wf("docker.yml")
    assert "branches: [main]" in docker and 'tags: ["v*"]' in docker
    assert "startsWith(github.ref, 'refs/tags/v')" in docker
    # encoder 의 ffmpeg 는 재배포할 수 없음(--enable-nonfree): 로그인도 푸시도 하지 않음
    assert "push: ${{ startsWith(github.ref, 'refs/tags/v') && matrix.image != 'encoder' }}" in docker
    assert docker.count("push: ${{") == 1
    login = docker.split("uses: docker/login-action")[0].rsplit("- if:", 1)[1]
    assert "startsWith(github.ref, 'refs/tags/v') && matrix.image != 'encoder'" in login
    assert "cache-from: ${{ matrix.image != 'encoder'" in docker
    assert "cache-to: ${{ matrix.image != 'encoder'" in docker


def test_third_party_notices_cover_every_package():
    """배포하는 이미지의 고지: requirements.txt 의 패키지가 빠짐없이 있고, 고지가 이미지에도 들어감. 배포하는 이미지는 encoder 를 뺀 둘."""
    notices = (ROOT / "nxbt" / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    table = notices.split("## Python packages in the image")[1].split("## Debian packages")[0]
    listed = {name.strip().lower().replace("_", "-") for row in re.findall(r"^\|[^|]+\|([^|]+)\|$", table, re.M)
              for name in re.sub(r"\([^)]*\)", "", row).split(",")}
    required = re.findall(r"^([\w-]+)==", (ROOT / "nxbt" / "requirements.txt").read_text(encoding="utf-8"), re.M)
    assert {n.lower().replace("_", "-") for n in required} | {"nxbt"} == listed - {"packages", "---"}
    for image in ("nxbt", "moonlight-bridge"):
        assert re.search(r"^COPY .*THIRD_PARTY_NOTICES\.md", (ROOT / image / "Dockerfile").read_text(encoding="utf-8"), re.M)


def test_dependency_review_workflow():
    """PR 의존성 취약점 검사는 읽기 권한만으로 Job Summary 에 남기고 SHA 고정 + moderate 기준을 유지한다."""
    text = _wf("dependency-review.yml")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert re.search(r"^on:\s*pull_request$", body, re.M)
    assert "pull-requests: write" not in body and "comment-summary-in-pr" not in body
    assert re.search(r"actions/dependency-review-action@[0-9a-f]{40}\s+#\s*v\d", text)
    assert "fail-on-severity: moderate" in body


def _run_changes(tmp_path, script, event_name, files, image=None):
    out_file = tmp_path / "out"
    out_file.write_text("", encoding="utf-8")
    shim = (
        "git() {\n"
        '  if [ "$1" = "rev-parse" ]; then return 0; fi\n'
        '  if [ "$1" = "diff" ]; then printf "%s" "$FAKE_FILES"; return 0; fi\n'
        "  return 1\n"
        "}\n"
    )
    env = {
        **os.environ,
        "EVENT_NAME": event_name,
        "GITHUB_OUTPUT": str(out_file),
        "FAKE_FILES": "\n".join(files) + ("\n" if files else ""),
    }
    if image is not None:
        env["IMAGE"] = image
    subprocess.run([shutil.which("sh"), "-e", "-c", shim + script], env=env, check=True)
    return dict(line.split("=", 1) for line in out_file.read_text(encoding="utf-8").splitlines() if "=" in line)


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh 없음")
@pytest.mark.parametrize(
    "event_name, files, want_test, want_docker",
    [
        ("pull_request", ["docs/usage.md", "README.md", "README.ko.md", "CONTRIBUTING.md"], "false", {"nxbt": "false", "encoder": "false", "moonlight-bridge": "false"}),
        ("pull_request", ["CHANGELOG.md"], "true", {"nxbt": "false", "encoder": "false", "moonlight-bridge": "false"}),
        ("pull_request", ["compose.yml"], "true", {"nxbt": "true", "encoder": "true", "moonlight-bridge": "true"}),
        ("pull_request", ["compose.image.yml"], "true", {"nxbt": "true", "encoder": "true", "moonlight-bridge": "true"}),
        ("pull_request", [".env.example"], "true", {"nxbt": "false", "encoder": "false", "moonlight-bridge": "false"}),
        ("pull_request", ["encoder/run.sh"], "true", {"nxbt": "false", "encoder": "true", "moonlight-bridge": "false"}),
        ("pull_request", [".github/workflows/test.yml"], "true", {"nxbt": "false", "encoder": "false", "moonlight-bridge": "false"}),
        ("pull_request", [".github/workflows/docker.yml"], "false", {"nxbt": "true", "encoder": "true", "moonlight-bridge": "true"}),
        ("pull_request", [".github/workflows/actionlint.yml"], "false", {"nxbt": "false", "encoder": "false", "moonlight-bridge": "false"}),
        ("pull_request", [".github/workflows/dependency-review.yml"], "false", {"nxbt": "false", "encoder": "false", "moonlight-bridge": "false"}),
        ("push", ["docs/usage.md"], "true", {"nxbt": "true", "encoder": "true", "moonlight-bridge": "true"}),
        ("workflow_dispatch", ["docs/usage.md"], "true", {"nxbt": "true", "encoder": "true", "moonlight-bridge": "true"}),
    ],
)
def test_path_detection_rules(tmp_path, event_name, files, want_test, want_docker):
    test_out = _run_changes(tmp_path, _extract_changes_script("test.yml"), event_name, files)
    assert test_out["code"] == want_test
    docker_script = _extract_changes_script("docker.yml")
    for img, want in want_docker.items():
        docker_out = _run_changes(tmp_path, docker_script, event_name, files, image=img)
        assert docker_out["build"] == want, (event_name, files, img)
