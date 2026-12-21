// 화면 컨트롤러: 상태를 window.touchInput 에 갱신하고 이벤트 시점에 즉시 전송을 트리거함.
const tp = document.getElementById('tp');
const tpToggle = document.getElementById('tpToggle');
const ti = (window.touchInput = { buttons: new Set(), l: [0, 0], r: [0, 0], shake: false });
const resets = [];
let resetting = false;
const emitTouchChange = () => { if (!resetting) window.notifyInputChange?.(); };
const buzz = () => navigator.vibrate?.(8); // 안드로이드만 지원, iOS 는 무시됨

tp.addEventListener('contextmenu', (e) => e.preventDefault()); // 길게 누를 때 메뉴 방지
// iOS Safari 는 touch-action 을 무시하고 연타를 확대로 처리함: 컨트롤러 위 touchend·제스처를 막음 (입력은 pointer 이벤트라 영향 없음)
tp.addEventListener('touchend', (e) => e.preventDefault(), { passive: false });
document.addEventListener('gesturestart', (e) => { if (document.body.classList.contains('tp-on')) e.preventDefault(); });

// 버튼: 손가락마다 독립 (멀티터치)
tp.querySelectorAll('[data-btn]').forEach((el) => {
  const name = el.dataset.btn;
  el.addEventListener('pointerdown', (e) => {
    el.setPointerCapture(e.pointerId);
    const had = ti.buttons.has(name);
    ti.buttons.add(name);
    el.classList.add('on');
    if (!had) emitTouchChange();
    buzz();
  });
  const up = () => {
    const removed = ti.buttons.delete(name);
    el.classList.remove('on');
    if (removed) emitTouchChange();
  };
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', up);
  el.addEventListener('lostpointercapture', up);
  resets.push(up);
});

// 흔들기 버튼: 누르고 있는 동안 서버가 흔들기 모션을 합성
tp.querySelectorAll('[data-action="shake"]').forEach((el) => {
  el.addEventListener('pointerdown', (e) => {
    el.setPointerCapture(e.pointerId);
    const had = ti.shake;
    ti.shake = true;
    el.classList.add('on');
    if (!had) emitTouchChange();
    buzz();
  });
  const up = () => {
    const had = ti.shake;
    ti.shake = false;
    el.classList.remove('on');
    if (had) emitTouchChange();
  };
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', up);
  el.addEventListener('lostpointercapture', up);
  resets.push(up);
});

// 방향키: 누른 위치의 각도로 8방향 (손가락을 미끄러뜨려 방향 전환 가능)
const dpad = tp.querySelector('.dpad');
const DIRS = { u: 'DPAD_UP', d: 'DPAD_DOWN', l: 'DPAD_LEFT', r: 'DPAD_RIGHT' };
let dpadRect = null;
function setDpad(dirs) {
  let changed = false;
  for (const [k, name] of Object.entries(DIRS)) {
    const on = dirs.includes(k);
    if (on) {
      if (!ti.buttons.has(name)) { ti.buttons.add(name); changed = true; }
    } else if (ti.buttons.delete(name)) {
      changed = true;
    }
    dpad.classList.toggle(k, on);
  }
  if (changed) emitTouchChange();
}
function dpadMove(e) {
  const x = e.clientX - (dpadRect.left + dpadRect.width / 2);
  const y = e.clientY - (dpadRect.top + dpadRect.height / 2);
  if (Math.hypot(x, y) < dpadRect.width * 0.12) return setDpad([]); // 가운데는 무입력
  const a = (Math.atan2(y, x) * 180) / Math.PI; // 0=오른쪽, 90=아래
  const dirs = [];
  if (a > -67.5 && a < 67.5) dirs.push('r');
  if (a > 22.5 && a < 157.5) dirs.push('d');
  if (a > 112.5 || a < -112.5) dirs.push('l');
  if (a > -157.5 && a < -22.5) dirs.push('u');
  setDpad(dirs);
}
dpad.addEventListener('pointerdown', (e) => {
  dpad.setPointerCapture(e.pointerId);
  dpadRect = dpad.getBoundingClientRect();
  dpadMove(e);
  buzz();
});
dpad.addEventListener('pointermove', (e) => dpadRect && dpadMove(e));
const dpadEnd = () => { dpadRect = null; setDpad([]); };
dpad.addEventListener('pointerup', dpadEnd);
dpad.addEventListener('pointercancel', dpadEnd);
dpad.addEventListener('lostpointercapture', dpadEnd);
resets.push(dpadEnd);

