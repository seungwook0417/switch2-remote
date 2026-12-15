"""Switch 2 페어링 테스트: Pro 컨트롤러로 접속 → A 버튼 1회 → PASS/FAIL."""
import os
import sys
import time

import nxbt

TIMEOUT = int(os.environ.get("PAIR_TIMEOUT", 120))

nx = nxbt.Nxbt()
idx = nx.create_controller(nxbt.PRO_CONTROLLER)
print(f"Switch 2에서 '컨트롤러 > 그립/순서 변경' 화면을 여세요. {TIMEOUT}초 대기...")

deadline = time.time() + TIMEOUT
last = None
while time.time() < deadline:
    st = nx.state[idx]
    if st["state"] != last:
        print("state:", st["state"])
        last = st["state"]
    if st["state"] == "connected":
        break
    if st["state"] == "crashed":
        sys.exit(f"FAIL: crashed: {st['errors']}")
    time.sleep(0.5)
else:
    sys.exit("FAIL: 시간 초과 (Switch 2가 컨트롤러를 받아주지 않음)")

nx.press_buttons(idx, [nxbt.Buttons.A])
time.sleep(2)
print("PASS: 연결되고 A 입력 전송. 화면에서 컨트롤러가 등록됐는지 확인하세요.")
