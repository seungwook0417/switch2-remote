const video = document.getElementById('video');
const rumbleFx = document.getElementById('rumbleFx');
const statusEl = document.getElementById('status');
const statsEl = document.getElementById('stats');
const startBtn = document.getElementById('start');

function readStorage(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}
function writeStorage(key, val) {
  try { localStorage.setItem(key, val); } catch {}
}
function readInt(key, min, max, fallback) {
  const raw = readStorage(key);
  if (raw === null || raw === '') return fallback;
  const n = Number(raw);
  return Number.isFinite(n) ? Math.max(min, Math.min(max, Math.round(n))) : fallback;
}

// --- 영상: mediamtx WHEP (브리지가 /whep 로 프록시) ---
let videoStateKey = 'video_connecting';
let pc = null;
async function startVideo() {
  const me = new RTCPeerConnection();
  pc = me;
  const stream = new MediaStream();
  video.srcObject = stream;
  me.addTransceiver('video', { direction: 'recvonly' });
  me.addTransceiver('audio', { direction: 'recvonly' });
  me.ontrack = (e) => {
    if ('jitterBufferTarget' in e.receiver) e.receiver.jitterBufferTarget = 0; // 지연 최소화 (지원 브라우저만)
    if ('playoutDelayHint' in e.receiver) e.receiver.playoutDelayHint = 0; // Chromium 계열 재생 버퍼 최소화
    stream.addTrack(e.track);
  };
  const retry = () => { if (pc !== me) return; me.close(); pc = null; videoStateKey = 'video_reconnecting'; setTimeout(startVideo, 2000); };
  me.retry = retry;
  me.onconnectionstatechange = () => {
    const s = me.connectionState;
    videoStateKey = s === 'new' ? 'video_connecting' : `video_${s}`;
    if (s === 'failed' || s === 'disconnected') retry();
  };
  try {
    await me.setLocalDescription(await me.createOffer());
    // 비-trickle: 후보 수집을 끝내고 한 번에 보냄 (최대 2초)
    await new Promise((done) => {
      if (me.iceGatheringState === 'complete') return done();
      me.onicegatheringstatechange = () => me.iceGatheringState === 'complete' && done();
      setTimeout(done, 2000);
    });
    const res = await fetch('whep', { method: 'POST', headers: { 'Content-Type': 'application/sdp' }, body: me.localDescription.sdp });
    if (!res.ok) throw new Error(`whep ${res.status}`);
    await me.setRemoteDescription({ type: 'answer', sdp: await res.text() });
  } catch (err) {
    console.warn(err);
    retry();
  }
}

// 시스템 대화상자·탭 전환 등으로 <video> 가 일시정지되면 다시 재생
video.addEventListener('pause', () => { if (document.body.classList.contains('playing')) video.play().catch(() => {}); });
// 연결은 살아 있는데 화면이 3초 넘게 멈추면 영상만 다시 연결
let lastTime = -1, stalls = 0;
setInterval(() => {
  if (!pc || pc.connectionState !== 'connected' || document.hidden) { stalls = 0; return; }
  stalls = video.currentTime === lastTime ? stalls + 1 : 0;
  lastTime = video.currentTime;
  if (stalls === 1) video.play().catch(() => {});
  if (stalls >= 3) { stalls = 0; pc.retry(); }
}, 1000);

// --- 설정 패널 · 컨트롤러 변경 · 다시 페어링 ---
const settingsBtn = document.getElementById('settingsBtn');
const settingsDlg = document.getElementById('settingsDlg');
const settingsClose = document.getElementById('settingsClose');
const modeSel = document.getElementById('mode');
const pairBtn = document.getElementById('pairBtn');
const swapAbOpt = document.getElementById('swapAbOpt');
const deadzoneOpt = document.getElementById('deadzoneOpt');
const deadzoneVal = document.getElementById('deadzoneVal');
const qualitySel = document.getElementById('qualitySel');
const statsOpt = document.getElementById('statsOpt');
const rumbleVisOpt = document.getElementById('rumbleVisOpt');
const langSel = document.getElementById('langSel');
const modeDlg = document.getElementById('modeDlg');
const modeTitle = document.getElementById('modeTitle');
const modeMsg = document.getElementById('modeMsg');
const modeOk = document.getElementById('modeOk');