// 스틱: 중심에서 끌어간 거리 = 기울기 (-100..100, 위가 +)
tp.querySelectorAll('[data-stick]').forEach((base) => {
  const knob = base.firstElementChild;
  const key = base.dataset.stick;
  let rect = null;
  const move = (e) => {
    const rad = rect.width / 2;
    let x = (e.clientX - rect.left - rad) / rad;
    let y = (e.clientY - rect.top - rad) / rad;
    const m = Math.hypot(x, y);
    if (m > 1) { x /= m; y /= m; }
    knob.style.transform = `translate(${x * rad * 0.55}px, ${y * rad * 0.55}px)`;
    const nx = Math.round(x * 100);
    const ny = Math.round(-y * 100);
    if (ti[key][0] !== nx || ti[key][1] !== ny) {
      ti[key] = [nx, ny];
      emitTouchChange();
    }
  };
  base.addEventListener('pointerdown', (e) => {
    base.setPointerCapture(e.pointerId);
    rect = base.getBoundingClientRect();
    move(e);
    buzz();
  });
  base.addEventListener('pointermove', (e) => rect && move(e));
  const end = () => {
    const changed = ti[key][0] !== 0 || ti[key][1] !== 0;
    rect = null;
    knob.style.transform = '';
    ti[key] = [0, 0];
    if (changed) emitTouchChange();
  };
  base.addEventListener('pointerup', end);
  base.addEventListener('pointercancel', end);
  base.addEventListener('lostpointercapture', end);
  resets.push(end);
});

// 포커스·화면 이탈 시 누른 채 고정되는 것 방지
const resetTouch = () => {
  const hadAny = ti.buttons.size > 0 || ti.shake || ti.l[0] !== 0 || ti.l[1] !== 0 || ti.r[0] !== 0 || ti.r[1] !== 0;
  resetting = true;
  try {
    resets.forEach((fn) => fn());
    ti.buttons.clear();
    ti.shake = false;
    ti.l = [0, 0];
    ti.r = [0, 0];
  } finally {
    resetting = false;
  }
  if (hadAny) emitTouchChange();
};
window.resetTouchInput = resetTouch;
document.addEventListener('visibilitychange', () => { if (document.hidden) resetTouch(); });
window.addEventListener('blur', resetTouch);

// 표시 여부: 저장된 수동 선택 > 자동(터치 기기이고 패드가 없을 때)
const coarse = matchMedia('(pointer: coarse)');
let pref = null;
try { pref = localStorage.getItem('touchpad'); } catch {} // 'on' | 'off' | null(자동)
let shown = null;
const syncToggleLabel = () => tpToggle.setAttribute('aria-label', t('touchpad'));
syncToggleLabel();
window.addEventListener('langchange', syncToggleLabel);
window.updateTouchVisibility = (hasPad) => {
  // 관전 링크는 입력이 없으므로 화면 컨트롤러도 없음
  const show = document.body.dataset.role !== 'watch' && (pref ? pref === 'on' : coarse.matches && !hasPad);
  if (show === shown) return;
  shown = show;
  document.body.classList.toggle('tp-on', show);
  tpToggle.setAttribute('aria-pressed', String(show));
  if (!show) resetTouch();
  window.onTouchVisibilityChange?.(show);
};
tpToggle.addEventListener('click', () => {
  pref = shown ? 'off' : 'on';
  try { localStorage.setItem('touchpad', pref); } catch {}
  shown = null;
  updateTouchVisibility(false);
});
// 새 패드를 연결하면 수동 선택을 풀고 자동으로 돌아감
window.addEventListener('gamepadconnected', () => { pref = null; try { localStorage.removeItem('touchpad'); } catch {} });
updateTouchVisibility(false);

