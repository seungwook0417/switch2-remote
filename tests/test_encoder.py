"""인코더 백엔드(VAAPI · NVENC · x264): 프리셋이 모든 백엔드에서 같은 뜻인지(명령 조립), x264 는 합성 영상으로 실제 인코딩."""
import json
import os
import pathlib
import shutil
import subprocess
import time

import pytest

RUN_SH = pathlib.Path(__file__).resolve().parent.parent / "encoder" / "run.sh"
SH = shutil.which("sh")
pytestmark = pytest.mark.skipif(SH is None, reason="sh 없음")
BACKENDS = ("vaapi", "nvenc", "x264")
# 프리셋 → (높이, fps, 비트레이트, 저지연 VBV 버퍼)
PRESETS = {"1080p60": (1080, 60, "10M", "2500k"), "1080p60-low": (1080, 60, "6M", "1500k"),
           "720p60": (720, 60, "5M", "1250k"), "720p30": (720, 30, "2.5M", "625k"), "540p30": (540, 30, "1.2M", "300k")}
WIDTHS = {1080: 1920, 720: 1280, 540: 960}


def _args(backend, preset, lowlat):
    out = subprocess.run([SH, str(RUN_SH), "args", backend, preset, lowlat], capture_output=True, text=True, timeout=10, check=True)
    return out.stdout.split("\n")[:-1]


def _opt(args, name):
    return args[args.index(name) + 1]


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("preset", PRESETS)
def test_preset_means_the_same_on_every_backend(backend, preset):
    height, fps, rate, buf = PRESETS[preset]
    for lowlat in ("on", "off"):
        a = _args(backend, preset, lowlat)
        assert (_opt(a, "-b:v"), _opt(a, "-maxrate"), _opt(a, "-g"), _opt(a, "-bf")) == (rate, rate, str(fps * 2), "0")
        assert ("-r" in a) == (fps == 30)
        vf = _opt(a, "-vf")
        assert ("scale" in vf) == (height != 1080)
        if height != 1080:
            assert (f"scale_vaapi=w={WIDTHS[height]}:h={height}" if backend == "vaapi" else f"scale={WIDTHS[height]}:{height}") in vf
        if lowlat == "on":
            assert _opt(a, "-bufsize") == buf  # 저지연: 어느 백엔드든 0.25초 버퍼


def test_vaapi_command_is_the_one_released_before():
    """VAAPI 경로는 백엔드를 넓히기 전과 같은 옵션이어야 함(Intel 실기에서 확인된 값)."""
    assert _args("vaapi", "720p30", "on") == [
        "-vf", "format=nv12,hwupload,scale_vaapi=w=1280:h=720", "-c:v", "h264_vaapi",
        "-async_depth", "1", "-rc_mode", "CBR", "-bufsize", "625k", "-bf", "0", "-g", "60", "-b:v", "2.5M", "-maxrate", "2.5M", "-r", "30"]
    assert _args("vaapi", "1080p60", "off") == [
        "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi",
        "-bf", "0", "-g", "120", "-b:v", "10M", "-maxrate", "10M"]


def test_nvenc_and_x264_low_latency_options():
    on, off = _args("nvenc", "1080p60", "on"), _args("nvenc", "1080p60", "off")
    assert _opt(on, "-c:v") == "h264_nvenc" and _opt(on, "-tune") == "ull" and _opt(on, "-rc") == "cbr"
    assert _opt(off, "-tune") == "ll" and "-rc" not in off
    for lowlat in ("on", "off"):  # x264 는 늘 zerolatency. -bufsize 가 없으면 -maxrate 가 무시되므로 꺼져 있어도 줌
        a = _args("x264", "1080p60", lowlat)
        assert _opt(a, "-c:v") == "libx264" and _opt(a, "-tune") == "zerolatency" and "-bufsize" in a


def _outputs(backend, *presets, lowlat="on"):
    out = subprocess.run([SH, str(RUN_SH), "outputs", backend, lowlat, *presets], capture_output=True, text=True, timeout=10, check=True)
    return out.stdout.split("\n")[:-1]


def test_one_preset_goes_to_the_switch_path_whatever_it_is():
    """화질 하나만 내보낼 때(x264 · LADDER=off)는 예전처럼 switch 하나: Moonlight 와 브라우저가 같은 주소를 읽음."""
    for preset in PRESETS:
        a = _outputs("x264", preset)
        assert [x for x in a if x.startswith("rtsp://")] == ["rtsp://127.0.0.1:8554/switch"]
        assert a.count("-map") == 2