settingsBtn.addEventListener('click', () => {
  window.resetKeyboardInput?.();
  langSel.value = i18n.getLang();
  if (quality) qualitySel.value = quality;
  syncRumbleVisOpt();
  settingsDlg.showModal();
});
settingsClose.addEventListener('click', () => settingsDlg.close());
langSel.value = i18n.getLang();
langSel.addEventListener('change', () => i18n.setLang(langSel.value));

// Safari 등 closedby="any" 미지원 브라우저용 바깥 클릭 닫기 폴백
if (!('closedBy' in HTMLDialogElement.prototype)) {
  const outside = (e, dlg) => {
    const r = dlg.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  for (const dlg of document.querySelectorAll('dialog[closedby="any"]')) {
    let downOutside = false;
    dlg.addEventListener('pointerdown', (e) => { downOutside = outside(e, dlg); });
    dlg.addEventListener('pointerup', (e) => { if (downOutside && outside(e, dlg)) dlg.close(); });
  }
}

let ws;
let switchState = 'unknown';
let mode = null;
let quality = null;
let pendingAction = null;
const modeLabel = (m) => t(`mode_${m}`);
const modeKeys = (m) => t(m === 'pro' ? 'keysPro' : 'keysJoycon');

function openConfirm({ title, msg, okLabel, action }) {
  window.resetKeyboardInput?.();
  pendingAction = action;
  modeTitle.textContent = title;
  modeMsg.textContent = msg;
  modeOk.textContent = okLabel;
  modeDlg.returnValue = '';
  modeDlg.showModal();
}

modeSel.addEventListener('change', () => {
  const next = modeSel.value;
  // 종류를 바꾸면 Switch 에 새로 등록해야 함: confirm() 은 모바일에서 영상을 멈추게 하므로 <dialog> 사용
  openConfirm({
    title: t('confirmSwitchTitle'),
    msg: t('confirmSwitchMsg', { mode: modeLabel(next), keys: modeKeys(next) }),
    okLabel: t('confirmSwitchOk'),
    action: { type: 'mode', value: next },
  });
});

pairBtn.addEventListener('click', () => {
  const cur = mode ?? modeSel.value ?? 'pro';
  openConfirm({
    title: t('confirmPairTitle'),
    msg: t('confirmPairMsg', { mode: modeLabel(cur), keys: modeKeys(cur) }),
    okLabel: t('confirmPairOk'),
    action: { type: 'pair' },
  });
});

qualitySel.addEventListener('change', () => {
  if (ws?.readyState !== WebSocket.OPEN) {
    qualitySel.value = quality ?? '1080p60';
    return;
  }
  ws.send(JSON.stringify({ quality: qualitySel.value }));
  // 인코더 재시작 직후 새 스트림에 바로 붙도록 한 번 재연결 유도
  pc?.retry();
});

modeDlg.addEventListener('close', () => {
  const choice = modeDlg.returnValue;
  modeDlg.returnValue = ''; // Esc 닫기 시 이전 값이 남지 않게 초기화
  const action = pendingAction;
  pendingAction = null;
  if (!action) return;
  const ok = choice === 'ok' && ws?.readyState === WebSocket.OPEN;
  if (action.type === 'mode') {
    if (ok) {
      ws.send(JSON.stringify({ mode: action.value }));
      if (settingsDlg.open) settingsDlg.close();
    } else {
      modeSel.value = mode ?? 'pro';
    }
  } else if (action.type === 'pair' && ok) {
    ws.send(JSON.stringify({ pair: true }));
    if (settingsDlg.open) settingsDlg.close();
  }
});

// --- 통계 오버레이 (WebRTC inbound-rtp + WS 입력 RTT) ---
let statsOn = readStorage('stats') === '1';
let statsTimer = null;
let prevStats = null;
let lastStats = { res: '-', fps: '-', bitrate: '-', jitter: '-', buf: '-', loss: '-' };
let inputRtt = null;

function formatBitrate(bps) {
  if (!Number.isFinite(bps) || bps < 0) return '-';
  return bps >= 1e6 ? `${(bps / 1e6).toFixed(1)} Mbps` : `${Math.round(bps / 1e3)} kbps`;
}

function renderStats() {
  if (!statsOn) return;
  const rtt = Number.isFinite(inputRtt) ? inputRtt.toFixed(1) : '-';
  statsEl.textContent = [
    t('statsLine1', lastStats),
    t('statsLine2', lastStats),
    t('statsLine3', { rtt }),
  ].join('\n');
}

async function sampleStats() {
  if (!statsOn || document.hidden) { prevStats = null; return; }
  if (ws?.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ ping: performance.now() }));
  }
  const curPc = pc;
  if (!curPc || curPc.connectionState !== 'connected') {
    prevStats = null;
    lastStats = { res: '-', fps: '-', bitrate: '-', jitter: '-', buf: '-', loss: '-' };
    renderStats();
    return;
  }
  try {
    const report = await curPc.getStats();
    let v = null;
    report.forEach((r) => {
      if (r.type === 'inbound-rtp' && (r.kind ?? r.mediaType) === 'video') v = r;
    });
    if (!v || curPc !== pc) return;
    const same = prevStats && prevStats.pc === curPc && v.timestamp > prevStats.ts;
    let bps = NaN;
    if (same && Number.isFinite(v.bytesReceived) && v.bytesReceived >= prevStats.bytes) {
      bps = ((v.bytesReceived - prevStats.bytes) * 8) / ((v.timestamp - prevStats.ts) / 1000);
    }
    // 최근 1초 구간의 평균 버퍼 지연(ms)을 우선 계산하고, 첫 샘플은 누적 평균 사용
    let bufMs = NaN;
    if (same && Number.isFinite(v.jitterBufferDelay) && Number.isFinite(v.jitterBufferEmittedCount)) {
      const dDelay = v.jitterBufferDelay - prevStats.jbDelay;
      const dCount = v.jitterBufferEmittedCount - prevStats.jbCount;
      if (dDelay >= 0 && dCount > 0) bufMs = (dDelay / dCount) * 1000;
    }
    if (!Number.isFinite(bufMs) && Number.isFinite(v.jitterBufferDelay) && v.jitterBufferEmittedCount > 0) {
      bufMs = (v.jitterBufferDelay / v.jitterBufferEmittedCount) * 1000;
    }
    prevStats = {
      pc: curPc,
      ts: v.timestamp,
      bytes: v.bytesReceived ?? 0,
      jbDelay: v.jitterBufferDelay ?? 0,
      jbCount: v.jitterBufferEmittedCount ?? 0,
    };
    const w = v.frameWidth || video.videoWidth;
    const h = v.frameHeight || video.videoHeight;
    lastStats = {
      res: w && h ? `${w}×${h}` : '-',
      fps: Number.isFinite(v.framesPerSecond) ? Math.round(v.framesPerSecond) : '-',
      bitrate: formatBitrate(bps),
      jitter: Number.isFinite(v.jitter) ? (v.jitter * 1000).toFixed(1) : '-',
      buf: Number.isFinite(bufMs) ? bufMs.toFixed(1) : '-',
      loss: Number.isFinite(v.packetsLost) ? v.packetsLost : '-',
    };
    renderStats();
  } catch {}
}

