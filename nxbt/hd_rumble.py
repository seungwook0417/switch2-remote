# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (c) 2020-2026 ndeadly (MissionControl: HD rumble decoder, GPL-2.0-only)
# Copyright 2018 Citra Emulator Project (yuzu: rumble frequency attenuation, GPL-2.0-or-later, used here under GPL-2.0)
# Copyright (c) 2026 seungwook0417 (Python port)
#
# This program is free software; you can redistribute it and/or modify it under the terms and
# conditions of the GNU General Public License, version 2, as published by the Free Software Foundation.
# This program is distributed in the hope it will be useful, but WITHOUT ANY WARRANTY; without even the
# implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE-GPL-2.0.txt.
#
# 이 저장소의 다른 파일은 MIT 이고, 이 파일만 GPL-2.0-only 이다.
# 그래서 server.py 는 이 파일을 불러오지 않고(import) 별도 프로그램으로 띄워 표준 입출력으로만 묻고 답을 받는다.
"""Nintendo Switch HD 진동 디코더 및 dual-rumble 변환 프로그램 (순수 Python, 외부 의존성 없음). 쓰는 법은 main().

디코더 원본:
  ndeadly/MissionControl
  - mc_mitm/source/controllers/switch_hd_rumble_types.hpp (L21-L107)
  - mc_mitm/source/controllers/switch_hd_rumble_decoder.cpp (L22-L311)
  - mc_mitm/source/controllers/switch_vibration_processor.cpp (L23-L48)

주파수 감쇠 원본:
  yuzu (GPL-2.0-or-later, PR #10119 "Improve emulation of HD Rumble")
  - src/input_common/drivers/sdl_driver.cpp RumblePlay (L111-L134)
"""

from __future__ import annotations

import json
import sys

# MissionControl switch_hd_rumble_decoder.cpp L22-L31
MIN_AMP = -8.0
MAX_AMP = 0.0
DEFAULT_AMP = MIN_AMP

MIN_FREQ = -2.0
MAX_FREQ = 2.0
DEFAULT_FREQ = 0.0

CENTER_FREQ_HIGH = 320.0
CENTER_FREQ_LOW = 160.0

# MissionControl switch_hd_rumble_decoder.cpp L33-L55
_EXP2_RES = 1.0 / 32.0
_EXP2_START = min(MIN_AMP, MIN_FREQ)  # -8.0
_EXP2_END = max(MAX_AMP, MAX_FREQ)    #  2.0
_EXP2_LEN = int((abs(_EXP2_END - _EXP2_START) + _EXP2_RES) / _EXP2_RES)  # 321
_AMP_THRESHOLD = -7.9375

EXP2_LOOKUP: tuple[float, ...] = tuple(
    2.0 ** (_EXP2_START + i * _EXP2_RES)
    if (_EXP2_START + i * _EXP2_RES) >= _AMP_THRESHOLD
    else 0.0
    for i in range(_EXP2_LEN)
)


def _lookup_exp2(val: float) -> float:
    idx = int((val - _EXP2_START) / _EXP2_RES)
    if idx < 0:
        idx = 0
    elif idx >= _EXP2_LEN:
        idx = _EXP2_LEN - 1
    return EXP2_LOOKUP[idx]


# MissionControl switch_hd_rumble_decoder.cpp L57-L83
AM_7BIT_LOOKUP: tuple[float, ...] = tuple(
    -8.0 if i == 0
    else (0.25 * i - 7.75 if i < 16
          else (0.0625 * i - 4.9375 if i < 32
                else 0.03125 * i - 3.96875))
    for i in range(128)
)

FM_7BIT_LOOKUP: tuple[float, ...] = tuple(
    0.03125 * i - 2.0 for i in range(128)
)

