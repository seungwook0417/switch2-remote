const video = document.getElementById('video');
const statusEl = document.getElementById('status');
const startBtn = document.getElementById('start');

// --- 영상: mediamtx WHEP (브리지가 /whep 로 프록시) ---
let videoState = '연결 중';
let pc = null;
async function startVideo() {
  const me = new RTCPeerConnection();
  pc = me;
  const stream = new MediaStream();
  video.srcObject = stream;
  me.addTransceiver('video', { direction: 'recvonly' });
  me.addTransceiver('audio', { direction: 'recvonly' });
  me.ontrack = (e) => {
    e.receiver.jitterBufferTarget = 0; // 지연 최소화 (지원 브라우저만)
    stream.addTrack(e.track);
  };
  const retry = () => { if (pc !== me) return; me.close(); pc = null; videoState = '재연결 중'; setTimeout(startVideo, 2000); };
  me.retry = retry;
  me.onconnectionstatechange = () => {
    videoState = { connected: '수신 중', failed: '실패', disconnected: '끊김' }[me.connectionState] ?? me.connectionState;
    if (me.connectionState === 'failed' || me.connectionState === 'disconnected') retry();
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

// --- 입력: Gamepad API → WebSocket ---
// 표준 매핑 인덱스 → Switch 버튼 (위치 기준: 아래=B, 오른쪽=A, 왼쪽=Y, 위=X)
const MAP = ['B', 'A', 'Y', 'X', 'L', 'R', 'ZL', 'ZR', 'MINUS', 'PLUS', 'LS', 'RS',
             'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT', 'HOME', 'CAPTURE'];
const NEUTRAL = JSON.stringify({ b: [], l: [0, 0], r: [0, 0] });
const axis = (v) => (Math.abs(v) < 0.08 ? 0 : Math.round(v * 100));
// Android 는 PS 버튼을 시스템이 가로채므로 Create(−) + Options(+) 동시 입력을 HOME 으로 대체
const withHomeCombo = (b) =>
  b.includes('MINUS') && b.includes('PLUS') ? [...b.filter((x) => x !== 'MINUS' && x !== 'PLUS'), 'HOME'] : b;

let ws;
let switchState = '?';
const MODE_NAMES = { pro: 'Pro', joycon_l: '조이콘 L', joycon_r: '조이콘 R' };
const modeSel = document.getElementById('mode');
let mode = null;
modeSel.addEventListener('change', () => {
  const next = modeSel.value;
  // 종류를 바꾸면 Switch 에 새로 등록해야 함: 등록 화면이 열려 있어야 붙는다
  // confirm() 은 모바일에서 영상을 멈추게 하므로 페이지 안 대화상자를 씀
  document.getElementById('modeMsg').textContent =
    `${MODE_NAMES[next]}(으)로 바꿉니다. 잠시 끊기고 등록을 기다립니다. Switch 에서 "컨트롤러 잡는 방법/순서 변경" 이나 게임의 컨트롤러 연결 화면을 연 뒤 ${next === 'pro' ? 'L+R' : 'L+R(= SL+SR)'} 을 누르세요.`;
  modeDlg.returnValue = '';
  modeDlg.showModal();
});
const modeDlg = document.getElementById('modeDlg');
modeDlg.addEventListener('close', () => {
  if (modeDlg.returnValue === 'ok' && ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ mode: modeSel.value }));
  else modeSel.value = mode;
});

// 진동: 서버는 세기가 바뀔 때만 보내므로, 켜져 있는 동안 400ms 마다 다시 재생해 이어지게 함.
let rumble = [0, 0];
let rumbleAt = 0;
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
}
function stopRumble() {
  if (rumble[0] > 0 || rumble[1] > 0) { rumble = [0, 0]; playRumble(); }
}
function connectWs() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.state) {
      switchState = m.state;
      if (m.state !== 'connected') stopRumble(); // 끊긴 뒤 poll() 이 마지막 진동을 계속 재생하지 않게
    }
    if (m.mode && m.mode !== mode) { mode = m.mode; modeSel.value = mode; }
    if (m.rumble) { rumble = m.rumble; playRumble(); }
  };
  ws.onclose = () => { switchState = '브리지 끊김'; stopRumble(); setTimeout(connectWs, 1000); };
}

