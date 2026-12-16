# NXBT는 2021년 이후 정체: 호스트(3.14)가 아닌 3.11로 고정
FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
      bluez dbus rfkill iproute2 procps v4l-utils vainfo intel-media-va-driver \
      build-essential pkg-config libdbus-1-dev libglib2.0-dev libffi-dev libssl-dev \
 && rm -rf /var/lib/apt/lists/* \
 && test -f /lib/systemd/system/bluetooth.service

# nxbt의 고정 버전 의존성(cryptography 3.3, eventlet 0.31 등)은 3.11에서 깨지므로 컨트롤러 동작에 필요한 것만 설치
# aiortc: 입력 전용 WebRTC DataChannel(UDP) 지원 (av/pylibsrtp/cryptography 는 manylinux 휠 사용)
RUN pip install --no-cache-dir dbus-python psutil blessed aiohttp aiortc \
 && pip install --no-cache-dir --no-deps nxbt \
 # nxbt가 검색 가능 시간을 180초로 고정함: 그 뒤엔 Switch 가 서버를 못 찾으므로 무제한(0)으로
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/controller.py \
 && sed -i 's/set_discoverable_timeout(180)/set_discoverable_timeout(0)/' $f \
 && grep -q 'set_discoverable_timeout(0)' $f \
 # nxbt 의 진동(rumble) 8바이트를 단방향 파이프로 즉시 전달 (바뀔 때만 조건 제거, 가득 차면 드롭, 파이프 없으면 state 폴백)
 && f=/usr/local/lib/python3.11/site-packages/nxbt/nxbt.py \
 && sed -i 's/reconnect_address=None):/reconnect_address=None, rumble_pipe=None):/' $f \
 && sed -i 's/"reconnect_address": reconnect_address,/&\n                    "rumble_pipe": rumble_pipe,/' $f \
 && sed -i 's/msg\["arguments"\]\["reconnect_address"\])/msg["arguments"]["reconnect_address"], msg["arguments"].get("rumble_pipe"))/' $f \
 && sed -i 's/colour_buttons=colour_buttons)/colour_buttons=colour_buttons, rumble_pipe=rumble_pipe)/' $f \
 && sed -i 's/^        controller\.start()$/&\n        if rumble_pipe is not None: rumble_pipe.close()/' $f \
 && grep -q '"rumble_pipe": rumble_pipe,' $f \
 && grep -q 'colour_buttons=colour_buttons, rumble_pipe=rumble_pipe)' $f \
 && python -m py_compile $f \
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/server.py \
 && sed -i 's/colour_buttons=None):/colour_buttons=None, rumble_pipe=None):/' $f \
 && sed -i 's/^        self\.colour_buttons = colour_buttons$/&\n        self._rumble_pipe = rumble_pipe/' $f \
 && sed -i 's/^        duration_start = time\.perf_counter()$/&\n        _rfd = self._rumble_pipe.fileno() if self._rumble_pipe is not None else None\n        if _rfd is not None: os.set_blocking(_rfd, False)/' $f \
 && sed -i 's/^                reply = itr\.recv(50)$/&\n                if len(reply) > 10 and reply[1] in (0x01, 0x10):\n                    rb = bytes(reply[3:11])\n                    if _rfd is not None:\n                        try: os.write(_rfd, rb)\n                        except BlockingIOError: pass\n                        except OSError: _rfd = None\n                    else:\n                        self.state["rumble"] = rb.hex()/' $f \
 && grep -q 'os\.write(_rfd, rb)' $f \
 && grep -q 'self\.state\["rumble"\] = rb\.hex()' $f \
 # nxbt 는 입력이 안 바뀌면 입력 리포트를 132틱(약 0.5초)에 한 번만 보냄. Switch 는 입력 리포트를 받은 직후에만
 # 출력(진동) 리포트를 보내므로 진동이 전달되지 않음: 실제 컨트롤러처럼 4틱(약 16ms, 60Hz)마다 보냄
 && sed -i 's/elif self.tick >= 132:/elif self.tick >= 4:/' $f \
 && grep -q 'elif self.tick >= 4:' $f && python -m py_compile $f \
 # nxbt 는 진동 켜기(0x48)에 기기 정보용 ACK 0x82 로 답함(복붙 오류): joycontrol 처럼 데이터 없는 ACK 0x80 으로
 && f=/usr/local/lib/python3.11/site-packages/nxbt/controller/protocol.py \
 && sed -i '/def enable_vibration/,/= 0x48/ s/self.report\[14\] = 0x82/self.report[14] = 0x80/' $f \
 && sed -n '/def enable_vibration/,/= 0x48/p' $f | grep -q 'self.report\[14\] = 0x80' && python -m py_compile $f

COPY systemctl /usr/local/bin/systemctl
COPY entrypoint.sh check.sh pair_test.py hd_rumble.py server.py /app/
COPY web /app/web
RUN chmod +x /usr/local/bin/systemctl /app/*.sh

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["check"]