# Switch 안전 최대 진폭(dekuNukem HA=0xC8 / LA=0x00 0x72, 7bit idx=100)을 1.0 으로 정규화
# (idx=100 → log2=-0.84375 → 2^-0.84375 ≈ 0.557193; idx=127 은 하드웨어 과구동 1.80x)
SAFE_MAX_AMP_IDX = 100
SAFE_MAX_AMP_RAW = _lookup_exp2(AM_7BIT_LOOKUP[SAFE_MAX_AMP_IDX])

# MissionControl switch_hd_rumble_decoder.cpp L85-L132
_IGNORE = 0
_DEFAULT = 1
_SUBSTITUTE = 2
_SUM = 3

# (am_action, fm_action, am_offset, fm_offset)
COMMAND_TABLE: tuple[tuple[int, int, float, float], ...] = (
    (_DEFAULT,    _DEFAULT,     0.0,      0.0),      # 0
    (_SUBSTITUTE, _IGNORE,      0.0,      0.0),      # 1
    (_SUBSTITUTE, _IGNORE,     -0.5,      0.0),      # 2
    (_SUBSTITUTE, _IGNORE,     -1.0,      0.0),      # 3
    (_SUBSTITUTE, _IGNORE,     -1.5,      0.0),      # 4
    (_SUBSTITUTE, _IGNORE,     -2.0,      0.0),      # 5
    (_SUBSTITUTE, _IGNORE,     -2.5,      0.0),      # 6
    (_SUBSTITUTE, _IGNORE,     -3.0,      0.0),      # 7
    (_SUBSTITUTE, _IGNORE,     -3.5,      0.0),      # 8
    (_SUBSTITUTE, _IGNORE,     -4.0,      0.0),      # 9
    (_SUBSTITUTE, _IGNORE,     -4.5,      0.0),      # 10
    (_SUBSTITUTE, _IGNORE,     -5.0,      0.0),      # 11
    (_IGNORE,     _SUBSTITUTE,  0.0,     -0.375),    # 12
    (_IGNORE,     _SUBSTITUTE,  0.0,     -0.1875),   # 13
    (_IGNORE,     _SUBSTITUTE,  0.0,      0.0),      # 14
    (_IGNORE,     _SUBSTITUTE,  0.0,      0.1875),   # 15
    (_IGNORE,     _SUBSTITUTE,  0.0,      0.375),    # 16
    (_SUM,        _SUM,         0.125,    0.03125),  # 17
    (_SUM,        _IGNORE,      0.125,    0.0),      # 18
    (_SUM,        _SUM,         0.125,   -0.03125),  # 19
    (_SUM,        _SUM,         0.03125,  0.03125),  # 20
    (_SUM,        _IGNORE,      0.03125,  0.0),      # 21
    (_SUM,        _SUM,         0.03125, -0.03125),  # 22
    (_IGNORE,     _SUM,         0.0,      0.03125),  # 23
    (_IGNORE,     _IGNORE,      0.0,      0.0),      # 24
    (_IGNORE,     _SUM,         0.0,     -0.03125),  # 25
    (_SUM,        _SUM,        -0.03125,  0.03125),  # 26
    (_SUM,        _IGNORE,     -0.03125,  0.0),      # 27
    (_SUM,        _SUM,        -0.03125, -0.03125),  # 28
    (_SUM,        _SUM,        -0.125,    0.03125),  # 29
    (_SUM,        _IGNORE,     -0.125,    0.0),      # 30
    (_SUM,        _SUM,        -0.125,   -0.03125),  # 31
)


def _apply_cmd(action: int, offset: float, cur: float, default: float, lo: float, hi: float) -> float:
    if action == _IGNORE:
        return cur
    if action == _SUBSTITUTE:
        return offset
    if action == _SUM:
        v = cur + offset
        if v < lo:
            return lo
        if v > hi:
            return hi
        return v
    return default


def _norm_amp(raw_amp: float) -> float:
    if raw_amp <= 0.0:
        return 0.0
    v = raw_amp / SAFE_MAX_AMP_RAW
    return 1.0 if v > 1.0 else v