def test_all_presets_at_once_each_get_a_path():
    """모든 화질을 함께 내보낼 때: 1080p60 은 switch(Moonlight), 나머지는 switch-<프리셋>. VAAPI 장치는 한 번만 만든다."""
    a = _outputs("vaapi", *PRESETS)
    assert [x for x in a if x.startswith("rtsp://")] == [
        "rtsp://127.0.0.1:8554/switch", "rtsp://127.0.0.1:8554/switch-1080p60-low",
        "rtsp://127.0.0.1:8554/switch-720p60", "rtsp://127.0.0.1:8554/switch-720p30", "rtsp://127.0.0.1:8554/switch-540p30"]
    assert a.count("-vaapi_device") == 1 and a.index("-vaapi_device") == 0
    assert [a[i + 1] for i, x in enumerate(a) if x == "-b:v"] == [PRESETS[p][2] for p in PRESETS]
    assert a.count("libopus") == len(PRESETS)  # 화질마다 소리도 함께


def _per_output(args):
    """출력마다 (영상 -map 값, 영상 인코더 인자) 로 나눔. 소리 -map 부터 주소까지는 뺌."""
    starts = [i for i, x in enumerate(args) if x == "-map" and args[i + 1] != "1:a"]
    return [(args[i + 1], args[i + 2:args.index("1:a", i) - 1]) for i in starts]


def _graphs(args):
    return [args[i + 1] for i, x in enumerate(args) if x == "-filter_complex"]


@pytest.mark.parametrize("lowlat", ["on", "off"])
def test_vaapi_uploads_the_picture_once_for_all_presets(lowlat):
    """GPU 로 올리기(hwupload)는 한 번이고, 화질마다의 크기 조절과 인코더 옵션은 하나만 내보낼 때와 같음.
    화질마다 자기 그래프가 있어야 함: 한 그래프에 모으면 프레임이 끊긴 뒤 화질이 하나씩 차례로 돌아옴."""
    a = _outputs("vaapi", *PRESETS, lowlat=lowlat)
    assert "-vf" not in a
    assert _graphs(a) == [
        "[0:v]format=nv12,hwupload,split=5[1080p60-in][1080p60-low-in][720p60-in][720p30-in][540p30-in]",
        "[1080p60-in]null[1080p60]", "[1080p60-low-in]null[1080p60-low]", "[720p60-in]scale_vaapi=w=1280:h=720[720p60]",
        "[720p30-in]scale_vaapi=w=1280:h=720[720p30]", "[540p30-in]scale_vaapi=w=960:h=540[540p30]"]
    assert _per_output(a) == [(f"[{p}]", _args("vaapi", p, lowlat)[2:]) for p in PRESETS]


@pytest.mark.parametrize("backend, presets", [("nvenc", PRESETS), ("x264", PRESETS), ("vaapi", ["1080p60"]), ("vaapi", ["720p30"])],
                         ids=["nvenc-all", "x264-all", "vaapi-1080p60", "vaapi-720p30"])
def test_other_encoders_and_one_preset_keep_a_filter_per_output(backend, presets):
    a = _outputs(backend, *presets)
    assert "-filter_complex" not in a
    assert _per_output(a) == [("0:v", _args(backend, p, "on")) for p in presets]


def test_unknown_preset_falls_back_to_1080p60():
    assert _args("x264", "nope", "on") == _args("x264", "1080p60", "on")


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg 없음 (CI 에서 실행)")
@pytest.mark.parametrize("preset", PRESETS)
def test_x264_really_encodes_each_preset(preset, tmp_path):
    height, fps, _, _ = PRESETS[preset]
    out = tmp_path / "out.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=60", "-t", "1",
                    *_args("x264", preset, "on"), "-y", str(out)], check=True, timeout=120)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_frames", "-show_entries",
                            "stream=codec_name,width,height,avg_frame_rate,has_b_frames,nb_read_frames", "-of", "json", str(out)],
                           capture_output=True, text=True, check=True, timeout=60)
    s = json.loads(probe.stdout)["streams"][0]
    assert (s["codec_name"], s["width"], s["height"], s["avg_frame_rate"], s["has_b_frames"]) == ("h264", WIDTHS[height], height, f"{fps}/1", 0)
    assert int(s["nb_read_frames"]) == fps