function setStatsEnabled(on, save = true) {
  statsOn = Boolean(on);
  statsOpt.checked = statsOn;
  statsEl.hidden = !statsOn;
  if (save) writeStorage('stats', statsOn ? '1' : '0');
  clearInterval(statsTimer);
  statsTimer = null;
  prevStats = null;
  if (statsOn) {
    renderStats();
    sampleStats();
    statsTimer = setInterval(sampleStats, 1000);
  } else {
    inputRtt = null;
  }
}
statsOpt.addEventListener('change', () => setStatsEnabled(statsOpt.checked));
window.addEventListener('langchange', renderStats);

// --- 입력: Gamepad API + 터치 + 키보드 → WebSocket ---
// 표준 매핑 인덱스 → Switch 버튼 (기본 위치 기준: 아래=B, 오른쪽=A, 왼쪽=Y, 위=X)
const MAP = ['B', 'A', 'Y', 'X', 'L', 'R', 'ZL', 'ZR', 'MINUS', 'PLUS', 'LS', 'RS',
             'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT', 'HOME', 'CAPTURE'];
// A/B 위치 바꾸기: 라벨 기준(아래=A, 오른쪽=B, 왼쪽=X, 위=Y)
const MAP_SWAPPED = ['A', 'B', 'X', 'Y', ...MAP.slice(4)];
const NEUTRAL = JSON.stringify({ b: [], l: [0, 0], r: [0, 0] });

