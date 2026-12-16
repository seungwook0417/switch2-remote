// 키보드 입력: 상태를 window.keyboardInput 에 갱신하고 이벤트 시점에 즉시 전송을 트리거함.
(() => {
  const ki = (window.keyboardInput = { buttons: new Set(), l: [0, 0], r: [0, 0], shake: false });

  const STICK_CODES = new Set([
    'KeyW', 'KeyA', 'KeyS', 'KeyD',
    'ArrowUp', 'ArrowLeft', 'ArrowDown', 'ArrowRight',
  ]);
  const BUTTON_MAP = {
    KeyT: 'DPAD_UP',
    KeyF: 'DPAD_LEFT',
    KeyG: 'DPAD_DOWN',
    KeyH: 'DPAD_RIGHT',
    Enter: 'A',
    KeyL: 'A',
    Backspace: 'B',
    KeyK: 'B',
    KeyI: 'X',
    KeyJ: 'Y',
    KeyQ: 'L',
    KeyE: 'R',
    Digit1: 'ZL',
    Digit3: 'ZR',
    KeyC: 'LS',
    KeyV: 'RS',
    Equal: 'PLUS',
    Minus: 'MINUS',
    Home: 'HOME',
    End: 'CAPTURE',
  };
  // 흔들기(모션) 키: G 는 방향키 아래(DPAD_DOWN)에 이미 배정되어 있어 회귀 방지를 위해 미사용 키 M 사용
  const SHAKE_CODE = 'KeyM';
  const USED_CODES = new Set([...STICK_CODES, ...Object.keys(BUTTON_MAP), SHAKE_CODE]);
  // 자리 빠른 전환 단축키 (기존 컨트롤러 키와 겹치지 않음, Switch 로 전송하지 않음)
  const SLOT_CYCLE_MAP = { BracketLeft: -1, BracketRight: 1 };

  // e.code 가 비어 있는 환경/합성 이벤트용 e.key 폴백
  const KEY_TO_CODE = {
    w: 'KeyW', a: 'KeyA', s: 'KeyS', d: 'KeyD',
    ArrowUp: 'ArrowUp', ArrowLeft: 'ArrowLeft', ArrowDown: 'ArrowDown', ArrowRight: 'ArrowRight',
    t: 'KeyT', f: 'KeyF', g: 'KeyG', h: 'KeyH',
    Enter: 'Enter', l: 'KeyL',
    Backspace: 'Backspace', k: 'KeyK',
    i: 'KeyI', j: 'KeyJ',
    q: 'KeyQ', e: 'KeyE',
    '1': 'Digit1', '3': 'Digit3',
    c: 'KeyC', v: 'KeyV',
    '=': 'Equal', '-': 'Minus',
    Home: 'Home', End: 'End',
    m: 'KeyM',
    '[': 'BracketLeft', ']': 'BracketRight',
  };

  const KEY_TABLE = [
    { label: 'kbdLStick', keys: [['W', ''], ['A', ''], ['S', ''], ['D', '']] },
    { label: 'kbdRStick', keys: [['↑', ''], ['←', ''], ['↓', ''], ['→', '']] },
    { label: 'kbdDpad', keys: [['T', '↑'], ['F', '←'], ['G', '↓'], ['H', '→']] },
    { label: 'kbdA', keys: [['Enter', ''], ['L', '']] },
    { label: 'kbdB', keys: [['Backspace', ''], ['K', '']] },
    { label: 'kbdX', keys: [['I', '']] },
    { label: 'kbdY', keys: [['J', '']] },
    { label: 'kbdL', keys: [['Q', '']] },
    { label: 'kbdR', keys: [['E', '']] },
    { label: 'kbdZL', keys: [['1', '']] },
    { label: 'kbdZR', keys: [['3', '']] },
    { label: 'kbdLS', keys: [['C', '']] },
    { label: 'kbdRS', keys: [['V', '']] },
    { label: 'kbdPlus', keys: [['=', '']] },
    { label: 'kbdMinus', keys: [['-', '']] },
    { label: 'kbdHome', keys: [['Home', '']] },
    { label: 'kbdCapture', keys: [['End', '']] },
    { label: 'kbdShake', keys: [['M', '']] },
    { label: 'kbdSlotCycle', keys: [['[', '←'], [']', '→']] },
    { label: 'kbdFullscreen', keys: [['Shift+F', ''], ['Alt+Enter', '']] },
  ];

  function readEnabled() {
    try { return localStorage.getItem('keyboard') !== '0'; } catch { return true; }
  }
  function saveEnabled(on) {
    try { localStorage.setItem('keyboard', on ? '1' : '0'); } catch {}
  }

  let enabled = readEnabled();
  const pressed = new Set();

  function resolveCode(e) {
    if (e.code) return e.code;
    if (!e.key) return '';
    return KEY_TO_CODE[e.key] ?? KEY_TO_CODE[e.key.toLowerCase()] ?? '';
  }

  function isIgnored(target) {
    if (document.querySelector('dialog[open]')) return true;
    const el = target instanceof Element ? target : document.activeElement;
    if (!el) return false;
    if (el.isContentEditable) return true;
    return Boolean(el.closest('input, textarea, select'));
  }

  function calcStick(up, down, left, right) {
    let x = (pressed.has(right) ? 1 : 0) - (pressed.has(left) ? 1 : 0);
    let y = (pressed.has(up) ? 1 : 0) - (pressed.has(down) ? 1 : 0);
    if (x !== 0 && y !== 0) {
      const inv = 1 / Math.SQRT2;
      x *= inv;
      y *= inv;
    }
    return [Math.round(x * 100), Math.round(y * 100)];
  }

  function syncState() {
    ki.buttons.clear();
    for (const code of pressed) {
      const btn = BUTTON_MAP[code];
      if (btn) ki.buttons.add(btn);
    }
    ki.l = calcStick('KeyW', 'KeyS', 'KeyA', 'KeyD');
    ki.r = calcStick('ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight');
    ki.shake = pressed.has(SHAKE_CODE);
    window.notifyInputChange?.();
  }

  function reset() {
    if (pressed.size === 0 && ki.buttons.size === 0 && !ki.shake && ki.l[0] === 0 && ki.l[1] === 0 && ki.r[0] === 0 && ki.r[1] === 0) {
      return;
    }
    pressed.clear();
    ki.buttons.clear();
    ki.shake = false;
    ki.l = [0, 0];
    ki.r = [0, 0];
    window.notifyInputChange?.();
  }
  window.resetKeyboardInput = reset;

  window.addEventListener('keydown', (e) => {
    if (isIgnored(e.target)) {
      if (enabled) reset();
      return;
    }
    const code = resolveCode(e);
    if (!code) return;
    // 전체 화면 토글: KeyF 는 DPAD_LEFT 와 충돌하므로 Shift+F · Alt+Enter 사용 (Switch 미전송, 키보드 입력 꺼짐에서도 동작)
    if (!e.repeat && (
      (e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && code === 'Enter') ||
      (e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && code === 'KeyF')
    )) {
      if (window.toggleFullscreen?.()) e.preventDefault();
      return;
    }
    if (!enabled) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const cycleDir = SLOT_CYCLE_MAP[code];
    if (cycleDir) {
      if (!e.repeat && window.cyclePrimarySlot?.(cycleDir)) e.preventDefault();
      return;
    }
    if (!USED_CODES.has(code)) return;
    e.preventDefault();
    if (e.repeat) return;
    pressed.add(code);
    syncState();
  });

  window.addEventListener('keyup', (e) => {
    const code = resolveCode(e);
    if (!code || !USED_CODES.has(code)) return;
    if (pressed.delete(code)) syncState();
    if (enabled && !isIgnored(e.target) && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
    }
  });

  document.addEventListener('visibilitychange', () => { if (document.hidden) reset(); });
  window.addEventListener('blur', reset);
  document.addEventListener('focusin', (e) => { if (isIgnored(e.target)) reset(); });

  // 설정 패널 토글 및 키 매핑 표 채우기
  const kbdOpt = document.getElementById('kbdOpt');
  if (kbdOpt) {
    kbdOpt.checked = enabled;
    kbdOpt.addEventListener('change', () => {
      enabled = kbdOpt.checked;
      saveEnabled(enabled);
      if (!enabled) reset();
    });
  }

  const kbdMapBody = document.getElementById('kbdMapBody');
  if (kbdMapBody) {
    const frag = document.createDocumentFragment();
    for (const row of KEY_TABLE) {
      const tr = document.createElement('tr');
      const th = document.createElement('th');
      th.scope = 'row';
      th.dataset.i18n = row.label;
      th.textContent = typeof t === 'function' ? t(row.label) : row.label;
      const td = document.createElement('td');
      td.className = 'kbd-keys';
      for (const [keyText, hint] of row.keys) {
        const item = document.createElement('span');
        item.className = 'key-item';
        const kbd = document.createElement('kbd');
        kbd.textContent = keyText;
        item.appendChild(kbd);
        if (hint) {
          const dir = document.createElement('span');
          dir.className = 'key-dir';
          dir.setAttribute('aria-hidden', 'true');
          dir.textContent = hint;
          item.appendChild(dir);
        }
        td.appendChild(item);
      }
      tr.append(th, td);
      frag.appendChild(tr);
    }
    kbdMapBody.appendChild(frag);
  }
})();