let padEvents = 0;
window.addEventListener('gamepadconnected', () => { padEvents++; });

let lastMsg = NEUTRAL;
let lastSent = 0;
function poll(t) {
  const pads = [...(navigator.getGamepads?.() ?? [])].filter(Boolean);
  const gp = pads.find((g) => g.mapping === 'standard') ?? pads[0];
  if ((rumble[0] > 0 || rumble[1] > 0) && t - rumbleAt > 400) playRumble();
  const ti = window.touchInput ??{ buttons: new Set(), l: [0, 0], r: [0, 0] };
  window.updateTouchVisibility?.(Boolean(gp));
  const touchStick = (s) => s[0] !== 0 || s[1] !== 0;
  const touching = ti.buttons.size > 0 || touchStick(ti.l) || touchStick(ti.r);
  if ((gp || touching) && ws?.readyState === WebSocket.OPEN) {
    const b = new Set(gp ? MAP.filter((_, i) => gp.buttons[i]?.pressed) : []);
    ti.buttons.forEach((x) => b.add(x));
    // 스틱은 화면 스틱을 만지는 중이면 그 값, 아니면 패드 값 (Gamepad API 는 아래가 +, Switch 는 위가 +)
    const pick = (touch, ax, ay) => (touchStick(touch) ? touch : gp ? [axis(gp.axes[ax]), -axis(gp.axes[ay])] : [0, 0]);
    const msg = JSON.stringify({ b: withHomeCombo([...b]), l: pick(ti.l, 0, 1), r: pick(ti.r, 2, 3) });
    // 바뀔 때 즉시, 그 외엔 100ms 마다 유지 신호 (서버는 300ms 무입력이면 중립 처리)
    if (msg !== lastMsg || t - lastSent > 100) {
      ws.send(msg);
      lastMsg = msg;
      lastSent = t;
    }
  } else if (lastMsg !== NEUTRAL && ws?.readyState === WebSocket.OPEN) {
    // 손을 뗀 순간 한 번만 중립을 보냄: 입력 없는 기기가 계속 보내면 다른 기기의 입력을 덮어씀
    ws.send(NEUTRAL);
    lastMsg = NEUTRAL;
  }
  // 패드가 안 잡힐 때 원인 구분용: 보안 컨텍스트 / API 존재 / 연결 이벤트 수
  const diag = `보안 ${window.isSecureContext ? 'O' : 'X'} · API ${'getGamepads' in navigator ? 'O' : 'X'} · 이벤트 ${padEvents}`;
  const padText = gp ? gp.id.split('(')[0].trim()
    : document.body.classList.contains('tp-on') ? '화면 컨트롤러' : `없음 (✕ 버튼을 눌러 깨우세요) [${diag}]`;
  const text = `Switch: ${switchState}${mode && mode !== 'pro' ? ` (${MODE_NAMES[mode]})` : ''} · 영상: ${videoState} · 패드: ${padText}`;
  if (statusEl.textContent !== text) statusEl.textContent = text;
  requestAnimationFrame(poll);
}

const sendNeutral = () => {
  if (lastMsg !== NEUTRAL && ws?.readyState === WebSocket.OPEN) { ws.send(NEUTRAL); lastMsg = NEUTRAL; }
};
document.addEventListener('visibilitychange', () => { if (document.hidden) sendNeutral(); });
window.addEventListener('blur', sendNeutral);

startBtn.addEventListener('click', async () => {
  video.muted = false;
  video.play().catch(() => {});
  document.body.classList.add('playing');
  await document.documentElement.requestFullscreen?.().catch(() => {});
  await navigator.wakeLock?.request('screen').catch(() => {});
});

startVideo();
connectWs();
requestAnimationFrame(poll);