let swapFace = readStorage('swapAB') === '1';
swapAbOpt.checked = swapFace;
swapAbOpt.addEventListener('change', () => {
  swapFace = swapAbOpt.checked;
  writeStorage('swapAB', swapFace ? '1' : '0');
});

let deadzonePct = readInt('deadzone', 0, 25, 8);
let deadzone = deadzonePct / 100;
function applyDeadzone(pct, save = true) {
  deadzonePct = Math.max(0, Math.min(25, Math.round(Number(pct) || 0)));
  deadzone = deadzonePct / 100;
  const label = `${deadzonePct}%`;
  deadzoneOpt.value = String(deadzonePct);
  deadzoneOpt.setAttribute('aria-valuetext', label);
  deadzoneVal.textContent = label;
  if (save) writeStorage('deadzone', String(deadzonePct));
}
deadzoneOpt.addEventListener('input', () => applyDeadzone(deadzoneOpt.value));

const axis = (v) => (!Number.isFinite(v) || Math.abs(v) < deadzone ? 0 : Math.round(v * 100) || 0);
// Android 는 PS 버튼을 시스템이 가로채므로 Create(−) + Options(+) 동시 입력을 HOME 으로 대체
const withHomeCombo = (b) =>
  b.includes('MINUS') && b.includes('PLUS') ? [...b.filter((x) => x !== 'MINUS' && x !== 'PLUS'), 'HOME'] : b;

// 진동: 서버는 세기가 바뀔 때만 보내므로, 켜져 있는 동안 400ms 마다 다시 재생해 이어지게 함.
// 진동 불가 환경(navigator.vibrate 및 vibrationActuator 없음)에서는 기본적으로 화면 가장자리 시각 피드백 표시.
let rumble = [0, 0];
let rumbleAt = 0;
let rumbleVisPref = readStorage('rumbleVisual'); // '1' | '0' | null(자동)
if (rumbleVisPref !== '1' && rumbleVisPref !== '0') rumbleVisPref = null;
let rumbleFxTimer = null;
let rumbleFxShownAt = 0;
const RUMBLE_FX_MIN_MS = 180;
const RUMBLE_FX_HOLD_MS = 450;

