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
 # 접속 대기 중인 컨트롤러를 제거해도 감시 스레드(non-daemon) 때문에 프로세스가 끝나지 않고 남아 0.1초마다 D-Bus 를 조회함: daemon 으로
 && sed -i 's/Thread(target = self.connection_reset_watchdog)/Thread(target=self.connection_reset_watchdog, daemon=True)/' $f \
 && grep -q 'connection_reset_watchdog, daemon=True)' $f && python -m py_compile $f \
 # 재연결 실패의 errno 이름을 상태에 남김 (주소마다 하나, 주소는 남기지 않음): 원래는 run() · reconnect() · save_connection() 이 OSError 를 버려
 # 스위치가 응답이 없는지 거절했는지 알 수 없음. 마지막의 OSError("Unable…", 주소) 는 errno 자리가 문장이라 건너뜀. connect() 의 bind 대체 경로는 재연결이 아니라 뺌
 && sed -i 's/^import socket$/import errno\n&/' $f \
 && sed -i 's/^        self\.state\["state"\] = "reconnecting"$/&\n        self.state["reconnect_errors"] = []/' $f \
 && sed -i '/def connect(self)/,/def reconnect(self/!s/^\( *\)except OSError:$/\1except OSError as e:\n\1    if isinstance(e.errno, int): self.state["reconnect_errors"] += [errno.errorcode.get(e.errno, str(e.errno))]/' $f \
 && grep -q '^import errno$' $f && grep -q 'self\.state\["reconnect_errors"\] = \[\]' $f \
 && [ "$(grep -c 'self\.state\["reconnect_errors"\] += ' $f)" = 3 ] && python -m py_compile $f \
 # 락은 준비와 재접속 동안만: 원래는 스위치가 붙을 때까지 접속 대기(connect)도 락을 잡아, 등록 대기 자리 하나가 다른 자리를 모두 막음
 && sed -i '/def run(self/,/def mainloop/s/^\( *\)itr, ctrl = self\.connect()$/\1itr = None/' $f \
 && sed -i 's/^            self\.switch_address = itr\.getpeername()\[0\]$/            if itr is None:\n                itr, ctrl = self.connect()\n&/' $f \
 && [ "$(grep -c '^ *itr = None$' $f)" = 3 ] && [ "$(grep -c 'itr, ctrl = self\.connect()' $f)" = 2 ] \
 # 보내다가 끊긴 것도 받다가 끊긴 것처럼 crashed 로 넘겨 server.py 가 그 자리만 재생성: save_connection() 은 락을 쥔 채 스위치의 응답과 접속을 끝없이 기다림
 && sed -i '/^ *# Attempt to reconnect to the Switch$/d; s/^\( *\)itr, ctrl = self\.save_connection(e)$/\1raise/' $f \
 && ! grep -q 'self\.save_connection(' $f \
 # 끊긴 이유(errors)를 쓴 다음에 crashed 로: 원래 순서면 server.py 가 그 사이에 읽어 이유 대신 처음 값(False)을 로그에 남김
 && sed -i -e '/^ *self\.state\["state"\] = "crashed"$/{h;d}' -e '/^ *self\.state\["errors"\] = traceback\.format_exc()$/G' $f \
 && grep -A1 'self\.state\["errors"\] = traceback\.format_exc()$' $f | grep -q 'self\.state\["state"\] = "crashed"$' \
 # 재접속은 자기 어댑터로: 묶지 않으면 커널이 아무 어댑터나 골라 스위치가 답하지 않음 (EHOSTDOWN)
 && sed -i 's/^\( *\)test_ctrl\.connect(.*$/\1test_ctrl.bind((self.bt.address, 0))\n\1test_itr.bind((self.bt.address, 0))\n&/' $f \
 && [ "$(grep -c 'test_itr\.bind((self\.bt\.address, 0))' $f)" = 2 ] \
 # 접속 대기도 자기 어댑터만: 주소가 아직 쓰이고 있으면 모든 어댑터(BDADDR_ANY)로 받는 대신 1초 뒤 다시 시도
 && sed -i -e 's/^\( *\)s_ctrl\.bind((socket\.BDADDR_ANY, 17))$/\1time.sleep(1)\n\1raise/' -e '/s_itr\.bind((socket\.BDADDR_ANY, 19))/d' $f \
 && ! grep -q BDADDR_ANY $f \
 # 감시 스레드는 자기 어댑터의 스위치만: 다른 자리의 스위치를 세어 지우려다 예외로 끝나지 않게
 && sed -i 's/^\( *\)paths = \(self\.bt\.find_connected_devices(.*)\)$/\1paths = [p for p in \2 if p.startswith(self.bt.device_path + "\/")]/' $f \
 && grep -q 'if p\.startswith(self\.bt\.device_path + "/")\]' $f && python -m py_compile $f \
 # D-Bus 연결은 쓰는 곳마다 따로: 기본은 프로세스 안에서 하나를 나눠 쓰고 fork 뒤에도 이어져, 응답이 뒤섞이거나 한쪽이 닫아 "Disconnected" 로 죽음
 && sed -i 's/dbus\.SystemBus()/dbus.SystemBus(private=True)/' ${f%controller/server.py}bluez.py ${f%controller/server.py}nxbt.py \
 && [ "$(cat ${f%controller/server.py}bluez.py ${f%controller/server.py}nxbt.py | grep -c 'dbus\.SystemBus(private=True)')" = 4 ] \
 # 스위치가 준 플레이어 번호를 상태에 남김: 게임 중에도 바뀜. 상태는 프로세스 사이를 오가므로 바뀔 때만 씀
 && sed -i 's/^        _imu_last = None$/&\n        _player = None/' $f \
 && sed -i 's/^            self\.protocol\.process_commands(reply)$/&\n            if self.protocol.player_number != _player: _player = self.state["player"] = self.protocol.player_number/' $f \
 && grep -q '^        _player = None$' $f && grep -q '_player = self\.state\["player"\]' $f && python -m py_compile $f \
 # SDP 레코드 등록을 setup() 에서 따로 부를 수 있게 나눔
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/controller.py \
 && sed -i 's/^        # Adding the SDP record$/        self.register_sdp()\n\n    def register_sdp(self):\n&/' $f \
 && grep -q 'def register_sdp(self):' $f && python -m py_compile $f \
 # bluetoothd 는 같은 UUID 를 하나만 받고 등록한 연결이 닫히면 지움: 자리가 재생성돼도 남도록 메인 프로세스가 등록해 들고 있음 (자리의 등록은 거절되고 setup() 이 넘어감)
 && f=/usr/local/lib/python3.11/site-packages/nxbt/nxbt.py \
 && sed -i 's/^from \.controller import ControllerServer$/import traceback\n\nfrom .controller import Controller, ControllerServer/' $f \
 && sed -i 's/^        toggle_clean_bluez(True)$/&\n        self._sdp = Controller(BlueZ(), PRO_CONTROLLER)\n        self._sdp.register_sdp()/' $f \
 # ControllerServer 를 자리 프로세스 안에서 만듦: 실패하면 관리 프로세스가 아니라 그 자리만 crashed. 만드는 동안도 락을 잡아 자리 순서대로 하나씩
 && sed -i 's/^        server = ControllerServer(/        server = lambda: ControllerServer(/' $f \
 && sed -i 's/Process(target=server\.run, args=(reconnect_address,))/Process(target=_run_controller, args=(server, self.lock, controller_state, reconnect_address))/' $f \
 && sed -i 's/^class _ControllerManager():$/def _run_controller(make_server, lock, state, reconnect_address):\n    try:\n        with lock:\n            server = make_server()\n    except Exception:\n        state["errors"] = traceback.format_exc()\n        state["state"] = "crashed"\n    else:\n        server.run(reconnect_address)\n\n\n&/' $f \
 # create_controller() 는 자리가 등록되면 바로 돌아옴: 앞 자리의 재접속(주소마다 약 5~10초)을 기다리지 않고, 바로 붙어 버린 자리(connected)를 못 알아보고 멈추지도 않음
 && sed -i '/^ *state = self\.manager_state\[controller_index\]$/,/^ *break$/c\                        break' $f \
 && grep -A1 'if controller_index in self\.manager_state\.keys():$' $f | grep -q '^ *break$' \
 && grep -q 'self\._sdp\.register_sdp()' $f && grep -q 'server = lambda: ControllerServer(' $f && grep -q '^def _run_controller(' $f \
 && grep -q 'target=_run_controller, args=(server, self\.lock, ' $f && python -m py_compile $f \
 # 제거한 프로세스가 끝난 뒤에 다음 컨트롤러를 만들도록 기다림 (같은 어댑터의 접속 대기 포트를 동시에 쓰지 않게)
 # 막 시작한 프로세스가 받은 종료 신호는 라이브러리 안에서 삼켜질 수 있어 1초 안에 안 끝나면 한 번 더 보냄: 살아남으면 포트를 계속 쥐어 그 자리는 다시 페어링할 수 없음
 && f=/usr/local/lib/python3.11/site-packages/nxbt/nxbt.py \
 && sed -i 's/^        self\._children\[index\]\.terminate()$/&\n        self._children[index].join(1)\n        self._children[index].terminate()\n        self._children[index].join(5)/' $f \
 # 제거한 자리의 Process(sentinel·상태 프록시 소켓)와 명령 Queue(파이프 2개)를 닫음: 안 닫으면 재생성마다 FD 가 4개씩 쌓여 EMFILE 로 죽음
 # 5초 안에 안 끝난 프로세스는 close() 가 ValueError 를 내므로 그대로 둠 (shutdown 때 다시 terminate)
 && sed -i 's/^        self\._children\[index\]\.join(5)$/&\n        if self._children[index].exitcode is not None: self._children.pop(index).close()\n        self._controller_queues.pop(index).close()/' $f \
 && grep -q '_children\[index\]\.join(5)' $f && grep -q '_controller_queues\.pop(index)\.close()' $f && python -m py_compile $f \
 # 옆으로 잡은 조이콘의 SL · SR 이 반대쪽 조이콘의 버튼으로 나가 게임이 무시함: 버튼을 비교하는 곳에서 JCL 과 JCR 을 서로 바꿈 (기본값 사전은 그대로)
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/input.py \
 && sed -i -E 's/"JCL_(S[LR]"(\]:|:$))/"JCX_\1/; s/"JCR_(S[LR]"(\]:|:$))/"JCL_\1/; s/"JCX_/"JCR_/' $f \
 && [ "$(grep -A1 '"JCR_S[LR]"\(\]:\|:\)$' $f | grep -c ' upper\[')" = 4 ] && [ "$(grep -A1 '"JCL_S[LR]"\(\]:\|:\)$' $f | grep -c ' lower\[')" = 4 ] && python -m py_compile $f \
 # protocol.py 패치:
 # - 진동 켜기(0x48) ACK 0x82 → 0x80 (joycontrol 준수)
 # - 플레이어 번호는 등 4개의 값(0~15)으로 찾음: 1~4번은 켜진 개수, 5~8번은 1001 · 1010 · 1011 · 0110 (리눅스 hid-nintendo.c 의 표).
 #   옆으로 잡은 조이콘 R 은 등이 거꾸로 와서(1번 = 0x08) 원래는 번호를 모르고 접속 대기가 끝나지 않음
 # - IMU 감도 설정(0x41) 서브커맨드 ACK 0x80 0x41 추가
 # - 0x30 리포트 IMU 36바이트 외부 주입 지원 + replace_subarray 길이 오기(49→36) 수정 (값 없으면 기존 정지값 폴백)
 # - SPI 0x6020 공장 IMU 캘리브레이션 원점 오프셋 0 (가속 0x4000·자이로 0x343B 유지), 0x8026/0x8028 사용자 캘리브레이션 0xFF
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/protocol.py \
 && sed -i '/def enable_vibration/,/= 0x48/ s/self.report\[14\] = 0x82/self.report[14] = 0x80/' $f \
 && sed -i '/^        if bitfield == 0x01 or /,/^            self\.player_number = 4$/c\        if bitfield:\n            self.player_number = int("0112168315672734"[bitfield \& 15 or bitfield >> 4])' $f \
 && grep -q 'self\.player_number = int("0112168315672734"\[bitfield & 15 or bitfield >> 4\])' $f && ! grep -q 'self\.player_number = 4' $f \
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
# hd_rumble.py 는 GPL-2.0-only: 라이선스 전문을 이미지에 함께 넣음. 나머지 남의 코드 · 패키지의 고지는 THIRD_PARTY_NOTICES.md
COPY entrypoint.sh check.sh pair_test.py hd_rumble.py LICENSE-GPL-2.0.txt THIRD_PARTY_NOTICES.md server.py /app/
COPY web /app/web
RUN chmod +x /usr/local/bin/systemctl /app/*.sh

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["check"]
