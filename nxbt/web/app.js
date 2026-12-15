const video = document.getElementById('video');
const rumbleFx = document.getElementById('rumbleFx');
const statusEl = document.getElementById('status');
const statsEl = document.getElementById('stats');
const slotToast = document.getElementById('slotToast');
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

// --- 설정 패널 · 멀티 자리 · 컨트롤러 변경 · 다시 페어링 ---
const settingsBtn = document.getElementById('settingsBtn');
const settingsDlg = document.getElementById('settingsDlg');
const settingsClose = document.getElementById('settingsClose');
const slotsFieldset = document.getElementById('slotsFieldset');
const slotSourcesEl = document.getElementById('slotSources');
const slotCardsEl = document.getElementById('slotCards');
const singleModeField = document.getElementById('singleModeField');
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
  renderSlotsPanel(true);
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
let slotsInfo = []; // [{ state, mode, users, pairing }, ...]
let youId = null;
let pendingAction = null;
const modeLabel = (m) => t(`mode_${m}`);
const modeKeys = (m) => t(m === 'pro' ? 'keysPro' : 'keysJoycon');
const isMultiSlot = () => slotsInfo.length >= 2;
const slotCount = () => Math.max(1, slotsInfo.length);
const slotName = (sid) => t('slotLabel', { n: sid + 1 });

function slotStateKind(info) {
  if (!info) return 'disconnected';
  if (info.state === 'connected') return 'connected';
  if (info.pairing || info.state === 'connecting' || info.state === 'initializing') return 'waiting';
  return 'disconnected';
}

// 입력 소스별 자리 매핑: 화면 컨트롤러+키보드 묶음('kbd_touch') 및 게임패드(id#index)
const KBD_TOUCH_KEY = 'kbd_touch';
const sourceSlots = new Map();
let lastActiveSource = null;
const gpComboState = new Map();
const getPads = () => [...(navigator.getGamepads?.() ?? [])].filter(Boolean);
const gpKey = (gp) => `${gp.id}#${gp.index}`;
const gpShortName = (gp) => gp.id.split('(')[0].trim() || t('gamepad');
function gpDisplayName(gp, pads) {
  const base = gpShortName(gp);
  const dup = pads.filter((g) => gpShortName(g) === base).length > 1;
  return dup ? `${base} #${gp.index + 1}` : base;
}

function getSourceSlot(key) {
  const count = slotCount();
  if (count <= 1) return 0;
  if (sourceSlots.has(key)) {
    const v = sourceSlots.get(key);
    return Number.isInteger(v) && v >= 0 && v < count ? v : 0;
  }
  const raw = readStorage(`slot:${key}`);
  if (raw !== null && raw !== '') {
    const n = Number(raw);
    if (Number.isInteger(n) && n >= 0 && n < count) {
      sourceSlots.set(key, n);
      return n;
    }
  }
  return 0;
}

function setSourceSlot(key, nextSlot, { save = true, toast = false } = {}) {
  const count = slotCount();
  const target = Number.isInteger(nextSlot) && nextSlot >= 0 && nextSlot < count ? nextSlot : 0;
  const prev = getSourceSlot(key);
  sourceSlots.set(key, target);
  if (save) writeStorage(`slot:${key}`, String(target));
  if (prev !== target) {
    const pads = getPads();
    const gp = pads.find((g) => gpKey(g) === key);
    if (gp) applyRumbleToPad(gp, target);
    syncVisualRumble(pads);
    syncSlotSourceSelects();
    if (toast) showSlotToast(t('toastSlot', { slot: slotName(target) }));
  }
}

function primarySourceKey(pads) {
  if (lastActiveSource) {
    if (lastActiveSource === KBD_TOUCH_KEY || pads.some((g) => gpKey(g) === lastActiveSource)) {
      return lastActiveSource;
    }
  }
  const gp = pads.find((g) => g.mapping === 'standard') ?? pads[0];
  return gp ? gpKey(gp) : KBD_TOUCH_KEY;
}

function cycleSourceSlot(key, delta) {
  const count = slotCount();
  if (count <= 1) return false;
  const cur = getSourceSlot(key);
  const next = (cur + delta + count) % count;
  lastActiveSource = key;
  setSourceSlot(key, next, { save: true, toast: true });
  return true;
}
window.cyclePrimarySlot = (delta) => cycleSourceSlot(primarySourceKey(getPads()), delta);