Sample = tuple[float, float, float, float]


class HdRumbleDecoder:
    """한쪽(좌 또는 우) HD 진동 4바이트 LE 상태 디코더.

    원본: MissionControl mc_mitm/source/controllers/switch_hd_rumble_decoder.cpp (L153-L311).
    """

    __slots__ = ("lo_amp_log", "lo_freq_log", "hi_amp_log", "hi_freq_log")

    def __init__(self) -> None:
        self.lo_amp_log = DEFAULT_AMP
        self.lo_freq_log = DEFAULT_FREQ
        self.hi_amp_log = DEFAULT_AMP
        self.hi_freq_log = DEFAULT_FREQ

    def reset(self) -> None:
        self.lo_amp_log = DEFAULT_AMP
        self.lo_freq_log = DEFAULT_FREQ
        self.hi_amp_log = DEFAULT_AMP
        self.hi_freq_log = DEFAULT_FREQ

    def _apply_5bit_lo(self, code: int) -> None:
        am_act, fm_act, am_off, fm_off = COMMAND_TABLE[code]
        self.lo_amp_log = _apply_cmd(am_act, am_off, self.lo_amp_log, DEFAULT_AMP, MIN_AMP, MAX_AMP)
        self.lo_freq_log = _apply_cmd(fm_act, fm_off, self.lo_freq_log, DEFAULT_FREQ, MIN_FREQ, MAX_FREQ)

    def _apply_5bit_hi(self, code: int) -> None:
        am_act, fm_act, am_off, fm_off = COMMAND_TABLE[code]
        self.hi_amp_log = _apply_cmd(am_act, am_off, self.hi_amp_log, DEFAULT_AMP, MIN_AMP, MAX_AMP)
        self.hi_freq_log = _apply_cmd(fm_act, fm_off, self.hi_freq_log, DEFAULT_FREQ, MIN_FREQ, MAX_FREQ)

    def _apply_5bit_pair(self, lo_code: int, hi_code: int) -> None:
        self._apply_5bit_lo(lo_code)
        self._apply_5bit_hi(hi_code)

    def current(self) -> Sample:
        """현재 출력 (lo_amp, lo_freq, hi_amp, hi_freq).
        진폭은 선형 0..1(0xC8 상당 = 1.0), 주파수는 Hz."""
        lo_amp = _norm_amp(_lookup_exp2(self.lo_amp_log))
        lo_freq = _lookup_exp2(self.lo_freq_log) * CENTER_FREQ_LOW
        hi_amp = _norm_amp(_lookup_exp2(self.hi_amp_log))
        hi_freq = _lookup_exp2(self.hi_freq_log) * CENTER_FREQ_HIGH
        return (lo_amp, lo_freq, hi_amp, hi_freq)

    def decode(self, raw4: bytes | bytearray | memoryview | int) -> list[Sample]:
        """4바이트 LE(또는 uint32) → 0..3개 샘플 [(lo_amp, lo_freq, hi_amp, hi_freq), ...]."""
        if isinstance(raw4, int):
            u = raw4 & 0xFFFFFFFF
        else:
            if len(raw4) != 4:
                raise ValueError(f"expected 4 bytes, got {len(raw4)}")
            u = int.from_bytes(raw4, "little")

        # MissionControl switch_hd_rumble_types.hpp L33-L97, switch_hd_rumble_decoder.cpp L162-L192
        packet_type = (u >> 30) & 0x3
        if packet_type == 0:
            return []

        if packet_type == 1:
            if (u & 0xFFFFF) == 0:
                # one5bit: [31:30]=1 [29:25]=lo [24:20]=hi [19:0]=0
                self._apply_5bit_pair((u >> 25) & 0x1F, (u >> 20) & 0x1F)
                return [self.current()]
            if (u & 0x3) == 0:
                # one7bit: [31:30]=1 [29:23]=am_lo [22:16]=fm_lo [15:9]=am_hi [8:2]=fm_hi [1:0]=0
                self.lo_amp_log = AM_7BIT_LOOKUP[(u >> 23) & 0x7F]
                self.lo_freq_log = FM_7BIT_LOOKUP[(u >> 16) & 0x7F]
                self.hi_amp_log = AM_7BIT_LOOKUP[(u >> 9) & 0x7F]
                self.hi_freq_log = FM_7BIT_LOOKUP[(u >> 2) & 0x7F]
                return [self.current()]
            # three7bit: [31:30]=1 [29:23]=xx_7bit [22:18]=lo1 [17:13]=hi1 [12:8]=lo2 [7:3]=hi2 [2]=freq_sel [1]=1 [0]=hi_sel
            xx = (u >> 23) & 0x7F
            high_select = u & 0x1
            freq_select = (u >> 2) & 0x1
            if high_select:
                if freq_select:
                    self.hi_freq_log = FM_7BIT_LOOKUP[xx]
                else:
                    self.hi_amp_log = AM_7BIT_LOOKUP[xx]
            else:
                if freq_select:
                    self.lo_freq_log = FM_7BIT_LOOKUP[xx]
                else:
                    self.lo_amp_log = AM_7BIT_LOOKUP[xx]
            s0 = self.current()
            self._apply_5bit_pair((u >> 18) & 0x1F, (u >> 13) & 0x1F)
            s1 = self.current()
            self._apply_5bit_pair((u >> 8) & 0x1F, (u >> 3) & 0x1F)
            s2 = self.current()
            return [s0, s1, s2]

        if packet_type == 2:
            if (u & 0x3FF) == 0:
                # two5bit: [31:30]=2 [29:25]=lo0 [24:20]=hi0 [19:15]=lo1 [14:10]=hi1 [9:0]=0
                self._apply_5bit_pair((u >> 25) & 0x1F, (u >> 20) & 0x1F)
                s0 = self.current()
                self._apply_5bit_pair((u >> 15) & 0x1F, (u >> 10) & 0x1F)
                s1 = self.current()
                return [s0, s1]
            # two7bit: [31:30]=2 [29:23]=am_xx [22:18]=5bit_other0 [17:13]=lo1 [12:8]=hi1 [7:1]=fm_xx [0]=hi_sel
            am_xx = (u >> 23) & 0x7F
            fm_xx = (u >> 1) & 0x7F
            other0 = (u >> 18) & 0x1F
            if u & 0x1:
                self.hi_amp_log = AM_7BIT_LOOKUP[am_xx]
                self.hi_freq_log = FM_7BIT_LOOKUP[fm_xx]
                self._apply_5bit_lo(other0)
            else:
                self.lo_amp_log = AM_7BIT_LOOKUP[am_xx]
                self.lo_freq_log = FM_7BIT_LOOKUP[fm_xx]
                self._apply_5bit_hi(other0)
            s0 = self.current()
            self._apply_5bit_pair((u >> 13) & 0x1F, (u >> 8) & 0x1F)
            s1 = self.current()
            return [s0, s1]

        # packet_type == 3 → three5bit: [31:30]=3 [29:25]=lo0 [24:20]=hi0 [19:15]=lo1 [14:10]=hi1 [9:5]=lo2 [4:0]=hi2
        self._apply_5bit_pair((u >> 25) & 0x1F, (u >> 20) & 0x1F)
        s0 = self.current()
        self._apply_5bit_pair((u >> 15) & 0x1F, (u >> 10) & 0x1F)
        s1 = self.current()
        self._apply_5bit_pair((u >> 5) & 0x1F, u & 0x1F)
        s2 = self.current()
        return [s0, s1, s2]