// 레이아웃 설정: 버튼 크기(70~140%, 기본 100) · 불투명도(20~100%, 기본 60) → CSS 변수로 즉시 반영
function readTouchInt(key, min, max, fallback) {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null || raw === '') return fallback;
    const n = Number(raw);
    return Number.isFinite(n) ? Math.max(min, Math.min(max, Math.round(n))) : fallback;
  } catch {
    return fallback;
  }
}
function saveTouchVal(key, val) {
  try { localStorage.setItem(key, String(val)); } catch {}
}

const tpScaleOpt = document.getElementById('tpScaleOpt');
const tpScaleVal = document.getElementById('tpScaleVal');
const tpOpacityOpt = document.getElementById('tpOpacityOpt');
const tpOpacityVal = document.getElementById('tpOpacityVal');
// 설정 목록의 한 줄 요약과 하위 화면(슬라이더)
const tpScaleSum = document.getElementById('tpScaleSum');
const tpOpacitySum = document.getElementById('tpOpacitySum');
const tpLayoutDlg = document.getElementById('tpLayoutDlg');
document.getElementById('tpLayoutBtn')?.addEventListener('click', () => tpLayoutDlg.showModal());
document.getElementById('tpLayoutBack')?.addEventListener('click', () => tpLayoutDlg.close());
// 설정이 다른 경로로 닫히면 하위 화면만 남지 않게 함께 닫음
document.getElementById('settingsDlg')?.addEventListener('close', () => { if (tpLayoutDlg.open) tpLayoutDlg.close(); });

function applyTouchScale(pct, save = true) {
  const v = Math.max(70, Math.min(140, Math.round(Number(pct) || 100)));
  const label = `${v}%`;
  tp.style.setProperty('--tp-scale', String(v / 100));
  if (tpScaleOpt) {
    tpScaleOpt.value = String(v);
    tpScaleOpt.setAttribute('aria-valuetext', label);
  }
  if (tpScaleVal) tpScaleVal.textContent = label;
  if (tpScaleSum) tpScaleSum.textContent = label;
  if (save) saveTouchVal('tpScale', v);
}

function applyTouchOpacity(pct, save = true) {
  const v = Math.max(20, Math.min(100, Math.round(Number(pct) || 60)));
  const label = `${v}%`;
  tp.style.setProperty('--tp-opacity', String(v / 100));
  if (tpOpacityOpt) {
    tpOpacityOpt.value = String(v);
    tpOpacityOpt.setAttribute('aria-valuetext', label);
  }
  if (tpOpacityVal) tpOpacityVal.textContent = label;
  if (tpOpacitySum) tpOpacitySum.textContent = label;
  if (save) saveTouchVal('tpOpacity', v);
}

if (tpScaleOpt) tpScaleOpt.addEventListener('input', () => applyTouchScale(tpScaleOpt.value));
if (tpOpacityOpt) tpOpacityOpt.addEventListener('input', () => applyTouchOpacity(tpOpacityOpt.value));
applyTouchScale(readTouchInt('tpScale', 70, 140, 100), false);
applyTouchOpacity(readTouchInt('tpOpacity', 20, 100, 60), false);

