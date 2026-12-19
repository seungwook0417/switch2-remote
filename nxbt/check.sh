#!/bin/sh
# [FAIL]은 지금 고쳐야 할 것, [WAIT]는 하드웨어를 아직 안 꽂아서 정상인 것
FAIL=0
ok()   { echo "[OK]   $*"; }
fail() { echo "[FAIL] $*"; FAIL=1; }
wait_() { echo "[WAIT] $*"; }

echo "== Bluetooth"
[ -d /sys/class/bluetooth/hci0 ] && ok "hci0 존재" || fail "hci0 없음"
if rfkill list bluetooth | grep -q "Soft blocked: yes\|Hard blocked: yes"; then fail "rfkill 차단됨"; else ok "rfkill 해제"; fi
pgrep -x bluetoothd >/dev/null && ok "bluetoothd 실행 중" || { fail "bluetoothd 안 뜸"; cat /var/log/bluetoothd.log; }
if out=$(timeout 30 python -c "import nxbt; print(nxbt.Nxbt().get_available_adapters())" 2>&1) && echo "$out" | grep -q hci; then
  ok "nxbt 로드 + 어댑터 $out"
else
  fail "nxbt: $out"
fi

echo "== 캡처보드"
if ls /dev/video* >/dev/null 2>&1; then
  ok "$(v4l2-ctl --list-devices 2>/dev/null | head -3 | tr '\n' ' ')"
  v4l2-ctl -d /dev/video0 --list-formats-ext 2>/dev/null | grep -E "\[|Size" | head -12
else wait_ "/dev/video* 없음 (캡처보드 미연결)"; fi

echo "== GPU 인코딩 (VAAPI, 선택)"
enc=$(vainfo --display drm --device /dev/dri/renderD128 2>/dev/null | grep -E "H264|HEVC" | grep -c EncSlice)
[ "${enc:-0}" -gt 0 ] && ok "H.264/HEVC 인코드 엔트리 ${enc}개" || echo "[SKIP] VAAPI 인코드 없음: 인코더가 NVENC(NVIDIA) 또는 x264(CPU)로 동작 (이 점검은 Intel 드라이버만 확인)"

echo "== Tailscale (선택)"
# tun 인터페이스는 상태가 UNKNOWN으로 나오므로 100.x 주소 유무로 판정. 안 쓰면 [SKIP]
ip -4 -br addr show tailscale0 2>/dev/null | grep -q " 100\." && ok "$(ip -4 -br addr show tailscale0)" || echo "[SKIP] tailscale0 없음 (선택 사항)"

echo
[ $FAIL -eq 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
exit $FAIL