class DualHdRumbleDecoder:
    """좌·우 각각 상태를 유지하는 8바이트 Switch HD 진동 디코더."""

    __slots__ = ("left", "right")

    def __init__(self) -> None:
        self.left = HdRumbleDecoder()
        self.right = HdRumbleDecoder()

    def reset(self) -> None:
        self.left.reset()
        self.right.reset()

    def current(self) -> tuple[Sample, Sample]:
        return (self.left.current(), self.right.current())

    def decode(self, raw8: bytes | bytearray | memoryview) -> list[tuple[Sample, Sample]]:
        """8바이트(좌4·우4) → 0..3개 (L, R) 샘플 쌍.
        한쪽이 0샘플이면 MissionControl SwitchVibrationProcessor (L23-L35) 처럼 현재 값을 유지."""
        if len(raw8) != 8:
            raise ValueError(f"expected 8 bytes, got {len(raw8)}")
        ls = self.left.decode(raw8[:4])
        rs = self.right.decode(raw8[4:8])
        n = max(len(ls), len(rs))
        if n == 0:
            return []
        l_fallback = ls[-1] if ls else self.left.current()
        r_fallback = rs[-1] if rs else self.right.current()
        return [
            (ls[i] if i < len(ls) else l_fallback, rs[i] if i < len(rs) else r_fallback)
            for i in range(n)
        ]