function hasHardwareRumble(pads = [...(navigator.getGamepads?.() ?? [])].filter(Boolean)) {
  return typeof navigator.vibrate === 'function' || pads.some((g) => Boolean(g.vibrationActuator));
}
function isRumbleVisualOn(pads) {
  if (rumbleVisPref === '1') return true;
  if (rumbleVisPref === '0') return false;
  return !hasHardwareRumble(pads);
}
function syncRumbleVisOpt() {
  rumbleVisOpt.checked = isRumbleVisualOn();
}
function clearVisualRumble() {
  clearTimeout(rumbleFxTimer);
  rumbleFxTimer = null;
  rumbleFxShownAt = 0;
  rumbleFx.classList.remove('on');
}
function triggerVisualRumble(l, r) {
  const amp = Math.max(0, Math.min(1, Math.max(Number(l) || 0, Number(r) || 0)));
  clearTimeout(rumbleFxTimer);
  rumbleFxTimer = null;
  if (amp > 0) {
    const spread = Math.round(3 + amp * 13);
    const blur = Math.round(10 + amp * 30);
    const opacity = (0.25 + amp * 0.65).toFixed(2);
    rumbleFx.style.setProperty('--rumble-spread', `${spread}px`);
    rumbleFx.style.setProperty('--rumble-blur', `${blur}px`);
    rumbleFx.style.setProperty('--rumble-opacity', opacity);
    if (!rumbleFx.classList.contains('on')) {
      rumbleFxShownAt = performance.now();
      rumbleFx.classList.add('on');
    }
    rumbleFxTimer = setTimeout(clearVisualRumble, RUMBLE_FX_HOLD_MS);
  } else if (rumbleFx.classList.contains('on')) {
    const remain = RUMBLE_FX_MIN_MS - (performance.now() - rumbleFxShownAt);
    if (remain > 0) {
      rumbleFxTimer = setTimeout(clearVisualRumble, remain);
    } else {
      clearVisualRumble();
    }
  }
}
rumbleVisOpt.addEventListener('change', () => {
  rumbleVisPref = rumbleVisOpt.checked ? '1' : '0';
  writeStorage('rumbleVisual', rumbleVisPref);
  if (!rumbleVisOpt.checked) clearVisualRumble();
});

function playRumble() {
  rumbleAt = performance.now();
  const [l, r] = rumble;
  const on = l > 0 || r > 0;
  const pads = [...(navigator.getGamepads?.() ?? [])].filter(Boolean);
  const act = pads.map((g) => g.vibrationActuator).find(Boolean);
  if (act) {
    // 왼쪽 = 강한(저주파) 모터, 오른쪽 = 약한(고주파) 모터
    on ? act.playEffect('dual-rumble', { duration: 600, strongMagnitude: l, weakMagnitude: r }).catch(() => {})
       : act.reset?.().catch(() => {});
  } else if (document.body.classList.contains('tp-on')) {
    navigator.vibrate?.(Math.max(l, r) > 0.2 ? 600 : 0); // 폰 진동은 세기 조절이 안 됨: 약한 진동은 버림
  }
  if (isRumbleVisualOn(pads)) {
    triggerVisualRumble(l, r);
  } else {
    clearVisualRumble();
  }
}
function stopRumble() {
  if (rumble[0] > 0 || rumble[1] > 0) { rumble = [0, 0]; playRumble(); }
  clearVisualRumble();
}
function connectWs() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onopen = () => { if (statsOn) ws.send(JSON.stringify({ ping: performance.now() })); };
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (typeof m.pong === 'number' && Number.isFinite(m.pong)) {
      const rtt = performance.now() - m.pong;
      if (rtt >= 0) { inputRtt = rtt; renderStats(); }
    }
    if (m.state) {
      switchState = m.state;
      if (m.state !== 'connected') stopRumble(); // 끊긴 뒤 poll() 이 마지막 진동을 계속 재생하지 않게
    }
    if (m.mode && m.mode !== mode) { mode = m.mode; if (!modeDlg.open) modeSel.value = mode; }
    if (m.quality && m.quality !== quality) { quality = m.quality; qualitySel.value = quality; }
    if (m.rumble) { rumble = m.rumble; playRumble(); }
  };
  ws.onclose = () => { switchState = 'bridge_closed'; inputRtt = null; renderStats(); stopRumble(); setTimeout(connectWs, 1000); };
}

let padEvents = 0;
window.addEventListener('gamepadconnected', () => { padEvents++; syncRumbleVisOpt(); });
window.addEventListener('gamepaddisconnected', syncRumbleVisOpt);

