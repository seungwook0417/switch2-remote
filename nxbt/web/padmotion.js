// 게임패드 자체 자이로(WebHID): HID 입력 리포트 → nxbt m = Pro 컨트롤러 축 [앞, 왼쪽, 위] 가속도(G) 3 + 같은 축 자이로(deg/s) 3
// 리포트 배치: Linux hid-playstation.c(DualSense · DualShock 4), dekuNukem/Nintendo_Switch_Reverse_Engineering(Pro 컨트롤러 0x30)
// WebHID 의 입력 리포트 data 에는 리포트 번호가 빠져 있음: 아래 위치는 모두 번호 다음 바이트부터 셈
const PAD_MOTION_FILTERS = [
  { vendorId: 0x054c, productId: 0x0ce6 }, // DualSense
  { vendorId: 0x054c, productId: 0x0df2 }, // DualSense Edge
  { vendorId: 0x054c, productId: 0x05c4 }, // DualShock 4
  { vendorId: 0x054c, productId: 0x09cc }, // DualShock 4 (2세대)
  { vendorId: 0x057e, productId: 0x2009 }, // Switch Pro 컨트롤러
];

function padMotionKind(vendorId, productId) {
  if (vendorId === 0x057e && productId === 0x2009) return 'pro';
  if (vendorId !== 0x054c) return null;
  if (productId === 0x0ce6 || productId === 0x0df2) return 'ds';
  if (productId === 0x05c4 || productId === 0x09cc) return 'ds4';
  return null;
}

// 공장 보정을 못 읽었을 때의 기준 눈금(커널의 폴백과 같음): 자이로 ±2048 deg/s, 가속도 8192 LSB/G
const PS_CAL_DEFAULT = { gyro: [2048 / 32767, 2048 / 32767, 2048 / 32767], acc: [1 / 8192, 1 / 8192, 1 / 8192], accBias: [0, 0, 0] };

// DualSense(0x05) · DualShock 4(USB 0x02, 블루투스 0x05) 공장 보정 리포트 → 축별 눈금.
// grouped: DualShock 4 블루투스만 자이로 기준값이 +3개, −3개 순서(나머지는 축마다 +, −)
function psCalibration(dv, grouped) {
  const off = dv.byteLength % 2; // 번호를 뺀 길이는 짝수(36 · 40): 홀수면 브라우저가 번호를 앞에 붙여 준 것
  if (dv.byteLength < off + 34) return PS_CAL_DEFAULT;
  const s = (i) => dv.getInt16(off + i * 2, true);
  const speed2x = s(9) + s(10);
  const cal = { gyro: [], acc: [], accBias: [] };
  for (let i = 0; i < 3; i++) {
    const plus = grouped ? s(3 + i) : s(3 + i * 2);
    const minus = grouped ? s(6 + i) : s(4 + i * 2);
    // 커널과 같이 자이로 공장 0점(s(i))은 눈금 계산에만 씀: 실제 0점은 gyroBiasStep 이 가만히 있을 때 잡음
    const den = Math.abs(plus - s(i)) + Math.abs(minus - s(i));
    const range = s(11 + i * 2) - s(12 + i * 2);
    const gyro = speed2x / den;
    const acc = 2 / range;
    // 복제 패드의 빈 · 엉뚱한 보정값은 버림(정상 값은 자이로 약 0.061, 가속도 약 1/8192)
    if (!(gyro > 0.03 && gyro < 0.12) || !(Math.abs(acc) > 1 / 16384 && Math.abs(acc) < 1 / 4096)) return PS_CAL_DEFAULT;
    cal.gyro.push(gyro);
    cal.acc.push(acc);
    cal.accBias.push(s(11 + i * 2) - range / 2);
  }
  return cal;
}

// 리포트에서 모션 6개 값이 시작하는 위치(모션이 없는 리포트면 -1).
// 블루투스 단순 모드의 0x01 리포트(9바이트)는 길이로 걸러짐
function padMotionOffset(kind, reportId, len) {
  let off = -1;
  if (kind === 'ds') off = reportId === 0x01 ? 15 : reportId === 0x31 ? 16 : -1;
  else if (kind === 'ds4') off = reportId === 0x01 ? 12 : reportId === 0x11 ? 14 : -1;
  else if (kind === 'pro') off = reportId === 0x30 ? 12 : -1;
  return off >= 0 && len >= off + 12 ? off : -1;
}

