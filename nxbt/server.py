"""입력 브리지: PWA(WebSocket) → nxbt Pro 컨트롤러 또는 조이콘(옆으로 잡기) → Switch 2 (블루투스 직결).
PWA 정적 파일과 mediamtx WHEP 시그널링 프록시도 같은 출처(127.0.0.1:8080)에서 제공한다."""
import asyncio
import collections
import hmac
from dataclasses import dataclass, field
import inspect
import io
import ipaddress
import json
import math
import multiprocessing
import os
from pathlib import Path
import queue
import re
import secrets
import struct
import subprocess
import sys
import threading
import time
import traceback
from urllib.parse import quote, urljoin, urlsplit
import zipfile

import aiohttp
from aiohttp import web
import nxbt

try:
    from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription
    HAS_AIORTC = True
    _AIORTC_ERR = None
except Exception as _err:
    RTCConfiguration = RTCIceServer = RTCPeerConnection = RTCSessionDescription = None
    HAS_AIORTC = False
    _AIORTC_ERR = _err

WEB = Path(__file__).parent / "web"
FILES = {"": "index.html", "index.html": "index.html", "i18n.js": "i18n.js",
         "keyboard.js": "keyboard.js", "padmotion.js": "padmotion.js", "app.js": "app.js", "touch.js": "touch.js", "sharpen.js": "sharpen.js",
         "manifest.webmanifest": "manifest.webmanifest", "icon.svg": "icon.svg",
         "icon-180.png": "icon-180.png", "icon-192.png": "icon-192.png", "icon-512.png": "icon-512.png",
         "apple-touch-icon.png": "icon-180.png"}  # iOS 가 메타 태그 없이도 루트에서 찾는 경로
WHEP = "http://127.0.0.1:8889/{}/whep"  # {}: mtx_path()
BUTTONS = {"A", "B", "X", "Y", "L", "R", "ZL", "ZR", "PLUS", "MINUS", "HOME", "CAPTURE",
           "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"}
VALID_BUTTONS = BUTTONS | {"LS", "RS"}
HZ = 120            # nxbt 패킷은 1사이클만 유효: Pro 컨트롤러 주기로 계속 다시 넣어야 버튼이 유지됨
STALE_SEC = 0.3     # 이 시간 동안 입력이 없으면 중립으로 (네트워크 끊김 시 버튼 눌린 채 고정 방지)
USER_ACTIVE_SEC = 3.0  # 상태 보고의 자리별 사용자 수 집계 윈도우
PUMP_FAIL_LIMIT = HZ * 3  # pump 가 이만큼(약 3초) 연달아 실패하면 프로세스를 끝내 컨테이너 재시작에 맡김
RETRY_SEC = 45      # 재접속 모드에서 이만큼 끊겨 있으면 그 자리 컨트롤러를 재생성해 재시도
RETRY_MAX_SEC = 300 # 계속 끊겨 있으면(스위치 절전 등) 재시도 간격을 두 배씩 여기까지 늘림: 잦은 재생성이 bluetoothd 를 멈추게 함
RETRY_NOW_GAP_SEC = 10  # 즉시 재시도(페이지를 엶 · 끊긴 자리의 버튼을 누름)는 앞선 시도에서 이만큼 지난 뒤에만
WAKE_ADV_SEC = 2    # 깨우기 광고를 내보내는 시간
WAKE_GAP_SEC = 10   # 깨우기는 이 간격에 한 번만
WAKE_RETRY_SEC = 60  # 깨운 뒤 이 시간 동안은 재접속 시도가 실패하는 대로 곧바로 다시 시도 (스위치가 받아 주는 첫 시점에 붙도록)
WAKE_RETRY_GAP_SEC = 3  # 그동안의 재시도 사이 최소 간격
QUICK_RETRY_GAPS = (3, 4, 5)  # 깨어 있는 스위치에 재접속이 안 된 경우(재시작 직후의 첫 자리 등) 이 간격으로 다시 시도하고, 다 쓰면 RETRY_SEC 로. 연결되면 처음부터
AWAKE_SEC = 5  # 답 없는 호출 하나의 길이(Page Timeout 5.12초): 다른 자리가 붙은 지 이만큼 지났는데 답이 없으면 스위치는 깨어 있고 호출만 놓친 것
TURN_GATHER_SEC = 0.3  # 여러 자리가 한꺼번에 끊기면 자리마다 조금씩 늦게 알게 됨: 이만큼 모은 뒤 낮은 자리부터
STABLE_SEC = 10  # 붙은 지 이 안에 끊기면 스위치가 받지 않는 화면(다른 종류만 받는 게임 등)일 수 있음
FLAP_FREE = 2  # 그런 끊김이 이보다 이어지면 다음 재연결을 FLAP_SEC 부터 두 배씩 RETRY_MAX_SEC 까지 미룸
FLAP_SEC = 15
PLAYER_HOLD_SEC = 2  # 스위치가 준 번호는 이만큼 그대로일 때만 알림: 붙는 도중 다른 번호가 잠깐 스침
SETTLE_SEC = 1  # 앞 자리가 붙고 이만큼 지나야 다음 자리를 시작: 재시작 직후에는 이전 프로세스가 남긴 링크로 붙었다가 약 0.5초 뒤 끊김
LINK_GONE_SEC = 5  # 이전 링크가 사라지기를 기다리는 한계: 소켓을 닫으면 커널이 2초(스위치가 건 링크는 4초) 뒤에 끊음
WAKE_HOLD_SEC = 20  # 깨운 뒤 이 시간 동안은 스위치가 덜 깨 답이 없어도 낮은 자리가 먼저 붙기를 기다림
WAKE_SCAN_SEC = 30  # 깨우기 등록: 컨트롤러의 깨우기 광고를 기다리는 최대 시간
# 재연결 실패의 errno 이름 → 이유. 리눅스 bt_to_errno()(net/bluetooth/lib.c)에서 뜻이 분명한 것만 나누고, 여기 없으면 "other"
FAIL_WHY = {
    "EHOSTDOWN": "silent",      # HCI 0x04 Page Timeout: 불러도 답이 없음 (절전 · 전원 꺼짐 · 거리)
    "ETIMEDOUT": "silent",      # 0x08 · 0x10: 붙는 도중에 답이 끊김
    "ECONNREFUSED": "refused",  # 0x0d~0x0f, L2CAP 연결 거절
    "EACCES": "refused",        # 0x05 인증 실패 · 0x18 페어링 거절
    "EBADE": "refused",         # 0x06 스위치에 이 컨트롤러의 키가 없음 (본체에서 등록을 지움)
}
FAIL_LOG = {"silent": "스위치 응답 없음, 절전·꺼짐", "refused": "스위치가 연결을 거절함, 페어링 문제", "kicked": "스위치가 지금 이 자리를 받지 않음", "other": "기타"}
RUMBLE_KEEPALIVE_SEC = 0.06     # 진동 중 유지 전송 주기 (클라이언트 100ms duration 대비 60ms)
RUMBLE_PEAK_WINDOW_SEC = 0.015  # 15ms(최대 3샘플) 피크 후 꼬리 상태 정착 대기
RUMBLE_FALLBACK_POLL_SEC = 0.005  # 파이프 미사용 시 200Hz 폴링 폴백
RUMBLE_PIPE_WATCH_SEC = 0.01    # 파이프 활성 시 keepalive·끊김 감시 주기

# Switch IMU raw 변환 (출처: dekuNukem/Nintendo_Switch_Reverse_Engineering imu_sensor_notes.md)
# SPI 0x6020 공장 캘리브레이션 원점=0, 가속 계수=0x4000(16384), 자이로 계수=0x343B(13371) 기준:
#   가속(±8G): acc_coeff = 4.0 / 16384 = 1/4096 G/LSB → 4096 LSB/G
#   자이로(±2000dps, LSM6DS3 포화 방지 70 mdps/LSB): gyro_cal_coeff = 936.0 / 13371 dps/LSB → 13371/936 ≈ 14.285 LSB/dps
IMU_ACCEL_SCALE = 4096.0
IMU_GYRO_SCALE = 13371.0 / 936.0
IMU_ACCEL_MAX_G = 8.0
IMU_GYRO_MAX_DPS = 2000.0
IMU_REST = (0.0, 0.0, 1.0, 0.0, 0.0, 0.0)  # 평평히 놓인 Pro 컨트롤러(az=+1G, 나머지 0)
IMU_STALE_SEC = 0.3
IMU_PUSH_INTERVAL_SEC = 1.0 / 60.0
SHAKE_HZ = 6.0
SHAKE_ACCEL_G = 2.5
SHAKE_GYRO_DPS = 120.0
SHAKE_DT_SEC = 0.005  # 0x30 리포트 내 3프레임 간격(5ms)

# 컨트롤러 종류는 볼륨에 저장. 종류를 바꾸면 Switch 에 새로 등록해야 하므로 다음 시작은 페어링 대기
MODES = {"pro": nxbt.PRO_CONTROLLER, "joycon_l": nxbt.JOYCON_L, "joycon_r": nxbt.JOYCON_R}
BT_DIR = Path("/var/lib/bluetooth")
SYS_BT = Path("/sys/class/bluetooth")
CFG = BT_DIR / "switch2-remote.json"
_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# 화질 프리셋·저지연 인코딩: 공유 볼륨(/config/*)에 쓰면 encoder/run.sh 가 감지해 ffmpeg 를 재시작
QUALITIES = ("1080p60", "1080p60-low", "720p60", "720p30", "540p30")
DEFAULT_QUALITY = "1080p60"
QUALITY_FILE = Path("/config/quality")
LOWLAT_VALUES = ("on", "off")
DEFAULT_LOWLAT = "on"
LOWLAT_FILE = Path("/config/lowlat")
# 자동 화질 조절: QUALITY_FILE 은 인코더가 지금 쓰는 프리셋, QUALITY_USER_FILE 은 사용자가 고른 프리셋(올릴 수 있는 한계).
# 인코더가 모든 화질을 함께 내보내면(ladder) 기기마다 따로 조절하고 QUALITY_FILE 은 고른 프리셋 그대로 둠
QUALITY_USER_FILE = Path("/config/quality-user")
AUTOQ_VALUES = ("on", "off")
DEFAULT_AUTOQ = "on"
AUTOQ_FILE = Path("/config/autoq")
NET_BAD_LOSS = 0.02      # 웹의 "네트워크 불안정" 표시와 같은 기준 (최근 10초 영상 손실 · 영상 왕복 시간)
NET_BAD_RTT_MS = 150
NET_REPORT_TTL = 12.0    # 시청 기기는 5초마다 보고: 이보다 오래된 보고는 버림
AUTOQ_DOWN_SEC = 15.0    # 나쁨이 이만큼 이어지면 한 단계 내림
AUTOQ_UP_SEC = 60.0      # 좋음이 이만큼 이어지면 한 단계 올림
AUTOQ_UP_MAX_SEC = 480.0  # 올린 직후 다시 내려가면 다음 올림까지 기다리는 시간을 두 배씩 늘리는 한계. 끊긴 기기의 화질을 기억하는 시간이기도 함
AUTOQ_START = {"bad_since": None, "good_since": None, "last_up": None, "up_wait": AUTOQ_UP_SEC}

# 친구에게 줄 링크(관전 · 자리 N): TOKEN 을 켠 설치에서만 쓰임. 관리자(TOKEN 으로 들어온 사람)만 만들고 지움
LINKS_FILE = Path("/config/links")
MAX_LINKS = 32
LINK_TTLS = (3600, 86400, 604800)  # 고를 수 있는 만료(초): 1시간 · 24시간 · 7일. 없으면 만료 없음
MAX_LINK_VIDEO = 16  # 링크 하나로 동시에 볼 수 있는 영상 세션 (다시 붙을 때마다 하나씩 늘어 오래된 것부터 끊김)
ADMIN = ("admin", None, None)  # (역할, 자리, 링크 토큰)
# 링크(관전 · 자리)로 들어온 접속이 보낼 수 있는 WS 키: 이 밖의 키가 하나라도 있으면 그 메시지를 버림.
# 허용 목록이라 관리자용 키를 새로 더해도 여기 넣지 않는 한 링크에는 닫혀 있음
LINK_KEYS = frozenset(("ping", "dc_offer", "net", "seat", "b", "l", "r", "m", "shake", "held", "s", "seq"))
# 자리 링크의 입력에서 빼는 버튼: 본체 메뉴 · 게임 종료 · 캡처는 관리자만 (메시지는 버리지 않고 이 버튼만 뺌)
ADMIN_BUTTONS = frozenset(("HOME", "CAPTURE"))

# 진단 화면(/diag): 실행 중인 서비스가 남긴 상태만 읽는다 (장치를 열거나 서비스를 멈추지 않음)
VERSION = "0.8.1"  # 릴리즈 때 CHANGELOG 와 함께 올림 (tests/test_compose.py 가 어긋남을 잡음)
SYS_V4L = Path("/sys/class/video4linux")
SYS_RFKILL = Path("/sys/class/rfkill")
ENCODER_STATE_FILE = Path("/config/encoder_state")  # 인코더가 ffmpeg 를 띄울 때 쓰는 "프리셋 캡처포맷 저지연 백엔드 ladder|single"
MTX_PATHS_API = "http://127.0.0.1:9997/v3/paths/list"
# shortcut: 포트 고정(encoder/run.sh 의 -progress 주소와 같아야 함), 겹치는 호스트가 나오면 환경변수로
ENC_PROGRESS_PORT = 8990
LOG_LINE_MAX = 500
LOG_RING = collections.deque(maxlen=2000)  # 이 서버가 stdout·stderr 에 남긴 최근 줄 (로그 묶음용, 약 1MB 이내)
BUNDLE_FILE_MAX = 1 << 20  # 로그 묶음에 넣는 파일 하나의 상한(글자): 넘으면 끝쪽(최근)만 남김
ENC_FRESH_SEC = 3.0  # ffmpeg 진행 보고(0.5초마다)가 이만큼 끊기면 인코더가 멈춘 것으로 봄


@dataclass
class Slot:
    """블루투스 어댑터 1개에 대응하는 컨트롤러 자리 상태."""
    slot_id: int
    adapter_path: str
    hci: str
    mac: str | None
    mode: str
    pair: bool
    addrs: list[str]
    idx: int | None
    last_seen: float
    probed: float = float("-inf")
    retry_after: float = RETRY_SEC
    wake_until: float = float("-inf")  # 깨운 뒤 빠른 재시도를 이어 갈 기한
    quick: int = 0  # 연결이 끊긴 뒤 쓴 빠른 재시도(QUICK_RETRY_GAPS) 횟수
    due: tuple | None = None  # 재연결할 차례를 기다리는 중 (이 시각부터, 이유)
    turns: int = 0  # 끊긴 뒤 받은 차례 수: 답 없는 앞 자리가 거듭 줄을 서도 뒤 자리가 막히지 않게 적게 받은 자리부터
    awake: bool = False  # 스위치가 방금까지 깨어 있었음 (연결을 끊음 · 거절함, 이전 링크가 남아 있었음): 이어서 답이 없는 호출 하나는 놓친 것으로 봄
    queued: list = field(default_factory=list, repr=False)  # 재생성하는 동안 사용자가 내린 명령 (끝나는 대로 실행)
    connected_at: float = float("-inf")
    flaps: int = 0  # 붙자마자(STABLE_SEC) 끊긴 일이 이어진 횟수
    player: tuple = (None, 0.0)  # 스위치가 준 플레이어 번호(모르면 None), 그 번호를 처음 본 시각
    gone: bool = False  # 이 자리의 어댑터가 빠져 있음 (failed 이기도 함)
    was_connected: bool = False  # 연결·끊김을 로그에 한 번씩만 남기기 위한 직전 상태
    seen: tuple = (None, None)  # pump 가 마지막으로 본 (idx, 상태)
    state_proxy: tuple = field(default=(None, None), repr=False)  # nx_state() 가 받아 둔 (idx, 그 컨트롤러의 상태 프록시)
    fail: dict | None = None  # 마지막 재연결 실패 {"why": FAIL_WHY 의 이유, "errno": 이름}, 붙자마자 끊기는 일이 이어지면 {"why": "kicked"}. 연결되거나 다시 페어링하면 지움
    prev_addrs: list[str] = field(default_factory=list)  # 페어링 대기로 바꾸기 전의 재접속 주소 (페어링 취소용)
    recreating: bool = False
    failed: bool = False
    last_rumble: list[float] = field(default_factory=lambda: [0, 0, 0, 0])
    rumble_conn: object = field(default=None, repr=False)
    rumble_fd: int | None = field(default=None, repr=False)
    rumble_buf: bytearray = field(default_factory=bytearray, repr=False)
    rumble_fresh: bool = True  # 다음 진동 리포트는 디코더의 이 자리 상태를 처음으로 되돌리고 풂
    rumble_seq: int = 0
    rumble_sent_at: float = 0.0
    rumble_tail: tuple[list[float], float] | None = field(default=None, repr=False)
    rumble_tail_handle: object = field(default=None, repr=False)
    last_raw_rumble: str | None = field(default=None, repr=False)
    imu_conn: object = field(default=None, repr=False)
    imu_fd: int | None = field(default=None, repr=False)
    last_imu_kind: str = field(default="rest", repr=False)
    last_imu_bytes: bytes | None = field(default=None, repr=False)
    imu_sent_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