# 캡처가 프레임을 안 줄 때의 복구: PATH 앞에 둔 가짜 ffmpeg · sleep · date 로 run.sh 를 실제로 돌림.
# 가짜 sleep 1 은 0.02초만 쉬고 가짜 시계를 1초 돌린다 (sleep · date 모두 T/ticks 를 봄)
FAKES = {
    "sleep": """[ "$1" = 0.1 ] || printf x >> "$T/ticks"
exec "$REAL_SLEEP" 0.02
""",
    "date": """wc -c < "$T/ticks"
""",
    "ffmpeg": """printf '%s\\n' ffmpeg "$@" >> "$T/args"
case " $* " in
  *" pipe:1 "*) echo probe >> "$T/calls"; echo "frame=$PROBE"; exit 0 ;;  # 캡처 형식 탐색
  *" null "*) ! printf '%s\\n' "$LIBVA_DRIVER_NAME $*" | grep -Eq -- "${NO:-^$}"; exit ;;  # 백엔드 시험: $NO 에 맞으면 실패
esac
echo start >> "$T/calls"
n=$(grep -c start "$T/calls")
i=0
while :; do
  # 처음 $BAD 번은 $GOOD_FRAMES 장 뒤에 멈춘 채 살아 있음
  if [ "$n" -gt "$BAD" ] || [ "$i" -lt "$GOOD_FRAMES" ]; then i=$((i + 1)); fi
  if [ "$i" -gt 0 ]; then
    case " $* " in *" -stats "*) printf 'frame=%5d fps= 60 q=20.0 size=N/A speed=1x    \\r' "$i" >&2 ;; esac
  fi
  if [ "$n" -le "$BAD" ]; then echo "Dequeued v4l2 buffer contains corrupted data (97811 bytes)." >&2; fi
  "$REAL_SLEEP" 0.02
done
""",
}


def _fake_bin(tmp_path):
    """가짜 명령을 PATH 앞에 둔 환경변수."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in FAKES.items():
        (bin_dir / name).write_text("#!/bin/sh\n" + body, encoding="utf-8", newline="\n")
        (bin_dir / name).chmod(0o755)
    return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "T": tmp_path.as_posix(), "NO": ""}


def _run_until(tmp_path, done, bad=0, good_frames=0, probe=120, quality="", ladder="auto", encoder="x264"):
    """run.sh 를 done(calls, 가짜 초) 이 참이 될 때까지(최대 15초) 돌리고 TERM 으로 끝냄 → (calls, 로그, 종료 코드, 형식 캐시)."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    script = tmp_path / "run.sh"
    script.write_text(RUN_SH.read_text(encoding="utf-8").replace("/config/", f"{cfg.as_posix()}/"), encoding="utf-8", newline="\n")
    (cfg / "capture_format_detected").write_text("yuyv422\n")
    (cfg / "quality").write_text(quality)
    calls, ticks, log = tmp_path / "calls", tmp_path / "ticks", tmp_path / "log"
    calls.touch()
    ticks.touch()
    env = {**_fake_bin(tmp_path), "TMPDIR": tmp_path.as_posix(),
           "REAL_SLEEP": shutil.which("sleep"), "ENCODER": encoder, "CAPTURE_FORMAT": "auto", "LADDER": ladder, "TEST_SOURCE": "",
           "BAD": str(bad), "GOOD_FRAMES": str(good_frames), "PROBE": str(probe)}
    with log.open("wb") as f:
        proc = subprocess.Popen([SH, str(script)], env=env, stdout=f, stderr=f, cwd=tmp_path)
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and not done(calls.read_text().split(), ticks.stat().st_size):
                time.sleep(0.02)
            proc.terminate()
            code = proc.wait(timeout=10)
        finally:
            proc.kill()
    return calls.read_text().split(), log.read_text(encoding="utf-8"), code, (cfg / "capture_format_detected").read_text().strip()


needs_posix = pytest.mark.skipif(os.name == "nt", reason="TERM 신호가 필요함 (CI 에서 실행)")


@needs_posix
@pytest.mark.parametrize("good_frames", [0, 5], ids=["never-starts", "freezes-later"])
def test_ffmpeg_without_frames_is_restarted_once(tmp_path, good_frames):
    seen = []

    def recovered(calls, ticks):  # 다시 띄운 뒤 가짜 40초를 더 지켜봄
        if len(calls) >= 2:
            seen.append(ticks)
        return bool(seen) and ticks - seen[0] >= 40

    calls, log, code, _ = _run_until(tmp_path, recovered, bad=1, good_frames=good_frames)
    assert calls == ["start", "start"]
    assert log.count("no new video frame") == 1 and "Dequeued v4l2 buffer" in log
    assert "frame=" not in log  # -stats 줄은 로그에 남기지 않음
    assert code == 0


@needs_posix
def test_three_stalls_in_a_row_reprobe_the_cached_format(tmp_path):
    calls, log, _, cache = _run_until(tmp_path, lambda calls, _: len(calls) >= 5, bad=3)
    assert calls == ["start", "start", "start", "probe", "start"]
    assert "cached capture format yuyv422 gave no frames 3 times, re-probing" in log and cache == "nv12"
    assert "(x264, fmt=nv12," in log.splitlines()[-1]


