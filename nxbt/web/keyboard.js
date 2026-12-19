// 키보드 입력: 상태를 window.keyboardInput 에 갱신하고 이벤트 시점에 즉시 전송을 트리거함.
(() => {
  const ki = (window.keyboardInput = { buttons: new Set(), l: [0, 0], r: [0, 0], shake: false });

  const STICK_CODES = new Set([
    'KeyW', 'KeyA', 'KeyS', 'KeyD',
    'ArrowUp', 'ArrowLeft', 'ArrowDown', 'ArrowRight',
  ]);
  const DEFAULT_MAP = {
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
  // 자리 빠른 전환 단축키 (기존 컨트롤러 키와 겹치지 않음, Switch 로 전송하지 않음)
  const SLOT_CYCLE_MAP = { BracketLeft: -1, BracketRight: 1 };

  // 버튼 재지정: 이 기기의 localStorage 'remap:kbd' 에 { Switch 버튼: 키 코드 } 로 저장. 바꾼 버튼은 그 키 하나만 씀
  const REMAP_KEY = 'remap:kbd';
  const RESERVED = new Set([...STICK_CODES, SHAKE_CODE, ...Object.keys(SLOT_CYCLE_MAP), 'Escape', 'Tab']);
  const BUTTONS = new Set(Object.values(DEFAULT_MAP));
  let overrides = {};
  let BUTTON_MAP = DEFAULT_MAP;
  let USED_CODES;
  function applyOverrides() {
    BUTTON_MAP = Object.fromEntries(Object.entries(DEFAULT_MAP).filter(([, btn]) => !(btn in overrides)));
    for (const [btn, code] of Object.entries(overrides)) BUTTON_MAP[code] = btn;
    USED_CODES = new Set([...STICK_CODES, ...Object.keys(BUTTON_MAP), SHAKE_CODE]);
  }
  try {
    for (const [btn, code] of Object.entries(JSON.parse(localStorage.getItem(REMAP_KEY)) ?? {})) {
      if (BUTTONS.has(btn) && typeof code === 'string' && code && !RESERVED.has(code)) overrides[btn] = code;
    }
  } catch {}
  applyOverrides();
  const codesOf = (btn) => Object.keys(BUTTON_MAP).filter((c) => BUTTON_MAP[c] === btn);
  const keyLabel = (code) => ({ Equal: '=', Minus: '-' })[code] ?? code.replace(/^(Key|Digit)/, '');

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
    { label: 'kbdDpad', btns: [['DPAD_UP', '↑'], ['DPAD_LEFT', '←'], ['DPAD_DOWN', '↓'], ['DPAD_RIGHT', '→']] },
    { label: 'kbdA', btns: [['A', '']] },
    { label: 'kbdB', btns: [['B', '']] },
    { label: 'kbdX', btns: [['X', '']] },
    { label: 'kbdY', btns: [['Y', '']] },
    { label: 'kbdL', btns: [['L', '']] },
    { label: 'kbdR', btns: [['R', '']] },
    { label: 'kbdZL', btns: [['ZL', '']] },
    { label: 'kbdZR', btns: [['ZR', '']] },
    { label: 'kbdLS', btns: [['LS', '']] },
    { label: 'kbdRS', btns: [['RS', '']] },
    { label: 'kbdPlus', btns: [['PLUS', '']] },
    { label: 'kbdMinus', btns: [['MINUS', '']] },
    { label: 'kbdHome', btns: [['HOME', '']] },
    { label: 'kbdCapture', btns: [['CAPTURE', '']] },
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
    if (document.querySelector('dialog[open]') || document.body.classList.contains('tp-edit')) return true; // 버튼 배치 편집 중: 키는 편집에만 씀
    const el = target instanceof Element ? target : document.activeElement;
    if (!el) return false;
    if (el.isContentEditable) return true;
    // 시작 전에는 초점 있는 버튼 · 링크를 Enter 로 누를 수 있게 둠 (플레이 중에는 Enter 가 A)
    if (!document.body.classList.contains('playing') && el.closest('button, a[href], summary')) return true;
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
  function renderKeyTable() {
    if (!kbdMapBody) return;
    const frag = document.createDocumentFragment();
    for (const row of KEY_TABLE) {
      const tr = document.createElement('tr');
      const th = document.createElement('th');
      th.scope = 'row';
      th.dataset.i18n = row.label;
      th.textContent = typeof t === 'function' ? t(row.label) : row.label;
      const td = document.createElement('td');
      td.className = 'kbd-keys';
      const keys = row.keys ?? row.btns.flatMap(([btn, hint]) => codesOf(btn).map((c) => [keyLabel(c), hint]));
      for (const [keyText, hint] of keys) {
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
        td.append(item, ' ');  // 표가 화면에 없어 여백 CSS 도 없음: 읽을 때 키 이름이 붙지 않게
      }
      tr.append(th, td);
      frag.appendChild(tr);
    }
    kbdMapBody.replaceChildren(frag);
    renderKeyFigure();
  }

  // 키보드 그림: 배열·표시·색 묶음은 Wiki 의 fig-keyboard(docs/images/wiki/_src/figures.py)와 같고, 버튼 재지정을 따라감
  const U = 58;
  const GAP = 6;
  const caps = (s) => [...s].map((c) => [(c < 'A' ? 'Digit' : 'Key') + c, c]);
  const FIG_ROWS = [
    [['Backquote', '`'], ...caps('1234567890'), ['Minus', '-'], ['Equal', '='], ['Backspace', 'Bksp', 1.9]],
    [['Tab', 'Tab', 1.5], ...caps('QWERTYUIOP'), ['BracketLeft', '['], ['BracketRight', ']']],
    [['CapsLock', 'Caps', 1.75], ...caps('ASDFGHJKL'), ['Semicolon', ';'], ['Quote', "'"], ['Enter', 'Enter', 2.15]],
    [['ShiftLeft', 'Shift', 2.25], ...caps('ZXCVBNM'), ['Comma', ','], ['Period', '.'], ['Slash', '/']],
  ];
  const FIG_NAV = [
    ['Home', 'Home', 966, 0, 96], ['End', 'End', 1068, 0, 96],
    ['ArrowUp', '↑', 1036, 128], ['ArrowLeft', '←', 972, 192], ['ArrowDown', '↓', 1036, 192], ['ArrowRight', '→', 1100, 192],
  ];
  const MARK = { DPAD_UP: '↑', DPAD_LEFT: '←', DPAD_DOWN: '↓', DPAD_RIGHT: '→', LS: 'L3', RS: 'R3', PLUS: '+', MINUS: '−', CAPTURE: 'CAP' };
  const GROUP = { A: 'h', B: 'h', X: 'h', Y: 'h', L: 'r', R: 'r', ZL: 'r', ZR: 'r', LS: 'i', RS: 'i' };
  // 그 키가 맡은 것: [표시, 색 묶음]. 맡은 것이 없으면 undefined
  function keyMark(code) {
    if (STICK_CODES.has(code)) return [code.startsWith('Key') ? 'LS' : 'RS', 'i'];
    if (code === SHAKE_CODE) return ['~', 'r'];
    if (SLOT_CYCLE_MAP[code]) return [SLOT_CYCLE_MAP[code] < 0 ? '◀' : '▶', 'm'];
    const btn = BUTTON_MAP[code];
    if (btn) return [MARK[btn] ?? btn, btn.startsWith('DPAD') ? 'v' : GROUP[btn] ?? 'm'];
  }
  const svgEl = (tag, attrs, text = '') => {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    el.textContent = text;
    return el;
  };
  const kbdFig = document.getElementById('kbdFig');
  function renderKeyFigure() {
    if (!kbdFig) return;
    const frag = document.createDocumentFragment();
    const drawn = new Set();
    const key = (code, cap, x, y, w = U) => {
      const m = keyMark(code);
      drawn.add(code);
      frag.append(svgEl('rect', { x, y, width: w, height: U, rx: 8, class: m ? 'on' : '' }), svgEl('text', { x: x + 8, y: y + 19 }, cap));
      if (m) frag.append(svgEl('text', { x: x + w / 2, y: y + 46, class: `mk kc-${m[1]}`, 'data-code': code }, m[0]));
    };
    FIG_ROWS.forEach((row, r) => {
      let x = 0;
      for (const [code, cap, units = 1] of row) {
        const w = units * U + (units - 1) * GAP;
        key(code, cap, x, r * (U + GAP), w);
        x += w + GAP;
      }
    });
    for (const [code, cap, x, y, w] of FIG_NAV) key(code, cap, x, y, w);
    kbdFig.replaceChildren(frag);
    // 그림에 없는 키(Space · F1 등)로 재지정한 버튼은 그림 아래 한 줄로
    const other = Object.keys(BUTTON_MAP).filter((c) => !drawn.has(c)).map((c) => `${keyLabel(c)} = ${keyMark(c)[0]}`);
    document.getElementById('kbdMapOther').hidden = !other.length;
    document.getElementById('kbdMapOtherList').textContent = other.join(' · ');
  }
  renderKeyTable();

  function saveOverrides() {
    try {
      if (Object.keys(overrides).length) localStorage.setItem(REMAP_KEY, JSON.stringify(overrides));
      else localStorage.removeItem(REMAP_KEY);
    } catch {}
    reset();
    applyOverrides();
    renderKeyTable();
  }
  window.keyboardRemap = {
    labels: (btn) => codesOf(btn).map(keyLabel),
    custom: () => Object.keys(overrides).length > 0,
    // 그 키를 다른 버튼이 쓰고 있었으면 그 버튼은 남은 키, 없으면 이 버튼의 옛 키를 받음(맞바꿈)
    set(btn, code) {
      if (!BUTTONS.has(btn) || !code || RESERVED.has(code)) return false;
      const owner = BUTTON_MAP[code];
      if (owner && owner !== btn) overrides[owner] = codesOf(owner).find((c) => c !== code) ?? codesOf(btn)[0];
      overrides[btn] = code;
      saveOverrides();
      return true;
    },
    reset() { overrides = {}; saveOverrides(); },
  };
})();