# 런타임 전역 상태 (init() 에서 초기화: import 시 하드웨어를 건드리지 않음)
nx = None
cfg = {"slots": [{"mode": "pro", "pair": False}]}
slots: list[Slot] = []
clients: dict[object, int] = {}
_next_client_id = 0
inputs: dict[tuple[int, int], tuple[dict, float]] = {}  # (client_id, slot_id) -> (입력, monotonic 시각)
input_seqs: dict[tuple[int, int], int] = {}  # (client_id, slot_id) -> 마지막 반영 순번(seq)
imu_samples: dict[tuple[int, int], tuple[list[float], float]] = {}  # (client_id, slot_id) -> ([ax..gz], monotonic 시각)
imu_shakes: dict[tuple[int, int], float] = {}  # (client_id, slot_id) -> shake 활성 monotonic 시각
net_reports: dict[int, tuple[bool, bool, float]] = {}  # client_id -> (손실 나쁨, 왕복 시간 나쁨, monotonic 시각)
_autoq = {**AUTOQ_START, "ladder": False}  # 서버 전체 자동 화질. ladder: 마지막으로 본 인코더 방식 (바뀌면 처음부터 다시)
# 기기별 자동 화질(ladder 일 때만). 기기는 브라우저가 만들어 /ws?d= 로 보내는 임의의 값: 다시 붙어도 이어 감. 로그 · 진단에는 넣지 않음
_DEV_RE = re.compile(r"[0-9a-f]{16}")
client_dev: dict[int, str] = {}  # client_id -> 기기
dev_autoq: dict[str, dict] = {}  # 보고한 적이 있는 기기 -> AUTOQ_START 의 값 + lvl(QUALITIES 번호) · net(이 기기의 net_reports) · seen(마지막으로 붙어 있던 시각)
links: list[dict] = []  # [{"k": 토큰, "role": "watch"} | {"k": 토큰, "role": "seat", "slot": N}], 만료가 있으면 "exp": 서버 시계(time.time) 초
client_auth: dict[int, tuple] = {}  # client_id -> (역할, 자리, 링크 토큰)
link_whep: dict[str, list[str]] = {}  # 링크 토큰 -> 그 링크로 연 mediamtx 영상 세션 주소 (링크를 지울 때 끊음)
seats: dict[int, set[int]] = {}  # client_id -> 이 클라이언트가 선택한 자리 번호 집합
client_pcs: dict[int, object] = {}  # client_id -> 입력 전용 aiortc RTCPeerConnection
client_dcs: dict[int, object] = {}  # client_id -> 입력 전용 aiortc RTCDataChannel ('input')
_event_loop: asyncio.AbstractEventLoop | None = None
_bg_tasks: set[asyncio.Task] = set()
_whep_session = None
_cfg_lock = threading.Lock()
_recreate_lock = threading.Lock()  # 스위치가 여러 자리를 한꺼번에 끊어도 재생성은 한 번에 하나씩


def _on_bg_done(task):
    _bg_tasks.discard(task)
    if not task.cancelled():
        exc = task.exception()
        if exc is not None:
            print(f"백그라운드 작업 오류: {exc}", flush=True)


def _spawn_bg(coro, loop=None):
    task = loop.create_task(coro) if loop is not None else asyncio.create_task(coro)
    _bg_tasks.add(task)
    task.add_done_callback(_on_bg_done)
    return task


def _is_mac(val):
    return isinstance(val, str) and bool(_MAC_RE.match(val))


def _adapter_sort_key(path):
    name = path.rsplit("/", 1)[-1]
    if name.startswith("hci") and name[3:].isdigit():
        return (0, int(name[3:]), path)
    return (1, 0, path)


def max_slots_env():
    try:
        return max(1, int(os.environ.get("SLOTS", "4")))
    except ValueError:
        return 4


def adapter_mac(hci):
    """어댑터 MAC 조회: /sys/class/bluetooth/<hci>/address 우선, 없으면 hciconfig 파싱."""
    try:
        raw = (SYS_BT / hci / "address").read_text().strip().upper()
        if _is_mac(raw):
            return raw
    except OSError:
        pass
    try:
        out = subprocess.run(["hciconfig", hci], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"BD Address:\s*([0-9A-Fa-f:]{17})", out)
        if m:
            return m.group(1).upper()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _bt_adapter_dir(mac):
    for name in (mac.upper(), mac.lower()):
        d = BT_DIR / name
        if d.is_dir():
            return d
    return None


def bt_devices(kind, mac=None):
    """bluetoothctl 로 기기 목록 조회 (어댑터 MAC 지정 시 select 로 범위 한정)."""
    try:
        if mac:
            out = subprocess.run(
                ["bluetoothctl"],
                input=f"select {mac}\ndevices {kind}\nquit\n",
                capture_output=True, text=True, timeout=5,
            ).stdout
        else:
            out = subprocess.run(
                ["bluetoothctl", "devices", kind],
                capture_output=True, text=True, timeout=5,
            ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    addrs = []
    for line in out.splitlines():
        clean = _ANSI_RE.sub("", line).strip()
        if clean.startswith("Device "):
            parts = clean.split()
            if len(parts) >= 2 and _is_mac(parts[1]):
                addr = parts[1].upper()
                if addr not in addrs:
                    addrs.append(addr)
    return addrs


def known_addresses(hci, mac=None):
    """어댑터별 재접속 주소: 그 어댑터의 Paired 기기(info) + cache/* 중 Name=Nintendo Switch."""
    mac = mac or adapter_mac(hci)
    if not mac:
        return []
    adir = _bt_adapter_dir(mac)
    if not adir:
        return []
    addrs = []
    # 이 어댑터에 페어링된 기기: BlueZ 는 LinkKey/LongTermKey 로 본딩 여부를 기록
    for info in sorted(adir.glob("*/info")):
        peer = info.parent.name.upper()
        if not _is_mac(peer):
            continue
        txt = info.read_text(errors="ignore")
        if ("[LinkKey]" in txt or "[LongTermKey]" in txt) and peer not in addrs:
            addrs.append(peer)
    # Switch 직결은 본딩이 남지 않아 Paired 에 없음: 이 어댑터의 BlueZ 캐시에서 이름으로 찾음
    cache = adir / "cache"
    if cache.is_dir():
        for f in sorted(cache.iterdir()):
            if not f.is_file():
                continue
            peer = f.name.upper()
            if _is_mac(peer) and "Name=Nintendo Switch" in f.read_text(errors="ignore") and peer not in addrs:
                addrs.append(peer)
    return addrs


def parse_wake(raw):
    """설정의 wake 항목 검증: 깨우기 광고를 보낼 주소와 제조사 데이터(회사 ID 뒤 24바이트, hex)."""
    if (isinstance(raw, dict) and isinstance(raw.get("addr"), str) and _is_mac(raw["addr"])
            and isinstance(raw.get("data"), str) and re.fullmatch(r"[0-9a-f]{48}", raw["data"])):
        return {"addr": raw["addr"].upper(), "data": raw["data"]}
    return None


# Moonlight 버튼 재지정 표의 순서(web/app.js 의 MAP · moonlight-bridge 의 MAP 과 같음)
ML_MAP = ("B", "A", "Y", "X", "L", "R", "ZL", "ZR", "MINUS", "PLUS", "LS", "RS",
          "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "HOME", "CAPTURE")
ML_PADS = 4  # 재지정을 둘 수 있는 Moonlight 컨트롤러 번호 수


def parse_mlmap(raw):
    """설정의 mlmap 검증: {"컨트롤러 번호(0 부터)": [ML_MAP 순서의 자리마다 보낼 Switch 버튼]}. 틀린 항목은 버림.
    표는 ML_MAP 을 다시 늘어놓은 것만 받음(설정 화면이 맞바꾸기로만 고치므로 버튼마다 자리가 하나)."""
    out = {}
    for n, table in raw.items() if isinstance(raw, dict) else ():
        if (n in map(str, range(ML_PADS)) and isinstance(table, list) and len(table) == len(ML_MAP)
                and all(isinstance(b, str) for b in table) and set(table) == set(ML_MAP)):
            out[n] = table
    return out


def set_mlmap(n, table):
    """컨트롤러 n 의 표를 저장(None 이면 기본값으로). 브리지는 다음 상태 메시지에서 받아 바로 적용."""
    if type(n) is not int or not 0 <= n < ML_PADS:
        raise ValueError("mlmap")
    maps = parse_mlmap({**cfg.get("mlmap", {}), str(n): table})
    if table is not None and str(n) not in maps:
        raise ValueError("mlmap")
    cfg.pop("mlmap", None)
    if maps:
        cfg["mlmap"] = maps
    save_cfg()


def normalize_cfg(raw):
    """설정 정규화: 자리 목록 + (등록돼 있으면) 깨우기 정보 + (바꿨으면) Moonlight 버튼 재지정."""
    out = _normalize_slots(raw)
    wake = parse_wake(raw.get("wake")) if isinstance(raw, dict) else None
    if wake:
        out["wake"] = wake
    mlmap = parse_mlmap(raw.get("mlmap")) if isinstance(raw, dict) else None
    if mlmap:
        out["mlmap"] = mlmap
    return out


def _normalize_slots(raw):
    """새 {"slots":[...]} 형식과 구 단일 {"mode","pair"} 형식 모두 수용."""
    if isinstance(raw, dict) and isinstance(raw.get("slots"), list) and raw["slots"]:
        out = []
        for entry in raw["slots"]:
            if isinstance(entry, dict) and entry.get("mode") in MODES:
                out.append({"mode": entry["mode"], "pair": bool(entry.get("pair", False))})
            else:
                out.append({"mode": "pro", "pair": False})
            if isinstance(entry, dict) and _is_mac(entry.get("adapter")):  # 이 자리를 받은 어댑터 (assign_seats)
                out[-1]["adapter"] = entry["adapter"].upper()
        return {"slots": out}
    # 기존 단일 자리 설정 파일은 slots[0] 으로 자동 이전
    if isinstance(raw, dict) and raw.get("mode") in MODES:
        return {"slots": [{"mode": raw["mode"], "pair": bool(raw.get("pair", False))}]}
    return {"slots": [{"mode": "pro", "pair": False}]}


def load_cfg(path=None):
    target = CFG if path is None else path
    try:
        return normalize_cfg(json.loads(target.read_text()))
    except (OSError, ValueError):
        return {"slots": [{"mode": "pro", "pair": False}]}


def save_cfg(data=None, path=None):
    target = CFG if path is None else path
    payload = cfg if data is None else data
    try:
        with _cfg_lock:  # 여러 스레드가 임시 파일 하나를 같이 씀
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload))
            os.replace(tmp, target)
    except OSError as e:
        print(f"설정 저장 실패: {e}", flush=True)


def ensure_cfg_slot(slot_id):
    while len(cfg["slots"]) <= slot_id:
        cfg["slots"].append({"mode": "pro", "pair": False})
    return cfg["slots"][slot_id]


def load_links(path=None):
    """저장된 링크 목록. 모양이 틀린 항목은 버림(자리 번호 범위는 입력 때 parse_slot 이 검사)."""
    try:
        raw = json.loads((LINKS_FILE if path is None else path).read_text())
    except (OSError, ValueError):
        return []
    out = []
    for ln in raw if isinstance(raw, list) else []:
        if not isinstance(ln, dict) or not isinstance(ln.get("k"), str) or len(ln["k"]) < 16:
            continue
        slot, exp = ln.get("slot"), ln.get("exp")
        # exp 가 없는 링크(만료 기능 이전에 저장된 것 포함)는 만료 없음
        if "exp" in ln and not _valid_ping_val(exp):
            continue  # 만료 값이 깨진 링크는 버림: 만료 없는 링크로 살아나지 않게
        more = {"exp": exp} if "exp" in ln else {}
        if ln.get("role") == "watch":
            out.append({"k": ln["k"], "role": "watch", **more})
        elif ln.get("role") == "seat" and isinstance(slot, int) and not isinstance(slot, bool) and slot >= 0:
            out.append({"k": ln["k"], "role": "seat", "slot": slot, **more})
    return out[:MAX_LINKS]


def add_link(spec, ttl=None):
    """관전("watch") 또는 자리 번호(int) 링크를 무작위 토큰으로 만들어 저장. ttl(초)은 LINK_TTLS 중 하나, None 이면 만료 없음."""
    if not TOKEN or len(links) >= MAX_LINKS or (ttl is not None and (isinstance(ttl, bool) or ttl not in LINK_TTLS)):
        raise ValueError("link")
    if spec == "watch":
        ln = {"k": secrets.token_urlsafe(16), "role": "watch"}
    else:
        ln = {"k": secrets.token_urlsafe(16), "role": "seat", "slot": parse_slot({"s": spec})}
    if ttl is not None:
        ln["exp"] = int(time.time()) + ttl  # 만료 시각은 서버 시계로만 정함
    links.append(ln)
    save_cfg(links, LINKS_FILE)
    return ln


async def del_link(k):
    """링크를 지우고 그 링크로 붙은 접속(입력 WS · 영상 세션)을 끊음."""
    if not isinstance(k, str) or not any(ln["k"] == k for ln in links):
        raise ValueError("link")
    links[:] = [ln for ln in links if ln["k"] != k]
    save_cfg(links, LINKS_FILE)
    gone = [(sock, cid) for sock, cid in clients.items() if client_auth.get(cid, ADMIN)[2] == k]
    for _, cid in gone:  # 입력 채널부터: 느린 소켓 닫기를 기다리는 동안 입력이 들어오지 않게
        pc = client_pcs.pop(cid, None)
        client_dcs.pop(cid, None)
        if pc is not None:
            _spawn_bg(_close_pc(pc))
    async def drop(sock):
        try:
            await sock.send_str(json.dumps({"denied": True}))  # 다시 붙지 않게
        except (ConnectionError, RuntimeError):
            pass
        await sock.close()

    # 영상 서버가 느려도 입력 접속(자리 차지 · 화질 보고)은 기다리지 않고 끊음
    # shortcut: 영상 세션 주소는 메모리에만 있어 nxbt 만 재시작하면 그 전에 연 영상은 못 끊음(다시 붙을 수는 없음), 필요해지면 mediamtx 세션 목록과 대조
    await asyncio.gather(_kick_whep(link_whep.pop(k, [])), *(drop(sock) for sock, _ in gone), return_exceptions=True)


def link_live(ln, now=None):
    return ln.get("exp", math.inf) > (time.time() if now is None else now)


async def expire_links(now=None):
    """만료 시각이 지난 링크를 지움: 지우는 경로(del_link)가 붙어 있는 접속과 영상도 끊음."""
    # 한꺼번에: del_link 는 기다리기 전에 목록에서 빼므로, 느린 영상 서버가 다른 만료 링크의 차단을 늦추지 않음
    await asyncio.gather(*(del_link(ln["k"]) for ln in links if not link_live(ln, now)), return_exceptions=True)


async def link_expiry_loop():
    while True:
        await asyncio.sleep(1)
        try:
            await expire_links()
        except Exception:  # 한 번의 실패로 만료 검사가 멈추지 않게
            traceback.print_exc()


async def _kick_whep(urls):
    for url in urls:
        try:
            async with _get_whep_session().delete(url):
                pass
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            pass  # 이미 끝난 세션


def _read_choice(path, allowed, default):
    try:
        v = path.read_text().strip()
        if v in allowed:
            return v
    except OSError:
        pass
    return default


def _write_choice(path, allowed, new, label):
    if not isinstance(new, str) or new not in allowed:
        raise ValueError(new)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(new + "\n")
        os.replace(tmp, path)
        print(f"{label} 변경: {new}", flush=True)
    except OSError as e:
        print(f"{label} 저장 실패: {e}", flush=True)


def read_quality():
    """인코더가 지금 쓰는 프리셋 (자동 조절로 내려가 있을 수 있음)."""
    return _read_choice(QUALITY_FILE, QUALITIES, DEFAULT_QUALITY)


def encoder_ladder():
    """인코더가 모든 화질을 함께 내보내는 중인지. 그러면 기기마다 다른 화질을 볼 수 있고, 화질이 바뀌어도 영상이 끊기지 않음."""
    return _sys_text(ENCODER_STATE_FILE).split()[4:5] == ["ladder"]


def mtx_path(want=None):
    """want 화질의 mediamtx 경로. 없거나 모르는 값 · 고른 화질보다 높은 값이면 고른 화질.
    1080p60 과 인코더가 화질 하나만 내보낼 때는 switch (Moonlight 가 읽는 주소)."""
    q = read_user_quality()
    if want in QUALITIES[QUALITIES.index(q):]:
        q = want
    return f"switch-{q}" if q != QUALITIES[0] and encoder_ladder() else "switch"


def read_user_quality():
    """사용자가 고른 프리셋. 자동 조절 이전 버전이 남긴 설정에는 파일이 없어 지금 프리셋을 그대로 씀."""
    return _read_choice(QUALITY_USER_FILE, QUALITIES, read_quality())


def quality_now(client_id=None):
    """이 접속이 지금 볼 프리셋: ladder 면 그 기기의 단계, 아니면 서버 전체가 쓰는 프리셋."""
    if not encoder_ladder():
        return read_quality()
    user = read_user_quality()
    st = dev_autoq.get(client_dev.get(client_id))
    return QUALITIES[max(st["lvl"], QUALITIES.index(user))] if st else user


def set_quality(new):
    """사용자가 프리셋을 고름: 바로 모든 기기를 그 프리셋으로 돌리고 자동 조절은 처음부터 다시 잼."""
    _write_choice(QUALITY_USER_FILE, QUALITIES, new, "화질 선택")
    _write_choice(QUALITY_FILE, QUALITIES, new, "화질")
    autoq_reset()


def read_autoq():
    return _read_choice(AUTOQ_FILE, AUTOQ_VALUES, DEFAULT_AUTOQ)


def set_autoq(new):
    _write_choice(AUTOQ_FILE, AUTOQ_VALUES, new, "자동 화질 조절")
    autoq_reset()
    autoq_tick(time.monotonic())  # 끄면 내려가 있던 프리셋을 바로 되돌림


def autoq_reset():
    net_reports.clear()
    dev_autoq.clear()
    _autoq.update(AUTOQ_START, ladder=encoder_ladder())


def parse_net(data):
    """WS 메시지 {"net": {"loss": 0~1, "rtt": ms 또는 null}} 검증 → (손실 나쁨, 왕복 시간 나쁨)."""
    raw = data["net"]
    loss, rtt = raw["loss"], raw.get("rtt")
    if not _valid_ping_val(loss) or not 0 <= loss <= 1 or (rtt is not None and (not _valid_ping_val(rtt) or rtt < 0)):
        raise ValueError("net")
    return loss >= NET_BAD_LOSS, rtt is not None and rtt >= NET_BAD_RTT_MS