// --- 버튼 배치 편집: 버튼·스틱을 끌어 옮기고, 눌러서 숨기거나 보이게 함 ---
// 저장은 이 기기의 localStorage, 가로·세로 따로. 옮긴 거리는 화면 폭·높이에 대한 비율이라 화면 크기가 바뀌어도 같은 자리.
const tpItems = [...tp.querySelectorAll('[data-btn], [data-action], [data-stick], .dpad')];
const tpItemKey = (el) => el.dataset.btn || el.dataset.action || (el.dataset.stick ? `stick-${el.dataset.stick}` : 'dpad');
const tpItemName = (el) => (el.dataset.stick ? t(el.dataset.stick === 'l' ? 'kbdLStick' : 'kbdRStick') : el.matches('.dpad') ? t('kbdDpad') : el.dataset.btn || t('tpShake')); // 이름 없는 건 흔들기(아이콘)뿐
const tpPortrait = matchMedia('(orientation: portrait)');
const tpLayoutKey = () => `tpLayout:${tpPortrait.matches ? 'portrait' : 'landscape'}`;
const tpEditBar = document.getElementById('tpEditBar');
let tpLayout = {}; // { 버튼 이름: [x 비율, y 비율, 숨김 0|1] } (지금 방향의 것)
let tpEditing = false;
let tpDrag = null;

function loadTouchLayout() {
  tpLayout = {};
  try {
    for (const [k, v] of Object.entries(JSON.parse(localStorage.getItem(tpLayoutKey())) || {})) {
      if (Array.isArray(v) && Number.isFinite(v[0]) && Number.isFinite(v[1])) tpLayout[k] = [Math.max(-1, Math.min(1, v[0])), Math.max(-1, Math.min(1, v[1])), v[2] ? 1 : 0];
    }
  } catch {} // 저장소를 못 쓰거나 모양이 틀리면 기본 배치
  applyTouchLayout();
}
function applyTouchLayout() {
  for (const el of tpItems) {
    const [x, y, hid] = tpLayout[tpItemKey(el)] || [0, 0, 0];
    el.style.translate = x || y ? `${x * innerWidth}px ${y * innerHeight}px` : '';
    el.classList.toggle('tp-hid', Boolean(hid));
    if (tpEditing) el.setAttribute('aria-label', `${tpItemName(el)}${hid ? ` (${t('tpEditHidden')})` : ''}`);
  }
}
// 한 항목을 옮기거나 숨김: 화면 밖과 편집 막대 밑(다시 잡을 수 없는 자리)으로는 가지 않음
function setTouchItem(el, dx, dy, hid) {
  const key = tpItemKey(el), cur = tpLayout[key] || [0, 0, 0];
  const r = el.getBoundingClientRect(), bar = tpEditBar.getBoundingClientRect();
  dx = Math.max(-r.left, Math.min(innerWidth - r.right, dx));
  dy = Math.max(-r.top, Math.min(innerHeight - r.bottom, dy));
  const cx = r.left + r.width / 2 + dx, cy = r.top + r.height / 2 + dy;
  if (cx > bar.left && cx < bar.right && cy > bar.top && cy < bar.bottom) dx = dy = 0;
  tpLayout[key] = [cur[0] + dx / innerWidth, cur[1] + dy / innerHeight, hid ?? cur[2]];
  saveTouchLayout();
  applyTouchLayout();
}
function saveTouchLayout() {
  for (const [k, v] of Object.entries(tpLayout)) if (!v[0] && !v[1] && !v[2]) delete tpLayout[k];
  try {
    if (Object.keys(tpLayout).length) localStorage.setItem(tpLayoutKey(), JSON.stringify(tpLayout));
    else localStorage.removeItem(tpLayoutKey());
  } catch {}
}
window.resetTouchLayout = () => { tpLayout = {}; saveTouchLayout(); applyTouchLayout(); };
window.addEventListener('resize', () => { tpDrag = null; applyTouchLayout(); });
tpPortrait.addEventListener('change', () => { tpDrag = null; loadTouchLayout(); });
loadTouchLayout();

