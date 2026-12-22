# NXBT는 2021년 이후 정체: 호스트(3.14)가 아닌 3.11로 고정
FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
      bluez dbus rfkill iproute2 procps v4l-utils vainfo \
      $([ "$(dpkg --print-architecture)" = amd64 ] && echo intel-media-va-driver) \
      build-essential pkg-config libdbus-1-dev libglib2.0-dev libffi-dev libssl-dev \
 && rm -rf /var/lib/apt/lists/* \
 && test -f /lib/systemd/system/bluetooth.service

# nxbt의 고정 버전 의존성(cryptography 3.3, eventlet 0.31 등)은 3.11에서 깨지므로 컨트롤러 동작에 필요한 것만 설치
# aiortc: 입력 전용 WebRTC DataChannel(UDP) 지원 (av/pylibsrtp/cryptography 는 manylinux 휠 사용)
# 버전은 requirements.txt 에 고정: 다시 빌드한 날에 따라 다른 버전이 들어오지 않게
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
 && pip install --no-cache-dir --no-deps nxbt==0.1.4 \
 # nxbt가 검색 가능 시간을 180초로 고정함: 그 뒤엔 Switch 가 서버를 못 찾으므로 무제한(0)으로
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/controller.py \
 && sed -i 's/set_discoverable_timeout(180)/set_discoverable_timeout(0)/' $f \
 && grep -q 'set_discoverable_timeout(0)' $f \
 # nxbt 의 진동(rumble) 8바이트를 단방향 파이프로 즉시 전달 (바뀔 때만 조건 제거, 가득 차면 드롭, 파이프 없으면 state 폴백)
 # 반대 방향 단방향 imu_pipe 로 36바이트(3프레임 int16 LE ×6) IMU 값을 non-blocking 수신해 최신 프레임만 0x30 에 반영
 && f=/usr/local/lib/python3.11/site-packages/nxbt/nxbt.py \
 && sed -i 's/reconnect_address=None):/reconnect_address=None, rumble_pipe=None, imu_pipe=None):/' $f \
 && sed -i 's/"reconnect_address": reconnect_address,/&\n                    "rumble_pipe": rumble_pipe,\n                    "imu_pipe": imu_pipe,/' $f \
 && sed -i 's/msg\["arguments"\]\["reconnect_address"\])/msg["arguments"]["reconnect_address"], msg["arguments"].get("rumble_pipe"), msg["arguments"].get("imu_pipe"))/' $f \
 && sed -i 's/colour_buttons=colour_buttons)/colour_buttons=colour_buttons, rumble_pipe=rumble_pipe, imu_pipe=imu_pipe)/' $f \
 && sed -i 's/^        controller\.start()$/&\n        if rumble_pipe is not None: rumble_pipe.close()\n        if imu_pipe is not None: imu_pipe.close()/' $f \
 && grep -q '"rumble_pipe": rumble_pipe,' $f \
 && grep -q '"imu_pipe": imu_pipe,' $f \
 && grep -q 'colour_buttons=colour_buttons, rumble_pipe=rumble_pipe, imu_pipe=imu_pipe)' $f \
 && python -m py_compile $f \
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/server.py \
 && sed -i 's/colour_buttons=None):/colour_buttons=None, rumble_pipe=None, imu_pipe=None):/' $f \
 && sed -i 's/^        self\.colour_buttons = colour_buttons$/&\n        self._rumble_pipe = rumble_pipe\n        self._imu_pipe = imu_pipe/' $f \
 && sed -i 's/^        duration_start = time\.perf_counter()$/&\n        _rfd = self._rumble_pipe.fileno() if self._rumble_pipe is not None else None\n        if _rfd is not None: os.set_blocking(_rfd, False)\n        _ifd = self._imu_pipe.fileno() if self._imu_pipe is not None else None\n        if _ifd is not None: os.set_blocking(_ifd, False)\n        _ibuf = bytearray()\n        _imu_last = None/' $f \
 && sed -i 's/^                reply = itr\.recv(50)$/&\n                if len(reply) > 10 and reply[1] in (0x01, 0x10):\n                    rb = bytes(reply[3:11])\n                    if _rfd is not None:\n                        try: os.write(_rfd, rb)\n                        except BlockingIOError: pass\n                        except OSError: _rfd = None\n                    else:\n                        self.state["rumble"] = rb.hex()/' $f \
 && sed -i 's/^            self\.protocol\.process_commands(reply)$/            if _ifd is not None:\n                while True:\n                    try: _ic = os.read(_ifd, 1440)\n                    except BlockingIOError: break\n                    except OSError: _ifd = None; break\n                    if not _ic: _ifd = None; break\n                    _ibuf.extend(_ic)\n                if len(_ibuf) >= 36:\n                    _n = (len(_ibuf) \/\/ 36) * 36\n                    _imu_last = bytes(_ibuf[_n - 36:_n])\n                    del _ibuf[:_n]\n            if _imu_last is not None:\n                self.protocol.imu_data = _imu_last\n&/' $f \
 && grep -q 'os\.write(_rfd, rb)' $f \
 && grep -q 'self\.state\["rumble"\] = rb\.hex()' $f \
 && grep -q 'self\.protocol\.imu_data = _imu_last' $f \
 # nxbt 는 입력이 안 바뀌면 입력 리포트를 132틱(약 0.5초)에 한 번만 보냄. Switch 는 입력 리포트를 받은 직후에만
 # 출력(진동) 리포트를 보내므로 진동이 전달되지 않음: 실제 컨트롤러처럼 4틱(약 16ms, 60Hz)마다 보냄
 && sed -i 's/elif self.tick >= 132:/elif self.tick >= 4:/' $f \
 && grep -q 'elif self.tick >= 4:' $f \
 # 접속 대기 중인 컨트롤러를 제거해도 감시 스레드(non-daemon) 때문에 프로세스가 끝나지 않고 남아 0.1초마다 D-Bus 를 조회함.
 # 컨트롤러 프로세스들은 관리 프로세스의 D-Bus 연결 하나를 같이 쓰므로 응답이 뒤섞여 연결이 끊기고 관리 프로세스가 죽음: daemon 으로
 && sed -i 's/Thread(target = self.connection_reset_watchdog)/Thread(target=self.connection_reset_watchdog, daemon=True)/' $f \
 && grep -q 'connection_reset_watchdog, daemon=True)' $f && python -m py_compile $f \
 # 재연결 실패의 errno 이름을 상태에 남김 (주소마다 하나, 주소는 남기지 않음): 원래는 run() · reconnect() · save_connection() 이 OSError 를 버려
 # 스위치가 응답이 없는지 거절했는지 알 수 없음. 마지막의 OSError("Unable…", 주소) 는 errno 자리가 문장이라 건너뜀. connect() 의 bind 대체 경로는 재연결이 아니라 뺌
 && sed -i 's/^import socket$/import errno\n&/' $f \
 && sed -i 's/^        self\.state\["state"\] = "reconnecting"$/&\n        self.state["reconnect_errors"] = []/' $f \
 && sed -i '/def connect(self)/,/def reconnect(self/!s/^\( *\)except OSError:$/\1except OSError as e:\n\1    if isinstance(e.errno, int): self.state["reconnect_errors"] += [errno.errorcode.get(e.errno, str(e.errno))]/' $f \
 && grep -q '^import errno$' $f && grep -q 'self\.state\["reconnect_errors"\] = \[\]' $f \
 && [ "$(grep -c 'self\.state\["reconnect_errors"\] += ' $f)" = 3 ] && python -m py_compile $f \
 # 제거한 프로세스가 끝난 뒤에 다음 컨트롤러를 만들도록 기다림 (같은 D-Bus 연결을 동시에 쓰지 않게)
 && f=/usr/local/lib/python3.11/site-packages/nxbt/nxbt.py \
 && sed -i 's/^        self\._children\[index\]\.terminate()$/&\n        self._children[index].join(5)/' $f \
 # 제거한 자리의 Process(sentinel·상태 프록시 소켓)와 명령 Queue(파이프 2개)를 닫음: 안 닫으면 재생성마다 FD 가 4개씩 쌓여 EMFILE 로 죽음
 # 5초 안에 안 끝난 프로세스는 close() 가 ValueError 를 내므로 그대로 둠 (shutdown 때 다시 terminate)
 && sed -i 's/^        self\._children\[index\]\.join(5)$/&\n        if self._children[index].exitcode is not None: self._children.pop(index).close()\n        self._controller_queues.pop(index).close()/' $f \
 && grep -q '_children\[index\]\.join(5)' $f && grep -q '_controller_queues\.pop(index)\.close()' $f && python -m py_compile $f \
 # protocol.py 패치:
 # - 진동 켜기(0x48) ACK 0x82 → 0x80 (joycontrol 준수)
 # - IMU 감도 설정(0x41) 서브커맨드 ACK 0x80 0x41 추가
 # - 0x30 리포트 IMU 36바이트 외부 주입 지원 + replace_subarray 길이 오기(49→36) 수정 (값 없으면 기존 정지값 폴백)
 # - SPI 0x6020 공장 IMU 캘리브레이션 원점 오프셋 0 (가속 0x4000·자이로 0x343B 유지), 0x8026/0x8028 사용자 캘리브레이션 0xFF
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/protocol.py \
 && sed -i '/def enable_vibration/,/= 0x48/ s/self.report\[14\] = 0x82/self.report[14] = 0x80/' $f \
 && sed -i 's/^    TOGGLE_IMU = 0x40$/&\n    SET_IMU_SENSITIVITY = 0x41/' $f \
 && sed -i 's/^        self\.imu_enabled = False$/&\n        self.imu_data = None/' $f \
 && sed -i 's/^            self\.toggle_imu(message)$/&\n        elif message.response == SwitchResponses.SET_IMU_SENSITIVITY:\n            self.set_subcommand_reply()\n            self.set_imu_sensitivity()/' $f \
 && sed -i 's/^        self\.report\[15\] = 0x40$/&\n\n    def set_imu_sensitivity(self):\n        self.report[14] = 0x80\n        self.report[15] = 0x41/' $f \
 && sed -i 's/replace_subarray(self\.report, 14, 49, replace_arr=imu_data)/replace_subarray(self.report, 14, 36, replace_arr=(self.imu_data if self.imu_data and len(self.imu_data) == 36 else imu_data))/' $f \
 && sed -i 's/\[0xD3, 0xFF, 0xD5, 0xFF, 0x55, 0x01,  # 1/[0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  # 1/' $f \
 && sed -i 's/0x19, 0x00, 0xDD, 0xFF, 0xDC, 0xFF,  # 3/0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  # 3/' $f \
 && sed -i 's/^            replace_subarray(self\.report, 21, 24, replace_arr=sa_calibration)$/&\n        elif addr_top == 0x80 and addr_bottom in (0x26, 0x28):\n            replace_subarray(self.report, 21, min(read_length, 29), 0xFF)/' $f \
 && sed -i 's/^        0x40: SwitchResponses\.TOGGLE_IMU,$/&\n        0x41: SwitchResponses.SET_IMU_SENSITIVITY,/' $f \
 && sed -n '/def enable_vibration/,/= 0x48/p' $f | grep -q 'self.report\[14\] = 0x80' \
 && grep -q 'SET_IMU_SENSITIVITY = 0x41' $f \
 && grep -q 'replace_subarray(self.report, 14, 36, replace_arr=(self.imu_data' $f \
 && grep -q 'addr_top == 0x80 and addr_bottom in (0x26, 0x28):' $f \
 && grep -q '\[0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  # 1' $f \
 && grep -q '0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  # 3' $f \
 && python -m py_compile $f

COPY systemctl /usr/local/bin/systemctl
# hd_rumble.py 는 GPL-2.0-only: 라이선스 전문을 이미지에 함께 넣음
COPY entrypoint.sh check.sh pair_test.py hd_rumble.py pico_usb.py LICENSE-GPL-2.0.txt server.py /app/
COPY web /app/web
RUN chmod +x /usr/local/bin/systemctl /app/*.sh

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["check"]