def autoq_step(st, cur, user, reports, now):
    """상태 st 와 보고들로 한 단계 내릴지(1) 올릴지(-1) 그대로 둘지(0) 정함. 서버 전체로 조절할 때와 기기마다 조절할 때가 같은 규칙.
    손실이 이어지면 한 단계씩 내리고, 왕복 시간만 긴 경우(거리 때문일 수 있음)는 고른 프리셋에서 한 단계까지만 내림.
    보고가 없으면(아무도 안 봄 · 화면이 가려짐) 좋음으로 쳐서 고른 프리셋까지 천천히 되돌림."""
    live = [(loss, rtt) for loss, rtt, ts in reports if now - ts < NET_REPORT_TTL]
    bad_loss, bad_rtt = any(r[0] for r in live), any(r[1] for r in live)
    step = 0
    if bad_loss or bad_rtt:
        st["good_since"] = None
        if not (bad_loss or cur == user):  # 왕복 시간만으로는 더 못 내림: 나중에 손실이 생기면 그때부터 새로 잼
            st["bad_since"] = None
        elif st["bad_since"] is None:
            st["bad_since"] = now
        elif now - st["bad_since"] >= AUTOQ_DOWN_SEC and cur < len(QUALITIES) - 1:
            step = 1
            # 올린 지 얼마 안 돼 다시 나빠졌으면 다음 올림을 더 늦춤 (오르내림 반복 방지). 오래 버텼으면 처음 값으로
            if st["last_up"] is not None:  # 올린 뒤 처음 내릴 때만 조정 (이어서 더 내려갈 때는 그대로)
                recent_up = now - st["last_up"] < 2 * st["up_wait"]
                st["up_wait"] = min(st["up_wait"] * 2, AUTOQ_UP_MAX_SEC) if recent_up else AUTOQ_UP_SEC
                st["last_up"] = None
    else:
        st["bad_since"] = None
        if st["good_since"] is None:
            st["good_since"] = now
        if cur > user and now - st["good_since"] >= st["up_wait"]:
            step = -1
            st["last_up"] = now
    if step:
        st["bad_since"] = st["good_since"] = None
    return step


def autoq_tick(now):
    """자동 화질 조절 한 걸음 (1초마다). 인코더가 모든 화질을 함께 내보내면(ladder) 기기마다 자기 보고로 자기 화질만,
    하나만 내보내면 영상을 받는 기기 가운데 가장 나쁜 기기를 기준으로 서버 전체를 조절함."""
    if _autoq["ladder"] != encoder_ladder():  # 인코더가 다시 시작하며 방식이 바뀜: 예전 방식으로 잰 것을 버림
        autoq_reset()
    ladder = _autoq["ladder"]
    user, cur = QUALITIES.index(read_user_quality()), QUALITIES.index(read_quality())
    if read_autoq() != "on" or cur < user or (ladder and cur != user):
        # 꺼짐 · 고른 것보다 높게 남은 값 · 서버 전체를 낮춰 둔 채 ladder 로 바뀜 → 모두 고른 프리셋으로
        if cur != user:
            _write_choice(QUALITY_FILE, QUALITIES, QUALITIES[user], "화질")
        autoq_reset()
        return
    if ladder:
        _autoq_devices(user, now)
        return
    step = autoq_step(_autoq, cur, user, net_reports.values(), now)
    if step:
        if _read_choice(QUALITY_USER_FILE, QUALITIES, None) is None:  # 이전 버전 설정: 내리기 전에 고른 프리셋을 남김
            _write_choice(QUALITY_USER_FILE, QUALITIES, QUALITIES[user], "화질 선택")
        _write_choice(QUALITY_FILE, QUALITIES, QUALITIES[cur + step], "자동 화질")
        net_reports.clear()  # 인코더가 다시 시작하는 동안의 보고는 버리고 새로 잼


def _autoq_devices(user, now):
    online = set(client_dev.values())
    for dev, st in list(dev_autoq.items()):
        if dev in online:
            st["seen"] = now
            cur = max(st["lvl"], user)
            step = autoq_step(st, cur, user, st["net"].values(), now)
            if step:
                st["lvl"] = cur + step
                st["net"] = {}  # 예전 화질에서 잰 보고는 버리고 새로 잼
                print(f"자동 화질 변경 (기기 하나): {QUALITIES[cur + step]}", flush=True)
            continue
        # 끊긴 기기: 다시 붙을 때 이어 가도록 낮춘 단계를 남겨 둠. 끊긴 동안은 좋았던 시간으로 치지 않음
        st["good_since"] = None
        if all(now - ts >= NET_REPORT_TTL for _, _, ts in st["net"].values()):  # 잠깐 끊긴 것이 아니면 나빴던 시간도 다시 붙은 뒤부터 새로 잼
            st["bad_since"] = None
        if now - st["seen"] >= AUTOQ_UP_MAX_SEC or (st["lvl"] <= user and AUTOQ_START.items() <= st.items()):  # 오래됨 · 남길 것이 없음
            del dev_autoq[dev]


async def autoq_loop():
    while True:
        await asyncio.sleep(1)
        try:
            autoq_tick(time.monotonic())
        except Exception as e:  # 한 번의 오류로 자동 조절이 영영 멈추지 않게
            print(f"자동 화질 조절 오류: {e}", flush=True)


def read_lowlat():
    return _read_choice(LOWLAT_FILE, LOWLAT_VALUES, DEFAULT_LOWLAT)


def set_lowlat(new):
    _write_choice(LOWLAT_FILE, LOWLAT_VALUES, new, "저지연 인코딩")


def make_packet():
    """빈 nxbt 입력 패킷 생성 (런타임에는 nx.create_input_packet 사용)."""
    if nx is not None:
        return nx.create_input_packet()
    p = {b: False for b in BUTTONS | {"JCL_SL", "JCL_SR", "JCR_SL", "JCR_SR"}}
    p["L_STICK"] = {"PRESSED": False, "X_VALUE": 0, "Y_VALUE": 0}
    p["R_STICK"] = {"PRESSED": False, "X_VALUE": 0, "Y_VALUE": 0}
    return p


def nx_state(slot):
    """자리의 nxbt 상태 (컨트롤러가 없으면 {}). 값은 읽을 때마다 가져오고 프록시만 다시 씀:
    nx.state 에서 꺼낸 프록시를 한 번 쓰고 버리면 그때마다 상태 관리 프로세스에 연결과 스레드가 3개씩 생김."""
    idx = slot.idx
    if idx not in nx.state:  # 제거된 컨트롤러: 받아 둔 프록시로는 마지막 상태가 계속 읽힘
        return {}
    owner, st = slot.state_proxy
    if owner != idx:
        st = nx.state.get(idx, {})
        slot.state_proxy = (idx, st)
    return st


def slot_state(slot):
    if slot.recreating:
        return "initializing"
    if slot.failed:
        return "crashed"
    if nx is None or slot.idx is None:
        return "initializing"
    state = nx_state(slot).get("state", "unknown")
    if state == "crashed" and slot.due:  # 끊긴 뒤 다시 연결할 차례를 기다림: 고장이 아님
        return "initializing"
    return state


def parse_slot(data, count=None):
    """WS 메시지의 자리 번호 s(기본 0) 타입·범위 검증."""
    total = len(slots) if count is None else count
    if "s" not in data:
        s = 0
    else:
        s = data["s"]
    if isinstance(s, bool) or not isinstance(s, int):
        raise ValueError("s")
    if s < 0 or s >= total:
        raise ValueError("s")
    return s


def parse_seat(data, count=None):
    """WS 메시지 {"seat": [자리 목록]} 형식·타입·범위 검증."""
    total = len(slots) if count is None else count
    raw = data["seat"]
    if not isinstance(raw, list) or len(raw) > max(total, 16):
        raise ValueError("seat")
    out = set()
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int):
            raise ValueError("seat")
        if item < 0 or item >= total:
            raise ValueError("seat")
        out.add(item)
    return out