// 입력 리포트 하나 → [ax, ay, az, gx, gy, gz] (Pro 컨트롤러 축, G · deg/s). 모션이 없으면 null
function parsePadMotion(kind, reportId, dv, cal = PS_CAL_DEFAULT) {
  const off = padMotionOffset(kind, reportId, dv.byteLength);
  if (off < 0) return null;
  const r = (i) => dv.getInt16(off + i * 2, true);
  if (kind === 'pro') {
    // 가속도 3 · 자이로 3 순서, 축은 이미 Pro 컨트롤러 축. IMU 가 꺼져 있으면 모두 0
    if (![0, 1, 2, 3, 4, 5].some((i) => r(i))) return null;
    // shortcut: 공장 보정(SPI 0x6020)은 읽지 않고 기준 눈금을 씀(서버 IMU_ACCEL_SCALE · IMU_GYRO_SCALE 의 역), 기울기가 눈에 띄게 어긋나면 읽기
    return [r(0) / 4096, r(1) / 4096, r(2) / 4096, r(3) * 936 / 13371, r(4) * 936 / 13371, r(5) * 936 / 13371];
  }
  // DualSense · DualShock 4: 자이로 3(X 오른쪽 · Y 위 · Z 몸쪽) 다음에 가속도 3. 축 옮김은 moonlight-bridge 의 motion_to_pro 와 같음
  const g = [0, 1, 2].map((i) => r(i) * cal.gyro[i]);
  const a = [0, 1, 2].map((i) => (r(3 + i) - cal.accBias[i]) * cal.acc[i]);
  return [-a[2], -a[0], a[1], -g[2], -g[0], g[1]];
}

// 자이로 0점: 1초 동안 모든 축이 거의 그대로면(패드를 내려놓음) 그 평균을 0점으로 삼아 뺌 → 가만히 두면 드리프트가 없음
const GYRO_STILL_DPS = 1.5, GYRO_STILL_MS = 1000, GYRO_BIAS_MAX_DPS = 10, GYRO_GAP_MS = 100;
const newGyroBias = () => ({ bias: [0, 0, 0], sum: [0, 0, 0], min: [0, 0, 0], max: [0, 0, 0], n: 0, t0: 0, last: 0 });
function gyroBiasStep(st, g, now) {
  // 리포트가 끊겼다 이어지면(블루투스 끊김 · 숨은 탭) 그 사이는 가만히 있었다고 보지 않음
  if (st.n && (now - st.last > GYRO_GAP_MS || [0, 1, 2].some((i) => Math.max(st.max[i], g[i]) - Math.min(st.min[i], g[i]) > GYRO_STILL_DPS))) st.n = 0;
  st.last = now;
  if (!st.n) {
    st.sum = [0, 0, 0];
    st.min = [...g];
    st.max = [...g];
    st.t0 = now;
  }
  st.n++;
  for (let i = 0; i < 3; i++) {
    st.sum[i] += g[i];
    st.min[i] = Math.min(st.min[i], g[i]);
    st.max[i] = Math.max(st.max[i], g[i]);
  }
  if (now - st.t0 >= GYRO_STILL_MS) {
    const mean = st.sum.map((v) => v / st.n);
    // 느리고 고른 회전을 0점으로 잘못 잡지 않게, 실제 0점 오차보다 큰 평균은 버림
    if (mean.every((v) => Math.abs(v) < GYRO_BIAS_MAX_DPS)) st.bias = mean;
    st.n = 0;
  }
  return [g[0] - st.bias[0], g[1] - st.bias[1], g[2] - st.bias[2]];
}

// HID 장치와 Gamepad API 패드 맞추기: 브라우저는 둘을 이어 주지 않으므로 같은 모델끼리 붙은 순서로 짝지음
function padMotionGamepad(dev, devs, pads) {
  const same = (d) => d.vendorId === dev.vendorId && d.productId === dev.productId;
  const hex = (n) => n.toString(16).padStart(4, '0');
  const re = new RegExp(`vendor:\\s*${hex(dev.vendorId)}\\s+product:\\s*${hex(dev.productId)}`, 'i');
  const mine = devs.filter(same), theirs = pads.filter((g) => re.test(g.id));
  // 같은 모델 중 아직 버튼을 안 눌러 안 보이는 패드가 있으면 순서를 믿을 수 없음: 다 보일 때까지 짝짓지 않음
  return mine.length === theirs.length ? theirs[mine.indexOf(dev)] ?? null : null;
}