// 자리 전환 토스트: popover="manual" + aria-live="polite" (모달 열림 중에는 억제)
const supportsPopover = 'popover' in HTMLElement.prototype && typeof slotToast?.showPopover === 'function';
let toastTimer = null;
function hideSlotToast() {
  clearTimeout(toastTimer);
  toastTimer = null;
  if (!slotToast) return;
  if (supportsPopover) {
    try { if (slotToast.matches(':popover-open')) slotToast.hidePopover(); } catch {}
  } else {
    slotToast.classList.remove('show');
  }
  slotToast.textContent = '';
}
function showSlotToast(text) {
  if (!slotToast || document.querySelector('dialog[open]')) return;
  clearTimeout(toastTimer);
  if (supportsPopover) {
    try { if (!slotToast.matches(':popover-open')) slotToast.showPopover(); } catch {}
  } else {
    slotToast.classList.add('show');
  }
  slotToast.textContent = text;
  toastTimer = setTimeout(hideSlotToast, 1000);
}

function openConfirm({ title, msg, okLabel, action }) {
  window.resetKeyboardInput?.();
  pendingAction = action;
  modeTitle.textContent = title;
  modeMsg.textContent = msg;
  modeOk.textContent = okLabel;
  modeDlg.returnValue = '';
  modeDlg.showModal();
}

function openSlotModeConfirm(slotId, next) {
  // 종류를 바꾸면 Switch 에 새로 등록해야 함: confirm() 은 모바일에서 영상을 멈추게 하므로 <dialog> 사용
  openConfirm({
    title: isMultiSlot() ? t('confirmSlotSwitchTitle', { slot: slotName(slotId) }) : t('confirmSwitchTitle'),
    msg: t('confirmSwitchMsg', { mode: modeLabel(next), keys: modeKeys(next) }),
    okLabel: t('confirmSwitchOk'),
    action: { type: 'mode', value: next, slot: slotId },
  });
}

function openSlotPairConfirm(slotId) {
  const cur = slotsInfo[slotId]?.mode ?? mode ?? modeSel.value ?? 'pro';
  openConfirm({
    title: isMultiSlot() ? t('confirmSlotPairTitle', { slot: slotName(slotId) }) : t('confirmPairTitle'),
    msg: t('confirmPairMsg', { mode: modeLabel(cur), keys: modeKeys(cur) }),
    okLabel: t('confirmPairOk'),
    action: { type: 'pair', slot: slotId },
  });
}

modeSel.addEventListener('change', () => openSlotModeConfirm(0, modeSel.value));
pairBtn.addEventListener('click', () => openSlotPairConfirm(0));

// 설정 패널 '자리' fieldset: 2자리 이상일 때만 표시, 1자리일 때는 기존 단일 컨트롤러 UI 유지
let lastSourcesSig = '';
let lastCardsSig = '';
const MODE_OPTS = ['pro', 'joycon_l', 'joycon_r'];

function syncSlotSourceSelects() {
  if (!slotSourcesEl) return;
  for (const sel of slotSourcesEl.querySelectorAll('select[data-src-key]')) {
    if (document.activeElement === sel) continue;
    sel.value = String(getSourceSlot(sel.dataset.srcKey));
  }
}

function renderSlotSources(force = false, pads = getPads()) {
  if (!slotSourcesEl || !isMultiSlot()) return;
  const count = slotsInfo.length;
  const list = [
    { key: KBD_TOUCH_KEY, label: t('sourceKbdTouch') },
    ...pads.map((g) => ({ key: gpKey(g), label: gpDisplayName(g, pads) })),
  ];
  const sig = `${i18n.getLang()}|${count}|${list.map((x) => `${x.key}=${x.label}`).join('|')}`;
  if (!force && sig === lastSourcesSig) {
    syncSlotSourceSelects();
    return;
  }
  lastSourcesSig = sig;
  const frag = document.createDocumentFragment();
  list.forEach((src, i) => {
    const row = document.createElement('div');
    row.className = 'field';
    const id = `slotSrc_${i}`;
    const label = document.createElement('label');
    label.htmlFor = id;
    label.textContent = src.label;
    const sel = document.createElement('select');
    sel.id = id;
    sel.dataset.srcKey = src.key;
    for (let s = 0; s < count; s++) {
      const opt = document.createElement('option');
      opt.value = String(s);
      opt.textContent = slotName(s);
      sel.appendChild(opt);
    }
    sel.value = String(getSourceSlot(src.key));
    sel.addEventListener('change', () => setSourceSlot(src.key, Number(sel.value), { save: true, toast: false }));
    row.append(label, sel);
    frag.appendChild(row);
  });
  slotSourcesEl.replaceChildren(frag);
}