def clamp(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(v)
    return max(-100, min(100, int(v)))


def _clamp_f(v, limit):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(v)
    return max(-limit, min(limit, float(v)))


def _clamp_i16(v):
    return max(-32768, min(32767, int(round(v))))


def parse_imu(raw):
    """클라이언트 IMU 6축 [ax,ay,az(G), gx,gy,gz(deg/s)] 검증 및 센서 범위 클램프."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 6:
        raise ValueError("m")
    return [
        _clamp_f(raw[0], IMU_ACCEL_MAX_G),
        _clamp_f(raw[1], IMU_ACCEL_MAX_G),
        _clamp_f(raw[2], IMU_ACCEL_MAX_G),
        _clamp_f(raw[3], IMU_GYRO_MAX_DPS),
        _clamp_f(raw[4], IMU_GYRO_MAX_DPS),
        _clamp_f(raw[5], IMU_GYRO_MAX_DPS),
    ]


def parse_shake(raw):
    if not isinstance(raw, bool):
        raise ValueError("shake")
    return raw


def imu_to_raw(sample):
    ax, ay, az, gx, gy, gz = sample
    return (
        _clamp_i16(ax * IMU_ACCEL_SCALE),
        _clamp_i16(ay * IMU_ACCEL_SCALE),
        _clamp_i16(az * IMU_ACCEL_SCALE),
        _clamp_i16(gx * IMU_GYRO_SCALE),
        _clamp_i16(gy * IMU_GYRO_SCALE),
        _clamp_i16(gz * IMU_GYRO_SCALE),
    )


def pack_imu_frames(frames):
    """3프레임(각 ax,ay,az,gx,gy,gz) → Switch 0x30 리포트용 36바이트(int16 LE ×18)."""
    if len(frames) != 3:
        raise ValueError("frames")
    vals = []
    for frame in frames:
        vals.extend(imu_to_raw(frame))
    return struct.pack("<18h", *vals)


IMU_REST_BYTES = pack_imu_frames((IMU_REST, IMU_REST, IMU_REST))


def synth_shake_frames(now):
    """흔들기 합성 파형: 가속 X ±2.5G 6Hz 사인 + 자이로 소량, 5ms 간격 3프레임."""
    frames = []
    for k in range(3):
        phase = 2.0 * math.pi * SHAKE_HZ * (now + k * SHAKE_DT_SEC)
        frames.append((
            SHAKE_ACCEL_G * math.sin(phase),
            0.0,
            1.0,
            0.0,
            SHAKE_GYRO_DPS * math.cos(phase),
            0.0,
        ))
    return frames


def merge_imu(sample_entries, shake_timestamps, now, stale_sec=IMU_STALE_SEC):
    """자리별 IMU 병합: shake 가 하나라도 유효하면 shake, 아니면 가장 최근 m, 모두 만료면 정지."""
    for ts in shake_timestamps:
        if now - ts < stale_sec:
            return ("shake", None)
    latest_sample = None
    latest_ts = float("-inf")
    for sample, ts in sample_entries:
        if now - ts < stale_sec and ts >= latest_ts:
            latest_ts = ts
            latest_sample = sample
    if latest_sample is not None:
        return ("m", latest_sample)
    return ("rest", IMU_REST)


# 조이콘 옆으로 잡기: 클라이언트는 화면 기준(오른쪽=A, 위로 밀기=위)으로 보내고, 여기서 실제 조이콘 버튼으로 바꿈.
# Switch 가 옆으로 잡은 조이콘의 버튼·스틱을 회전해서 해석하므로 그 역방향으로 돌려서 보냄.
#   조이콘(R): 레일이 위로 가게 시계 방향 90° → 물리 X 가 오른쪽(A 자리)
#   조이콘(L): 반시계 방향 90° → 물리 ↓ 가 오른쪽(A 자리)
SIDEWAYS = {
    "joycon_r": {"stick": "R_STICK", "rot": lambda x, y: (-y, x), "SL": "JCR_SL", "SR": "JCR_SR",
                 "A": "X", "B": "A", "Y": "B", "X": "Y", "PLUS": "PLUS", "MINUS": "PLUS", "HOME": "HOME"},
    "joycon_l": {"stick": "L_STICK", "rot": lambda x, y: (y, -x), "SL": "JCL_SL", "SR": "JCL_SR",
                 "A": "DPAD_DOWN", "B": "DPAD_LEFT", "Y": "DPAD_UP", "X": "DPAD_RIGHT",
                 "PLUS": "MINUS", "MINUS": "MINUS", "CAPTURE": "CAPTURE"},
}
SHOULDER = {"L": "SL", "ZL": "SL", "R": "SR", "ZR": "SR"}
DPAD_VEC = {"DPAD_UP": (0, 100), "DPAD_DOWN": (0, -100), "DPAD_LEFT": (-100, 0), "DPAD_RIGHT": (100, 0)}


def parse_seq(data):
    """입력 메시지 순번 seq(선택) 검증: 음이 아닌 정수만 허용."""
    if "seq" not in data:
        return None
    seq = data["seq"]
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ValueError("seq")
    return seq


def parse_input(msg):
    """신뢰 경계: 알 수 없는 키·타입은 ValueError/TypeError 로 버림."""
    b = msg["b"]
    if not isinstance(b, (list, tuple)) or len(b) > 32:
        raise ValueError("b")
    buttons = []
    for item in b:
        if not isinstance(item, str) or item not in VALID_BUTTONS:
            raise ValueError(item)
        buttons.append(item)
    l_raw, r_raw = msg["l"], msg["r"]
    if not isinstance(l_raw, (list, tuple)) or len(l_raw) != 2:
        raise ValueError("l")
    if not isinstance(r_raw, (list, tuple)) or len(r_raw) != 2:
        raise ValueError("r")
    return {"b": buttons, "l": [clamp(l_raw[0]), clamp(l_raw[1])], "r": [clamp(r_raw[0]), clamp(r_raw[1])]}


def merge_inputs(entries, now, stale_sec=STALE_SEC):
    """자리별 클라이언트 입력 병합: STALE_SEC 지난 입력 제외, 버튼 OR, 스틱은 절대값 큰 쪽."""
    buttons = set()
    lx = ly = rx = ry = 0
    fresh = False
    for inp, ts in entries:
        if now - ts >= stale_sec:
            continue
        fresh = True
        buttons.update(inp["b"])
        ilx, ily = inp["l"]
        irx, iry = inp["r"]
        if abs(ilx) > abs(lx):
            lx = ilx
        if abs(ily) > abs(ly):
            ly = ily
        if abs(irx) > abs(rx):
            rx = irx
        if abs(iry) > abs(ry):
            ry = iry
    if not fresh:
        return None
    return {"b": list(buttons), "l": [lx, ly], "r": [rx, ry]}


def to_packet(msg, mode="pro"):
    """정규화된 입력 dict 를 nxbt 컨트롤러 패킷으로 변환."""
    inp = parse_input(msg)
    p = make_packet()
    lx, ly = inp["l"]
    rx, ry = inp["r"]
    if mode == "pro":
        for b in inp["b"]:
            if b in ("LS", "RS"):
                p[b[0] + "_STICK"]["PRESSED"] = True
            else:
                p[b] = True
        p["L_STICK"]["X_VALUE"], p["L_STICK"]["Y_VALUE"] = lx, ly
        p["R_STICK"]["X_VALUE"], p["R_STICK"]["Y_VALUE"] = rx, ry
        return p
    m = SIDEWAYS[mode]
    dx = dy = 0
    for b in inp["b"]:
        if b in DPAD_VEC:  # 조이콘 하나에는 방향키가 없음: 스틱으로 (대각선 합산)
            vx, vy = DPAD_VEC[b]
            dx += vx
            dy += vy
        elif b in ("LS", "RS"):
            p[m["stick"]]["PRESSED"] = True
        elif b in SHOULDER:
            p[m[SHOULDER[b]]] = True
        elif b in m:  # 없는 버튼(조이콘 L 의 HOME 등)은 버림
            p[m[b]] = True
    if (lx, ly) == (0, 0) and (dx or dy):
        lx, ly = clamp(dx), clamp(dy)
    x, y = m["rot"](lx, ly)
    p[m["stick"]]["X_VALUE"], p[m["stick"]]["Y_VALUE"] = x, y
    return p


def _check():
    t = lambda b, l=(0, 0), mode="joycon_r": to_packet({"b": b, "l": list(l), "r": [0, 0]}, mode)
    assert t(["A"])["X"] and not t(["A"])["A"]
    assert t(["L"])["JCR_SL"] and t(["ZR"])["JCR_SR"]
    r = t(["DPAD_RIGHT"])["R_STICK"]  # 화면 오른쪽 = 시계 방향으로 돌린 조이콘(R)의 물리 위쪽
    assert (r["X_VALUE"], r["Y_VALUE"]) == (0, 100)
    d = t(["DPAD_UP", "DPAD_RIGHT"])["R_STICK"]  # 방향키 대각선: 벡터 합산 후 회전
    assert (d["X_VALUE"], d["Y_VALUE"]) == (-100, 100)
    l = t([], (0, 100), "joycon_l")["L_STICK"]  # 화면 위 = 반시계로 돌린 조이콘(L)의 물리 오른쪽
    assert (l["X_VALUE"], l["Y_VALUE"]) == (100, 0)
    assert t(["A"], mode="joycon_l")["DPAD_DOWN"] and not t(["HOME"], mode="joycon_l")["HOME"]
    assert t(["A"], mode="pro")["A"]
    # 병합 로직 검사: 버튼 OR, 스틱 절대값 큰 쪽, STALE_SEC 경과 입력 제외
    m = merge_inputs([
        ({"b": ["A"], "l": [80, -10], "r": [0, 0]}, 10.0),
        ({"b": ["B"], "l": [-50, 90], "r": [-70, 20]}, 10.1),
        ({"b": ["X"], "l": [100, 100], "r": [100, 100]}, 9.5),  # stale
    ], now=10.2)
    assert set(m["b"]) == {"A", "B"} and m["l"] == [80, 90] and m["r"] == [-70, 20]
    assert merge_inputs([({"b": ["A"], "l": [0, 0], "r": [0, 0]}, 1.0)], now=2.0) is None
    # 설정 이전 검사: 구 단일 형식 → slots[0], 신 형식 유지, 깨진 값 기본값
    assert normalize_cfg({"mode": "joycon_l", "pair": True}) == {"slots": [{"mode": "joycon_l", "pair": True}]}
    assert normalize_cfg({"slots": [{"mode": "pro", "pair": False}, {"mode": "joycon_r", "pair": True}]}) == {
        "slots": [{"mode": "pro", "pair": False}, {"mode": "joycon_r", "pair": True}]
    }
    assert normalize_cfg({"mode": "bad"}) == {"slots": [{"mode": "pro", "pair": False}]}
    # 자리 번호 s 검증: 기본값 0, 범위·타입 위반 거부
    assert parse_slot({}, count=2) == 0 and parse_slot({"s": 1}, count=2) == 1
    for bad in (-1, 2, True, False, 0.0, "0", None):
        try:
            parse_slot({"s": bad}, count=2)
            assert False, f"잘못된 s 허용됨: {bad!r}"
        except ValueError:
            pass
    # 자리 선택 목록 seat 검증: 빈 목록·중복 허용, 타입·범위·길이 위반 거부
    assert parse_seat({"seat": []}, count=2) == set()
    assert parse_seat({"seat": [1, 0, 1]}, count=2) == {0, 1}
    for bad in (None, 0, "0", {}, [True], [False], [0.0], ["0"], [-1], [2], [0] * 17):
        try:
            parse_seat({"seat": bad}, count=2)
            assert False, f"잘못된 seat 허용됨: {bad!r}"
        except ValueError:
            pass


_check()


def _supports_rumble_pipe(nx_obj=None):
    """POSIX + 패치된 nxbt(create_controller 에 rumble_pipe 인자 지원) 여부."""
    obj = nx if nx_obj is None else nx_obj
    if os.name != "posix" or obj is None:
        return False
    try:
        return "rumble_pipe" in inspect.signature(obj.create_controller).parameters
    except (TypeError, ValueError):
        return False


def _supports_imu_pipe(nx_obj=None):
    """POSIX + 패치된 nxbt(create_controller 에 imu_pipe 인자 지원) 여부."""
    obj = nx if nx_obj is None else nx_obj
    if os.name != "posix" or obj is None:
        return False
    try:
        return "imu_pipe" in inspect.signature(obj.create_controller).parameters
    except (TypeError, ValueError):
        return False


def _open_nonblocking_pipe(label):
    r_conn = w_conn = None
    try:
        r_conn, w_conn = multiprocessing.Pipe(duplex=False)
        os.set_blocking(r_conn.fileno(), False)
        os.set_blocking(w_conn.fileno(), False)
        return r_conn, w_conn
    except Exception as e:
        print(f"{label} pipe 생성 실패(폴백): {e}", flush=True)
        for c in (r_conn, w_conn):
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass
        return None, None


def _close_quiet(conn):
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def wait_link_gone(hci, addrs):
    """스위치와의 이전 링크(ACL)가 사라질 때까지 기다림: 남은 링크로 다시 붙으면 스위치가 새 컨트롤러로 여기지 않아, 연결됨인데 입력을 받지 않음.
    제거한 자리의 프로세스가 아직 끝나지 않았으면 링크도 남아 있으므로 함께 기다리게 됨. 링크가 남아 있었으면 True."""
    linked = False
    end = time.monotonic() + LINK_GONE_SEC
    while time.monotonic() < end:
        try:
            out = subprocess.run(["hcitool", "-i", hci, "con"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):  # 알 수 없으면 기다리지 않음
            break
        if not any(addr in out for addr in addrs):
            break
        linked = True
        time.sleep(0.1)
    return linked


def power_cycle(adapter_path):
    """등록 대기 전에 어댑터를 껐다 켬(약 0.1초): 드물게 스위치의 연결 요청을 모두 거절하는 상태로 남는데, 겉으로는 정상이고 자리를 다시 만들어도 풀리지 않음.
    실패해도 등록은 그대로 기다림."""
    try:
        bt = nxbt.BlueZ(adapter_path)
        try:
            bt.set_powered(False)
            try:
                bt.set_powered(True)
            except Exception:  # 꺼진 채로 두지 않게 한 번 더. 연달아 다시 페어링하면 이전 자리의 프로세스가 마침 켜는 중일 수 있어(Busy) 잠깐 쉼
                time.sleep(0.5)
                bt.set_powered(True)
        finally:
            bt.bus.close()  # 닫지 않으면 부를 때마다 FD 가 하나씩 남음
    except Exception as e:
        print(f"어댑터를 껐다 켜지 못함({adapter_path.rsplit('/', 1)[-1]}): {e}", flush=True)


def _create_controller(controller_type, *, adapter_path, reconnect_address):
    """가능하면 단방향 rumble/imu Pipe 를 연결해 생성, 미지원·실패 시 기존 방식으로 폴백. (idx, 진동 Pipe, IMU Pipe, 이전 링크가 남아 있었는지)"""
    linked = bool(reconnect_address) and wait_link_gone(adapter_path.rsplit("/", 1)[-1], reconnect_address)
    # 주소를 못 읽어 번호로만 찾은 어댑터(find_hci)는 다른 자리가 쓰는 중일 수 있음: nxbt 가 거절하기 전에 꺼 버리지 않게 먼저 봄
    if not reconnect_address and not any(s.idx is not None and s.adapter_path == adapter_path for s in slots):
        power_cycle(adapter_path)
    r_conn, w_conn = _open_nonblocking_pipe("rumble") if _supports_rumble_pipe() else (None, None)
    imu_r, imu_w = _open_nonblocking_pipe("imu") if _supports_imu_pipe() else (None, None)
    extra = {}
    if w_conn is not None:
        extra["rumble_pipe"] = w_conn
    if imu_r is not None:
        extra["imu_pipe"] = imu_r
    if extra:
        try:
            idx = nx.create_controller(
                controller_type,
                adapter_path=adapter_path,
                reconnect_address=reconnect_address,
                **extra,
            )
            return idx, r_conn, imu_w, linked
        except TypeError:
            _close_quiet(r_conn)
            _close_quiet(imu_w)
            r_conn = imu_w = None
        except Exception:
            _close_quiet(r_conn)
            _close_quiet(imu_w)
            raise
        finally:
            _close_quiet(w_conn)
            _close_quiet(imu_r)
    idx = nx.create_controller(
        controller_type,
        adapter_path=adapter_path,
        reconnect_address=reconnect_address,
    )
    return idx, None, None, linked


def _conn_fd(conn):
    if conn is None:
        return None
    try:
        return conn.fileno()
    except Exception:
        return None


def detach_imu_writer(slot):
    """슬롯의 IMU 파이프 쓰기 핸들과 상태를 정리."""
    conn = slot.imu_conn
    slot.imu_conn = None
    slot.imu_fd = None
    slot.last_imu_kind = "rest"
    slot.last_imu_bytes = None
    slot.imu_sent_at = 0.0
    _close_quiet(conn)


def write_slot_imu(slot, raw36):
    fd = slot.imu_fd
    if fd is None:
        return False
    try:
        os.write(fd, raw36)
        return True
    except BlockingIOError:
        return False
    except OSError:
        detach_imu_writer(slot)
        return False


def push_slot_imu(slot, now=None, force=False):
    """지정 자리의 유효 IMU/흔들기 상태를 병합해 36바이트로 패킹·전송."""
    if slot.recreating or slot_state(slot) != "connected":
        return False
    ts = time.monotonic() if now is None else now
    sid = slot.slot_id
    sample_entries = [v for (_, s), v in imu_samples.items() if s == sid]
    shake_ts = [v for (_, s), v in imu_shakes.items() if s == sid]
    kind, sample = merge_imu(sample_entries, shake_ts, ts)
    if kind == "rest":
        if not force and (slot.last_imu_bytes is None or (slot.last_imu_kind == "rest" and slot.last_imu_bytes == IMU_REST_BYTES)):
            return False
        raw36 = IMU_REST_BYTES
    elif kind == "shake":
        if not force and slot.last_imu_kind == "shake" and ts - slot.imu_sent_at < IMU_PUSH_INTERVAL_SEC:
            return False
        raw36 = pack_imu_frames(synth_shake_frames(ts))
    else:
        raw36 = pack_imu_frames((sample, sample, sample))
        if not force and slot.last_imu_kind == "m" and raw36 == slot.last_imu_bytes:
            return False
    slot.last_imu_kind = kind
    slot.last_imu_bytes = raw36
    slot.imu_sent_at = ts
    write_slot_imu(slot, raw36)
    return True


class AdapterGone(Exception):
    """자리의 어댑터가 빠져 있음."""


def assign_seats(adapters, limit):
    """자리 순서대로 [(어댑터 경로, 주소)]. 어댑터를 주소로 알아보므로 hci 번호가 바뀌어도 받은 자리와 설정을 유지.
    경로가 None 인 자리는 어댑터가 빠져 있음: 뒤 자리의 번호가 밀리지 않게 비워 둠 (맨 뒤는 만들지 않음)."""
    entries, seats_, new = cfg["slots"], {}, []
    for path in adapters:
        mac = adapter_mac(path.rsplit("/", 1)[-1])
        i = next((i for i, e in enumerate(entries[:limit]) if mac and e.get("adapter") == mac and i not in seats_), None)
        if i is None:
            new.append((path, mac))
        else:
            seats_[i] = (path, mac)
    # 처음 보는 어댑터는 임자 없는 자리로. 빠진 어댑터의 자리는 남은 자리가 없거나 아는 어댑터가 하나도 없을 때(동글 교체)만 물려받음
    known = bool(seats_)
    free = [i for i in range(min(limit, len(entries) + len(new))) if i not in seats_]
    free.sort(key=lambda i: known and i < len(entries) and "adapter" in entries[i])
    seats_.update(zip(free, new))
    for i, (_, mac) in seats_.items():
        entry = ensure_cfg_slot(i)
        entry.update(next((e for e in entries[limit:] if mac and e.get("adapter") == mac), {}))  # SLOTS 를 줄여 앞자리로 옮긴 어댑터: 종류도 함께
        entry.pop("adapter", None)
        if mac:
            entry["adapter"] = mac
    macs = {mac for _, mac in seats_.values() if mac}  # 옮긴 어댑터의 옛 뒷자리 기록을 지움
    entries[:] = [e for i, e in enumerate(entries) if i < limit or e.get("adapter") not in macs]
    return [seats_.get(i) or (None, entries[i].get("adapter")) for i in range(max(seats_) + 1)]


def find_hci(slot):
    """자리에 묶인 어댑터의 지금 이름: 다시 꽂으면 hci 번호가 바뀔 수 있음. 빠져 있으면 AdapterGone."""
    if slot.adapter_path and not slot.mac:  # 주소를 못 읽은 어댑터: 번호로만 알 수 있음
        return slot.hci
    for hci in (slot.hci, *(d.name for d in _sys_dirs(SYS_BT, "hci") if d.name[3:].isdigit())):
        if slot.mac and adapter_mac(hci) == slot.mac:
            return hci
    raise AdapterGone("어댑터가 빠져 있음")


def init(nx_inst=None, max_slots=None):
    """단일 Nxbt 인스턴스에서 사용 가능한 어댑터마다 자리를 하나씩 생성."""
    global nx, cfg, slots
    for old in slots:
        detach_rumble_reader(old)
        detach_imu_writer(old)
    cfg = load_cfg()
    links[:] = load_links()
    nx = nx_inst if nx_inst is not None else nxbt.Nxbt(debug=os.environ.get("NXBT_DEBUG") == "1")
    limit = max_slots if max_slots is not None else max_slots_env()
    adapters = sorted(nx.get_available_adapters(), key=_adapter_sort_key)
    if not adapters:
        raise RuntimeError("사용 가능한 블루투스 어댑터가 없습니다")
    force_pair = os.environ.get("PAIR") == "1"  # PAIR=1 이면 모든 자리 페어링 대기
    slots = []
    inputs.clear()
    input_seqs.clear()
    imu_samples.clear()
    imu_shakes.clear()
    seats.clear()
    before = json.dumps(cfg)
    assigned = assign_seats(adapters, limit)
    if json.dumps(cfg) != before:
        save_cfg()
    calling = False
    for i, (adapter_path, mac) in enumerate(assigned):
        scfg = ensure_cfg_slot(i)
        hci = adapter_path.rsplit("/", 1)[-1] if adapter_path else "-"
        pair_wait = force_pair or bool(scfg.get("pair"))
        addrs = [] if pair_wait else known_addresses(hci, mac)
        # 재연결은 첫 자리만 여기서 시작하고 나머지는 pump 가 차례대로: 스위치는 붙은 순서로 플레이어 번호를 줌
        wait_turn = bool(adapter_path and addrs and calling)
        calling = calling or bool(adapter_path and addrs)
        idx, rumble_conn, imu_conn, linked = _create_controller(
            MODES[scfg["mode"]],
            adapter_path=adapter_path,
            reconnect_address=addrs or None,
        ) if adapter_path and not wait_turn else (None, None, None, False)
        slot = Slot(
            slot_id=i,
            adapter_path=adapter_path,
            hci=hci,
            mac=mac,
            mode=scfg["mode"],
            pair=bool(scfg.get("pair")),
            addrs=addrs,
            idx=idx,
            last_seen=time.monotonic(),
            rumble_conn=rumble_conn,
            imu_conn=imu_conn,
            imu_fd=_conn_fd(imu_conn),
            failed=not adapter_path,
            gone=not adapter_path,
            due=(time.monotonic(), "start") if wait_turn else None,
            awake=linked,
        )
        slots.append(slot)
        if slot.gone:
            print(f"slot {i}: 어댑터가 빠져 있음, 다시 꽂으면 이 자리로 돌아옴", flush=True)
            continue
        print(
            f"slot {i} ({hci}, idx={idx}, {slot.mode}): "
            f"{'reconnect ' + ','.join(addrs) if addrs else '페어링 대기'}",
            flush=True,
        )
    return slots


def recreate_slot(slot, *, mode=None, pair=None, reason=""):
    """프로세스를 죽이지 않고 지정 자리만 제거 후 재생성 (단일 자리 실패 시에만 os._exit)."""
    with slot.lock, _recreate_lock:
        was = slot.recreating
        slot.recreating = True
        slot.due = None
        try:
            new_mode = slot.mode if mode is None else mode
            new_pair = slot.pair if pair is None else bool(pair)
            if pair is not None:  # 사용자가 내린 명령: 미루는 간격을 처음 쪽으로 되돌림. 안내(kicked)는 붙거나 다시 페어링해야 지워짐
                slot.flaps = min(slot.flaps, FLAP_FREE + 1)
            slot.mode = new_mode
            slot.pair = new_pair
            scfg = ensure_cfg_slot(slot.slot_id)
            scfg["mode"] = new_mode
            scfg["pair"] = new_pair
            save_cfg()
            if new_pair and slot.addrs:
                slot.prev_addrs = list(slot.addrs)
            if new_pair:
                slot.fail, slot.flaps = None, 0
            new_addrs = [] if new_pair else (
                known_addresses(slot.hci, slot.mac) or list(slot.addrs) or list(slot.prev_addrs)
            )
            detach_rumble_reader(slot)
            detach_imu_writer(slot)
            try:
                old_idx = slot.idx
                slot.idx = None
                if old_idx is not None:
                    nx.remove_controller(old_idx)
                slot.hci = find_hci(slot)
                slot.adapter_path = f"/org/bluez/{slot.hci}"
                slot.idx, slot.rumble_conn, slot.imu_conn, linked = _create_controller(
                    MODES[new_mode],
                    adapter_path=slot.adapter_path,
                    reconnect_address=new_addrs or None,
                )
                slot.imu_fd = _conn_fd(slot.imu_conn)
                slot.awake = slot.awake or linked
            except Exception as e:
                if len(slots) <= 1:
                    # 단일 자리만 compose 의 restart: unless-stopped 로 컨테이너를 재시작해 BT 스택 복구
                    print(f"slot {slot.slot_id} ({slot.hci}) 재생성 실패({reason}): {e} → 프로세스 재시작", flush=True)
                    traceback.print_exc()
                    os._exit(1)
                    return None
                was_gone, slot.gone = slot.gone, isinstance(e, AdapterGone)
                slot.failed = True
                slot.addrs = new_addrs
                slot.last_seen = time.monotonic()
                slot.probed = float("-inf")
                if slot.gone:  # bluetoothd 를 건드리지 않는 확인뿐이므로 간격을 늘리지 않고, 로그는 빠졌을 때 한 번만
                    slot.retry_after, slot.turns = RETRY_SEC, 0
                    if not was_gone:
                        print(f"slot {slot.slot_id} ({slot.hci}) 어댑터가 빠짐, 다시 꽂으면 이 자리로 돌아옴", flush=True)
                    return None
                print(f"slot {slot.slot_id} ({slot.hci}) 재생성 실패({reason}): {e} → {slot.retry_after}s 후 재시도", flush=True)
                traceback.print_exc()
                return None
            slot.failed = slot.gone = False
            if slot.rumble_conn is not None and _event_loop is not None and not _event_loop.is_closed():
                _event_loop.call_soon_threadsafe(attach_rumble_reader, slot, _event_loop)
            slot.addrs = new_addrs
            slot.last_seen = time.monotonic()
            slot.probed = float("-inf")
            print(
                f"slot {slot.slot_id} ({slot.hci}, idx={slot.idx}, {new_mode}) 재생성({reason}): "
                f"{'reconnect ' + ','.join(new_addrs) if new_addrs else '페어링 대기'}",
                flush=True,
            )
            return slot.idx
        finally:
            if not was:
                slot.recreating = False


def switch_mode(new, slot_id=0):
    if new not in MODES:
        raise ValueError(new)
    sid = parse_slot({"s": slot_id})
    slot = slots[sid]
    if new == slot.mode:
        return slot.idx
    return recreate_slot(slot, mode=new, pair=True, reason="mode")


def request_pair(slot_id=0):
    sid = parse_slot({"s": slot_id})
    slot = slots[sid]
    return recreate_slot(slot, pair=True, reason="pair")


def schedule_recreate(slot, fn, *args, **kwargs):
    """다른 자리 120Hz 입력이 멈추지 않도록 자리 재생성을 스레드에서 비동기 실행. 재생성 중에 온 명령은 끝난 뒤 이어서 실행."""
    cmd = (fn, args, kwargs)
    if slot.recreating:
        slot.queued = [c for c in slot.queued if c != cmd] + [cmd]  # 같은 명령은 한 번만, 마지막에 누른 순서로
        return
    slot.recreating = True

    async def _run():
        try:
            await asyncio.to_thread(fn, *args, **kwargs)
        finally:
            slot.recreating = False
            if slot.queued:
                nxt, a, kw = slot.queued.pop(0)
                schedule_recreate(slot, nxt, *a, **kw)

    _spawn_bg(_run())


def reconnect(slot, reason, delay=0):
    """끊긴 자리를 다시 연결. 자리가 여럿이면 pump 가 낮은 자리부터 하나씩 시작 (스위치는 붙은 순서로 플레이어 번호를 줌)."""
    if len(slots) == 1 and not _wake_sending:
        schedule_recreate(slot, recreate_slot, slot, reason=reason)
    elif not slot.due:
        slot.due = (time.monotonic() + delay, reason)


def quick_left(slot, state, now):
    """곧 다시 시도할 자리: 스위치가 답은 했거나, 답이 없었어도 깨어 있어 호출을 놓친 것으로 보일 때."""
    if state != "connecting" or not slot.fail or slot.quick >= len(QUICK_RETRY_GAPS):
        return False
    if slot.fail["why"] != "silent" or slot.awake:  # 자리를 모두 끊은 직후의 스위치는 깨어 있어도 호출 하나를 놓침
        return True
    if slot.quick and any(o.due and o.due[0] <= now + TURN_GATHER_SEC for o in slots):  # 다시 해도 답이 없었으면 줄 선 자리가 먼저
        return False
    return now - max((o.connected_at for o in slots if o.was_connected), default=now) >= AWAKE_SEC


def my_turn(slot, now):
    """자리가 지금 재연결을 시작해도 되는지: 먼저 할 자리가 기다리지 않고, 재연결 중인 자리가 없을 때."""
    def waking(o):
        return now < o.wake_until - WAKE_RETRY_SEC + WAKE_HOLD_SEC

    def order(o):  # due 가 없으면 빠른 재시도: 이미 받은 차례를 이어 감. 깨운 뒤에는 거절당하면 다시 줄을 서므로 빠른 재시도 횟수만큼 봐줌
        refused = now < o.wake_until and o.fail and o.fail["why"] != "silent"
        return (0 if waking(o) else max(0, o.turns - (len(QUICK_RETRY_GAPS) if refused else not o.due)), o.slot_id)

    if _wake_sending or (slot.due and now - slot.due[0] < TURN_GATHER_SEC):
        return False
    for o in slots:
        if o is slot:
            continue
        if o.recreating:
            return False
        if o.due:
            if o.due[0] <= now + TURN_GATHER_SEC and order(o) < order(slot):  # 이 바퀴에 막 줄을 선 자리의 시각은 now 보다 조금 늦음
                return False
            continue
        if not o.addrs or o.failed:
            continue
        s = slot_state(o)
        if (o.idx, s) != o.seen:  # 방금 바뀌어 pump 이 아직 처리하지 않음 (끊김, 재접속 실패): 다음 바퀴에 판단
            return False
        if s in ("initializing", "reconnecting"):
            return False
        if slot.due and o.flaps <= FLAP_FREE and order(o) < order(slot) and quick_left(o, s, now):  # 붙자마자 끊기는 자리는 기다려 주지 않음
            return False
        if o.slot_id < slot.slot_id and (now - o.connected_at < SETTLE_SEC if s == "connected" else waking(o)):
            return False
    return True


def start_over(slot, reason):
    """걸고 있는 호출을 끊고 낮은 자리부터 다시 줄을 서게 함. 자리를 만드는 중이었으면 그 뒤에 불리므로, 그사이 붙었거나 페어링(종류 변경)을 기다리게 된 자리는 그대로 둠."""
    if slot.pair or not slot.addrs or (slot.idx is not None and nx_state(slot).get("state") == "connected"):
        return
    slot.turns, slot.due = 0, (time.monotonic(), reason)
    idx, slot.idx = slot.idx, None
    if idx is not None:
        nx.remove_controller(idx)


def retry_now(slot, now=None, force=False, reason="retry-now"):
    """끊긴 자리를 다음 재시도까지 기다리지 않고 지금 한 번 다시 연결 (페이지를 열 때 · 버튼을 누를 때). 재생성했으면 True.
    force: 이미 걸고 있거나 앞선 시도 직후여도 처음부터 다시 (깨우기 · 다시 연결을 누름)."""
    ts = time.monotonic() if now is None else now
    if force and slot.recreating:
        schedule_recreate(slot, start_over, slot, reason)
        return True
    if (slot.recreating or (slot.due and slot.due[0] <= ts) or slot.pair or not slot.addrs
            or (not force and ts - slot.last_seen < RETRY_NOW_GAP_SEC)):
        return False
    s = slot_state(slot)
    calling = not slot.due and s in ("initializing", "reconnecting")
    if s == "connected" or (calling and not force):
        return False
    if calling:  # 걸던 호출을 두면 낮은 자리와 함께 걸어 뒤 자리가 먼저 붙을 수 있음
        schedule_recreate(slot, start_over, slot, reason)
        return True
    slot.turns, slot.due = 0, None
    reconnect(slot, reason)
    return True


# --- 스위치 깨우기 ---
# Switch 2 는 본체에 등록된 Switch 2 컨트롤러가 보내는 BLE 광고(Nintendo 0x0553, wake 플래그 0x81)로 절전에서 깨어난다.
# 등록: 그 컨트롤러가 실제로 보내는 광고를 한 번 받아 주소와 데이터를 저장. 실행: 같은 광고를 그 주소(LE random 주소)로 2초 송신.
# 확장 광고(Bluetooth 5.0)가 필요하므로 자리 번호와 상관없이 지원하는 어댑터를 골라 씀.
# 어댑터의 public 주소와 NXBT 페어링은 건드리지 않는다. 주소는 화면·로그·진단에 내지 않는다.
_wake_at = float("-inf")
_wake_sending = False
_wake_scanning = False
_BTMON_ADDR_RE = re.compile(r"Address: ((?:[0-9A-F]{2}:){5}[0-9A-F]{2})")
_SCAN_ON = (  # 확장 스캔: 받기만(passive), 60ms 마다 30ms
    ["0x08", "0x0041", "00", "00", "01", "00", "60", "00", "30", "00"],
    ["0x08", "0x0042", "01", "00", "00", "00", "00", "00"],
)
_SCAN_OFF = ["0x08", "0x0042", "00", "00", "00", "00", "00", "00"]


class WakeAdvFinder:
    """btmon 출력 줄을 받아 깨우기 광고를 찾으면 (보낸 주소, 제조사 데이터 hex) 를 돌려줌."""

    def __init__(self):
        self.addr = None
        self.nintendo = False

    def feed(self, line):
        line = _ANSI_RE.sub("", line)
        m = _BTMON_ADDR_RE.search(line)
        if m:
            self.addr, self.nintendo = m.group(1), False
        elif "Company: Nintendo" in line:
            self.nintendo = True
        elif self.nintendo and "Data: " in line:
            self.nintendo = False
            data = line.split("Data: ", 1)[1].strip()
            if self.addr and re.fullmatch(r"[0-9a-f]{48}", data) and data[18:20] == "81":
                return self.addr, data
        return None


def wake_cmds(addr, data):
    """깨우기 광고의 HCI 명령(hcitool cmd 인자) 목록: (시작, 정리). 확장 광고 세트 1, 레거시 ADV_IND, 20~40ms."""
    adv = ["02", "01", "06", "1B", "FF", "53", "05"] + [data[i:i + 2].upper() for i in range(0, 48, 2)]
    start = [
        ["0x08", "0x0036", *"01 13 00 20 00 00 40 00 00 07 01 00 00 00 00 00 00 00 00 7F 01 00 01 00 00".split()],
        ["0x08", "0x0035", "01", *addr.split(":")[::-1]],  # 이 세트에만 쓰는 random 주소: public 주소는 그대로
        ["0x08", "0x0037", "01", "03", "01", "1F", *adv],
        ["0x08", "0x0039", "01", "01", "01", "00", "00", "00"],
    ]
    stop = [["0x08", "0x0039", "00", "01", "01", "00", "00", "00"], ["0x08", "0x003C", "01"]]
    return start, stop


def _hci(hci, args):
    """HCI 명령 하나를 실행하고 상태 뒤의 응답 바이트(hex)를 돌려줌. 응답 상태가 성공(00)이 아니면 OSError (확장 광고 미지원 어댑터 등).

    hcitool 은 다음에 오는 이벤트를 그냥 찍으므로 다른 이벤트가 끼면 응답이 밀림: 자기 명령의 응답이 나올 때까지 3번까지 다시 보냄.
    여기 쓰는 명령은 두 번 보내도 됨: 광고 · 스캔이 켜져 있으면 거절되는 것(0x0035 · 0x0036 · 0x0041)은 켜기 전에만 보냄."""
    op = int(args[0], 16) << 10 | int(args[1], 16)
    own = ["0x0e", f"{op & 0xFF:02X}", f"{op >> 8:02X}"]  # Command Complete, 명령 번호 (낮은 바이트부터)
    for _ in range(4):
        out = subprocess.run(["hcitool", "-i", hci, "cmd", *args], capture_output=True, text=True, timeout=5).stdout
        ev = out.partition("> HCI Event: ")[2].split()  # 0x0e plen 4 01 36 20 00
        if ev[:1] + ev[4:6] == own:
            if ev[6:7] == ["00"]:
                return ev[7:]
            break
    raise OSError(f"HCI {args[1]} 실패 (응답 {' '.join(ev[3:7]) or '없음'})")


def wake_hci():
    """깨우기 신호를 보내고 받을 어댑터: LE 기능 비트 12(확장 광고)가 있는 첫 자리의 것. 없으면 OSError."""
    for slot in slots:
        try:
            feat = _hci(slot.hci, ["0x08", "0x0003"])  # LE Read Local Supported Features: 8바이트, 낮은 바이트부터
        except (OSError, subprocess.SubprocessError):
            continue
        if len(feat) == 8 and int(feat[1], 16) & 0x10:
            return slot.hci
    raise OSError("확장 광고(Bluetooth 5.0)를 지원하는 어댑터가 없음")


def send_wake(hci, addr, data):
    start, stop = wake_cmds(addr, data)
    for c in stop:  # 앞선 실행이 남긴 세트가 있으면 지움
        try:
            _hci(hci, c)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        for c in start:
            _hci(hci, c)
        time.sleep(WAKE_ADV_SEC)
    finally:
        for c in stop:
            try:
                _hci(hci, c)
            except (OSError, subprocess.SubprocessError):
                pass


async def wake_switch(now=None):
    """깨우기 광고를 보내고 끊긴 자리를 곧바로 다시 연결. 결과: sent / unregistered / busy / failed."""
    global _wake_at, _wake_sending
    ts = time.monotonic() if now is None else now
    wake = cfg.get("wake")
    if not wake:
        return "unregistered"
    if _wake_scanning or ts - _wake_at < WAKE_GAP_SEC:
        return "busy"
    _wake_at, _wake_sending = ts, True
    try:
        # 걸던 호출은 스위치가 자는 동안 끊고, 광고를 다 보낼 때까지 새로 걸지 않음(my_turn · reconnect):
        # 깨어나 답하는 순간에 끊으면 연결이 스위치 쪽에 남아, 그 자리의 다음 호출이 20초 넘게 바로 실패함 (EALREADY)
        for slot in slots:
            if slot_state(slot) in ("initializing", "reconnecting"):
                retry_now(slot, force=True)
        await asyncio.to_thread(lambda: send_wake(wake_hci(), wake["addr"], wake["data"]))
    except (OSError, subprocess.SubprocessError) as e:
        print(f"깨우기 송신 실패: {e}", flush=True)
        return "failed"
    finally:
        _wake_sending = False
    print("깨우기 광고 송신", flush=True)
    for slot in slots:
        slot.retry_after = RETRY_SEC
        slot.wake_until = ts + WAKE_RETRY_SEC
        retry_now(slot, force=True)
    return "sent"


async def register_wake():
    """등록된 Switch 2 컨트롤러가 보내는 깨우기 광고를 최대 WAKE_SCAN_SEC 동안 기다려 저장. 결과: ok / timeout / busy / failed."""
    global _wake_scanning
    if _wake_scanning:
        return "busy"
    _wake_scanning = True
    hci = mon = found = None
    try:
        hci = await asyncio.to_thread(wake_hci)
        mon = await asyncio.create_subprocess_exec(
            "btmon", "-i", hci, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        for c in _SCAN_ON:
            await asyncio.to_thread(_hci, hci, c)
        finder = WakeAdvFinder()

        async def _read():
            async for raw in mon.stdout:
                hit = finder.feed(raw.decode(errors="replace"))
                if hit:
                    return hit
            return None

        found = await asyncio.wait_for(_read(), WAKE_SCAN_SEC)
    except asyncio.TimeoutError:
        pass
    except (OSError, subprocess.SubprocessError) as e:
        print(f"깨우기 등록 실패: {e}", flush=True)
        return "failed"
    finally:
        _wake_scanning = False
        if hci is not None:
            try:
                await asyncio.to_thread(_hci, hci, _SCAN_OFF)
            except (OSError, subprocess.SubprocessError):
                pass
        if mon is not None:
            try:
                mon.kill()
            except ProcessLookupError:
                pass
            await mon.wait()
    if not found:
        return "timeout"
    cfg["wake"] = {"addr": found[0], "data": found[1]}
    save_cfg()
    print("깨우기 등록됨", flush=True)
    return "ok"


def wake_status():
    """웹에 알릴 깨우기 상태. asleep: 재접속 주소가 있는데 연결이 안 된 자리가 있음 = 스위치가 꺼졌거나 절전 (추정).
    연결을 거절하거나 붙자마자 끊는 스위치는 깨어 있으므로 빼고, 어댑터가 빠진 자리는 알 수 없으므로 뺌."""
    return {
        "reg": "wake" in cfg,
        "scan": _wake_scanning,
        "asleep": any(s.addrs and not s.pair and not s.gone and slot_state(s) != "connected" and (s.fail or {}).get("why") not in ("refused", "kicked") for s in slots),
    }


async def _wake_reply(sock, key, coro):
    res = await coro
    if not sock.closed:
        try:
            await sock.send_str(json.dumps({key: res}))
            await sock.send_str(status_msg(clients.get(sock)))
        except (ConnectionError, RuntimeError):
            pass


async def _probe_addrs(slot):
    found = await asyncio.to_thread(
        lambda: known_addresses(slot.hci, slot.mac) or bt_devices("Connected", slot.mac)
    )
    if found and not slot.addrs and not slot.pair:
        slot.addrs = found


def push_slot_input(slot, now=None, neutral=None):
    """지정 자리의 유효 입력을 병합해 즉시 nxbt 에 반영 (연결 상태일 때만)."""
    if slot.recreating or slot_state(slot) != "connected":
        return False
    ts = time.monotonic() if now is None else now
    entries = [v for (_, sid), v in inputs.items() if sid == slot.slot_id]
    merged = merge_inputs(entries, ts)
    pkt = to_packet(merged, slot.mode) if merged is not None else (
        neutral if neutral is not None else make_packet()
    )
    nx_state(slot)["direct_input"] = pkt  # nx.set_controller_input() 은 부를 때마다 프록시를 새로 만듦
    return True


def apply_client_input(client_id, data, now=None, who=ADMIN):
    """WS/DataChannel 입력 스냅샷을 검증·순번 확인 후 즉시 해당 자리에 반영 (선택 m/shake 포함).
    관전 링크는 입력 없음, 자리 링크는 그 자리에만."""
    sid = parse_slot(data)
    if who[0] != "admin" and (who[0] != "seat" or sid != who[1] or not any(ln["k"] == who[2] and link_live(ln) for ln in links)):
        return False  # 마지막 조건: 지워진 링크로 아직 붙어 있는 접속
    has_pad = ("b" in data or "l" in data or "r" in data)
    has_m = "m" in data
    has_shake = "shake" in data
    if not has_pad and not has_m and not has_shake:
        parse_input(data)
    inp = parse_input(data) if has_pad else None
    if inp and who[0] != "admin":
        inp["b"] = [b for b in inp["b"] if b not in ADMIN_BUTTONS]
    seq = parse_seq(data)
    m_val = parse_imu(data["m"]) if has_m else None
    shake_val = parse_shake(data["shake"]) if has_shake else None
    key = (client_id, sid)
    if has_pad and seq is not None:
        prev = input_seqs.get(key)
        if prev is not None and seq <= prev:
            return False
        input_seqs[key] = seq
    ts = time.monotonic() if now is None else now
    if has_pad:
        old = inputs.get(key)
        inputs[key] = (inp, ts)
        inp["held"] = bool(data.get("held"))  # 다른 자리에서 누른 채 옮겨 온 버튼뿐임: 새로 누른 것인지는 보낸 쪽만 앎 (없으면 새로 누른 것으로 봄)
        if has_shake and shake_val:
            imu_shakes[key] = ts
        else:
            imu_shakes.pop(key, None)
        if (not push_slot_input(slots[sid], now=ts) and not inp["held"]
                and set(inp["b"]).difference(old[0]["b"] if old and not old[0]["held"] else ())):  # held 가 사라짐: 거기서 새로 누름
            retry_now(slots[sid], ts)  # 끊긴 자리에서 버튼을 새로 누름: 진짜 컨트롤러처럼 바로 다시 연결. 누르고 있는 버튼은 계속 오므로 뺌
    elif has_shake:
        if shake_val:
            imu_shakes[key] = ts
        else:
            imu_shakes.pop(key, None)
    if has_m:
        imu_samples[key] = (m_val, ts)
    if has_m or has_shake or (has_pad and slots[sid].last_imu_kind == "shake"):
        push_slot_imu(slots[sid], now=ts)
    return True


def note_fail(slot, state):
    """자리 상태가 바뀐 순간: 연결되면 실패 이유를 지우고, 재접속에 실패해 접속 대기(connecting)로 넘어갔으면 이유를 기억. 로그는 이유가 바뀔 때만."""
    kicked = slot.flaps > FLAP_FREE  # 붙자마자 끊기는 일이 이어짐: 게임이 이 자리나 종류를 쓰지 않음
    if state == "connected":
        slot.fail = None
    elif state == "crashed" and kicked and "TimeoutError" not in str(nx_state(slot).get("errors")):  # 시간 초과는 전파가 약해 끊긴 것
        slot.fail = {"why": "kicked"}
    elif state == "connecting" and (names := nx_state(slot).get("reconnect_errors")):
        # nxbt 가 재접속 주소마다 하나씩 남김: 여럿이면 답이 온 스위치의 이유가 먼저 (꺼 둔 예전 스위치의 응답 없음보다)
        name = min(names, key=lambda n: ("refused", "other", "silent").index(FAIL_WHY.get(n, "other")))
        fail = {"why": FAIL_WHY.get(name, "other"), "errno": name}
        if kicked and name in ("ECONNREFUSED", "ECONNRESET"):  # 방금까지 붙었으므로 페어링 문제가 아님
            fail = {"why": "kicked"}
        if fail != slot.fail:
            slot.fail = fail
            print(f"slot {slot.slot_id} ({slot.hci}) 재연결 실패: {FAIL_LOG[fail['why']]} ({name})", flush=True)


async def pump():
    neutral = make_packet()
    fails = 0
    while True:
        try:
            now = time.monotonic()
            for slot in slots:
                if slot.recreating:
                    continue
                s = slot_state(slot)
                up = slot.was_connected
                if (s == "connected") != up:
                    slot.was_connected = s == "connected"
                    if slot.was_connected:
                        slot.connected_at = now
                    else:
                        cut = s == "crashed"  # 스위치가 끊으면 nxbt 는 늘 crashed 를 거침. 아니면 서버가 다시 만든 것
                        slot.awake = slot.awake or cut
                        slot.flaps = slot.flaps + cut if now - slot.connected_at < STABLE_SEC else 0
                    print(f"slot {slot.slot_id} ({slot.hci}) {'연결됨' if slot.was_connected else '연결 끊김'}", flush=True)
                if (slot.idx, s) != slot.seen:  # nx.state 는 읽을 때마다 프로세스 사이를 오가므로 바뀔 때만 이유를 읽음
                    slot.seen = (slot.idx, s)
                    note_fail(slot, s)
                if slot.due:
                    if s == "connected":  # 기다리는 사이 스위치가 먼저 붙음
                        slot.due = None
                    else:
                        if my_turn(slot, now):
                            slot.turns += 1
                            schedule_recreate(slot, recreate_slot, slot, reason=slot.due[1])
                        continue
                if s == "crashed" and not slot.failed:
                    errs = nx_state(slot).get("errors")
                    last = str(errs).strip().rpartition("\n")[2]
                    lost = last.startswith(("ConnectionResetError", "TimeoutError", "OSError: [Errno 107]"))  # 스위치가 절전에 들어가거나 멀어지면 늘 이렇게 끊김: 고장이 아님
                    print(f"slot {slot.slot_id} ({slot.hci}) " + (f"스위치와 연결이 끊어짐: {last}" if lost else f"crashed: {errs}"), flush=True)
                    if not up:  # 붙은 적이 없음 (켜지지 않는 어댑터 등): 바로 다시 만들면 끝없이 되풀이되므로 평소 간격으로
                        slot.failed = True
                        continue
                    delay = min(FLAP_SEC * 2 ** (slot.flaps - FLAP_FREE - 1), RETRY_MAX_SEC) if slot.flaps > FLAP_FREE and len(slots) > 1 else 0
                    if slot.flaps > FLAP_FREE:
                        print(f"slot {slot.slot_id} ({slot.hci}) 붙자마자 끊기는 일이 이어짐: {delay}s 뒤 다시 연결", flush=True)
                    reconnect(slot, "link-lost" if lost else "crashed", delay)
                    continue
                # nxbt 재접속은 시작할 때 한 번뿐: 오래 끊겨 있으면 그 자리만 재생성해 다시 시도 (페어링 대기 중엔 제외)
                if s == "connected":
                    if slot.pair:
                        slot.pair = False  # 새 종류로 등록 끝: 다음 시작부터는 재접속
                        ensure_cfg_slot(slot.slot_id)["pair"] = False
                        save_cfg()
                    if not slot.addrs and now - slot.probed > 1:  # 페어링 대기에서 연결되면 이후 끊김 재시도가 돌게 주소 확보
                        slot.probed = now
                        _spawn_bg(_probe_addrs(slot))
                if s == "connected":
                    slot.retry_after = RETRY_SEC
                    slot.quick = slot.turns = 0
                if s == "connected" or (not slot.addrs and not slot.failed):
                    slot.last_seen = now
                elif s == "connecting" and now < slot.wake_until and now - slot.last_seen >= WAKE_RETRY_GAP_SEC:
                    # 깨운 직후: nxbt 가 재접속에 실패해 접속 대기로 넘어갔음 (스위치가 아직 덜 깸) → 기다리지 않고 다시 시도
                    reconnect(slot, "wake-retry")
                    continue
                elif quick_left(slot, s, now) and now - slot.last_seen >= QUICK_RETRY_GAPS[slot.quick] and my_turn(slot, now):
                    slot.awake = slot.fail["why"] != "silent"  # 거절도 깨어 있다는 답
                    slot.quick += 1
                    schedule_recreate(slot, recreate_slot, slot, reason="quick-retry")
                    continue
                elif now - slot.last_seen > slot.retry_after:
                    if not slot.gone:
                        print(f"slot {slot.slot_id} ({slot.hci}) {slot.retry_after}s 동안 연결 안 됨: 자리 재생성", flush=True)
                    slot.retry_after = min(slot.retry_after * 2, RETRY_MAX_SEC)
                    reconnect(slot, "retry")
                    continue
                if s == "connected":
                    push_slot_input(slot, now=now, neutral=neutral)
                    push_slot_imu(slot, now=now)
            fails = 0
        except asyncio.CancelledError:
            raise
        except Exception:
            fails += 1
            for slot in slots:  # 프록시가 나눠 쓰는 연결이 끊겼을 수 있음: 모두 버리면 다음 바퀴에 새로 연결
                slot.state_proxy = (None, None)
            if fails == 1:  # 같은 예외가 이어지는 동안은 처음 한 번만 기록
                traceback.print_exc()
            if fails >= PUMP_FAIL_LIMIT:
                # nxbt 관리 프로세스가 죽은 경우 등: 살아 있어도 조작이 안 되므로 restart: unless-stopped 로 복구
                print(f"pump {fails}회 연속 실패 → 프로세스 재시작", flush=True)
                os._exit(1)
        await asyncio.sleep(1 / HZ)


def _cancel_tail_timer(slot):
    h = slot.rumble_tail_handle
    slot.rumble_tail_handle = None
    slot.rumble_tail = None
    if h is not None:
        try:
            h.cancel()
        except Exception:
            pass


def _detach_conn_on_loop(loop, conn, fd):
    if fd is not None and loop is not None:
        try:
            loop.remove_reader(fd)
        except Exception:
            pass
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def _reset_rumble_on_loop(slot, loop, conn, fd):
    _cancel_tail_timer(slot)
    _detach_conn_on_loop(loop, conn, fd)
    slot.rumble_buf.clear()
    slot.last_raw_rumble = None
    slot.rumble_fresh = True


def detach_rumble_reader(slot):
    """슬롯의 진동 파이프 리더·디코더 상태를 정리 (스레드·루프 모두 안전)."""
    conn = slot.rumble_conn
    fd = slot.rumble_fd
    slot.rumble_conn = None
    slot.rumble_fd = None
    loop = _event_loop
    if loop is not None and not loop.is_closed():
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            _reset_rumble_on_loop(slot, loop, conn, fd)
        else:
            try:
                loop.call_soon_threadsafe(_reset_rumble_on_loop, slot, loop, conn, fd)
            except RuntimeError:
                _reset_rumble_on_loop(slot, None, conn, fd)
    else:
        _reset_rumble_on_loop(slot, None, conn, fd)


def attach_rumble_reader(slot, loop=None):
    """이벤트 루프에 단방향 진동 파이프 읽기 콜백 등록 (실패 시 200Hz 폴링 폴백)."""
    target = loop or _event_loop
    conn = slot.rumble_conn
    if target is None or conn is None or slot.rumble_fd is not None:
        return False
    try:
        fd = conn.fileno()
        os.set_blocking(fd, False)
        target.add_reader(fd, _on_rumble_readable, slot, conn, fd)
        slot.rumble_fd = fd
        return True
    except Exception as e:
        print(f"slot {slot.slot_id} rumble pipe reader 등록 실패(폴링 폴백): {e}", flush=True)
        slot.rumble_conn = None
        slot.rumble_fd = None
        try:
            conn.close()
        except Exception:
            pass
        return False


class RumbleDecoder:
    """진동 디코더 hd_rumble.py 를 별도 프로그램으로 띄우고 표준 입출력 한 줄로 묻고 답을 받음.
    그 파일만 GPL-2.0-only 라 여기로 불러오지(import) 않음: aiohttp(Apache-2.0) 등과 한 프로그램이 되지 않게."""
    START_SEC = 5.0  # 막 띄운 프로그램의 첫 답을 기다리는 한계
    REPLY_SEC = 1.0  # 그 뒤의 답(보통 1ms 안)
    RETRY_SEC = 5.0  # 답이 없거나 끝나 버리면 이만큼 쉬고 다시 띄움. 그동안은 진동만 없음

    def __init__(self):
        self.proc = None
        self.replies = None
        self.answered = False
        self.retry_at = 0.0

    def start(self):
        if self.proc is not None or time.monotonic() < self.retry_at:
            return
        self.proc = subprocess.Popen([sys.executable, str(Path(__file__).with_name("hd_rumble.py"))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="ascii")
        self.replies, self.answered = queue.SimpleQueue(), False
        threading.Thread(target=self._read, args=(self.proc.stdout, self.replies), daemon=True).start()

    @staticmethod
    def _read(out, replies):
        # 읽기는 따로 도는 스레드가: 답이 안 와도 이벤트 루프가 정한 시간만 기다리게
        for line in out:
            replies.put(line)
        replies.put("")  # 프로그램이 끝남

    def decode(self, seat, fresh, packets):
        """→ 리포트마다 샘플 [left, right, strong, weak] 0~3개. 디코더가 없으면 None."""
        try:
            self.start()
            if self.proc is None:
                return None
            self.proc.stdin.write(f"{seat} {'new' if fresh else 'same'} {b''.join(packets).hex()}\n")
            self.proc.stdin.flush()
            decoded = json.loads(self.replies.get(timeout=self.REPLY_SEC if self.answered else self.START_SEC))
            self.answered = True
            return decoded
        except (OSError, ValueError, queue.Empty) as e:  # 끝난 프로그램의 빈 답은 ValueError(JSON)
            print(f"진동 디코더가 답하지 않아 {self.RETRY_SEC:.0f}초 뒤 다시 띄움: {type(e).__name__}", flush=True)
            self.stop(self.RETRY_SEC)
            return None

    def stop(self, pause=0.0):
        proc, self.proc = self.proc, None
        self.retry_at = time.monotonic() + pause
        if proc is not None:
            proc.kill()  # 파이프만 닫으면 nxbt 의 자식 프로세스가 사본을 쥐고 있어 끝나지 않음
            proc.wait()
            try:
                proc.stdin.close()
            except OSError:
                pass


rumble_decoder = RumbleDecoder()


def _peak(samples):
    return [round(max(level), 2) for level in zip(*samples)]


def decode_rumble_packets(slot, packets):
    """8바이트 진동 리포트 목록을 디코더 프로그램에 맡겨 푼 뒤 보낼 값을 고름.
    반환: (peak_quad, tail_quad_or_None) 또는 None (새 샘플 없음).
    quad = [left_amp, right_amp, strong, weak] (0..1)."""
    if not packets:
        return None
    decoded = rumble_decoder.decode(slot.slot_id, slot.rumble_fresh, packets)
    if decoded is None:  # 멈추라는 리포트도 못 푸니, 떨던 패드가 계속 떨지 않게 멈춤
        slot.rumble_fresh = True
        return ([0.0, 0.0, 0.0, 0.0], None) if any(slot.last_rumble) else None
    slot.rumble_fresh = False
    decoded = [samples for samples in decoded if samples]
    if not decoded:
        return None
    # 마지막 패킷 자체가 0 정지이고 현재 진동 중이면 15ms 피크 유지 없이 즉시 정지
    if any(slot.last_rumble) and not any(_peak(decoded[-1])):
        return ([0.0, 0.0, 0.0, 0.0], None)
    # 15ms 안의 최대 3샘플 중 피크를 사용
    flat = [sample for samples in decoded for sample in samples]
    peak_quad, tail_quad = _peak(flat[-3:]), _peak(flat[-1:])
    return (peak_quad, tail_quad if tail_quad != peak_quad else None)


async def _send_ws_many(socks, msg):
    for sock in socks:
        try:
            await sock.send_str(msg)
        except (ConnectionError, RuntimeError):
            pass  # 끊기는 중인 소켓: ws_handler 가 정리함


def dispatch_rumble(slot, quad, now=None, *, force=False):
    """값이 바뀌거나 진동 중 60ms 경과 또는 0 정지 시 전송.
    열린 입력 DataChannel(UDP)이 있으면 rseq 붙여 DC 로 전송, 0 정지는 WS 로도 동시 전송."""
    ts = time.monotonic() if now is None else now
    is_stop = not any(quad)
    was_active = any(slot.last_rumble)
    changed = quad != slot.last_rumble
    keepalive = (not is_stop) and (ts - slot.rumble_sent_at >= RUMBLE_KEEPALIVE_SEC)
    if not force and not changed and not keepalive:
        return None
    if is_stop and not was_active and not force:
        return None
    slot.last_rumble = list(quad)
    slot.rumble_sent_at = ts
    slot.rumble_seq += 1
    # rumble = [왼쪽, 오른쪽] (화면 흔들림), lh = [저주파, 고주파] (패드·폰 진동)
    msg = json.dumps({
        "rumble": quad[:2],
        "lh": quad[2:],
        "s": slot.slot_id,
        "rseq": slot.rumble_seq,
    })
    ws_targets = []
    for sock, cid in list(clients.items()):
        who = client_auth.get(cid, ADMIN)
        if who[0] == "seat" and who[1] != slot.slot_id:
            continue  # 자리 링크는 그 자리의 진동만 받음
        sent_dc = False
        dc = client_dcs.get(cid)
        if dc is not None and getattr(dc, "readyState", None) == "open":
            try:
                dc.send(msg)
                sent_dc = True
            except Exception:
                pass
        if is_stop or not sent_dc:
            ws_targets.append(sock)
    if ws_targets:
        try:
            loop = asyncio.get_running_loop()
            _spawn_bg(_send_ws_many(ws_targets, msg), loop=loop)
        except RuntimeError:
            pass
    return msg


def _settle_rumble_tail(slot):
    slot.rumble_tail_handle = None
    tail = slot.rumble_tail
    slot.rumble_tail = None
    if tail is None or slot.recreating or slot_state(slot) != "connected":
        return
    dispatch_rumble(slot, tail[0])


def _schedule_rumble_tail(slot, tail_quad, now):
    _cancel_tail_timer(slot)
    if tail_quad is None:
        return
    slot.rumble_tail = (tail_quad, now + RUMBLE_PEAK_WINDOW_SEC)
    loop = _event_loop
    if loop is not None and not loop.is_closed():
        try:
            slot.rumble_tail_handle = loop.call_later(RUMBLE_PEAK_WINDOW_SEC, _settle_rumble_tail, slot)
        except Exception:
            slot.rumble_tail_handle = None


def process_rumble_packets(slot, packets, now=None):
    """수신된 8바이트 진동 패킷 목록을 디코딩해 즉시 전송하고 필요 시 15ms 꼬리 정착 예약."""
    if not packets or slot.recreating or slot_state(slot) != "connected":
        return None
    ts = time.monotonic() if now is None else now
    res = decode_rumble_packets(slot, packets)
    if res is None:
        return None
    peak_quad, tail_quad = res
    _schedule_rumble_tail(slot, tail_quad, ts)
    return dispatch_rumble(slot, peak_quad, now=ts)


def _on_rumble_readable(slot, conn, fd):
    if slot.rumble_conn is not conn:
        _detach_conn_on_loop(_event_loop, None, fd)
        return
    chunks = []
    eof = False
    while True:
        try:
            data = os.read(fd, 512)
        except BlockingIOError:
            break
        except OSError:
            eof = True
            break
        if not data:
            eof = True
            break
        slot.rumble_buf.extend(data)
    while len(slot.rumble_buf) >= 8:
        chunks.append(bytes(slot.rumble_buf[:8]))
        del slot.rumble_buf[:8]
    if chunks:
        process_rumble_packets(slot, chunks)
    if eof:
        slot.rumble_conn = None
        slot.rumble_fd = None
        slot.rumble_buf.clear()
        _detach_conn_on_loop(_event_loop, conn, fd)


async def rumble_watch():
    # 파이프 활성 시: 끊김 정지·60ms 유지 전송 감시; 파이프 없는 자리는 state["rumble"] 200Hz 폴링 폴백
    while True:
        has_fallback = False
        any_active = False
        try:
            now = time.monotonic()
            for slot in slots:
                if slot.recreating or slot_state(slot) != "connected":
                    _cancel_tail_timer(slot)
                    slot.last_raw_rumble = None
                    slot.rumble_fresh = True
                    if any(slot.last_rumble):
                        dispatch_rumble(slot, [0, 0, 0, 0], now=now)
                    continue
                if slot.rumble_fd is None:
                    has_fallback = True
                    raw = nx_state(slot).get("rumble")
                    if raw and raw != slot.last_raw_rumble:
                        slot.last_raw_rumble = raw
                        try:
                            raw8 = bytes.fromhex(raw)
                        except ValueError:
                            raw8 = b""
                        if len(raw8) == 8:
                            process_rumble_packets(slot, [raw8], now=now)
                if slot.rumble_tail is not None and slot.rumble_tail_handle is None and now >= slot.rumble_tail[1]:
                    tail_quad, _ = slot.rumble_tail
                    slot.rumble_tail = None
                    dispatch_rumble(slot, tail_quad, now=now)
                if any(slot.last_rumble):
                    any_active = True
                    if now - slot.rumble_sent_at >= RUMBLE_KEEPALIVE_SEC:
                        dispatch_rumble(slot, slot.last_rumble, now=now)
        except asyncio.CancelledError:
            raise
        except Exception:
            traceback.print_exc()
        if has_fallback:
            await asyncio.sleep(RUMBLE_FALLBACK_POLL_SEC)
        elif any_active:
            await asyncio.sleep(RUMBLE_PIPE_WATCH_SEC)
        else:
            await asyncio.sleep(0.02)


# 스위치의 호출을 듣는 창:간격(0.625ms 단위). 실기에서 등록이 평균 25초 → 10초. 창까지 넓히면(128:256) 스위치에 아예 안 보였음
SCAN_PAIRING = ("inqparms", "18:512", "pageparms", "18:256")
SCAN_DEFAULT = ("inqparms", "18:4096", "pageparms", "18:2048")


async def class_guard():
    """페어링 대기 중인 자리마다 해당 hciN 의 Class 를 게임패드(0x002508)로 유지.
    nxbt 가 설정한 직후 bluetoothd 가 0 으로 되돌리는 경우가 있어 (nxbt 주석의 경쟁 조건) Switch 가 못 찾음.
    스캔 간격도 대기하는 동안만 줄이고, 붙거나 취소하면 되돌림: 남으면 게임 중에 전파 시간을 뺏음."""
    scans = {}  # 자리마다 간격을 줄여 둔 컨트롤러 (None: 기본값). 처음엔 비어 있어, 다시 시작하기 전에 줄여 둔 값도 되돌림
    while True:
        for slot in slots:
            if slot.recreating or slot.failed:
                continue
            waiting = not slot.addrs and slot_state(slot) != "connected"
            if waiting and len(slots) > 1 and SYS_BT.is_dir() and not (SYS_BT / slot.hci).exists():
                # 접속 대기 중에는 어댑터가 빠져도 nxbt 가 모름: 다시 꽂으면 페어링 대기를 새로 시작하게 자리를 내려 둠
                schedule_recreate(slot, recreate_slot, slot, reason="adapter-gone")
                continue
            try:
                scan = slot.idx if waiting else None  # 새로 대기할 때마다 어댑터가 껐다 켜져 기본값이 되므로 컨트롤러마다 다시 넣음
                if scans.get(slot.slot_id, "") != scan:
                    p = await asyncio.create_subprocess_exec(
                        "hciconfig", slot.hci, *(SCAN_PAIRING if waiting else SCAN_DEFAULT),
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                    )
                    if await p.wait() == 0:  # 어댑터가 꺼져 있었으면 다음에 다시
                        scans[slot.slot_id] = scan
                if not waiting:
                    continue
                p = await asyncio.create_subprocess_exec(
                    "hciconfig", slot.hci, "class",
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                )
                out = (await p.communicate())[0].decode(errors="ignore")
                if "0x002508" not in out.lower():
                    p2 = await asyncio.create_subprocess_exec(
                        "hciconfig", slot.hci, "class", "0x002508",
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                    )
                    await p2.wait()
                    print(f"페어링 대기({slot.hci}): 어댑터 Class 를 게임패드로 다시 설정", flush=True)
            except OSError:
                pass
        await asyncio.sleep(2)


WOLF_SOCK = "/run/wolf/wolf.sock"  # compose 프로필 moonlight 의 Wolf 가 여는 API 소켓. 없으면 Moonlight 를 안 켠 설치


async def wolf_api(path, body=None):
    """Wolf API 호출(유닉스 소켓, 본문이 있으면 POST) → 응답 JSON. 실패하면 {"success": False}."""
    try:
        async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(WOLF_SOCK),
                                         timeout=aiohttp.ClientTimeout(total=3)) as http:
            async with http.request("GET" if body is None else "POST", "http://wolf/api/v1/" + path, json=body) as res:
                return await res.json(content_type=None)
    except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError):
        return {"success": False}


def parse_ml(data):
    """Moonlight 페어링 요청 {"ml": "list" | "pair" | "unpair"} 검증 → Wolf API (경로, 본문). 목록만 볼 때는 None."""
    op = data["ml"]
    if op == "list":
        return None
    if op == "pair":  # Moonlight 화면에 나온 PIN 을 대기 중인 요청(secret)에 넣음
        secret, pin = data["secret"], data["pin"]
        if not (isinstance(secret, str) and re.fullmatch(r"[0-9A-Za-z]{1,64}", secret)
                and isinstance(pin, str) and re.fullmatch(r"[0-9]{4}", pin)):
            raise ValueError("ml")
        return "pair/client", {"pair_secret": secret, "pin": pin}
    if op == "unpair":
        cid = data["id"]
        if not (isinstance(cid, str) and re.fullmatch(r"[0-9]{1,32}", cid)):
            raise ValueError("ml")
        return "unpair/client", {"client_id": cid}
    raise ValueError("ml")


async def moonlight_reply(sock, call):
    """페어링 · 해제를 Wolf 에 넘기고, 대기 중인 요청과 페어링된 기기(스트리밍 중이면 그 주소)를 돌려줌."""
    try:  # Wolf 응답 모양이 다르면(버전 차이 등) 실패로 알림: 예외로 /ws 를 끊지 않음
        ok = call is None or (await wolf_api(*call)).get("success") is True
        pending, paired, sessions = await asyncio.gather(wolf_api("pair/pending"), wolf_api("clients"), wolf_api("sessions"))
        live = {s.get("client_id"): s.get("client_ip") for s in sessions.get("sessions", [])}
        msg = {"ml": {
            "ok": ok and paired.get("success") is True,
            "pending": [{"secret": r["pair_secret"], "ip": r["client_ip"]} for r in pending.get("requests", [])],
            "clients": [{"id": c["client_id"], "ip": live.get(c["client_id"])} for c in paired.get("clients", [])],
        }}
    except (AttributeError, KeyError, TypeError):
        msg = {"ml": {"ok": False, "pending": [], "clients": []}}
    if not sock.closed:
        await sock.send_str(json.dumps(msg))


def _reject_const(s):
    raise ValueError(s)


def status_msg(client_id=None, now=None):
    now = time.monotonic() if now is None else now
    slot_list = []
    for slot in slots:
        st = slot_state(slot)
        users = sum(
            1 for (_, sid), (_, ts) in inputs.items()
            if sid == slot.slot_id and now - ts < USER_ACTIVE_SEC
        )
        claimers = sum(1 for sset in seats.values() if slot.slot_id in sset)
        you_claimed = client_id is not None and slot.slot_id in seats.get(client_id, ())
        player = nx_state(slot).get("player") if st == "connected" else None
        if player != slot.player[0]:
            slot.player = (player, now)
        slot_list.append({
            "state": st,
            "mode": slot.mode,
            "users": users,
            "pairing": not slot.addrs and st != "connected" and not slot.failed,
            "claimed": {"claimers": claimers, "you": you_claimed},
            "fail": None if st in ("connected", "crashed") else slot.fail,  # 연결 안 된 이유. 재시도로 상태가 오가는 동안에도 그대로
            **({"player": player} if player and now - slot.player[1] >= PLAYER_HOLD_SEC else {}),  # 스위치가 준 번호: 자리 번호와 다를 수 있음
        })
    s0 = slot_list[0] if slot_list else {"state": "unknown", "mode": "pro"}
    msg = {
        "slots": slot_list,
        "state": s0["state"],  # 하위 호환용(자리 0)
        "mode": s0["mode"],
        "quality": read_user_quality(),
        "qualityNow": quality_now(client_id),  # 자동 조절로 내려가 있으면 quality 와 다름 (ladder 면 이 기기만의 값)
        "ladder": encoder_ladder(),  # 참이면 화질이 바뀔 때 브라우저가 새 영상을 먼저 연결한 뒤 바꿈
        "autoq": read_autoq(),
        "lowlat": read_lowlat(),
        "wake": wake_status(),
    }
    if client_id is not None:
        msg["you"] = client_id
    who = client_auth.get(client_id)
    if who:
        msg["role"] = who[0]
        if who[0] == "seat":
            msg["own"] = who[1]
        if who[0] == "admin" and TOKEN:  # 링크 관리는 TOKEN 을 켠 설치의 관리자만
            wall = time.time()  # 남은 시간은 서버가 계산해 보냄: 기기 시계가 틀려도 맞게 보이도록
            msg["links"] = [{**ln, "left": max(0, int(ln["exp"] - wall))} if "exp" in ln else ln for ln in links]
        if who[0] == "admin" and os.path.exists(WOLF_SOCK):  # 설정 화면에 Moonlight 페어링을 보임
            msg["moonlight"] = True
        if who[0] == "admin" and cfg.get("mlmap"):  # 웹 설정 화면과 moonlight-bridge(관리자로 붙음)가 읽음
            msg["mlmap"] = cfg["mlmap"]
    return json.dumps(msg)


def _sys_text(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def _sys_dirs(root, prefix):
    try:
        return sorted(p for p in root.iterdir() if p.name.startswith(prefix))
    except OSError:
        return []


def diag_capture():
    """캡처 장치 이름(sysfs, 장치를 열지 않음)과 인코더가 고른 포맷."""
    names = []
    for d in _sys_dirs(SYS_V4L, "video"):
        name = _sys_text(d / "name")
        if name and name not in names:  # 장치 하나가 videoN 노드를 여러 개 만듦
            names.append(name)
    state = _sys_text(ENCODER_STATE_FILE).split()
    return {"devices": names, "format": state[1] if len(state) >= 3 else None}


def diag_bluetooth():
    blocked = any(
        _sys_text(d / "type") == "bluetooth" and "1" in (_sys_text(d / "soft"), _sys_text(d / "hard"))
        for d in _sys_dirs(SYS_RFKILL, "rfkill")
    )
    # hci0:11 처럼 연결마다 생기는 항목은 어댑터가 아님
    return {"adapters": sum(d.name[3:].isdigit() for d in _sys_dirs(SYS_BT, "hci")), "blocked": blocked}


class EncoderProgress(asyncio.DatagramProtocol):
    """ffmpeg -progress udp://… 가 보내는 "frame=N" 을 받아 최근 몇 초의 실제 fps 를 계산."""

    def __init__(self):
        self.samples = []  # (monotonic 시각, 누적 프레임 수)

    def datagram_received(self, data, addr):
        m = re.search(rb"^frame=\s*(\d+)", data, re.M)
        if m:
            self.feed(int(m.group(1)), time.monotonic())

    def feed(self, frame, now):
        if self.samples and frame < self.samples[-1][1]:
            self.samples.clear()  # ffmpeg 가 다시 떠서 프레임 수가 0 부터
        self.samples.append((now, frame))
        while now - self.samples[0][0] > ENC_FRESH_SEC:
            self.samples.pop(0)

    def status(self, now):
        fresh = [(t, f) for t, f in self.samples if now - t <= ENC_FRESH_SEC]
        if not fresh:
            return {"running": False, "fps": None}
        (t0, f0), (t1, f1) = fresh[0], fresh[-1]
        return {"running": True, "fps": round((f1 - f0) / (t1 - t0), 1) if t1 - t0 >= 1 else None}


enc_progress = EncoderProgress()
_mtx_rate = [None, 0, None]  # 직전 (monotonic 시각, bytesReceived, kbps): 두 번의 조회 사이 증가량으로 비트레이트 계산


def diag_stream(path, now):
    """mediamtx API 의 경로 정보(dict, 못 읽었으면 None) → 송출 여부 · 코덱 · 비트레이트 · 시청자 수."""
    if not isinstance(path, dict):
        return {"api": False}
    got = path.get("bytesReceived")
    t0, b0 = _mtx_rate[:2]
    if _mtx_rate[3:] != [path.get("name")]:  # 화질이 바뀌어 다른 경로를 봄: 예전 경로의 바이트 수와 비교하지 않음
        t0 = None
    if not isinstance(got, int) or not path.get("ready"):
        _mtx_rate[:] = [None, 0, None]  # 송출이 끊기면 예전 비트레이트를 남기지 않음
    elif t0 is None or now - t0 >= 1 or got < b0:
        kbps = round((got - b0) * 8 / (now - t0) / 1000) if t0 is not None and got >= b0 and now - t0 < 30 else None
        _mtx_rate[:] = [now, got, kbps, path.get("name")]
    readers, tracks = path.get("readers"), path.get("tracks")
    return {
        "api": True,
        "ready": bool(path.get("ready")),
        "codecs": [str(c)[:16] for c in tracks][:4] if isinstance(tracks, list) else [],
        "kbps": _mtx_rate[2],
        "viewers": len(readers) if isinstance(readers, list) else 0,
    }


def diag_report(mtx_path, now=None):
    """진단 화면용 상태. 주소·MAC·토큰 같은 개인 값은 넣지 않는다(버그 신고에 그대로 붙이므로)."""
    now = time.monotonic() if now is None else now
    enc = enc_progress.status(now)
    state = _sys_text(ENCODER_STATE_FILE).split()
    enc["preset"], enc["lowlat"] = (state[0], state[2]) if len(state) >= 3 else (None, None)
    enc["backend"] = state[3] if len(state) > 3 else None  # vaapi(iHD) · nvenc · x264
    autoq = {"on": read_autoq() == "on", "quality": read_quality(), "picked": read_user_quality()}
    if encoder_ladder():  # 기기마다 다름: 단계별 기기 수만 (같은 기기의 탭 여러 개는 하나로 셈)
        levels = [quality_now(cid) for cid in {dev: cid for cid, dev in client_dev.items()}.values()]
        autoq["levels"] = {q: levels.count(q) for q in QUALITIES if q in levels}
    return {
        "version": VERSION,
        "capture": diag_capture(),
        "bluetooth": diag_bluetooth(),
        "slots": [{k: s[k] for k in ("state", "mode", "pairing", "fail")} for s in json.loads(status_msg(now=now))["slots"]],
        "encoder": enc,
        "stream": diag_stream(mtx_path, now),
        "input": {"udp": HAS_AIORTC, "dc": len(client_dcs), "clients": len(clients)},
        "token": bool(TOKEN),
        "autoq": autoq,
        "ice": ICE_SERVERS[0]["urls"].split(":")[0] if ICE_SERVERS else None,  # 종류만(stun·turn·turns): 주소는 개인 값
    }


def _valid_ping_val(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)


async def _close_pc(pc):
    try:
        await pc.close()
    except Exception:
        pass


async def handle_dc_offer(client_id, offer, sock, who=ADMIN):
    """WS 위로 SDP offer/answer 를 교환해 입력 전용 WebRTC DataChannel 수립 (ICE_URL 이 없으면 호스트 ICE 후보만)."""
    if not HAS_AIORTC:
        if not sock.closed:
            try:
                await sock.send_str(json.dumps({"dc_unavailable": True}))
            except (ConnectionError, RuntimeError):
                pass
        return
    if not isinstance(offer, dict):
        return
    sdp = offer.get("sdp")
    typ = offer.get("type")
    if not isinstance(sdp, str) or typ != "offer" or len(sdp) > 65536:
        return

    prev_pc = client_pcs.pop(client_id, None)
    client_dcs.pop(client_id, None)
    if prev_pc is not None:
        _spawn_bg(_close_pc(prev_pc))

    # 기본은 외부 서버 없이 호스트 후보만 수집. ICE_URL 을 정했을 때만 STUN/TURN 사용
    pc = RTCPeerConnection(RTCConfiguration(iceServers=[RTCIceServer(**s) for s in ICE_SERVERS]))
    client_pcs[client_id] = pc

    @pc.on("datachannel")
    def on_datachannel(channel):
        if channel.label != "input":
            return
        if client_pcs.get(client_id) is pc:
            client_dcs[client_id] = channel

        @channel.on("close")
        def on_close():
            if client_dcs.get(client_id) is channel:
                client_dcs.pop(client_id, None)

        @channel.on("message")
        def on_message(message):
            if client_pcs.get(client_id) is not pc:
                return
            if not isinstance(message, str) or len(message) > 4096:
                return
            try:
                data = json.loads(message, parse_constant=_reject_const)
                if not isinstance(data, dict):
                    return
                if "ping" in data:
                    v = data["ping"]
                    if _valid_ping_val(v) and channel.readyState == "open":
                        try:
                            channel.send(json.dumps({"pong": v}))
                        except Exception:
                            pass
                    return
                apply_client_input(client_id, data, who=who)
            except (ValueError, TypeError, KeyError, OverflowError):
                return

    @pc.on("connectionstatechange")
    async def on_conn_state():
        if pc.connectionState in ("failed", "closed"):
            if client_pcs.get(client_id) is pc:
                client_pcs.pop(client_id, None)
                client_dcs.pop(client_id, None)
            await _close_pc(pc)

    try:
        await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type=typ))
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)
        if client_pcs.get(client_id) is not pc or sock.closed:
            await _close_pc(pc)
            return
        await sock.send_str(json.dumps({
            "dc_answer": {
                "type": pc.localDescription.type,
                "sdp": pc.localDescription.sdp,
            }
        }))
    except Exception as e:
        print(f"DC 시그널링 실패(client {client_id}): {e}", flush=True)
        if client_pcs.get(client_id) is pc:
            client_pcs.pop(client_id, None)
            client_dcs.pop(client_id, None)
        await _close_pc(pc)
        if not sock.closed:
            try:
                await sock.send_str(json.dumps({"dc_error": True}))
            except (ConnectionError, RuntimeError):
                pass