function setTouchEdit(on) {
  if (on === tpEditing) return;
  if (on) resetTouch(); // 누르고 있던 입력을 놓은 것으로 보낸 뒤 막음
  tpEditing = on;
  tpDrag = null;
  window.resetKeyboardInput?.();
  document.body.classList.toggle('tp-edit', on);
  document.body.classList.toggle('tp-on', on || Boolean(shown)); // 꺼 둔 컨트롤러도 편집 중에는 실제와 같은 자리·크기로 보임
  tpEditBar.hidden = !on;
  // 편집 중에만 키보드·보조 기기로 닿게: Tab 으로 고르고 화살표로 옮기고 Enter 로 숨기거나 보임
  if (on) tp.removeAttribute('aria-hidden'); else tp.setAttribute('aria-hidden', 'true');
  for (const el of tpItems) {
    el.tabIndex = on ? 0 : -1;
    if (!on) el.removeAttribute('aria-label');
    if (el.tagName === 'BUTTON') continue;
    if (on) el.setAttribute('role', 'button'); else el.removeAttribute('role');
  }
  applyTouchLayout();
  document.getElementById(on ? 'tpEditDone' : 'settingsBtn')?.focus();
}
// 편집 중에는 컨트롤러 위의 포인터 이벤트를 버튼·스틱의 입력 처리기보다 먼저 잡아 멈춤: 스위치로 입력이 나가지 않음
for (const type of ['pointerdown', 'pointermove', 'pointerup', 'pointercancel', 'lostpointercapture']) {
  tp.addEventListener(type, (e) => {
    if (!tpEditing) return;
    e.stopPropagation();
    if (type === 'pointerdown') {
      const el = e.target.closest('[data-btn], [data-action], [data-stick], .dpad');
      if (!el || tpDrag || e.button !== 0) return;
      el.setPointerCapture(e.pointerId);
      const cur = tpLayout[tpItemKey(el)] || [0, 0, 0];
      tpDrag = { el, id: e.pointerId, x0: e.clientX, y0: e.clientY, ox: cur[0] * innerWidth, oy: cur[1] * innerHeight, hid: cur[2], rect: el.getBoundingClientRect(), moved: false };
    } else if (tpDrag && e.pointerId === tpDrag.id) {
      const d = tpDrag, r = d.rect;
      const dx = Math.max(-r.left, Math.min(innerWidth - r.right, e.clientX - d.x0));
      const dy = Math.max(-r.top, Math.min(innerHeight - r.bottom, e.clientY - d.y0));
      if (Math.hypot(e.clientX - d.x0, e.clientY - d.y0) > 6) d.moved = true;
      if (type === 'pointermove') {
        if (d.moved) d.el.style.translate = `${d.ox + dx}px ${d.oy + dy}px`;
        return;
      }
      tpDrag = null;
      applyTouchLayout(); // 끌기 전 자리로 돌린 뒤 한 번에 반영
      if (type === 'pointerup') { // 끌었으면 옮기기, 제자리에서 뗐으면 숨기기·보이기
        if (d.moved) setTouchItem(d.el, e.clientX - d.x0, e.clientY - d.y0);
        else setTouchItem(d.el, 0, 0, d.hid ? 0 : 1);
      }
    }
  }, true);
}
tp.addEventListener('keydown', (e) => {
  const el = tpEditing && e.target.closest('[data-btn], [data-action], [data-stick], .dpad');
  const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!el || !(step || e.key === 'Enter' || e.key === ' ')) return;
  e.preventDefault();
  const px = (e.shiftKey ? 0.05 : 0.01) * Math.min(innerWidth, innerHeight);
  if (step) setTouchItem(el, step[0] * px, step[1] * px);
  else setTouchItem(el, 0, 0, el.classList.contains('tp-hid') ? 0 : 1);
});
document.getElementById('tpEditBtn').addEventListener('click', () => {
  tpLayoutDlg.close();
  document.getElementById('settingsDlg')?.close();
  setTouchEdit(true);
});
document.getElementById('tpEditDone').addEventListener('click', () => setTouchEdit(false));
document.getElementById('tpEditReset').addEventListener('click', () => openConfirm({
  title: t('tpEditResetTitle'), msg: t('tpEditResetMsg'), okLabel: t('tpEditReset'), action: { type: 'tpReset' },
}));
document.addEventListener('keydown', (e) => {
  if (!tpEditing || e.key !== 'Escape' || document.querySelector('dialog[open]')) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  setTouchEdit(false);
}, true);
