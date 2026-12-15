// 다국어(한국어/영어) 사전과 번역 함수: 기본은 브라우저 언어(ko* → ko, 그 외 en), 수동 변경은 localStorage 저장
(() => {
  const DICT = {
    ko: {
      title: 'Switch 2 리모트',
      start: '시작 (소리 켜기 · 전체 화면)',
      connecting: '연결 중…',
      settings: '설정',
      close: '닫기',
      touchpad: '화면 컨트롤러',
      secController: '컨트롤러',
      controllerMode: '컨트롤러 종류',
      modeOpt_pro: 'Pro 컨트롤러',
      modeOpt_joycon_l: '조이콘 L (옆으로)',
      modeOpt_joycon_r: '조이콘 R (옆으로)',
      mode_pro: 'Pro',
      mode_joycon_l: '조이콘 L',
      mode_joycon_r: '조이콘 R',
      repair: '다시 페어링',
      swapAB: 'A/B 위치 바꾸기 (X/Y 포함)',
      deadzone: '스틱 데드존',
      secTouch: '화면 컨트롤러',
      tpScale: '버튼 크기',
      tpOpacity: '불투명도',
      secKeyboard: '키보드',
      kbdToggle: '키보드 입력',
      kbdMapCaption: '기본 키 매핑',
      kbdColControl: 'Switch 입력',
      kbdColKey: '키',
      kbdLStick: '왼쪽 스틱',
      kbdRStick: '오른쪽 스틱',
      kbdDpad: '방향키',
      kbdA: 'A',
      kbdB: 'B',
      kbdX: 'X',
      kbdY: 'Y',
      kbdL: 'L',
      kbdR: 'R',
      kbdZL: 'ZL',
      kbdZR: 'ZR',
      kbdLS: '왼스틱 누름 (LS)',
      kbdRS: '오른스틱 누름 (RS)',
      kbdPlus: '+',
      kbdMinus: '−',
      kbdHome: 'HOME',
      kbdCapture: '캡처',
      secQuality: '화질',
      qualityPreset: '화질 프리셋',
      qualityOpt_1080p60: '1080p 60fps · 10Mbps (기본)',
      qualityOpt_1080p60_low: '1080p 60fps · 6Mbps',
      qualityOpt_720p60: '720p 60fps · 5Mbps',
      qualityOpt_720p30: '720p 30fps · 2.5Mbps (저대역)',
      secDisplay: '화면',
      statsToggle: '통계 오버레이',
      rumbleVisual: '진동 시각 피드백',
      secGeneral: '일반',
      language: '언어',
      cancel: '취소',
      confirmSwitchTitle: '컨트롤러 종류 변경',
      confirmSwitchOk: '바꾸기',
      confirmSwitchMsg: '{mode}(으)로 바꿉니다. 잠시 끊기고 등록을 기다립니다. Switch 에서 "컨트롤러 잡는 방법/순서 변경" 이나 게임의 컨트롤러 연결 화면을 연 뒤 {keys} 을 누르세요.',
      confirmPairTitle: '다시 페어링',
      confirmPairOk: '다시 페어링',
      confirmPairMsg: '현재 컨트롤러({mode})를 다시 페어링합니다. 잠시 끊기고 등록을 기다립니다. Switch 에서 "컨트롤러 잡는 방법/순서 변경" 이나 게임의 컨트롤러 연결 화면을 연 뒤 {keys} 을 누르세요.',
      keysPro: 'L+R',
      keysJoycon: 'L+R(= SL+SR)',
      video_connecting: '연결 중',
      video_reconnecting: '재연결 중',
      video_connected: '수신 중',
      video_failed: '실패',
      video_disconnected: '끊김',
      video_closed: '닫힘',
      sw_unknown: '?',
      sw_initializing: '초기화 중',
      sw_connecting: '연결 중',
      sw_reconnecting: '재연결 중',
      sw_connected: '연결됨',
      sw_disconnected: '끊김',
      sw_crashed: '오류',
      sw_bridge_closed: '브리지 끊김',
      yes: 'O',
      no: 'X',
      diag: '보안 {sec} · API {api} · 이벤트 {n}',
      padNone: '없음 (✕ 버튼을 눌러 깨우세요) [{diag}]',
      statusLine: 'Switch: {sw} · 영상: {video} · 패드: {pad}',
      statsLine1: '{res} · {fps} fps · {bitrate}',
      statsLine2: '지터 {jitter} ms · 버퍼 {buf} ms · 손실 {loss}',
      statsLine3: '입력 RTT {rtt} ms',
    },
    en: {
      title: 'Switch 2 Remote',
      start: 'Start (Unmute · Fullscreen)',
      connecting: 'Connecting…',
      settings: 'Settings',
      close: 'Close',
      touchpad: 'On-screen controller',
      secController: 'Controller',
      controllerMode: 'Controller type',
      modeOpt_pro: 'Pro Controller',
      modeOpt_joycon_l: 'Joy-Con L (Sideways)',
      modeOpt_joycon_r: 'Joy-Con R (Sideways)',
      mode_pro: 'Pro',
      mode_joycon_l: 'Joy-Con L',
      mode_joycon_r: 'Joy-Con R',
      repair: 'Re-pair',
      swapAB: 'Swap A/B layout (includes X/Y)',
      deadzone: 'Stick deadzone',
      secTouch: 'On-screen controller',
      tpScale: 'Button size',
      tpOpacity: 'Opacity',
      secKeyboard: 'Keyboard',
      kbdToggle: 'Keyboard input',
      kbdMapCaption: 'Default key mapping',
      kbdColControl: 'Switch input',
      kbdColKey: 'Key',
      kbdLStick: 'Left stick',
      kbdRStick: 'Right stick',
      kbdDpad: 'D-Pad',
      kbdA: 'A',
      kbdB: 'B',
      kbdX: 'X',
      kbdY: 'Y',
      kbdL: 'L',
      kbdR: 'R',
      kbdZL: 'ZL',
      kbdZR: 'ZR',
      kbdLS: 'Left stick click (LS)',
      kbdRS: 'Right stick click (RS)',
      kbdPlus: '+',
      kbdMinus: '−',
      kbdHome: 'HOME',
      kbdCapture: 'Capture',
      secQuality: 'Quality',
      qualityPreset: 'Quality preset',
      qualityOpt_1080p60: '1080p 60fps · 10Mbps (Default)',
      qualityOpt_1080p60_low: '1080p 60fps · 6Mbps',
      qualityOpt_720p60: '720p 60fps · 5Mbps',
      qualityOpt_720p30: '720p 30fps · 2.5Mbps (Low bandwidth)',
      secDisplay: 'Display',
      statsToggle: 'Stats overlay',
      rumbleVisual: 'Visual rumble feedback',
      secGeneral: 'General',
      language: 'Language',
      cancel: 'Cancel',
      confirmSwitchTitle: 'Change controller type',
      confirmSwitchOk: 'Switch',
      confirmSwitchMsg: 'Switch to {mode}? The bridge will briefly disconnect to wait for pairing. Open "Change Grip/Order" or the in-game controller pairing screen on Switch, then press {keys}.',
      confirmPairTitle: 'Re-pair controller',
      confirmPairOk: 'Re-pair',
      confirmPairMsg: 'Re-pair the current controller ({mode})? The bridge will briefly disconnect to wait for pairing. Open "Change Grip/Order" or the in-game controller pairing screen on Switch, then press {keys}.',
      keysPro: 'L+R',
      keysJoycon: 'L+R (= SL+SR)',
      video_connecting: 'Connecting',
      video_reconnecting: 'Reconnecting',
      video_connected: 'Live',
      video_failed: 'Failed',
      video_disconnected: 'Disconnected',
      video_closed: 'Closed',
      sw_unknown: '?',
      sw_initializing: 'Initializing',
      sw_connecting: 'Connecting',
      sw_reconnecting: 'Reconnecting',
      sw_connected: 'Connected',
      sw_disconnected: 'Disconnected',
      sw_crashed: 'Crashed',
      sw_bridge_closed: 'Bridge disconnected',
      yes: 'Y',
      no: 'N',
      diag: 'Secure {sec} · API {api} · Events {n}',
      padNone: 'None (press a button to wake) [{diag}]',
      statusLine: 'Switch: {sw} · Video: {video} · Pad: {pad}',
      statsLine1: '{res} · {fps} fps · {bitrate}',
      statsLine2: 'Jitter {jitter} ms · Buffer {buf} ms · Loss {loss}',
      statsLine3: 'Input RTT {rtt} ms',
    },
  };

  function loadLang() {
    try {
      const saved = localStorage.getItem('lang');
      if (saved && saved in DICT) return saved;
    } catch {}
    return (navigator.language || '').toLowerCase().startsWith('ko') ? 'ko' : 'en';
  }

  let lang = loadLang();

  function t(key, vars) {
    const str = DICT[lang]?.[key] ?? DICT.en[key] ?? key;
    if (!vars) return str;
    return str.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : `{${k}}`));
  }

  function apply(root = document) {
    document.documentElement.lang = lang;
    document.title = t('title');
    root.querySelectorAll('[data-i18n]').forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    root.querySelectorAll('[data-i18n-aria]').forEach((el) => {
      el.setAttribute('aria-label', t(el.dataset.i18nAria));
    });
  }

  function setLang(next) {
    if (!(next in DICT)) return;
    lang = next;
    try { localStorage.setItem('lang', lang); } catch {}
    apply();
    window.dispatchEvent(new CustomEvent('langchange', { detail: lang }));
  }

  window.t = t;
  window.i18n = { t, getLang: () => lang, setLang, apply, has: (key) => key in DICT.en };
  apply();
})();