TOKEN = os.environ.get("TOKEN", "")  # 접속 토큰(선택): 비어 있으면 검사 없음


def ice_servers(env):
    """ICE_URL(stun:·turn:·turns: 주소 하나)·ICE_USERNAME·ICE_PASSWORD → 브라우저 RTCIceServer 목록.
    비어 있으면 [] = 호스트 후보만. compose 가 같은 값을 mediamtx(webrtcICEServers2)에도 넘김."""
    url = env.get("ICE_URL", "").strip()
    if not url:
        return []
    if not url.startswith(("stun:", "turn:", "turns:")):
        print(f"ICE_URL 무시 (stun:·turn:·turns: 로 시작해야 함): {url}", flush=True)
        return []
    if url.startswith("stun:"):
        return [{"urls": url}]
    if not env.get("ICE_USERNAME") or not env.get("ICE_PASSWORD"):
        # 자격 증명 없는 TURN 은 브라우저가 연결 자체를 거부함
        print("ICE_URL 무시 (TURN 은 ICE_USERNAME·ICE_PASSWORD 가 필요함)", flush=True)
        return []
    return [{"urls": url, "username": env["ICE_USERNAME"], "credential": env["ICE_PASSWORD"]}]


ICE_SERVERS = ice_servers(os.environ)