@needs_posix
def test_reprobe_without_any_frame_keeps_the_format(tmp_path):
    """신호가 없어 어느 포맷도 프레임을 안 주면(절전 등) mjpeg 로 굳지 않고 원래 포맷으로 계속 시도."""
    calls, log, _, cache = _run_until(tmp_path, lambda calls, _: len(calls) >= 7, bad=3, probe=0)
    assert calls == ["start"] * 3 + ["probe"] * 3 + ["start"]
    assert cache == "yuyv422" and "(x264, fmt=yuyv422," in log.splitlines()[-1]


@needs_posix
def test_healthy_ffmpeg_is_left_alone(tmp_path):
    calls, log, code, _ = _run_until(tmp_path, lambda _, ticks: ticks >= 70)
    assert calls == ["start"] and "no new video frame" not in log and "frame=" not in log
    assert code == 0


@needs_posix
@pytest.mark.parametrize("preset", PRESETS)
def test_picked_preset_is_what_gets_encoded(tmp_path, preset):
    """/config/quality 의 화질을 그대로 인코딩(모르는 값으로 보고 1080p60 으로 되돌리지 않음). LADDER=on 이면 모든 화질을 함께."""
    for name, ladder, encoded in (("one", "auto", preset), ("all", "on", " ".join(PRESETS))):
        (tmp_path / name).mkdir()
        _, log, _, _ = _run_until(tmp_path / name, lambda calls, _: "start" in calls, quality=preset, ladder=ladder)
        assert f"encoder: {encoded} (x264, fmt=yuyv422, lowlat=on)" in log
        state = (tmp_path / name / "config" / "encoder_state").read_text().split()
        assert (state[0], state[4]) == (preset, "ladder" if ladder == "on" else "single")


@needs_posix
def test_vaapi_labels_reach_ffmpeg_as_written(tmp_path):
    """필터그래프의 [이름표] 를 셸이 파일 이름 패턴으로 보면 안 됨: [1080p60] 은 "1" 이라는 파일에도 맞음."""
    (tmp_path / "1").touch()
    _, log, _, _ = _run_until(tmp_path, lambda calls, _: "start" in calls, encoder="vaapi")
    assert "all presets at once" in log
    runs = [r.split("\n")[:-1] for r in (tmp_path / "args").read_text().split("ffmpeg\n")[1:]]
    trial, real = [r for r in runs if "-filter_complex" in r]  # 시작할 때의 시험 인코딩, 실제 실행
    assert _graphs(trial) == _graphs(real) and [m for m, _ in _per_output([*trial, "-map", "1:a"])] == [f"[{p}]" for p in PRESETS]
    assert real[real.index("-vaapi_device"):] == _outputs("vaapi", *PRESETS)


@pytest.mark.parametrize("fails, encoder, said", [
    ("", "auto", ["backend vaapi(iHD) (ENCODER=auto)", "all presets at once"]),
    ("^iHD.*vaapi", "auto", ["backend vaapi(iHD) not usable", "backend vaapi(radeonsi) (ENCODER=auto)", "all presets at once"]),
    ("-b:v .* -b:v", "auto", ["backend vaapi(iHD) (ENCODER=auto)", "vaapi(iHD) cannot encode all presets at once"]),
    ("vaapi", "auto", ["backend vaapi(iHD) not usable", "backend vaapi(radeonsi) not usable", "backend nvenc (ENCODER=auto)", "all presets at once"]),
    ("vaapi|nvenc", "auto", ["backend vaapi(iHD) not usable", "backend vaapi(radeonsi) not usable", "backend nvenc not usable", "backend x264 (ENCODER=auto)"]),
    ("vaapi", "vaapi", ["backend vaapi(iHD) not usable", "backend vaapi(radeonsi) not usable", "using vaapi(iHD) anyway"])],
    ids=["intel", "amd", "one-preset-only", "nvidia", "cpu", "nothing-works"])
def test_backend_choice_and_fallbacks(tmp_path, fails, encoder, said):
    env = {**_fake_bin(tmp_path), "NO": fails, "ENCODER": encoder, "LADDER": "auto", "LIBVA_DRIVER_NAME": ""}
    out = subprocess.run([SH, str(RUN_SH), "probe"], env=env, capture_output=True, text=True, timeout=60, check=True)
    lines = out.stdout.splitlines()
    assert len(lines) == len(said) and all(want in line for want, line in zip(said, lines)), lines
