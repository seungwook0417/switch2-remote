"""nxbt/hd_rumble.py 단위 테스트: dekuNukem rumble_data_table.md 대표 값, 모든 packet_type, hd_to_dual."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nxbt"))
import hd_rumble  # noqa: E402


def _approx(a, b, tol=1e-3):
    assert abs(a - b) <= tol, f"expected {a} ≈ {b} (tol={tol})"


def _pack_one7bit(am_lo, fm_lo, am_hi, fm_hi):
    u = (1 << 30) | ((am_lo & 0x7F) << 23) | ((fm_lo & 0x7F) << 16) | ((am_hi & 0x7F) << 9) | ((fm_hi & 0x7F) << 2)
    return u.to_bytes(4, "little")


def _pack_one5bit(lo_cmd, hi_cmd):
    u = (1 << 30) | ((lo_cmd & 0x1F) << 25) | ((hi_cmd & 0x1F) << 20)
    return u.to_bytes(4, "little")


def _pack_two5bit(lo0, hi0, lo1, hi1):
    u = (2 << 30) | ((lo0 & 0x1F) << 25) | ((hi0 & 0x1F) << 20) | ((lo1 & 0x1F) << 15) | ((hi1 & 0x1F) << 10)
    return u.to_bytes(4, "little")


def _pack_two7bit(high_select, am_xx, fm_xx, other0, lo1, hi1):
    u = (
        (2 << 30)
        | ((am_xx & 0x7F) << 23)
        | ((other0 & 0x1F) << 18)
        | ((lo1 & 0x1F) << 13)
        | ((hi1 & 0x1F) << 8)
        | ((fm_xx & 0x7F) << 1)
        | (high_select & 0x1)
    )
    assert (u & 0x3FF) != 0, "two7bit requires reserved bits [9:0] != 0"
    return u.to_bytes(4, "little")


def _pack_three5bit(lo0, hi0, lo1, hi1, lo2, hi2):
    u = (
        (3 << 30)
        | ((lo0 & 0x1F) << 25)
        | ((hi0 & 0x1F) << 20)
        | ((lo1 & 0x1F) << 15)
        | ((hi1 & 0x1F) << 10)
        | ((lo2 & 0x1F) << 5)
        | (hi2 & 0x1F)
    )
    return u.to_bytes(4, "little")


def _pack_three7bit(high_select, freq_select, xx, lo1, hi1, lo2, hi2):
    u = (
        (1 << 30)
        | ((xx & 0x7F) << 23)
        | ((lo1 & 0x1F) << 18)
        | ((hi1 & 0x1F) << 13)
        | ((lo2 & 0x1F) << 8)
        | ((hi2 & 0x1F) << 3)
        | ((freq_select & 0x1) << 2)
        | (1 << 1)  # always 1 → one7bit.reserved != 0
        | (high_select & 0x1)
    )
    return u.to_bytes(4, "little")


def test_dekunukem_neutral_and_worked_example():
    dec = hd_rumble.HdRumbleDecoder()

    # 중립: 00 01 40 40 → amp 0, lo 160Hz, hi 320Hz
    samples = dec.decode(bytes.fromhex("00014040"))
    assert len(samples) == 1
    lo_a, lo_f, hi_a, hi_f = samples[0]
    assert lo_a == 0.0 and hi_a == 0.0
    _approx(lo_f, 160.0, 1e-4)
    _approx(hi_f, 320.0, 1e-4)

    # 안전 최대(HA=0xC8, LA=0x00 0x72): 00 c9 40 72 → 진폭 1.0, lo 160Hz, hi 320Hz
    samples = dec.decode(bytes.fromhex("00c94072"))
    assert len(samples) == 1
    lo_a, lo_f, hi_a, hi_f = samples[0]
    _approx(lo_a, 1.0, 1e-6)
    _approx(hi_a, 1.0, 1e-6)
    _approx(lo_f, 160.0, 1e-4)
    _approx(hi_f, 320.0, 1e-4)

    # 과구동 영역(HA=0xFE, LA=0x80 0x7F): 00 ff c0 7f → 1.0 클램프
    samples = dec.decode(bytes.fromhex("00ffc07f"))
    assert samples[0][0] == 1.0 and samples[0][2] == 1.0

    # dekuNukem rumble_data_table.md L41-L52 예제:
    # hf=0x01a8 (794.789Hz), hf_amp=0x88 (0.501), lf=0x63 (341.485Hz), lf_amp=0x804d (0.189)
    # bytes = [0xa8, 0x89, 0xe3, 0x4d]
    samples = dec.decode(bytes.fromhex("a889e34d"))
    assert len(samples) == 1
    lo_a, lo_f, hi_a, hi_f = samples[0]
    _approx(lo_a, 0.189, 0.002)
    _approx(lo_f, 341.484924, 1e-3)
    _approx(hi_a, 0.500, 0.002)
    _approx(hi_f, 794.789001, 1e-3)


def test_dekunukem_frequency_and_amplitude_tables():
    dec = hd_rumble.HdRumbleDecoder()

    # 주파수 표 대표 값 (dekuNukem rumble_data_table.md L61-L219)
    lf_cases = [
        (0x01, 40.875885),
        (0x20, 80.0),
        (0x40, 160.0),
        (0x60, 320.0),
        (0x7F, 626.286133),
    ]
    hf_cases = [
        (0x01, 81.75177),    # HF bytes 04 00 → fm_hi = 1
        (0x20, 160.0),       # HF bytes 80 00 → fm_hi = 32
        (0x40, 320.0),       # HF bytes 00 01 → fm_hi = 64
        (0x60, 640.0),       # HF bytes 80 01 → fm_hi = 96
        (0x7F, 1252.572266), # HF bytes fc 01 → fm_hi = 127
    ]
    for (lf_idx, lf_hz), (hf_idx, hf_hz) in zip(lf_cases, hf_cases):
        lo_a, lo_f, hi_a, hi_f = dec.decode(_pack_one7bit(0, lf_idx, 0, hf_idx))[0]
        assert lo_a == 0.0 and hi_a == 0.0
        _approx(lo_f, lf_hz, 1e-3)
        _approx(hi_f, hf_hz, 1e-3)

    # 진폭 표 3개 구간(idx<16, 16<=idx<32, idx>=32) 대표 값 (dekuNukem L227-L327)
    # dekuNukem 표는 HA=0xC8 을 1.002867 로 표기하므로 0xC8=1.0 정규화와 0.3% 내 일치
    amp_cases = [
        (0,   0.000),   # HA=00
        (1,   0.010),   # HA=02 (idx < 16)
        (2,   0.012),   # HA=04
        (8,   0.033),   # HA=10
        (15,  0.112),   # HA=1e
        (16,  0.117),   # HA=20 (16 <= idx < 32)
        (27,  0.189),   # HA=36
        (32,  0.230),   # HA=40 (idx >= 32)
        (64,  0.459),   # HA=80
        (68,  0.500),   # HA=88 (정확히 0.5)
        (80,  0.648),   # HA=a0
        (96,  0.917),   # HA=c0
        (100, 1.000),   # HA=c8 (안전 최대)
    ]
    for idx, expected in amp_cases:
        lo_a, _, hi_a, _ = dec.decode(_pack_one7bit(idx, 64, idx, 64))[0]
        _approx(lo_a, expected, 0.004)
        _approx(hi_a, expected, 0.004)
    # idx=68 은 정확히 2^-1 = 0.5, idx=100 은 정확히 1.0
    _approx(dec.decode(_pack_one7bit(68, 64, 68, 64))[0][0], 0.5, 1e-6)
    _approx(dec.decode(_pack_one7bit(100, 64, 100, 64))[0][0], 1.0, 1e-6)


def test_packet_type_0_and_one5bit():
    dec = hd_rumble.HdRumbleDecoder()
    # 초기 상태 설정: lo_amp=0.5 (idx=68), lo_freq=160Hz, hi_amp=0.25 (idx=36? 정확히 idx=36: 0.03125*36-3.96875=-2.84375 → 2^-2 = 0.25)
    s = dec.decode(_pack_one7bit(68, 64, 36, 64))[0]
    _approx(s[0], 0.5, 1e-6)
    _approx(s[2], 0.25, 1e-6)

    # packet_type == 0: 0샘플 반환, 내부 상태 보존
    assert dec.decode(bytes.fromhex("12345600")) == []
    assert dec.current() == s

    # one5bit: lo=18 (Sum +0.125 amp), hi=24 (Ignore)
    s1 = dec.decode(_pack_one5bit(18, 24))
    assert len(s1) == 1
    _approx(s1[0][0], 0.5 * (2.0 ** 0.125), 1e-5)
    _approx(s1[0][1], 160.0, 1e-4)
    _approx(s1[0][2], 0.25, 1e-6)

    # one5bit: lo=15 (Substitute freq +0.1875), hi=3 (Substitute amp -1.0)
    s2 = dec.decode(_pack_one5bit(15, 3))[0]
    _approx(s2[1], 160.0 * (2.0 ** 0.1875), 1e-3)
    _approx(s2[2], min(1.0, (2.0 ** -1.0) / hd_rumble.SAFE_MAX_AMP_RAW), 1e-5)

    # one5bit: lo=0 (Default), hi=0 (Default) → 정지 + 기본 주파수
    s3 = dec.decode(_pack_one5bit(0, 0))[0]
    assert s3[0] == 0.0 and s3[2] == 0.0
    _approx(s3[1], 160.0, 1e-4)
    _approx(s3[3], 320.0, 1e-4)


def test_two5bit_and_two7bit():
    dec = hd_rumble.HdRumbleDecoder()
    # 기준 상태: lo/hi 모두 idx=68 (0.5), 160/320Hz
    dec.decode(_pack_one7bit(68, 64, 68, 64))

    # two5bit: sample0 = lo(+0.125, +0.03125)[17], hi(Ignore)[24]; sample1 = lo(-0.125, -0.03125)[31], hi(Default)[0]
    samples = dec.decode(_pack_two5bit(17, 24, 31, 0))
    assert len(samples) == 2
    _approx(samples[0][0], 0.5 * (2.0 ** 0.125), 1e-5)
    _approx(samples[0][1], 160.0 * (2.0 ** 0.03125), 1e-3)
    _approx(samples[0][2], 0.5, 1e-6)
    # sample1 에서 lo 는 다시 0.5 / 160Hz 로 복귀, hi 는 Default(0.0 / 320Hz)
    _approx(samples[1][0], 0.5, 1e-6)
    _approx(samples[1][1], 160.0, 1e-4)
    assert samples[1][2] == 0.0
    _approx(samples[1][3], 320.0, 1e-4)

    # two7bit (high_select=1): hi=7bit(idx=100, fm=96→640Hz), lo=5bit(14: freq=0→160Hz); sample1: lo=30(-0.125), hi=30(-0.125)
    s_hi = dec.decode(_pack_two7bit(1, 100, 96, 14, 30, 30))
    assert len(s_hi) == 2
    _approx(s_hi[0][2], 1.0, 1e-6)
    _approx(s_hi[0][3], 640.0, 1e-3)
    _approx(s_hi[1][0], 0.5 * (2.0 ** -0.125), 1e-5)
    _approx(s_hi[1][2], 1.0 * (2.0 ** -0.125), 1e-5)

    # two7bit (high_select=0): lo=7bit(idx=68, fm=32→80Hz), hi=5bit(0: Default); sample1: lo=24(Ignore), hi=24(Ignore)
    s_lo = dec.decode(_pack_two7bit(0, 68, 32, 0, 24, 24))
    assert len(s_lo) == 2
    _approx(s_lo[0][0], 0.5, 1e-6)
    _approx(s_lo[0][1], 80.0, 1e-3)
    assert s_lo[0][2] == 0.0
    assert s_lo[1] == s_lo[0]


def test_three5bit_and_three7bit():
    dec = hd_rumble.HdRumbleDecoder()
    dec.decode(_pack_one7bit(68, 64, 68, 64))  # 0.5 / 160Hz, 0.5 / 320Hz

    # three5bit: 3연속 증가 (+0.125 × 3 = +0.375) on lo, 3연속 감소 (-0.125 × 3 = -0.375) on hi
    s3 = dec.decode(_pack_three5bit(18, 30, 18, 30, 18, 30))
    assert len(s3) == 3
    for k in range(3):
        _approx(s3[k][0], 0.5 * (2.0 ** (0.125 * (k + 1))), 1e-5)
        _approx(s3[k][2], 0.5 * (2.0 ** (-0.125 * (k + 1))), 1e-5)

    # three7bit: 4가지 (high_select, freq_select) 조합 모두 검증
    dec.reset()
    # (0, 0): lo_amp = idx 68 (0.5), sample1: lo=18(+0.125), sample2: lo=0(Default)
    r00 = dec.decode(_pack_three7bit(0, 0, 68, 18, 24, 0, 24))
    assert len(r00) == 3
    _approx(r00[0][0], 0.5, 1e-6)
    _approx(r00[1][0], 0.5 * (2.0 ** 0.125), 1e-5)
    assert r00[2][0] == 0.0

    # (0, 1): lo_freq = fm 32 (80Hz)
    r01 = dec.decode(_pack_three7bit(0, 1, 32, 23, 24, 23, 24))  # +0.03125 twice
    _approx(r01[0][1], 80.0, 1e-3)
    _approx(r01[2][1], 80.0 * (2.0 ** 0.0625), 1e-3)

    # (1, 0): hi_amp = idx 100 (1.0)
    r10 = dec.decode(_pack_three7bit(1, 0, 100, 24, 30, 24, 30))
    _approx(r10[0][2], 1.0, 1e-6)
    _approx(r10[2][2], 2.0 ** -0.25, 1e-5)

    # (1, 1): hi_freq = fm 96 (640Hz)
    r11 = dec.decode(_pack_three7bit(1, 1, 96, 24, 25, 24, 25))  # -0.03125 twice
    _approx(r11[0][3], 640.0, 1e-3)
    _approx(r11[2][3], 640.0 * (2.0 ** -0.0625), 1e-3)


def test_dual_decoder_and_hd_to_dual():
    dual = hd_rumble.DualHdRumbleDecoder()
    # 좌: 0.5 @ 160Hz (저주파만), 우: 1.0 @ 320Hz (고주파만)
    raw_l = _pack_one7bit(68, 64, 0, 64)
    raw_r = _pack_one7bit(0, 64, 100, 64)
    pairs = dual.decode(raw_l + raw_r)
    assert len(pairs) == 1
    strong, weak = hd_rumble.hd_to_dual(*pairs[0])
    # Eden sdl_driver.cpp 감쇠 검증:
    # low: 160Hz → 1 - (160-140)/400 = 0.95 → 0.5 * 0.95 = 0.475
    # high: 320Hz → 1 - (320-200)/700 = 580/700 ≈ 0.828571 → 1.0 * 580/700
    _approx(strong, 0.5 * 0.95, 1e-5)
    _approx(weak, 580.0 / 700.0, 1e-5)

    # 경계 주파수 감쇠 검증: <=140 / <=200 은 감쇠 없음(1.0), 초고주파는 하한 0.3
    s_lo, w_lo = hd_rumble.hd_to_dual((0.8, 100.0, 0.6, 150.0), (0.0, 160.0, 0.0, 320.0))
    _approx(s_lo, 0.8, 1e-6)
    _approx(w_lo, 0.6, 1e-6)

    s_hi, w_hi = hd_rumble.hd_to_dual((1.0, 600.0, 1.0, 1200.0), (0.0, 160.0, 0.0, 320.0))
    _approx(s_hi, 0.3, 1e-6)
    _approx(w_hi, 0.3, 1e-6)

    # 양쪽 중 큰 값 선택 (감쇠 후 비교): 좌=0.8@600Hz(0.24), 우=0.5@140Hz(0.5) → 0.5
    s_pick, _ = hd_rumble.hd_to_dual((0.8, 600.0, 0.0, 320.0), (0.5, 140.0, 0.0, 320.0))
    _approx(s_pick, 0.5, 1e-6)

    # 비대칭 샘플 수: 좌=packet_type 0 (0샘플, 이전 0.5 유지), 우=three5bit (3샘플: 1.0 → 0.5 → 0.0)
    raw_l0 = bytes.fromhex("00000000")
    raw_r3 = _pack_three5bit(24, 1, 24, 24, 24, 0)  # hi: Sub 0.0(1.0) → Ignore(1.0) → Default(0.0)
    pairs3 = dual.decode(raw_l0 + raw_r3)
    assert len(pairs3) == 3
    # 좌는 0.5 유지, 우는 [1.0, 1.0, 0.0]
    _approx(pairs3[0][0][0], 0.5, 1e-6)
    _approx(pairs3[2][0][0], 0.5, 1e-6)
    _approx(pairs3[0][1][2], 1.0, 1e-6)
    assert pairs3[2][1][2] == 0.0

    # peak_samples: 3샘플 중 피크 추출
    rumble_lr, lh = hd_rumble.peak_samples(pairs3)
    assert rumble_lr == [0.5, 1.0]
    assert lh == [round(0.5 * 0.95, 2), round(580.0 / 700.0, 2)]


def test_5bit_clamping():
    dec = hd_rumble.HdRumbleDecoder()
    # MinAmplitude(-8.0) 에서 계속 감소해도 -8.0 유지, MaxAmplitude(0.0) 에서 계속 증가해도 0.0 유지
    for _ in range(10):
        dec.decode(_pack_one5bit(30, 30))
    assert dec.lo_amp_log == hd_rumble.MIN_AMP
    assert dec.current()[0] == 0.0

    dec.decode(_pack_one5bit(1, 1))  # Substitute 0.0
    for _ in range(10):
        dec.decode(_pack_one5bit(18, 18))
    assert dec.lo_amp_log == hd_rumble.MAX_AMP
    assert dec.current()[0] == 1.0

    # MinFrequency(-2.0) / MaxFrequency(+2.0) 클램프
    dec.decode(_pack_one7bit(0, 0, 0, 127))
    dec.decode(_pack_one5bit(25, 23))  # lo -0.03125, hi +0.03125
    assert dec.lo_freq_log == hd_rumble.MIN_FREQ
    assert dec.hi_freq_log == hd_rumble.MAX_FREQ
    _approx(dec.current()[1], 40.0, 1e-4)
    _approx(dec.current()[3], 1280.0, 1e-3)


TESTS = [
    test_dekunukem_neutral_and_worked_example,
    test_dekunukem_frequency_and_amplitude_tables,
    test_packet_type_0_and_one5bit,
    test_two5bit_and_two7bit,
    test_three5bit_and_three7bit,
    test_dual_decoder_and_hd_to_dual,
    test_5bit_clamping,
]


if __name__ == "__main__":
    for fn in TESTS:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"ALL PASS ({len(TESTS)}/{len(TESTS)})")