def auth(req):
    """주소의 ?k= → (역할, 자리, 링크 토큰). TOKEN 이 없으면 모두 관리자, 맞는 것이 없으면 None.
    (브라우저 WebSocket 은 헤더를 못 붙여 주소로 받음)"""
    if not TOKEN:
        return ADMIN
    k = req.query.get("k", "").encode()
    if hmac.compare_digest(k, TOKEN.encode()):
        return ADMIN
    for ln in links:
        if hmac.compare_digest(k, ln["k"].encode()) and link_live(ln):  # 만료 뒤 정리(1초 주기)를 기다리지 않고 바로 거부
            return (ln["role"], ln.get("slot"), ln["k"])
    return None


def token_ok(req):
    """TOKEN 을 켰으면 /ws·/whep·/ice 주소의 ?k= 가 TOKEN 이나 만들어 둔 링크의 토큰이어야 함."""
    return auth(req) is not None


def same_origin(req):
    """다른 사이트의 페이지가 보낸 요청 차단: 브라우저가 붙인 Origin 의 호스트가 요청 Host 와 같아야 함.
    Origin 이 없는 요청(브라우저가 아닌 클라이언트)은 통과. 프록시 뒤에서는 X-Forwarded-Host 도 인정."""
    origin = req.headers.get("Origin")
    if not origin:
        return True
    host = urlsplit(origin).netloc.lower()
    return host in {h.lower() for h in (req.host, req.headers.get("X-Forwarded-Host")) if h}