function updateSlotCardsInPlace() {
  if (!slotCardsEl) return;
  const cards = slotCardsEl.children;
  for (let i = 0; i < slotsInfo.length && i < cards.length; i++) {
    const info = slotsInfo[i];
    const card = cards[i];
    const kind = slotStateKind(info);
    const badge = card.querySelector('.slot-badge');
    if (badge) {
      badge.className = `slot-badge ${kind}`;
      badge.textContent = t(`slotState_${kind}`);
    }
    const modeTxt = card.querySelector('.slot-mode-txt');
    if (modeTxt) modeTxt.textContent = modeLabel(info.mode || 'pro');
    const usersEl = card.querySelector('.slot-users');
    if (usersEl) usersEl.textContent = t('slotUsers', { n: info.users ?? 0 });
    const sel = card.querySelector('select[data-slot-mode]');
    if (sel && !modeDlg.open && document.activeElement !== sel && info.mode) {
      sel.value = info.mode;
    }
  }
}

function renderSlotCards(force = false) {
  if (!slotCardsEl || !isMultiSlot()) return;
  const count = slotsInfo.length;
  const sig = `${i18n.getLang()}|${count}`;
  if (!force && sig === lastCardsSig) {
    updateSlotCardsInPlace();
    return;
  }
  lastCardsSig = sig;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i++) {
    const card = document.createElement('div');
    card.className = 'slot-card';
    const head = document.createElement('div');
    head.className = 'slot-card-head';
    const tag = document.createElement('span');
    tag.className = 'slot-tag';
    tag.textContent = slotName(i);
    const meta = document.createElement('div');
    meta.className = 'slot-meta';
    const badge = document.createElement('span');
    badge.className = 'slot-badge';
    const modeTxt = document.createElement('span');
    modeTxt.className = 'slot-mode-txt';
    const usersEl = document.createElement('span');
    usersEl.className = 'slot-users';
    meta.append(badge, modeTxt, usersEl);
    head.append(tag, meta);

    const actions = document.createElement('div');
    actions.className = 'slot-card-actions';
    const sel = document.createElement('select');
    sel.dataset.slotMode = String(i);
    sel.setAttribute('aria-label', t('slotModeAria', { slot: slotName(i) }));
    for (const m of MODE_OPTS) {
      const opt = document.createElement('option');
      opt.value = m;
      opt.textContent = t(`modeOpt_${m}`);
      sel.appendChild(opt);
    }
    sel.value = slotsInfo[i]?.mode || 'pro';
    sel.addEventListener('change', () => openSlotModeConfirm(i, sel.value));

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = t('repair');
    btn.setAttribute('aria-label', t('slotRepairAria', { slot: slotName(i) }));
    btn.addEventListener('click', () => openSlotPairConfirm(i));

    actions.append(sel, btn);
    card.append(head, actions);
    frag.appendChild(card);
  }
  slotCardsEl.replaceChildren(frag);
  updateSlotCardsInPlace();
}