def _attenuate_low(amp: float, freq: float) -> float:
    # yuzu src/input_common/drivers/sdl_driver.cpp RumblePlay (L113-L122)
    if amp <= 0.0:
        return 0.0
    scale = 1.0 if freq <= 140.0 else max(1.0 - (freq - 140.0) / 400.0, 0.3)
    v = amp * scale
    return 1.0 if v > 1.0 else v


def _attenuate_high(amp: float, freq: float) -> float:
    # yuzu src/input_common/drivers/sdl_driver.cpp RumblePlay (L115-L134)
    if amp <= 0.0:
        return 0.0
    scale = 1.0 if freq <= 200.0 else max(1.0 - (freq - 200.0) / 700.0, 0.3)
    v = amp * scale
    return 1.0 if v > 1.0 else v


def hd_to_dual(left: Sample, right: Sample) -> tuple[float, float]:
    """좌·우 HD 진동 샘플 (lo_amp, lo_freq, hi_amp, hi_freq) → (strong, weak) 0..1.

    strong = 저주파, weak = 고주파, 양쪽 중 큰 값.
    주파수 감쇠: yuzu src/input_common/drivers/sdl_driver.cpp RumblePlay (L111-L134).
    ERM 보정 곡선은 클라이언트(app.js)에서 패드 종류별로 적용한다.
    """
    strong = max(_attenuate_low(left[0], left[1]), _attenuate_low(right[0], right[1]))
    weak = max(_attenuate_high(left[2], left[3]), _attenuate_high(right[2], right[3]))
    return (strong, weak)


def levels(left: Sample, right: Sample) -> list[float]:
    """좌·우 샘플 하나 → [왼쪽, 오른쪽, strong, weak] (0..1)."""
    return [max(left[0], left[2]), max(right[0], right[2]), *hd_to_dual(left, right)]


def main() -> None:
    """한 줄 묻고 한 줄 답함.
    물음: "<자리> <new|same> <8바이트 리포트를 이어 붙인 16진수>". new 면 그 자리의 상태를 처음으로 되돌리고 시작.
    답: 리포트마다 샘플 0~3개의 JSON. 샘플 = [왼쪽, 오른쪽, strong, weak]."""
    seats: dict[str, DualHdRumbleDecoder] = {}
    for line in sys.stdin:
        seat, state, data = line.split()
        dec = seats.setdefault(seat, DualHdRumbleDecoder())
        if state == "new":
            dec.reset()
        raw = bytes.fromhex(data)
        print(json.dumps([[levels(*pair) for pair in dec.decode(raw[i:i + 8])] for i in range(0, len(raw), 8)]), flush=True)


if __name__ == "__main__":
    main()