async def ws_handler(req):
    global _next_client_id
    if not same_origin(req):
        return web.Response(status=403, text="cross-origin request refused")
    # WebRTC SDP offer 수용을 위해 max_msg_size=65536 (일반 메시지는 아래에서 4096B 제한)
    sock = web.WebSocketResponse(heartbeat=5, max_msg_size=65536)
    await sock.prepare(req)
    who = auth(req)
    if who is None:
        # 브라우저는 WebSocket 의 HTTP 상태 코드를 볼 수 없어서, 연 뒤 이유를 알려 주고 닫음 (다시 붙지 않게)
        await sock.send_str(json.dumps({"denied": True}))
        await sock.close()
        return sock
    _next_client_id += 1
    client_id = _next_client_id
    client_auth[client_id] = who
    if _DEV_RE.fullmatch(req.query.get("d", "")):  # 없으면(예전 페이지 · moonlight-bridge) 기기별 조절 없이 고른 화질
        client_dev[client_id] = req.query["d"]
    role = who[0]

    async def report():
        while not sock.closed:
            try:
                await sock.send_str(status_msg(client_id))
            except (ConnectionError, RuntimeError):
                break
            await asyncio.sleep(1)

    reporter = asyncio.create_task(report())
    clients[sock] = client_id
    for slot in slots:  # 재시도 간격이 길어져 있어도 접속하면 바로 붙도록
        retry_now(slot)
    try:
        async for m in sock:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            try:
                data = json.loads(m.data, parse_constant=_reject_const)
                if not isinstance(data, dict):
                    continue
                if role != "admin" and not LINK_KEYS.issuperset(data):
                    continue  # 설정 · 페어링 · 깨우기 · 링크 관리 등 그 밖의 모든 것은 관리자만
                if "dc_offer" in data:
                    if role == "watch":  # 입력 전용 채널: 관전은 쓸 일이 없음 (웹이 다시 시도하지 않게 알림)
                        await sock.send_str(json.dumps({"dc_unavailable": True}))
                    else:
                        _spawn_bg(handle_dc_offer(client_id, data["dc_offer"], sock, who))
                    continue
                if len(m.data) > 4096:
                    continue
                if "ping" in data:
                    v = data["ping"]
                    # 입력 RTT 측정: 유한 숫자만 회신 (bool 은 int 하위 타입이라 제외)
                    if _valid_ping_val(v) and not sock.closed:
                        await sock.send_str(json.dumps({"pong": v}))
                    continue
                if "link_add" in data or "link_del" in data:
                    if "link_add" in data:
                        add_link(data["link_add"], data.get("ttl"))
                    else:
                        await del_link(data["link_del"])
                    if not sock.closed:
                        await sock.send_str(status_msg(client_id))
                    continue
                if "ml" in data:
                    _spawn_bg(moonlight_reply(sock, parse_ml(data)))
                    continue
                if "mlmap" in data:  # {"mlmap": 표 | None, "n": 컨트롤러 번호}
                    set_mlmap(data.get("n"), data["mlmap"])
                    if not sock.closed:
                        await sock.send_str(status_msg(client_id))
                    continue
                if "pair" in data:
                    if data["pair"] is True:
                        sid = parse_slot(data)
                        schedule_recreate(slots[sid], request_pair, sid)
                    elif data["pair"] is False:  # 페어링 취소: 이전 재접속 주소로 되돌려 다시 연결
                        sid = parse_slot(data)
                        schedule_recreate(slots[sid], recreate_slot, slots[sid], pair=False, reason="pair-cancel")
                    continue
                if "reconnect" in data:  # 45초 재시도를 기다리지 않고 지금 다시 연결
                    if data["reconnect"] is True:
                        slot = slots[parse_slot(data)]
                        slot.turns = 0
                        if slot.recreating or (slot.addrs and not slot.pair and (_wake_sending
                                or any(o.recreating or o.due or slot_state(o) == "reconnecting" for o in slots if o is not slot))):
                            slot.flaps = min(slot.flaps, FLAP_FREE + 1)
                            retry_now(slot, force=True, reason="manual")  # 여러 자리를 한 번에 눌러도 pump 가 낮은 자리부터 하나씩
                        elif not slot.pair or slot.failed:  # 페어링 취소는 {"pair": false}: 페이지가 페어링이 시작된 것을 아직 모르고 보냈을 수 있음
                            schedule_recreate(slot, recreate_slot, slot, pair=False, reason="manual")
                    continue
                if "wake" in data:
                    if data["wake"] is True:
                        _spawn_bg(_wake_reply(sock, "wake", wake_switch()))
                    continue
                if "wake_reg" in data:
                    if data["wake_reg"] is True:
                        _spawn_bg(_wake_reply(sock, "wake_reg", register_wake()))
                    continue
                if "mode" in data:
                    new_mode = data["mode"]
                    if new_mode not in MODES:
                        raise ValueError(new_mode)
                    sid = parse_slot(data)
                    if new_mode != slots[sid].mode or slots[sid].recreating:  # 앞선 종류 변경이 아직 끝나지 않았을 수 있음
                        schedule_recreate(slots[sid], switch_mode, new_mode, sid)
                    continue
                if "quality" in data:
                    set_quality(data["quality"])
                    if not sock.closed:
                        await sock.send_str(status_msg(client_id))
                    continue
                if "lowlat" in data:
                    set_lowlat(data["lowlat"])
                    if not sock.closed:
                        await sock.send_str(status_msg(client_id))
                    continue
                if "autoq" in data:
                    set_autoq(data["autoq"])
                    if not sock.closed:
                        await sock.send_str(status_msg(client_id))
                    continue
                if "net" in data:
                    now = time.monotonic()
                    if not encoder_ladder():
                        if role != "watch":  # 관전 기기의 나쁜 연결이 조작하는 사람의 화질을 낮추지 않게
                            net_reports[client_id] = (*parse_net(data), now)
                    elif client_id in client_dev:  # 자기 화질만 바뀌므로 관전 기기의 보고도 받음
                        st = dev_autoq.setdefault(client_dev[client_id], {**AUTOQ_START, "lvl": 0, "net": {}, "seen": now})
                        # 탭이 여럿이면 가장 나쁜 보고가 기준. 끊긴 접속의 보고는 새 보고가 올 때까지만 남김
                        st["net"] = {c: r for c, r in st["net"].items() if c in client_dev} | {client_id: (*parse_net(data), now)}
                    continue
                if "seat" in data:
                    if role == "watch":  # 관전은 자리를 차지하지 않음
                        continue
                    new_seats = parse_seat(data)
                    if role == "seat":
                        new_seats &= {who[1]}
                    changed = seats.get(client_id) != new_seats
                    seats[client_id] = new_seats
                    if changed:
                        for s_sock, cid in list(clients.items()):
                            if not s_sock.closed:
                                try:
                                    await s_sock.send_str(status_msg(cid))
                                except (ConnectionError, RuntimeError):
                                    pass
                    continue
                apply_client_input(client_id, data, who=who)
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
    finally:
        clients.pop(sock, None)
        client_auth.pop(client_id, None)
        client_dev.pop(client_id, None)
        seats.pop(client_id, None)
        net_reports.pop(client_id, None)
        reporter.cancel()
        pc = client_pcs.pop(client_id, None)
        client_dcs.pop(client_id, None)
        if pc is not None:
            _spawn_bg(_close_pc(pc))
        # 종료된 클라이언트의 입력·순번·IMU만 제거해 다른 사용자의 입력은 유지하고 즉시 반영
        affected = set()
        affected_imu = set()
        for key in [k for k in inputs if k[0] == client_id]:
            inputs.pop(key, None)
            affected.add(key[1])
        for key in [k for k in input_seqs if k[0] == client_id]:
            input_seqs.pop(key, None)
        for key in [k for k in imu_samples if k[0] == client_id]:
            imu_samples.pop(key, None)
            affected_imu.add(key[1])
        for key in [k for k in imu_shakes if k[0] == client_id]:
            imu_shakes.pop(key, None)
            affected_imu.add(key[1])
        for sid in affected:
            if 0 <= sid < len(slots):
                push_slot_input(slots[sid])
        for sid in affected_imu:
            if 0 <= sid < len(slots):
                push_slot_imu(slots[sid])
    return sock