let lastMsg = NEUTRAL;
let lastSent = 0;
function poll(tNow) {
  const pads = [...(navigator.getGamepads?.() ?? [])].filter(Boolean);
  const gp = pads.find((g) => g.mapping === 'standard') ?? pads[0];
  if ((rumble[0] > 0 || rumble[1] > 0) && tNow - rumbleAt > 400) playRumble();
  const ti = window.touchInput ?? { buttons: new Set(), l: [0, 0], r: [0, 0] };
  const ki = window.keyboardInput ?? { buttons: new Set(), l: [0, 0], r: [0, 0] };
  window.updateTouchVisibility?.(Boolean(gp));
  const nonZero = (s) => s[0] !== 0 || s[1] !== 0;
  const touching = ti.buttons.size > 0 || nonZero(ti.l) || nonZero(ti.r);
  const keying = ki.buttons.size > 0 || nonZero(ki.l) || nonZero(ki.r);
  if ((gp || touching || keying) && ws?.readyState === WebSocket.OPEN) {
    const activeMap = swapFace ? MAP_SWAPPED : MAP;
    const b = new Set(gp ? activeMap.filter((_, i) => gp.buttons[i]?.pressed) : []);
    ti.buttons.forEach((x) => b.add(x));
    ki.buttons.forEach((x) => b.add(x));
    // 스틱은 터치 → 키보드 → 패드 순으로 0 이 아닌 값 우선 (Gamepad API 는 아래가 +, Switch 는 위가 +)
    const pick = (touch, kbd, ax, ay) =>
      (nonZero(touch) ? touch : nonZero(kbd) ? kbd : gp ? [axis(gp.axes[ax]), -axis(gp.axes[ay])] : [0, 0]);
    const msg = JSON.stringify({ b: withHomeCombo([...b]), l: pick(ti.l, ki.l, 0, 1), r: pick(ti.r, ki.r, 2, 3) });
    // 바뀔 때 즉시, 그 외엔 100ms 마다 유지 신호 (서버는 300ms 무입력이면 중립 처리)
    if (msg !== lastMsg || tNow - lastSent > 100) {
      ws.send(msg);
      lastMsg = msg;
      lastSent = tNow;
    }
  } else if (lastMsg !== NEUTRAL && ws?.readyState === WebSocket.OPEN) {
    // 손을 뗀 순간 한 번만 중립을 보냄: 입력 없는 기기가 계속 보내면 다른 기기의 입력을 덮어씀
    ws.send(NEUTRAL);
    lastMsg = NEUTRAL;
  }
  // 패드가 안 잡힐 때 원인 구분용: 보안 컨텍스트 / API 존재 / 연결 이벤트 수
  const diag = t('diag', {
    sec: window.isSecureContext ? t('yes') : t('no'),
    api: 'getGamepads' in navigator ? t('yes') : t('no'),
    n: padEvents,
  });
  const padText = gp ? gp.id.split('(')[0].trim()
    : document.body.classList.contains('tp-on') ? t('touchpad') : t('padNone', { diag });
  const swText = i18n.has(`sw_${switchState}`) ? t(`sw_${switchState}`) : switchState;
  const videoText = i18n.has(videoStateKey) ? t(videoStateKey) : videoStateKey.replace(/^video_/, '');
  const sw = `${swText}${mode && mode !== 'pro' ? ` (${modeLabel(mode)})` : ''}`;
  const text = t('statusLine', { sw, video: videoText, pad: padText });
  if (statusEl.textContent !== text) statusEl.textContent = text;
  requestAnimationFrame(poll);
}

const sendNeutral = () => {
  if (lastMsg !== NEUTRAL && ws?.readyState === WebSocket.OPEN) { ws.send(NEUTRAL); lastMsg = NEUTRAL; }
};
document.addEventListener('visibilitychange', () => { if (document.hidden) { sendNeutral(); clearVisualRumble(); prevStats = null; } });
window.addEventListener('blur', sendNeutral);

startBtn.addEventListener('click', async () => {
  video.muted = false;
  video.play().catch(() => {});
  document.body.classList.add('playing');
  await document.documentElement.requestFullscreen?.().catch(() => {});
  await navigator.wakeLock?.request('screen').catch(() => {});
});

applyDeadzone(deadzonePct, false);
syncRumbleVisOpt();
setStatsEnabled(statsOn, false);
startVideo();
connectWs();
requestAnimationFrame(poll);