function renderSlotsPanel(force = false) {
  const multi = isMultiSlot();
  if (slotsFieldset) slotsFieldset.hidden = !multi;
  if (singleModeField) singleModeField.hidden = multi;
  if (pairBtn) pairBtn.hidden = multi;
  if (!multi) {
    lastSourcesSig = '';
    lastCardsSig = '';
    return;
  }
  renderSlotSources(force);
  renderSlotCards(force);
}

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
  const sid = action.slot ?? 0;
  const ok = choice === 'ok' && ws?.readyState === WebSocket.OPEN;
  if (action.type === 'mode') {
    if (ok) {
      ws.send(JSON.stringify(isMultiSlot() ? { mode: action.value, s: sid } : { mode: action.value }));
      if (settingsDlg.open) settingsDlg.close();
    } else if (isMultiSlot()) {
      const sel = slotCardsEl?.querySelector(`select[data-slot-mode="${sid}"]`);
      if (sel) sel.value = slotsInfo[sid]?.mode ?? 'pro';
    } else {
      modeSel.value = mode ?? 'pro';
    }
  } else if (action.type === 'pair' && ok) {
    ws.send(JSON.stringify(isMultiSlot() ? { pair: true, s: sid } : { pair: true }));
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
window.addEventListener('langchange', () => { renderStats(); renderSlotsPanel(true); });

// --- 입력: Gamepad API + 터치 + 키보드 → WebSocket ---
// 표준 매핑 인덱스 → Switch 버튼 (기본 위치 기준: 아래=B, 오른쪽=A, 왼쪽=Y, 위=X)
const MAP = ['B', 'A', 'Y', 'X', 'L', 'R', 'ZL', 'ZR', 'MINUS', 'PLUS', 'LS', 'RS',
             'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT', 'HOME', 'CAPTURE'];
// A/B 위치 바꾸기: 라벨 기준(아래=A, 오른쪽=B, 왼쪽=X, 위=Y)
const MAP_SWAPPED = ['A', 'B', 'X', 'Y', ...MAP.slice(4)];
const neutralPayload = (sid) => JSON.stringify(isMultiSlot() ? { b: [], l: [0, 0], r: [0, 0], s: sid } : { b: [], l: [0, 0], r: [0, 0] });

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

// 자리별 진동: 해당 자리로 입력 중인 게임패드/소스에 대해서만 재생 (켜져 있는 동안 400ms 마다 유지)
const slotRumble = new Map(); // slotId -> { amp: [l, r], at: number }
let rumbleVisPref = readStorage('rumbleVisual'); // '1' | '0' | null(자동)
if (rumbleVisPref !== '1' && rumbleVisPref !== '0') rumbleVisPref = null;
let rumbleFxTimer = null;
let rumbleFxShownAt = 0;
const RUMBLE_FX_MIN_MS = 180;
const RUMBLE_FX_HOLD_MS = 450;

function hasHardwareRumble(pads = getPads()) {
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

function applyRumbleToPad(gp, sid) {
  const act = gp.vibrationActuator;
  if (!act) return;
  const [l, r] = slotRumble.get(sid)?.amp ?? [0, 0];
  // 왼쪽 = 강한(저주파) 모터, 오른쪽 = 약한(고주파) 모터
  if (l > 0 || r > 0) {
    act.playEffect('dual-rumble', { duration: 600, strongMagnitude: l, weakMagnitude: r }).catch(() => {});
  } else {
    act.reset?.().catch(() => {});
  }
}

function syncVisualRumble(pads = getPads()) {
  if (!isRumbleVisualOn(pads)) {
    clearVisualRumble();
    return;
  }
  const activeSlots = new Set(pads.map((g) => getSourceSlot(gpKey(g))));
  activeSlots.add(getSourceSlot(KBD_TOUCH_KEY));
  let maxL = 0, maxR = 0;
  for (const sid of activeSlots) {
    const amp = slotRumble.get(sid)?.amp;
    if (amp) {
      if (amp[0] > maxL) maxL = amp[0];
      if (amp[1] > maxR) maxR = amp[1];
    }
  }
  triggerVisualRumble(maxL, maxR);
}

function playSlotRumble(sid, pads = getPads()) {
  const entry = slotRumble.get(sid);
  const [l, r] = entry ? entry.amp : [0, 0];
  if (entry) entry.at = performance.now();
  const targetPads = pads.filter((g) => getSourceSlot(gpKey(g)) === sid);
  targetPads.forEach((g) => applyRumbleToPad(g, sid));
  if (getSourceSlot(KBD_TOUCH_KEY) === sid && document.body.classList.contains('tp-on') && !targetPads.some((g) => Boolean(g.vibrationActuator))) {
    navigator.vibrate?.(Math.max(l, r) > 0.2 ? 600 : 0); // 폰 진동은 세기 조절이 안 됨: 약한 진동은 버림
  }
  syncVisualRumble(pads);
}

function stopSlotRumble(sid) {
  const entry = slotRumble.get(sid);
  if (entry && (entry.amp[0] > 0 || entry.amp[1] > 0)) {
    entry.amp = [0, 0];
    playSlotRumble(sid);
  }
}

function stopAllRumble() {
  for (const sid of slotRumble.keys()) stopSlotRumble(sid);
  slotRumble.clear();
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
    if (typeof m.you === 'number') youId = m.you;
    if (Array.isArray(m.slots)) {
      slotsInfo = m.slots;
      slotsInfo.forEach((s, i) => { if (s.state !== 'connected') stopSlotRumble(i); });
      renderSlotsPanel(false);
    }
    if (m.state) {
      switchState = m.state;
      if (!Array.isArray(m.slots) && m.state !== 'connected') stopAllRumble();
    }
    if (m.mode && m.mode !== mode) { mode = m.mode; if (!modeDlg.open) modeSel.value = mode; }
    if (m.quality && m.quality !== quality) { quality = m.quality; qualitySel.value = quality; }
    if (Array.isArray(m.rumble)) {
      const sid = Number.isInteger(m.s) && m.s >= 0 ? m.s : 0;
      slotRumble.set(sid, { amp: [Number(m.rumble[0]) || 0, Number(m.rumble[1]) || 0], at: performance.now() });
      playSlotRumble(sid);
    }
  };
  ws.onclose = () => { switchState = 'bridge_closed'; inputRtt = null; renderStats(); stopAllRumble(); setTimeout(connectWs, 1000); };
}

let padEvents = 0;
window.addEventListener('gamepadconnected', () => { padEvents++; syncRumbleVisOpt(); renderSlotSources(false); });
window.addEventListener('gamepaddisconnected', () => { syncRumbleVisOpt(); renderSlotSources(false); });

const lastSlotInput = new Map(); // slotId -> { msg, sentAt, neutral }
const nonZero = (s) => s[0] !== 0 || s[1] !== 0;
const pickAbs = (a, b) => (Math.abs(b) > Math.abs(a) ? b : a);

function getBucket(buckets, sid) {
  let b = buckets.get(sid);
  if (!b) {
    b = { buttons: new Set(), tl: [0, 0], tr: [0, 0], kl: [0, 0], kr: [0, 0], pl: [0, 0], pr: [0, 0] };
    buckets.set(sid, b);
  }
  return b;
}

function poll(tNow) {
  const pads = getPads();
  const gp = pads.find((g) => g.mapping === 'standard') ?? pads[0];
  for (const [sid, entry] of slotRumble) {
    if ((entry.amp[0] > 0 || entry.amp[1] > 0) && tNow - entry.at > 400) playSlotRumble(sid, pads);
  }
  const ti = window.touchInput ?? { buttons: new Set(), l: [0, 0], r: [0, 0] };
  const ki = window.keyboardInput ?? { buttons: new Set(), l: [0, 0], r: [0, 0] };
  window.updateTouchVisibility?.(pads.length > 0);
  const touching = ti.buttons.size > 0 || nonZero(ti.l) || nonZero(ti.r);
  const keying = ki.buttons.size > 0 || nonZero(ki.l) || nonZero(ki.r);

  const buckets = new Map();
  const activeMap = swapFace ? MAP_SWAPPED : MAP;
  const multi = isMultiSlot();

  // 연결된 게임패드마다 자기 자리 버킷에 적재 (SELECT/− + L3 + L/R 조합은 자리 전환 후 Switch 전송에서 제외)
  for (const pad of pads) {
    const key = gpKey(pad);
    const btns = new Set(activeMap.filter((_, i) => pad.buttons[i]?.pressed));
    if (multi) {
      let st = gpComboState.get(key);
      if (!st) { st = { prevL: false, prevR: false, suppress: false }; gpComboState.set(key, st); }
      const hasMinus = btns.has('MINUS');
      const hasLS = btns.has('LS');
      const hasL = btns.has('L');
      const hasR = btns.has('R');
      if (hasMinus && hasLS) {
        if (hasL && !st.prevL) { cycleSourceSlot(key, -1); st.suppress = true; }
        if (hasR && !st.prevR) { cycleSourceSlot(key, 1); st.suppress = true; }
        btns.delete('MINUS'); btns.delete('LS'); btns.delete('L'); btns.delete('R');
      } else if (st.suppress) {
        if (!hasMinus && !hasLS && !hasL && !hasR) st.suppress = false;
        else { btns.delete('MINUS'); btns.delete('LS'); btns.delete('L'); btns.delete('R'); }
      }
      st.prevL = hasL;
      st.prevR = hasR;
    }
    const gl = [axis(pad.axes[0]), -axis(pad.axes[1])]; // Gamepad API 는 아래가 +, Switch 는 위가 +
    const gr = [axis(pad.axes[2]), -axis(pad.axes[3])];
    if (btns.size > 0 || nonZero(gl) || nonZero(gr)) lastActiveSource = key;
    const bucket = getBucket(buckets, getSourceSlot(key));
    btns.forEach((x) => bucket.buttons.add(x));
    bucket.pl = [pickAbs(bucket.pl[0], gl[0]), pickAbs(bucket.pl[1], gl[1])];
    bucket.pr = [pickAbs(bucket.pr[0], gr[0]), pickAbs(bucket.pr[1], gr[1])];
  }

  // 화면 컨트롤러 + 키보드 묶음 소스
  if (touching || keying) {
    lastActiveSource = KBD_TOUCH_KEY;
    const bucket = getBucket(buckets, getSourceSlot(KBD_TOUCH_KEY));
    ti.buttons.forEach((x) => bucket.buttons.add(x));
    ki.buttons.forEach((x) => bucket.buttons.add(x));
    bucket.tl = ti.l;
    bucket.tr = ti.r;
    bucket.kl = ki.l;
    bucket.kr = ki.r;
  }

  if (ws?.readyState === WebSocket.OPEN) {
    for (const [sid, bucket] of buckets) {
      // 같은 자리에 묶인 소스끼리는 스틱 터치 → 키보드 → 패드 순 우선
      const l = nonZero(bucket.tl) ? bucket.tl : nonZero(bucket.kl) ? bucket.kl : bucket.pl;
      const r = nonZero(bucket.tr) ? bucket.tr : nonZero(bucket.kr) ? bucket.kr : bucket.pr;
      const b = withHomeCombo([...bucket.buttons]);
      const isNeu = b.length === 0 && !nonZero(l) && !nonZero(r);
      const msg = JSON.stringify(multi ? { b, l, r, s: sid } : { b, l, r });
      const prev = lastSlotInput.get(sid);
      // 바뀔 때 즉시, 그 외엔 100ms 마다 유지 신호 (서버는 300ms 무입력이면 중립 처리)
      if (!prev || msg !== prev.msg || tNow - prev.sentAt > 100) {
        ws.send(msg);
        lastSlotInput.set(sid, { msg, sentAt: tNow, neutral: isNeu });
      }
    }
    for (const [sid, prev] of lastSlotInput) {
      if (!buckets.has(sid) && !prev.neutral) {
        // 손을 떼거나 자리를 옮긴 순간 한 번만 중립을 보냄 (서버가 병합하므로 다른 사용자 입력은 보존)
        const nMsg = neutralPayload(sid);
        ws.send(nMsg);
        lastSlotInput.set(sid, { msg: nMsg, sentAt: tNow, neutral: true });
      }
    }
  }

  if (settingsDlg.open && multi) renderSlotSources(false, pads);

  // 패드가 안 잡힐 때 원인 구분용: 보안 컨텍스트 / API 존재 / 연결 이벤트 수
  const diag = t('diag', {
    sec: window.isSecureContext ? t('yes') : t('no'),
    api: 'getGamepads' in navigator ? t('yes') : t('no'),
    n: padEvents,
  });
  const videoText = i18n.has(videoStateKey) ? t(videoStateKey) : videoStateKey.replace(/^video_/, '');
  let sw, padText;
  if (multi && switchState !== 'bridge_closed') {
    sw = slotsInfo.map((s, i) => `${slotName(i)} ${t(`slotShort_${slotStateKind(s)}`)}`).join(' · ');
    if (pads.length > 0) {
      padText = pads.map((g) => `${slotName(getSourceSlot(gpKey(g)))} ${gpShortName(g)}`).join(' · ');
    } else if (document.body.classList.contains('tp-on')) {
      padText = `${t('touchpad')} (${slotName(getSourceSlot(KBD_TOUCH_KEY))})`;
    } else {
      padText = `${t('padNone', { diag })} (${slotName(getSourceSlot(KBD_TOUCH_KEY))})`;
    }
  } else {
    padText = gp ? gpShortName(gp)
      : document.body.classList.contains('tp-on') ? t('touchpad') : t('padNone', { diag });
    const swText = i18n.has(`sw_${switchState}`) ? t(`sw_${switchState}`) : switchState;
    sw = `${swText}${mode && mode !== 'pro' ? ` (${modeLabel(mode)})` : ''}`;
  }
  const text = t('statusLine', { sw, video: videoText, pad: padText });
  if (statusEl.textContent !== text) statusEl.textContent = text;
  requestAnimationFrame(poll);
}

const sendNeutral = () => {
  if (ws?.readyState !== WebSocket.OPEN) return;
  const now = performance.now();
  for (const [sid, prev] of lastSlotInput) {
    if (!prev.neutral) {
      const nMsg = neutralPayload(sid);
      ws.send(nMsg);
      lastSlotInput.set(sid, { msg: nMsg, sentAt: now, neutral: true });
    }
  }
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
renderSlotsPanel(false);
startVideo();
connectWs();
requestAnimationFrame(poll);