async def ice(req):
    """브라우저가 쓸 ICE 서버 목록. TURN 자격 증명이 들어 있어 /ws·/whep 와 같은 검사를 통과해야 내려줌."""
    if not same_origin(req):
        return web.Response(status=403, text="cross-origin request refused")
    if not token_ok(req):
        return web.Response(status=401, text="access token required")
    return web.json_response(ICE_SERVERS, headers={"Cache-Control": "no-store"})


def _get_whep_session():
    global _whep_session
    if _whep_session is None or _whep_session.closed:
        _whep_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
    return _whep_session


async def whep(req):
    if not same_origin(req):
        return web.Response(status=403, text="cross-origin request refused")
    who = auth(req)
    if who is None:
        return web.Response(status=401, text="access token required")
    body = await req.read()
    try:
        s = _get_whep_session()
        upstream = WHEP.format(mtx_path(req.query.get("q")))
        async with s.post(upstream, data=body,
                          headers={"Content-Type": "application/sdp"}) as r:
            if who[2] and r.headers.get("Location"):  # 링크로 연 영상 세션: 링크를 지울 때 끊으려고 주소를 기억
                url = urljoin(upstream, r.headers["Location"])
                if any(ln["k"] == who[2] and link_live(ln) for ln in links):
                    urls = link_whep.get(who[2], []) + [url]
                    link_whep[who[2]] = urls[-MAX_LINK_VIDEO:]
                    await _kick_whep(urls[:-MAX_LINK_VIDEO])  # 기억에서 밀려난 세션은 끊어 둠: 지울 때 못 끊는 영상이 남지 않게
                else:  # 응답을 기다리는 사이에 지워지거나 만료된 링크
                    await _kick_whep([url])
            return web.Response(status=r.status, body=await r.read(),
                                content_type=r.content_type)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
        print(f"WHEP 프록시 실패: {e}", flush=True)
        return web.Response(status=502, text="WHEP upstream error")


async def fetch_mtx_path():
    """mediamtx API 에서 고른 화질의 경로 정보를 읽음. API 가 꺼져 있거나 응답이 없으면 None.
    기기마다 다른 화질을 볼 수 있어 시청자는 모든 경로의 것을 합침."""
    try:
        async with _get_whep_session().get(MTX_PATHS_API, timeout=aiohttp.ClientTimeout(total=2)) as r:
            if r.status != 200:
                return None
            paths = {p["name"]: p for p in (await r.json())["items"]}
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError):
        return None
    readers = [x for p in paths.values() for x in p.get("readers") or []]
    return {**paths.get(mtx_path(), {}), "readers": readers}  # 경로가 아직 없으면(인코더가 안 붙음) 시청자만


async def diag(req):
    if not same_origin(req):
        return web.Response(status=403, text="cross-origin request refused")
    who = auth(req)
    if who is None:
        return web.Response(status=401, text="access token required")
    if who[0] != "admin":
        return web.Response(status=403, text="admin only")
    return web.Response(text=json.dumps(diag_report(await fetch_mtx_path())),
                        content_type="application/json", headers={"Cache-Control": "no-store"})


_log_lock = threading.Lock()  # print 는 작업 스레드(to_thread)에서도 불림


class _LogTee:
    """stdout·stderr 에 쓰는 글을 그대로 내보내면서 최근 줄을 LOG_RING 에 남김 (main() 에서만 끼움)."""

    def __init__(self, stream):
        self.stream, self.part = stream, ""

    def write(self, s):
        with _log_lock:
            *lines, part = (self.part + s).split("\n")
            self.part = part[:LOG_LINE_MAX]
            stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
            LOG_RING.extend(f"{stamp} {ln[:LOG_LINE_MAX]}" for ln in lines)
        return self.stream.write(s)

    def __getattr__(self, name):
        return getattr(self.stream, name)


_MAC_ANY_RE = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:_-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")  # dev_AA_BB_… (BlueZ 경로) 포함
_IP6_RE = re.compile(r"(?<![0-9A-Za-z])[0-9A-Fa-f.]*:[0-9A-Fa-f.]*:[0-9A-Fa-f:.]*")  # 콜론이 둘 이상인 덩어리: 아래에서 주소인지 확인
_IP4_RE = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?!\w|\.\d)")
_KEY_RE = re.compile(r"([?&]k=)[^&\s\"'<>]+")


def _redact_ip(m):
    tok = m.group().rstrip(":.")
    for cand in (tok, tok.rpartition(":")[0]):  # 뒤쪽은 "주소:포트" 꼴
        try:
            ip = ipaddress.ip_address(cand)
        except ValueError:  # 12:34:56 같은 시각, MAC, 999.1.1.1
            continue
        ip = getattr(ip, "ipv4_mapped", None) or ip  # ::ffff:1.2.3.4
        return "[ip]" + m.group()[len(cand):] if ip.is_global else m.group()
    return m.group()


def redact(text, extra=()):
    """로그 묶음에 넣기 전에 가림: 관리자·링크 토큰, TURN 주소·자격, 접속한 주소의 호스트 이름, MAC, 공인 IP.
    (웹의 "진단 내용 복사"가 쓰는 redactPrivate 과 같은 일을 서버가 아는 값까지 넣어서 함. 사설 IP 는 원인 찾기에 필요해 남김)"""
    known = {TOKEN, *(ln["k"] for ln in links), *extra}
    for srv in ICE_SERVERS:
        addr = srv["urls"].split(":", 1)[1].lstrip("/")  # 호스트:포트?transport=… 통째로도, 호스트만 적힌 것도 가림
        host = addr[1:].split("]")[0] if addr.startswith("[") else re.split(r"[:?]", addr)[0]
        known.update((srv.get("username"), srv.get("credential"), addr, host))
    for secret in sorted(filter(None, known), key=len, reverse=True):
        # JSON 안에서 이스케이프된 꼴 · 주소에 인코딩된 꼴도, 호스트 이름은 대소문자가 달라도
        for form in {secret, json.dumps(secret)[1:-1], quote(secret, safe="")}:
            text = re.sub(re.escape(form), "[hidden]", text, flags=re.I)
    text = _IP4_RE.sub(_redact_ip, _IP6_RE.sub(_redact_ip, _KEY_RE.sub(r"\1[hidden]", text)))  # IP 먼저: 2606:…:11:22:33:44:55 를 MAC 으로 잘못 자르지 않게
    return _MAC_ANY_RE.sub("[mac]", text)


def bundle_zip(mtx_path, hosts=()):
    """진단 JSON · 이 서버의 최근 로그 · 이 컨테이너가 볼 수 있는 다른 서비스의 상태를 가린 뒤 zip 하나로."""
    cfg_dir = ENCODER_STATE_FILE.parent
    services = {
        "encoder": {"state": _sys_text(ENCODER_STATE_FILE), "capture_format_detected": _sys_text(cfg_dir / "capture_format_detected")},
        "mediamtx": mtx_path,
        "moonlight": {"wolf_socket": os.path.exists(WOLF_SOCK)},  # moonlight-bridge 는 Wolf 가 떠 있을 때만 돎
    }
    files = {
        "diag.json": json.dumps(diag_report(mtx_path), indent=1),
        "services.json": json.dumps(services, indent=1, default=str),
        "nxbt.log": "\n".join(list(LOG_RING)) + "\n",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, redact(text, hosts)[-BUNDLE_FILE_MAX:])
    return buf.getvalue()


async def diag_bundle(req):
    if not same_origin(req):
        return web.Response(status=403, text="cross-origin request refused")
    who = auth(req)
    if who is None or who[0] != "admin":
        return web.Response(status=403, text="admin only")
    hosts = []
    for h in (req.host or "", *req.headers.get("X-Forwarded-Host", "").split(",")):  # 프록시가 여럿이면 쉼표로 이어짐
        try:
            hosts.append(urlsplit("//" + h.strip()).hostname)
        except ValueError:
            pass
    return web.Response(body=bundle_zip(await fetch_mtx_path(), hosts), content_type="application/zip",
                        headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="switch2-remote-logs.zip"'})


async def static(req):
    name = FILES.get(req.match_info["name"])
    if not name:
        raise web.HTTPNotFound()
    return web.FileResponse(WEB / name, headers={"Cache-Control": "no-cache"})


async def start_pump(app):
    global _event_loop
    _event_loop = asyncio.get_running_loop()
    for slot in slots:
        attach_rumble_reader(slot, _event_loop)
    try:
        rumble_decoder.start()  # 첫 진동이 프로그램이 뜨기를 기다리지 않게 미리
    except OSError as e:  # 진동만 없을 뿐이므로 서비스는 계속. 진동이 오면 다시 띄워 봄
        print(f"진동 디코더 시작 실패: {e}", flush=True)
    app["pump"] = asyncio.create_task(pump())
    app["rumble"] = asyncio.create_task(rumble_watch())
    app["class"] = asyncio.create_task(class_guard())
    app["autoq"] = asyncio.create_task(autoq_loop())
    app["links"] = asyncio.create_task(link_expiry_loop())
    try:
        app["enc_progress"], _ = await _event_loop.create_datagram_endpoint(
            lambda: enc_progress, local_addr=("127.0.0.1", ENC_PROGRESS_PORT))
    except OSError as e:  # 진단의 fps 만 못 볼 뿐이므로 서비스는 계속
        print(f"인코더 진행 보고 포트({ENC_PROGRESS_PORT}) 열기 실패: {e}", flush=True)


async def stop_pcs(app):
    global _event_loop, _whep_session
    tasks = [t for k in ("pump", "rumble", "class", "autoq", "links") if (t := app.get(k)) is not None] + list(_bg_tasks)
    for t in tasks:
        t.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    if app.get("enc_progress") is not None:
        app["enc_progress"].close()
    for slot in slots:
        detach_rumble_reader(slot)
        detach_imu_writer(slot)
    rumble_decoder.stop()
    pcs = list(client_pcs.values())
    client_pcs.clear()
    client_dcs.clear()
    if pcs:
        await asyncio.gather(*(_close_pc(pc) for pc in pcs), return_exceptions=True)
    if _whep_session is not None:
        sess = _whep_session
        _whep_session = None
        if not sess.closed:
            await sess.close()
    _event_loop = None


def make_app():
    app = web.Application()
    app.router.add_get("/ws", ws_handler)
    app.router.add_post("/whep", whep)
    app.router.add_get("/ice", ice)
    app.router.add_get("/diag", diag)
    app.router.add_get("/diag/bundle", diag_bundle)
    app.router.add_get("/{name:.*}", static)
    app.on_startup.append(start_pump)
    app.on_shutdown.append(stop_pcs)
    return app


def main():
    if not HAS_AIORTC:
        print(f"aiortc 미사용 (WS 전용으로 동작): {_AIORTC_ERR}", flush=True)
    sys.stdout, sys.stderr = _LogTee(sys.stdout), _LogTee(sys.stderr)
    init()
    # 기본은 LAN 전체에 공개. tailscale serve 등 앞단 프록시만 쓰려면 HOST=127.0.0.1
    web.run_app(
        make_app(),
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8080")),
        print=None,
    )


if __name__ == "__main__":
    main()
