"""USB 자리(실험): 패드 상태를 직렬 포트로 Raspberry Pi Pico 2 W 에 보내면 스위치에는 유선 패드로 보임.
Pico 의 펌웨어는 s2pipe v0.1.6(https://github.com/8borane8/s2pipe, MIT, Copyright (c) 2026 Borane)을 고치지 않고 씀.
아래 프레임 형식 · 버튼 순서 · 스틱 방향은 그 firmware/packet.h · packet.c · main.c 를 따름."""
import binascii
import os
import select
import struct
import threading
import time

try:
    import termios
except ImportError:  # 윈도우에서 도는 테스트: 포트를 열 수 없는 상태로 동작
    termios = None

PADS = 8  # 펌웨어가 스위치에 보이는 패드 수: 프레임에도 늘 8개를 실음
BUTTON_BITS = {b: 1 << i for i, b in enumerate((
    "Y", "B", "A", "X", "L", "R", "ZL", "ZR", "MINUS", "PLUS", "LS", "RS", "HOME", "CAPTURE",
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"))}
NEUTRAL = struct.pack("<I4B", 0, 128, 128, 128, 128)
KEEPALIVE_SEC = 0.05  # 값이 그대로여도 다시 보내는 주기: 펌웨어는 프레임이 0.25초 끊기면 모든 패드를 중립으로 돌림
FRAME_SEC = 84 * 10 / 921600  # 프레임 하나가 선을 지나는 시간(0.9ms): 더 자주 쓰면 커널 버퍼에 쌓여 입력이 늦어짐
WRITE_TIMEOUT_SEC = 0.25
RETRY_SEC = 2.0


def pad_bytes(inp):
    """{"b": 버튼들, "l": [x, y], "r": [x, y]} (스틱 -100..100, 위가 +) → 패드 하나의 8바이트. None 이면 중립.
    직렬 쪽 스틱은 0..255, 가운데 128, 왼쪽 · 위가 0. 십자키를 방향 스위치(hat) 값으로 바꾸는 일은 펌웨어가 함."""
    if inp is None:
        return NEUTRAL
    (lx, ly), (rx, ry) = inp["l"], inp["r"]
    axes = [(v * 255 + 25600) // 200 for v in (lx, -ly, rx, -ry)]
    return struct.pack("<I4B", sum(BUTTON_BITS[b] for b in set(inp["b"])), *axes)


def frame(pads):
    """패드 8개의 상태 → 84바이트: 머리 4(magic · 버전 · 플래그), 패드 64, CRC16-CCITT 2, 깨우기용 14(안 쓰므로 0)."""
    body = struct.pack("<HBB", 0x5332, 1, 0) + b"".join(pads)
    return body + struct.pack("<H14x", binascii.crc_hqx(body, 0xFFFF))


def host_path(path):
    """컨테이너의 /dev 는 시작할 때의 사본이라 나중에 꽂은 장치가 없음: compose 가 붙인 호스트의 /dev 에서 찾음."""
    return "/host" + path if path.startswith("/dev/") and os.path.isdir("/host/dev") else path


def open_serial(path):
    """직렬 포트를 921600 8N1, 흐름 제어 없음, 논블로킹으로 엶."""
    if termios is None:
        raise OSError("직렬 포트는 리눅스에서만 쓸 수 있음")
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        speed = [termios.B921600, termios.B921600]
        chars = termios.tcgetattr(fd)[6]
        termios.tcsetattr(fd, termios.TCSANOW, [0, 0, termios.CS8 | termios.CREAD | termios.CLOCAL, 0, *speed, chars])
        if termios.tcgetattr(fd)[4:6] != speed:  # tcsetattr 는 일부만 적용돼도 성공으로 끝남
            raise OSError("어댑터가 921600bps 를 지원하지 않음")
        return fd
    except termios.error as e:  # OSError 가 아님
        os.close(fd)
        raise OSError(*e.args) from None
    except OSError:
        os.close(fd)
        raise


def write_all(fd, data):
    poll = select.poll()
    poll.register(fd, select.POLLOUT)
    end = time.monotonic() + WRITE_TIMEOUT_SEC
    while data:
        if not poll.poll(max(0, end - time.monotonic()) * 1000):
            raise OSError("쓰기 시간 초과")
        data = data[os.write(fd, data):]


class PicoPads:
    """패드 상태를 직렬 포트로 보내는 스레드. 포트가 막히거나 뽑혀도 set() 을 부르는 입력 루프는 기다리지 않음."""

    def __init__(self, path):
        self.opened = False  # 직렬 포트로 프레임이 나가고 있는지. 펌웨어가 답을 보내지 않아 스위치가 패드를 인식했는지는 알 수 없음
        self._path = path
        self._pads = [NEUTRAL] * PADS
        self._due = False
        self._sent_at = 0.0
        self._cond = threading.Condition()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="pico-usb", daemon=True)
        self._thread.start()

    def set(self, i, inp):
        """패드 i 의 상태. 바뀌면 바로, 그대로면 KEEPALIVE_SEC 마다 보냄.
        유지 전송도 서버의 pump 가 이것을 부를 때만 나감: 서버가 멈추면 프레임이 끊겨 펌웨어가 눌린 입력을 놓음."""
        data = pad_bytes(inp)
        with self._cond:
            if data != self._pads[i] or time.monotonic() - self._sent_at >= KEEPALIVE_SEC:
                self._pads[i] = data
                self._due = True
                self._cond.notify()

    def close(self):
        self._stop.set()
        with self._cond:
            self._cond.notify()
        self._thread.join(2)

    def _next(self):
        """보낼 것이 생길 때까지 기다렸다가 지금 상태의 프레임을 돌려줌. 끝내는 중이면 None."""
        with self._cond:
            self._cond.wait_for(lambda: self._due or self._stop.is_set())
            self._due = False
            self._sent_at = time.monotonic()
            return None if self._stop.is_set() else frame(self._pads)

    def _run(self):
        shown = None  # 같은 이유로 거듭 실패하는 동안은 한 번만 기록
        while not self._stop.is_set():
            fd = None
            try:
                fd = open_serial(host_path(self._path))
                while (data := self._next()) is not None:
                    write_all(fd, data)
                    if not self.opened:
                        self.opened, shown = True, None
                        print("Pico USB: 직렬 포트 열림", flush=True)
                    time.sleep(FRAME_SEC)
            except OSError as e:
                reason = e.strerror or str(e)  # str(e) 에는 장치 경로(어댑터 일련번호)가 들어감
                if reason != shown:
                    print(f"Pico USB: 직렬 포트 {'끊김' if self.opened else '열기 실패'}: {reason} → {RETRY_SEC:g}초마다 다시 시도", flush=True)
                shown = reason
            finally:
                self.opened = False
                if fd is not None:
                    try:
                        termios.tcflush(fd, termios.TCOFLUSH)  # 막힌 포트의 close 가 남은 바이트를 30초까지 기다리지 않게
                    except termios.error:  # 이미 뽑힌 장치
                        pass
                    os.close(fd)
            self._stop.wait(RETRY_SEC)
