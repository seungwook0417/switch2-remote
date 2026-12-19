"""인코더 백엔드(VAAPI · NVENC · x264): 프리셋이 모든 백엔드에서 같은 뜻인지(명령 조립), x264 는 합성 영상으로 실제 인코딩."""
import json
import pathlib
import shutil
import subprocess

import pytest

RUN_SH = pathlib.Path(__file__).resolve().parent.parent / "encoder" / "run.sh"
SH = shutil.which("sh")
pytestmark = pytest.mark.skipif(SH is None, reason="sh 없음")
BACKENDS = ("vaapi", "nvenc", "x264")
# 프리셋 → (높이, fps, 비트레이트, 저지연 VBV 버퍼)
PRESETS = {"1080p60": (1080, 60, "10M", "2500k"), "1080p60-low": (1080, 60, "6M", "1500k"),
           "720p60": (720, 60, "5M", "1250k"), "720p30": (720, 30, "2.5M", "625k")}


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
        assert (("scale_vaapi=w=1280:h=720" if backend == "vaapi" else "scale=1280:720") in vf) == (height == 720)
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


def _outputs(backend, *presets):
    out = subprocess.run([SH, str(RUN_SH), "outputs", backend, "on", *presets], capture_output=True, text=True, timeout=10, check=True)
    return out.stdout.split("\n")[:-1]


def test_one_preset_goes_to_the_switch_path_whatever_it_is():
    """화질 하나만 내보낼 때(x264 · LADDER=off)는 예전처럼 switch 하나: Moonlight 와 브라우저가 같은 주소를 읽음."""
    for preset in PRESETS:
        a = _outputs("x264", preset)
        assert [x for x in a if x.startswith("rtsp://")] == ["rtsp://127.0.0.1:8554/switch"]
        assert a.count("-map") == 2


def test_all_presets_at_once_each_get_a_path():
    """네 화질을 함께 내보낼 때: 1080p60 은 switch(Moonlight), 나머지는 switch-<프리셋>. VAAPI 장치는 한 번만 만든다."""
    a = _outputs("vaapi", *PRESETS)
    assert [x for x in a if x.startswith("rtsp://")] == [
        "rtsp://127.0.0.1:8554/switch", "rtsp://127.0.0.1:8554/switch-1080p60-low",
        "rtsp://127.0.0.1:8554/switch-720p60", "rtsp://127.0.0.1:8554/switch-720p30"]
    assert a.count("-vaapi_device") == 1 and a.index("-vaapi_device") == 0
    assert [a[i + 1] for i, x in enumerate(a) if x == "-b:v"] == [PRESETS[p][2] for p in PRESETS]
    assert a.count("libopus") == 4  # 화질마다 소리도 함께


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
    assert (s["codec_name"], s["height"], s["avg_frame_rate"], s["has_b_frames"]) == ("h264", height, f"{fps}/1", 0)
    assert int(s["nb_read_frames"]) == fps
