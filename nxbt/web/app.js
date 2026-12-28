const video = document.getElementById('video');
const audio = document.getElementById('audio');
const rumbleFx = document.getElementById('rumbleFx');
const statusEl = document.getElementById('status');
const statsEl = document.getElementById('stats');
const seatBar = document.getElementById('seatBar');
const seatRadios = document.getElementById('seatRadios');
const seatHelpBtn = document.getElementById('seatHelpBtn');
const slotToast = document.getElementById('slotToast');
const startBtn = document.getElementById('start');
const startHint = document.getElementById('startHint');
const turnFollowOpt = document.getElementById('turnFollowOpt');
const fsToggle = document.getElementById('fsToggle');
const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent)
  || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const isAndroid = /Android/i.test(navigator.userAgent);

function readStorage(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}
function writeStorage(key, val) {
  try { localStorage.setItem(key, val); } catch {}
}
function removeStorage(key) {
  try { localStorage.removeItem(key); } catch {}
}
function readInt(key, min, max, fallback) {
  const raw = readStorage(key);
  if (raw === null || raw === '') return fallback;
  const n = Number(raw);
  return Number.isFinite(n) ? Math.max(min, Math.min(max, Math.round(n))) : fallback;
}

// --- 접속 토큰(서버가 TOKEN 을 켰을 때만 필요): 주소의 ?k= 를 한 번 받아 저장하고 /ws·/whep 에 붙임.
// 홈 화면에 추가한 앱은 시작 주소에 ?k= 가 없으므로 저장한 값을 씀. 주소 표시줄에서는 지움 ---
const accessToken = (() => {
  const url = new URL(location.href);
  const k = url.searchParams.get('k');
  if (!k) return readStorage('token') || '';
  writeStorage('token', k);
  url.searchParams.delete('k');
  try { history.replaceState(null, '', url); } catch {}
  return k;
})();
// extra: 토큰 뒤에 붙일 인자 하나('이름=값')
const withToken = (path, extra) => {
  const query = [accessToken && `k=${encodeURIComponent(accessToken)}`, extra].filter(Boolean).join('&');
  return query ? `${path}?${query}` : path;
};
let accessDenied = false; // 토큰이 없거나 틀림: 다시 붙어도 같으므로 재시도하지 않음

// 이 브라우저가 만든 임의의 값(이름 · 주소와 무관): 끊겼다 다시 붙어도 서버가 이 기기에 맞춰 낮춘 화질을 이어 가는 데만 씀
const deviceId = (() => {
  const saved = readStorage('deviceId');
  if (/^[0-9a-f]{16}$/.test(saved ?? '')) return saved;
  const id = Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, '0')).join('');
  writeStorage('deviceId', id);
  return id;
})();

// --- ICE 서버(STUN/TURN): 서버가 ICE_URL 을 정했을 때만 있음. 토큰 검사를 거치는 /ice 에서 받고, 못 받으면 호스트 후보만 ---
let iceServers = null;
async function getIceServers() {
  if (!iceServers) {
    try {
      const res = await fetch(withToken('ice'), { signal: AbortSignal.timeout(5000) });
      if (res.ok) iceServers = await res.json();
    } catch {}
  }
  return iceServers || [];
}
// 브라우저가 거부하는 목록이면 호스트 후보만으로 연결 (예외로 연결 시도가 멈추지 않게)
function newPeer(servers) {
  try { return new RTCPeerConnection({ iceServers: servers }); } catch { return new RTCPeerConnection({ iceServers: [] }); }
}

// --- 영상: mediamtx WHEP (브리지가 /whep 로 프록시) ---
let videoStateKey = 'video_connecting';
let pc = null;
let videoRetryTimer = null;
let avUnsync = readStorage('avUnsync') !== '0';
// 영상 수신 버퍼(jitterBufferTarget): auto = 와이파이 20ms · 이동통신 40ms, 망 종류를 모르면(PC·미지원 브라우저) 20ms.
// 잃은 패킷은 다시 보내 달라고 해서 받으므로 왕복 시간만큼 늦게 옴: 그래서 화면이 기다리는 동안만 auto 는 왕복 시간을 더함 (growJbuf)
const netInfo = navigator.connection;
let jbufPref = ['20', '40'].includes(readStorage('jbuf')) ? readStorage('jbuf') : 'auto';
let videoReceiver = null;
// 늘린 만큼 조작이 늦게 보이므로 120ms 까지. 150ms 로 재 보니 30ms 더 늦고 초당 장수는 LTE 그대로, 나쁜 와이파이 · 먼 회선 +2, 붐비는 LTE +4
const JBUF_MAX_MS = 120;
let jbufNeeds = []; // 최근 검사 6번에서 더할 왕복 시간(ms), 0 = 늘릴 필요 없었음. 가장 큰 값을 써서 바로 늘리고 30초 남짓 지나 줄임
const jbufBase = () => (netInfo?.type === 'cellular' ? 40 : 20);
function jbufMs() {
  return jbufPref === 'auto' ? Math.min(JBUF_MAX_MS, jbufBase() + Math.max(0, ...jbufNeeds)) : Number(jbufPref);
}
// 재연결 없이 수신기 목표값만 바꿈 (망 전환 · 설정 변경 · 새 트랙 수신 시)
function applyJbuf() {
  const r = videoReceiver;
  try {
    if (r && 'jitterBufferTarget' in r) r.jitterBufferTarget = jbufMs(); // ms
    else if (r && 'playoutDelayHint' in r) r.playoutDelayHint = jbufMs() / 1000; // 초
  } catch {}
  renderStats();
}
netInfo?.addEventListener?.('change', applyJbuf);
let videoOff = readStorage('videoOff') === '1'; // 컨트롤러 전용: 영상·소리를 받지 않음 (화면은 TV·PC 로 볼 때)

// 원격 answer SDP 의 audio m-line msid(stream id)를 video 와 다른 값으로 분리해 브라우저 A/V 립싱크 대기를 해제
function unsyncAudioMsid(sdp) {
  if (typeof sdp !== 'string' || !sdp.includes('m=audio')) return sdp;
  const eol = sdp.includes('\r\n') ? '\r\n' : '\n';
  const trailing = sdp.endsWith('\r\n') || sdp.endsWith('\n');
  const lines = sdp.split(/\r?\n/);
  if (trailing) lines.pop();

  const videoSids = new Set();
  let curKind = '';
  for (const line of lines) {
    if (line.startsWith('m=')) {
      curKind = line.slice(2).split(/\s/, 1)[0];
      continue;
    }
    if (curKind !== 'video') continue;
    const m = line.match(/^a=msid:(\S+)/)
      || line.match(/^a=ssrc:\S+\s+msid:(\S+)/)
      || line.match(/^a=ssrc:\S+\s+mslabel:(\S+)/);
    if (m) videoSids.add(m[1]);
  }

  let audioSid = 'av-unsync-audio';
  for (let n = 1; videoSids.has(audioSid); n++) audioSid = `av-unsync-audio-${n}`;

  const sections = [];
  let sec = { kind: '', rejected: false, lines: [] };
  for (const line of lines) {
    if (line.startsWith('m=')) {
      sections.push(sec);
      const parts = line.slice(2).split(/\s+/);
      sec = { kind: parts[0], rejected: parts[1] === '0', lines: [line] };
    } else {
      sec.lines.push(line);
    }
  }
  sections.push(sec);

  let changed = false;
  for (const s of sections) {
    if (s.kind !== 'audio' || s.rejected) continue;
    let hasMsid = false;
    let trackId = '';
    for (let i = 1; i < s.lines.length; i++) {
      const line = s.lines[i];
      let m = line.match(/^a=msid:(\S+)(\s+.*)?$/);
      if (m) {
        hasMsid = true;
        s.lines[i] = `a=msid:${audioSid}${m[2] ?? ''}`;
        changed = true;
        continue;
      }
      m = line.match(/^(a=ssrc:\S+\s+msid:)(\S+)(\s+.*)?$/);
      if (m) {
        if (!trackId && m[3]) trackId = m[3].trim().split(/\s/, 1)[0];
        s.lines[i] = `${m[1]}${audioSid}${m[3] ?? ''}`;
        changed = true;
        continue;
      }
      m = line.match(/^(a=ssrc:\S+\s+mslabel:)(\S+)(\s*)$/);
      if (m) {
        s.lines[i] = `${m[1]}${audioSid}${m[3]}`;
        changed = true;
        continue;
      }
      if (!trackId) {
        m = line.match(/^a=ssrc:\S+\s+label:(\S+)/);
        if (m) trackId = m[1];
      }
    }
    if (!hasMsid) {
      s.lines.push(`a=msid:${audioSid} ${trackId || 'av-unsync-audio-track'}`);
      changed = true;
    }
  }

  // 세션 레벨 a=msid-semantic: WMS 가 특정 stream id 목록이면 새 audioSid 도 함께 허용
  if (changed && sections.length > 0) {
    const sess = sections[0].lines;
    for (let i = 0; i < sess.length; i++) {
      const m = sess[i].match(/^(a=msid-semantic:\s*WMS)\s+(.+)$/);
      if (!m) continue;
      const tokens = m[2].trim().split(/\s+/);
      if (!tokens.includes('*') && !tokens.includes(audioSid)) {
        sess[i] = `${m[1]} ${tokens.join(' ')} ${audioSid}`;
      }
    }
  }

  const out = sections.flatMap((s) => s.lines).join(eol);
  return trailing ? out + eol : out;
}

function restartVideo(delayMs = 0) {
  clearTimeout(videoRetryTimer);
  videoRetryTimer = null;
  jbufNeeds = []; // 망이 바뀌었을 수 있으니 새로 잼
  if (pc) {
    const old = pc;
    pc = null;
    old.close();
    old.prev?.close(); // 화질 전환 도중이었으면 보여 주던 예전 연결도
  }
  videoStateKey = 'video_reconnecting';
  if (delayMs > 0) {
    videoRetryTimer = setTimeout(() => {
      videoRetryTimer = null;
      startVideo();
    }, delayMs);
  } else {
    startVideo();
  }
}

// 화질만 바뀜(인코더가 모든 화질을 함께 내보내는 중): 지금 영상을 보여 주면서 새 화질을 연결하고,
// 새 영상의 첫 화면이 준비된 뒤 바꿔 화면이 멈추거나 검게 되지 않게 함
function switchVideo() {
  const live = pc?.prev ?? pc; // 전환 도중에 또 바뀌면: 연결하던 것은 버리고 보여 주던 것에서 다시
  if (live?.connectionState !== 'connected' || !live.stream || videoOff) {
    if (pc?.prev) restartVideo(0); else pc?.retry(); // 보여 주던 연결도 끊겼으면 처음부터
    return;
  }
  // 이미 멈춘 화면이면 지킬 것이 없음: 예전 연결부터 끊어, 좁은 회선을 새 화질에 내줌
  if (stalls) { restartVideo(0); return; }
  if (live !== pc) pc.close();
  startVideo(live);
}

// 트랙의 첫 화면이 디코딩되면 부름 (화면에 붙이지 않은 <video> 로 확인, 5초 안에 안 되면 그냥 진행)
function whenPicture(track, done) {
  const probe = document.createElement('video');
  probe.muted = true;
  probe.playsInline = true;
  probe.srcObject = new MediaStream([track]);
  let called = false;
  const finish = () => {
    if (called) return;
    called = true;
    clearTimeout(timer);
    done();
    probe.srcObject = null;
  };
  const timer = setTimeout(finish, 5000);
  probe.addEventListener('loadeddata', finish);
  probe.play().catch(() => {});
}

// prev: 새 영상이 준비될 때까지 계속 보여 줄 지금 연결 (화질 전환). 없으면 처음부터 연결
async function startVideo(prev = null) {
  clearTimeout(videoRetryTimer);
  videoRetryTimer = null;
  if (accessDenied) { videoStateKey = 'video_denied'; return; }
  // 영상을 여는 길은 여기 하나: 재연결 감시·복귀 처리가 불러도 꺼 둔 동안에는 연결하지 않음
  if (videoOff) { videoStateKey = 'video_off'; return; }
  // 목록을 기다리는 동안 다른 시도가 끼어들지 못하게 자리를 먼저 잡음 (pc 가 바뀌면 이 시도는 버림)
  const turn = { close() {}, retry() {}, prev };
  pc = turn;
  const servers = await getIceServers();
  if (pc !== turn) return;
  const me = newPeer(servers);
  pc = me;
  me.prev = prev;
  const unsync = me.unsync = prev ? prev.unsync : avUnsync;
  const stream = me.stream = prev ? prev.stream : new MediaStream();
  let audioStream = me.audioStream = prev ? prev.audioStream : null;
  const fresh = []; // 화질 전환: 새 트랙을 모아 두었다가 첫 화면이 준비되면 한꺼번에 바꿈
  // 빈 MediaStream 을 load 전에 srcObject 에 미리 할당하면 Chromium 에서 <audio> readyState=0 이 풀리지 않아
  // 문서 load 이벤트(탭 로딩 스피너)가 영구 지연되므로 첫 트랙 수신 시점에 srcObject 를 연결
  if (!prev && video.srcObject) video.srcObject = null;
  if (!prev && audio) {
    if (audio.srcObject) audio.srcObject = null;
    audio.muted = video.muted;
    audio.volume = video.volume;
  }
  const attach = (track) => {
    if (unsync && audio && track.kind === 'audio') {
      if (!audioStream) {
        audioStream = me.audioStream = new MediaStream([track]);
        audio.srcObject = audioStream;
      } else {
        audioStream.addTrack(track);
      }
      if (document.body.classList.contains('playing')) audio.play().catch(() => {});
    } else {
      stream.addTrack(track);
      if (video.srcObject !== stream) {
        video.srcObject = stream;
        if (document.body.classList.contains('playing')) video.play().catch(() => {});
      }
    }
  };
  const swap = () => {
    if (pc !== me || !me.prev) return;
    if (me.connectionState !== 'connected') { me.retry(); return; } // 첫 화면을 못 받고 시간만 지남: 예전 영상 유지
    // 같은 MediaStream 에 새 트랙을 넣고 예전 트랙을 빼면 <video> 가 다시 시작하지 않고 이어서 그림
    const olds = stream.getTracks();
    // 따로 재생하는 소리(<audio>)는 새 스트림으로 바꿈: 화면과 무관하고, 트랙만 바꾸면 소리가 안 이어지는 브라우저가 있음
    if (fresh.some((track) => track.kind === 'audio')) audioStream = null;
    fresh.forEach(attach);
    for (const old of olds) stream.removeTrack(old);
    me.prev = null;
    prev.close();
    videoReceiver = me.videoReceiver;
    applyJbuf();
    videoStateKey = `video_${me.connectionState}`;
  };
  me.addTransceiver('video', { direction: 'recvonly' });
  me.addTransceiver('audio', { direction: 'recvonly' });
  me.ontrack = (e) => {
    if (pc !== me) return;
    if (e.track.kind === 'video') {
      me.videoReceiver = e.receiver;
      if (!me.prev) { videoReceiver = e.receiver; applyJbuf(); } // 화질 전환 중에는 바꾸는 순간에 (그때까지는 보여 주는 쪽이 대상)
    } else {
      if ('jitterBufferTarget' in e.receiver) e.receiver.jitterBufferTarget = 0; // 지연 최소화 (지원 브라우저만)
      if ('playoutDelayHint' in e.receiver) e.receiver.playoutDelayHint = 0; // Chromium 계열 재생 버퍼 최소화
    }
    if (!me.prev) { attach(e.track); return; }
    fresh.push(e.track);
    if (e.track.kind === 'video') whenPicture(e.track, swap);
  };
  const retry = () => {
    if (pc !== me) return;
    if (me.prev?.connectionState !== 'connected') { restartVideo(2000); return; }
    // 새 화질 연결 실패: 보여 주던 영상은 그대로 두고 조금 뒤 다시 시도
    pc = me.prev;
    me.close();
    videoRetryTimer = setTimeout(switchVideo, 2000);
  };
  me.retry = retry;
  me.onconnectionstatechange = () => {
    const s = me.connectionState;
    if (!me.prev) videoStateKey = s === 'new' ? 'video_connecting' : `video_${s}`;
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
    if (pc !== me) return;
    // 응답 없는 요청이 재연결을 영영 붙잡지 않도록 10초 제한
    me.q = qualityNow; // null: 첫 상태를 아직 못 받아 서버가 고른 화질로 엶
    const res = await fetch(withToken('whep', me.q && `q=${me.q}`), { method: 'POST', headers: { 'Content-Type': 'application/sdp' }, body: me.localDescription.sdp, signal: AbortSignal.timeout(10000) });
    if (res.status === 401) { accessDenied = true; restartVideo(0); return; }
    if (!res.ok) throw new Error(`whep ${res.status}`);
    const rawSdp = await res.text();
    if (pc !== me) return;
    await me.setRemoteDescription({ type: 'answer', sdp: unsync ? unsyncAudioMsid(rawSdp) : rawSdp });
  } catch (err) {
    if (pc !== me) return;
    console.warn(err);
    retry();
  }
}

// 시스템 대화상자·탭 전환 등으로 <video>/<audio> 가 일시정지되면 다시 재생
video.addEventListener('pause', () => { if (document.body.classList.contains('playing')) video.play().catch(() => {}); });
video.addEventListener('volumechange', () => {
  if (!audio) return;
  audio.muted = video.muted;
  audio.volume = video.volume;
});
audio?.addEventListener('pause', () => {
  if (document.body.classList.contains('playing') && audio.srcObject) audio.play().catch(() => {});
});
// 연결은 살아 있는데 화면이 3초 넘게 멈추면 영상만 다시 연결.
// 크롬 · 사파리는 새 그림이 안 와도 currentTime 이 흐르므로 받은 장수를 봄 (세지 않는 브라우저는 0 → currentTime)
const pictures = () => video.getVideoPlaybackQuality?.().totalVideoFrames || video.currentTime;
// 멈춘 동안 영상 패킷이 왔는지. 안 왔으면 회선이 잠깐 끊긴 것: 돌아오면 그대로 이어지는데(더 길면 연결 상태가 바뀜) 다시 연결하면 오히려 늦어짐
async function packetsCame(cur) {
  let n = 0;
  (await cur.getStats().catch(() => null))?.forEach((r) => { if (r.type === 'inbound-rtp' && (r.kind ?? r.mediaType) === 'video') n = r.packetsReceived ?? 0; });
  const came = n !== lastPackets;
  lastPackets = n;
  return came;
}
let lastPictures = -1, lastPackets = 0, stalls = 0, waits = 0;
setInterval(async () => {
  if (document.hidden) { stalls = waits = 0; return; }
  if (pc?.connectionState !== 'connected') {
    stalls = 0;
    // 재생 중인데 연결 시도가 15초 넘게 끝나지 않으면(응답 없음 · ICE 정체 · 예외로 pc 없음) 처음부터 다시
    waits = document.body.classList.contains('playing') ? waits + 1 : 0;
    if (waits >= 15) { waits = 0; restartVideo(0); }
    return;
  }
  waits = 0;
  const cur = pc, now = pictures();
  const frozen = now === lastPictures && (!now || await packetsCame(cur)); // 첫 그림도 못 받았으면 패킷과 상관없이 셈
  if (pc !== cur) return;
  stalls = frozen ? stalls + 1 : 0;
  lastPictures = now;
  if (stalls === 1) {
    video.play().catch(() => {});
    if (audio?.srcObject) audio.play().catch(() => {});
  }
  if (stalls >= 3) {
    stalls = 0;
    if (pc.prev) restartVideo(0); // 화질 전환 중에 예전 화면이 멈춤: 돌아갈 곳이 없으니 새 화질로 처음부터
    else checkNet(true).finally(pc.retry);
  }
}, 1000);

// --- 설정 패널 · 멀티 자리 · 컨트롤러 변경 · 다시 페어링 ---
const settingsBtn = document.getElementById('settingsBtn');
const settingsDlg = document.getElementById('settingsDlg');
const settingsClose = document.getElementById('settingsClose');
const padCol = document.getElementById('padCol');
const seatLines = document.getElementById('seatLines');
const slotTypes = document.getElementById('slotTypes');
const seatsSum = document.getElementById('seatsSum');
const slotSourcesEl = document.getElementById('slotSources');
const settingsSeatHelpBtn = document.getElementById('settingsSeatHelpBtn');
const slotCardsEl = document.getElementById('slotCards');
const seatDlg = document.getElementById('seatDlg');
const seatPickGrid = document.getElementById('seatPickGrid');
const seatDlgHelpBtn = document.getElementById('seatDlgHelpBtn');
const seatHelpDlg = document.getElementById('seatHelpDlg');
const seatHelpClose = document.getElementById('seatHelpClose');
const padTabList = document.getElementById('padTabList');
const padTabs = padTabList ? [...padTabList.querySelectorAll('[role="tab"]')] : [];
const padPanels = seatHelpDlg ? [...seatHelpDlg.querySelectorAll('[role="tabpanel"]')] : [];
const singleModeField = document.getElementById('singleModeField');
const modeSel = document.getElementById('mode');
const pairBtn = document.getElementById('pairBtn');
const reconnectBtn = document.getElementById('reconnectBtn');
const kickedHint = document.getElementById('kickedHint');
const numberHint = document.getElementById('numberHint');
const swapAbOpt = document.getElementById('swapAbOpt');
const deadzoneOpt = document.getElementById('deadzoneOpt');
const deadzoneVal = document.getElementById('deadzoneVal');
const deadzoneSum = document.getElementById('deadzoneSum');
const deadzoneDlg = document.getElementById('deadzoneDlg');
const motionOpt = document.getElementById('motionOpt');
const motionHint = document.getElementById('motionHint');
const motionIosNote = document.getElementById('motionIosNote');
const motionStatus = document.getElementById('motionStatus');
const motionZeroBtn = document.getElementById('motionZeroBtn');
const motionHelpBtn = document.getElementById('motionHelpBtn');
const motionHelpDlg = document.getElementById('motionHelpDlg');
const motionHelpClose = document.getElementById('motionHelpClose');
const qualitySel = document.getElementById('qualitySel');
const lowlatOpt = document.getElementById('lowlatOpt');
const autoqOpt = document.getElementById('autoqOpt');
const autoqHint = document.getElementById('autoqHint');
const avUnsyncOpt = document.getElementById('avUnsyncOpt');
const videoOffOpt = document.getElementById('videoOffOpt');
const autoFullscreenOpt = document.getElementById('autoFullscreenOpt');
const statsOpt = document.getElementById('statsOpt');

// 네이티브 <input type="checkbox" switch> 미지원 브라우저(Chromium/Firefox)용 role="switch" + CSS 폴백
if (!('switch' in HTMLInputElement.prototype)) {
  const switches = document.querySelectorAll('input[type="checkbox"][switch]');
  if (switches.length > 0) {
    document.documentElement.classList.add('no-switch');
    for (const el of switches) el.setAttribute('role', 'switch');
  }
}
const rumbleVisOpt = document.getElementById('rumbleVisOpt');
const langSel = document.getElementById('langSel');
const modeDlg = document.getElementById('modeDlg');
const modeTitle = document.getElementById('modeTitle');
const modeMsg = document.getElementById('modeMsg');
const modeOk = document.getElementById('modeOk');

settingsBtn.addEventListener('click', () => {
  window.resetKeyboardInput?.();
  window.resetTouchInput?.();
  langSel.value = i18n.getLang();
  if (quality) qualitySel.value = quality;
  syncAutoqUi();
  if (lowlat && lowlatOpt) lowlatOpt.checked = lowlat === 'on';
  if (avUnsyncOpt) avUnsyncOpt.checked = !avUnsync;
  syncFullscreenUi();
  syncMotionUi();
  syncRumbleVisOpt();
  renderSlotsPanel(true);
  syncSettingsSums();
  if (!mlCol.hidden) mlSend({ ml: 'list' }); // 첫 화면의 "PIN 대기"
  settingsDlg.showModal();
});
settingsClose.addEventListener('click', () => settingsDlg.close());
// 설정 홈 ↔ 묶음별 화면 ↔ 하위 화면(data-up). 한 번에 한 화면만 보여 스크롤 거리와 잘못 건드릴 일을 줄임
const settingsTitle = document.getElementById('settingsTitle');
const settingsBack = document.getElementById('settingsBack');
function showSettingsPage(id) {
  const from = settingsDlg.querySelector('.page.on')?.id;
  for (const p of settingsDlg.querySelectorAll('.page')) p.classList.toggle('on', p.id === id);
  // 제목도 data-i18n 으로 두어 묶음 화면에서 언어를 바꿔도 따라 바뀜
  settingsTitle.dataset.i18n = id ? settingsDlg.querySelector('.page.on > legend').dataset.i18n : 'settings';
  settingsTitle.textContent = i18n.t(settingsTitle.dataset.i18n);
  settingsDlg.scrollTop = 0;
  syncSettingsSums();
  syncPageWatchers(!id ? 0 : document.getElementById(id).dataset.up ? 2 : 1);
  if (id === 'pageShare' && !mlCol.hidden) { mlMsg.textContent = ''; mlSend({ ml: 'list' }); }
  if (id === 'pageRemap' || from === 'pageRemap') renderRemap(); // 들어올 때 새로 그리고, 나갈 때 잡는 중이면 취소
  if (!settingsDlg.open) return;
  const opener = settingsDlg.querySelector(`[data-page="${from}"]`); // 돌아온 화면에 보이면 그 화면을 연 줄
  (opener?.offsetParent ? opener : id ? settingsBack : settingsClose).focus();
}
const settingsUp = () => showSettingsPage(settingsDlg.querySelector('.page.on')?.dataset.up ?? '');
// Chromium 은 화면을 누르지 않고 이어 누른 Esc · 안드로이드 뒤로를 cancel 로 두 번은 못 막게 함(창이 통째로 닫힘): 들어간 단계마다 CloseWatcher 를 둠
const pageWatchers = [];
function syncPageWatchers(depth) {
  while (pageWatchers.length > depth) pageWatchers.pop().destroy();
  while (window.CloseWatcher && pageWatchers.length < depth) {
    const w = new CloseWatcher();
    w.onclose = settingsUp;
    pageWatchers.push(w);
  }
}
settingsDlg.addEventListener('click', (e) => {
  const row = e.target.closest('[data-page]');
  if (row) showSettingsPage(row.dataset.page);
});
settingsBack.addEventListener('click', settingsUp);
// 하위 화면으로 가는 줄 오른쪽에 그 화면의 대표 스위치가 켜졌는지 보임
function syncSettingsSums() {
  for (const el of settingsDlg.querySelectorAll('[data-sum]')) el.textContent = t(document.getElementById(el.dataset.sum).checked ? 'valOn' : 'valOff');
}
// 묶음 이름은 설치에 있는 것만 담음: 여는 줄 · 화면 제목이 같은 이름을 씀
function setPageName(id, key) {
  const page = document.getElementById(id);
  for (const el of [settingsDlg.querySelector(`[data-page="${id}"] > span`), page.querySelector('legend')]) setI18n(el, key);
  if (page.classList.contains('on')) setI18n(settingsTitle, key);
}
settingsDlg.addEventListener('change', syncSettingsSums);
// Esc · 안드로이드 뒤로 · 바깥 탭도 한 단계만 (하위 대화상자와 같게)
settingsDlg.addEventListener('cancel', (e) => {
  if (settingsDlg.querySelector('.page.on')) { e.preventDefault(); settingsUp(); }
});
settingsDlg.addEventListener('close', () => showSettingsPage(''));
// 창 아래쪽의 접힌 칸을 펴면 내용이 안 보이는 곳에 생기므로 그 칸을 끌어올림 (toggle 은 버블하지 않음)
settingsDlg.addEventListener('toggle', (e) => { if (e.target.matches('details[open]')) e.target.scrollIntoView({ block: 'nearest' }); }, true);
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
    dlg.addEventListener('pointerup', (e) => { // 다른 브라우저처럼 cancel 부터: 설정 창은 한 단계만 돌아감
      if (downOutside && outside(e, dlg) && dlg.dispatchEvent(new Event('cancel', { cancelable: true }))) dlg.close();
    });
  }
}

let ws;
let switchState = 'unknown';
let mode = null;
let quality = null;
let qualityNow = null; // 이 기기가 지금 볼 프리셋: 자동 조절로 내려가 있으면 quality 와 다름
let autoq = null;
let lowlat = null;
let slotsInfo = []; // [{ state, mode, users, pairing, claimed }, ...]
let youId = null;
let role = 'admin'; // 서버가 알려 줌: 'admin' | 'watch'(관전 링크) | 'seat'(자리 링크, ownSeat 에만 입력). 검사는 서버가 함
let ownSeat = 0;
let pendingAction = null;
const modeLabel = (m) => t(`mode_${m}`);
const modeKeys = (m) => t(m === 'pro' ? 'keysPro' : 'keysJoycon');
const isMultiSlot = () => slotsInfo.length >= 2;
const slotCount = () => Math.max(1, slotsInfo.length);
const slotName = (sid) => t('slotLabel', { n: sid + 1 });

// 개발·UI 확인 전용: URL ?demoSlots=3 등으로 서버 보고의 slots 를 가짜 데이터로 덮어써 UI 만 확인 (입력 전송은 그대로)
const demoSlotsCount = (() => {
  const raw = new URLSearchParams(location.search).get('demoSlots');
  if (raw === null || raw === '') return 0;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 2 && n <= 4 ? n : 0;
})();
if (demoSlotsCount > 0) {
  console.warn(`[dev] demoSlots=${demoSlotsCount} 활성: 서버 slots 보고를 가짜 데이터로 덮어씁니다 (입력 전송은 그대로).`);
}
function makeDemoSlots(count) {
  const base = [
    { state: 'connected', mode: 'pro', users: 1, pairing: false, claimed: { claimers: 0, you: false } },
    { state: 'connecting', mode: 'joycon_l', users: 0, pairing: true, claimed: { claimers: 1, you: false } },
    { state: 'disconnected', mode: 'joycon_r', users: 0, pairing: false, claimed: { claimers: 0, you: false } },
    { state: 'connected', mode: 'pro', users: 0, pairing: false, claimed: { claimers: 0, you: false } },
  ];
  return base.slice(0, count).map((s) => ({ ...s, claimed: { ...s.claimed } }));
}

function slotStateKind(info) {
  if (!info) return 'disconnected';
  if (info.state === 'connected') return 'connected';
  if (info.fail) return 'disconnected'; // 이유를 아는 동안은 재시도로 상태가 오가도 그대로
  if (info.pairing || ['connecting', 'initializing', 'reconnecting'].includes(info.state)) return 'waiting';
  return 'disconnected';
}
// 연결 안 된 이유(서버가 알려 줌). 다시 페어링은 관리자만 할 수 있어 링크로 들어온 사람에게는 이유만 보임
const failText = (fail) => t(fail.why === 'refused' && role === 'admin' ? 'fail_refusedAdmin' : `fail_${fail.why}`, fail);
const slotStateText = (info) => {
  if (info?.fail) return failText(info.fail);
  const kind = slotStateKind(info);
  return t(`slotState_${kind === 'waiting' && !info.pairing ? 'connecting' : kind}`); // 등록된 자리가 다시 이어질 차례를 기다리거나 스위치를 부르는 동안은 페어링 대기가 아님
};
// 스위치가 이 자리에 준 번호. 우리 자리 번호와 같거나 아직 모르거나, 자리가 하나라 번호를 쓰지 않으면 0
const gameNumber = (i) => (!isMultiSlot() || slotsInfo[i]?.player === i + 1 ? 0 : slotsInfo[i]?.player ?? 0);
// 설정 → 이 이름: 깨우기 등록 · 다시 페어링이 있는 화면
const seatsPageName = () => t(isMultiSlot() ? 'secSeats' : 'secSwitch');

function otherClaimersCount(info) {
  if (!info) return 0;
  if (info.claimed && typeof info.claimed === 'object') {
    const total = Number(info.claimed.claimers) || 0;
    return Math.max(0, total - (info.claimed.you ? 1 : 0));
  }
  if (typeof info.claimers === 'number') {
    return Math.max(0, info.claimers - (info.claimed === true ? 1 : 0));
  }
  return 0;
}

// 입력 소스별 자리 매핑: 화면 컨트롤러+키보드 묶음('kbd_touch') 및 게임패드(id#index)
// 우선순위: 소스별 명시 선택('slot:<키>') > 기기 기본 자리('seat:default') > 0 (범위 벗어나면 0)
const SEAT_DEFAULT_KEY = 'seat:default';
const KBD_TOUCH_KEY = 'kbd_touch';
const sourceSlots = new Map();
// 자동 자리: 직접 고르지 않은 패드는 붙는 순서대로 빈 자리를 받고 기억함(auto:<패드>). 직접 고른 자리(slot:<패드>)가 먼저
const autoSlots = new Map();
const TURN_FOLLOW_KEY = 'turnFollow';
// 차례 따라가기: 이만큼 쉰 패드만, 다른 자리가 울리기 시작하고 이만큼 지켜본 뒤에, 이 시간 안에 울린 자리가 하나뿐일 때 넘어감
const TURN_IDLE_MS = 1000, TURN_CONFIRM_MS = 150, TURN_QUIET_MS = 500;
// 실기 기록에서 차례 알림은 약함(인생게임 0.1, 게임전집51 0.06). 그보다 세면 이만큼 떨려야 차례로 봄(짧고 센 것은 연출). 0.02 는 앞 진동의 꼬리
const TURN_FEEL = 0.03, TURN_WEAK = 0.12, TURN_STRONG_MS = 200;
const TURN_REPLY_MS = 2000; // 조작한 자리가 이 안에 울리기 시작하면 차례가 아니라 그 조작에 대한 반응
const TURN_JOIN_MS = 5000; // 스위치는 붙은 자리를 등록하며 한 번 떪(세게 0.1초 안팎, 서버가 바쁘면 더 길게 보임): 붙은 뒤 이 동안의 진동은 차례로 치지 않음
const SEAT_FORGET_MS = 600000; // 패드가 모두 빠지고 이만큼 지나면 눌러서 배운 자리를 잊음
let turnFollowPref = readStorage(TURN_FOLLOW_KEY); // '1' | '0' | null(고른 적 없음: 패드 여럿이 자리를 나눠 맡으면 켬)
let hadTwoPads = false; // 이번에 연 뒤 패드가 둘 이상 붙어 있은 적이 있음: 하나가 빠져도 계속 켜 두고, 다음 날 하나만 붙이면 켜지 않음
let pressedAt = -Infinity; // 실제로 누른 때만 (seatUsedAt 은 자리를 고를 때도 바뀜)
const seatUsedAt = new Map(); // 자리 → 이 기기가 마지막으로 조작하거나 고른 때
const seatJoinedAt = new Map(); // 자리 → 스위치에 붙은 것을 안 때(페이지를 열 때 이미 붙어 있던 자리는 없음)
const turnRumbles = new Map(); // 자리 → 이어진 진동 { since, last, at, on, sum, max }
let turnSeat = null; // 차례 따라가기로 잠시 옮긴 자리 { key, seat }: 직접 고르거나 기능을 끄면 원래 자리로
let lastActiveSource = null;
let seatPromptDone = false;
let lastSentSeatJson = null;
const gpComboState = new Map();
// 게임패드 id 문자열로 패드 종류 판별 (대소문자 무시): 'xbox' | 'playstation' | 'nintendo' | 'generic'
function detectPadKind(id) {
  const s = String(id ?? '').toLowerCase();
  if (s.includes('xbox') || s.includes('xinput') || s.includes('045e')) return 'xbox';
  if (s.includes('dualsense') || s.includes('dualshock') || s.includes('054c')) return 'playstation';
  if (s.includes('pro controller') || s.includes('057e')) return 'nintendo';
  if (s.includes('wireless controller')) return 'playstation';
  return 'generic';
}
const padKindLabel = (kind) => t(`padKind_${kind}`);
const getPads = () => [...(navigator.getGamepads?.() ?? [])].filter(Boolean);
const primaryPad = (pads = getPads()) => pads.find((g) => g.mapping === 'standard') ?? pads[0] ?? null;
const gpKey = (gp) => `${gp.id}#${gp.index}`;
const gpShortName = (gp) => padKindLabel(detectPadKind(gp?.id));
function gpDisplayName(gp, pads) {
  const base = gpShortName(gp);
  const dup = pads.filter((g) => gpShortName(g) === base).length > 1;
  return dup ? `${base} #${gp.index + 1}` : base;
}

// 소스의 이름. 그사이 빠진 패드도 키(id#index)로 알 수 있음
function sourceName(key, pads = getPads()) {
  if (key === KBD_TOUCH_KEY) return t('sourceKbdTouch');
  const at = key.lastIndexOf('#');
  return gpDisplayName({ id: key.slice(0, at), index: Number(key.slice(at + 1)) }, pads);
}

function readDeviceDefaultSeatRaw() {
  const raw = readStorage(SEAT_DEFAULT_KEY);
  if (raw === null || raw === '') return null;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 0 ? n : null;
}

function getDeviceDefaultSeat() {
  const n = readDeviceDefaultSeatRaw();
  if (n === null) return null;
  return n < slotCount() ? n : 0;
}

function hasExplicitSourceSlot(key) {
  if (sourceSlots.has(key)) return true;
  const raw = readStorage(`slot:${key}`);
  if (raw === null || raw === '') return false;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 0;
}

function hasSavedSeatChoice() {
  if (readDeviceDefaultSeatRaw() !== null) return true;
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (!k || !/^(slot|auto):/.test(k)) continue;
      const raw = localStorage.getItem(k);
      if (raw === null || raw === '') continue;
      const n = Number(raw);
      if (Number.isInteger(n) && n >= 0) return true;
    }
  } catch {}
  return false;
}

function getSourceSlot(key) {
  if (role === 'seat') return ownSeat;
  const count = slotCount();
  if (count <= 1) return 0;
  if (turnSeat?.key === key && turnSeat.seat < count) return turnSeat.seat;
  if (sourceSlots.has(key)) {
    const v = sourceSlots.get(key);
    return Number.isInteger(v) && v >= 0 && v < count ? v : 0;
  }
  const raw = readStorage(`slot:${key}`);
  if (raw !== null && raw !== '') {
    const n = Number(raw);
    if (Number.isInteger(n) && n >= 0) {
      if (n < count) {
        sourceSlots.set(key, n);
        return n;
      }
      return 0;
    }
  }
  if (key !== KBD_TOUCH_KEY && role === 'admin') return autoSeat(key, count);
  const def = getDeviceDefaultSeat();
  return def !== null ? def : 0;
}

// 이 기기 기본 자리(첫 패드) → 이 기기의 다른 패드도 다른 기기도 안 맡은 가장 앞 자리 → 맡은 패드가 다른 자리에 가 있어 비어 있는 자리 → 다 찼으면 같이 씀. 단계마다 스위치에 붙어 있는 자리부터
// mine 이 기기의 다른 패드가 맡은 자리, busy 그중 지금 앉아 있는 자리, touch 터치 · 키보드가 맡아 앉은 자리(다른 빈 자리가 없을 때만 같이 씀), up 자리마다 스위치에 붙어 있는지
function pickAutoSeat(count, mine, others, prefer, busy = mine, touch = null, up = []) {
  if (prefer !== null && prefer < count && !mine.has(prefer)) return prefer;
  const all = [...Array(count).keys()].sort((a, b) => up[b] - up[a] || a - b), free = all.filter((i) => !mine.has(i)), idle = all.filter((i) => !busy.has(i) && !others[i]);
  return free.find((i) => !others[i]) ?? idle.find((i) => i !== touch) ?? idle[0] ?? free[0] ?? (prefer !== null && prefer < count ? prefer : 0);
}
console.assert(pickAutoSeat(3, new Set(), [0, 0, 0], null) === 0 && pickAutoSeat(3, new Set([0]), [0, 0, 0], null) === 1, 'pickAutoSeat order');
console.assert(pickAutoSeat(3, new Set(), [1, 0, 0], null) === 1 && pickAutoSeat(2, new Set(), [1, 1], null) === 0, 'pickAutoSeat others');
console.assert(pickAutoSeat(3, new Set(), [0, 0, 0], 2) === 2 && pickAutoSeat(3, new Set([2]), [0, 0, 0], 2) === 0, 'pickAutoSeat default');
console.assert(pickAutoSeat(2, new Set([0, 1]), [0, 0], null) === 0, 'pickAutoSeat full');
console.assert(pickAutoSeat(4, new Set([0, 1, 2, 3]), [0, 0, 0, 0], null, new Set([0, 3])) === 1 && pickAutoSeat(5, new Set([0, 1, 2, 3]), [0, 0, 1, 0, 1], null, new Set([0, 1])) === 3, 'pickAutoSeat idle');
console.assert(pickAutoSeat(4, new Set([1]), [0, 0, 1, 0], null, undefined, null, [false, true, true, true]) === 3 && pickAutoSeat(2, new Set([1]), [0, 0], null, undefined, null, [false, true]) === 0, 'pickAutoSeat connected');

function explicitSlot(key) {
  if (sourceSlots.has(key)) return sourceSlots.get(key);
  const raw = readStorage(`slot:${key}`);
  const n = raw ? Number(raw) : NaN;
  return Number.isInteger(n) && n >= 0 ? n : null;
}

function storedAutoSeat(key) {
  if (autoSlots.has(key)) return autoSlots.get(key);
  const raw = readStorage(`auto:${key}`);
  const n = raw ? Number(raw) : NaN;
  return Number.isInteger(n) && n >= 0 ? n : null;
}

// 지금 붙어 있는 다른 패드들의 자리. settled: 이번에 이미 자리가 정해진 패드만(직접 고른 것 · autoSlots), 아니면 기억한 자동 자리도
function otherPadSeats(key, count, settled) {
  const seats = new Set();
  for (const g of getPads()) {
    const k = gpKey(g);
    if (k === key) continue;
    const s = explicitSlot(k) ?? (settled ? autoSlots.get(k) : storedAutoSeat(k)) ?? count;
    if (s < count) seats.add(s); // 없어진 자리를 기억하는 패드는 곧 다른 자리를 받음(returnToOwnSeats)
  }
  return seats;
}

function freshAutoSeat(key, count) {
  const busy = otherPadSeats(key, count, false), touch = ownSeatList(KBD_TOUCH_KEY); // 터치 · 키보드가 자리 정하기 창에서 맡은 자리도 비켜 감
  const mine = new Set([...busy, ...touch, ...otherPads(key).flatMap(ownSeats)]);
  return pickAutoSeat(count, mine, slotsInfo.map(otherClaimersCount), readDeviceDefaultSeatRaw(), busy, touch.length > 0 ? getSourceSlot(KBD_TOUCH_KEY) : null, slotsInfo.map((s) => s.state === 'connected'));
}

// autoSlots 는 지금 쓰는 자리, 저장소(auto:<패드>)는 기억한 자리. 기억한 자리를 이미 다른 패드나 다른 기기가 쓰거나 자리가 줄어 없으면 새로 받음
function autoSeat(key, count) {
  if (autoSlots.has(key)) return autoSlots.get(key);
  const raw = readStorage(`auto:${key}`);
  let v = raw ? Number(raw) : NaN;
  const known = Number.isInteger(v) && v >= 0;
  // 자리가 줄어든 동안(기억한 자리나 다른 패드가 직접 고른 자리가 지금 없음)에는 임시 자리만 씀: 돌아오면 기억한 자리로
  const shrunk = (known && v >= count) || getPads().some((g) => Number(readStorage(`slot:${gpKey(g)}`)) >= count);
  // 기억한 자리를 그사이 다른 기기가 맡았으면 겹치지 않게 새로 받음(같이 쓰려면 직접 고름: 그 자리는 slot: 로 기억됨)
  if (!known || v >= count || otherPadSeats(key, count, true).has(v) || ownSeatList(KBD_TOUCH_KEY).includes(v)
      || otherPads(key).some((k) => ownSeats(k).includes(v)) || otherClaimersCount(slotsInfo[v]) > 0) {
    v = freshAutoSeat(key, count);
    if (!shrunk) writeStorage(`auto:${key}`, String(v));
    if (!known && seatDlg?.open) seatDlg.close(); // 패드가 처음 자리를 받았으면 자리 고르기 창은 필요 없음
    if (!known && getPads().length > 1) { // 둘째 패드부터는 어느 패드의 자리인지와 바꾸는 곳을 알림
      showSlotToast(t('toastNewPad', { pad: sourceName(key), slot: slotName(v) }), 4000);
      wakeChrome(6000); // 알림을 읽고 누를 때까지 위쪽 바가 보이게
      wakeSeatBar();
    } else showSlotToast(t('toastSlot', { slot: slotName(v) }));
  }
  autoSlots.set(key, v);
  // 거의 동시에 붙은 두 기기는 서로를 못 보고 같은 자리를 받음: 기기마다 다른 때에 다시 보고, 겹쳤는데 빈 자리가 있으면 그리로
  setTimeout(() => {
    const shared = (s) => otherClaimersCount(slotsInfo[s]) > 0;
    if (autoSlots.get(key) === v && explicitSlot(key) === null && shared(v) && !shared(freshAutoSeat(key, slotCount()))) clearSourceSlot(key);
  }, 100 + Math.random() * 400);
  return v;
}

function forgetAutoSeat(key) {
  autoSlots.delete(key);
  removeStorage(`auto:${key}`);
}

function clearStoredSeats(prefix) {
  try {
    const keys = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && k.startsWith(prefix)) keys.push(k);
    }
    for (const k of keys) localStorage.removeItem(k);
  } catch {}
}

function clearAutoSeats() {
  autoSlots.clear();
  clearStoredSeats('auto:');
}

// 자리의 진동을 이어진 묶음(끊김이 TURN_QUIET_MS 이하)으로 모음. sum: 떨린 시간의 합, max: 가장 센 값
function noteTurnRumble(rumbles, s, amp, now) {
  let b = rumbles.get(s);
  if (b?.on) b.sum += now - b.at;
  const on = amp >= TURN_FEEL;
  if (on && !(b && now - b.last <= TURN_QUIET_MS)) rumbles.set(s, b = { since: now, sum: 0, max: 0 });
  if (!b) return;
  Object.assign(b, { on, at: now });
  if (on) Object.assign(b, { last: now, max: Math.max(b.max, amp) });
}

// 차례가 온 자리(없으면 null). 울리기 직전(TURN_CONFIRM_MS)부터 다른 자리도 울렸으면 차례 알림이 아니라 모두에게 가는 연출로 봄
function turnSignal(rumbles, usedAt, now) {
  for (const [s, b] of rumbles) {
    if (now - b.last <= TURN_QUIET_MS && now - b.since >= TURN_CONFIRM_MS
      && (b.max <= TURN_WEAK || b.sum >= TURN_STRONG_MS)
      && b.since - (usedAt.get(s) ?? -Infinity) >= TURN_REPLY_MS
      && [...rumbles].every(([o, x]) => o === s || x.last < b.since - TURN_CONFIRM_MS)) return s;
  }
  return null;
}

const isTurnFollowOn = (pads = getPads()) => turnFollowPref === '1' || (turnFollowPref === null && hadTwoPads && pads.some((g) => ownSeatList(gpKey(g)).length > 1));

// 패드가 하나(또는 터치·키보드만)면 어느 자리로든, 여럿이면 그 자리를 맡은 패드만 옮김
function followTurn(pads, now) {
  if (!isTurnFollowOn(pads) || role !== 'admin' || !isMultiSlot() || !document.body.classList.contains('playing')) return;
  const seat = turnSignal(turnRumbles, seatUsedAt, now);
  // 다른 기기가 맡은 자리로는 넘어가지 않음(남의 조작에 끼어듦). 창이 열려 있는 동안에도 그대로 둠
  if (seat === null || seat >= slotCount() || otherClaimersCount(slotsInfo[seat]) > 0 || document.querySelector('dialog[open]')) return;
  const key = pads.length > 1 ? pads.map(gpKey).find((k) => ownSeats(k).includes(seat)) : barSourceKey(pads);
  if (!key) return;
  const cur = getSourceSlot(key);
  if (cur === seat || now - (seatUsedAt.get(cur) ?? -Infinity) < TURN_IDLE_MS) return;
  setSourceSlot(key, seat, { toast: true, follow: pads.length < 2 });
}

// --- 맡은 자리: 한 패드가 자리를 둘 이상 맡으면 차례 따라가기와 단축키는 그 안에서만 옮김 ---
// 창에서 정하거나(own:<패드> 로 저장), 단축키로 옮겨 간 자리에서 버튼을 누르면 맡음(저장 안 함: 새로고침하면 잊음)
const ownSeatLists = new Map();
const leftSeats = new Map(); // gpKey → 단축키로 떠나온 자리(옮겨 간 자리에서 아직 안 누름)
const learnedSeats = new Map(); // gpKey → 눌러서 배운 자리. 맡은 자리 목록에 있는 동안만 뜻이 있음
function ownSeatList(key) {
  if (!ownSeatLists.has(key)) {
    const taken = [...ownSeatLists.values()].flat(); // 다른 날 따로 정한 목록끼리 겹치면 먼저 붙은 패드의 것
    ownSeatLists.set(key, (readStorage(`own:${key}`) ?? '').match(/\d+/g)?.map(Number).filter((s) => !taken.includes(s)) ?? []);
  }
  return ownSeatLists.get(key);
}
// 지금 오갈 수 있는 맡은 자리(둘 이상일 때만). 패드가 하나만 붙어 있으면 혼자 모든 자리를 하므로 묶지 않고, 다른 패드가 앉은 자리는 뺌
function ownSeats(key) {
  const busy = otherPadSeats(key, slotCount(), true);
  const own = getPads().length > 1 ? ownSeatList(key).filter((s) => s < slotCount() && !busy.has(s)) : [];
  return own.length > 1 ? own : [];
}
// save: 저장할 자리들(true 는 모두, false 는 저장소를 그대로 둠). 안 주면 저장해 둔 패드만 배운 자리를 빼고
function setOwnSeats(key, seats, save = readStorage(`own:${key}`) !== null && seats.filter((s) => s !== learnedSeats.get(key))) {
  const sorted = (list) => [...list].sort((a, b) => a - b), saved = sorted(save === true ? seats : save || []);
  ownSeatLists.set(key, sorted(seats));
  if (seats.length < 2 || saved.includes(learnedSeats.get(key))) learnedSeats.delete(key); // 하나 남은 자리와 창에서 고른 자리는 배운 것으로 안 봄
  if (saved.length > 1) writeStorage(`own:${key}`, saved.join());
  else if (save) removeStorage(`own:${key}`);
  if (sourceSlots.has(key)) saveSlot(key, sourceSlots.get(key));
}
// 눌러서 배운 자리는 다음에 켤 때 잊으므로, 지금 자리가 아니라 맡은 첫 자리에서 시작하게 적음(1P 가 비거나 한 자리에 겹치지 않게)
function saveSlot(key, seat) {
  const own = readStorage(`own:${key}`) === null ? ownSeatList(key) : [];
  writeStorage(`slot:${key}`, String(own.length > 1 ? own[0] : seat));
}
// 자리 하나는 한 패드만 맡음: 다른 패드(빠져 있는 패드도)의 목록에서는 뺌
function giveSeats(key, seats, save) {
  for (const [k, own] of ownSeatLists) if (k !== key && own.some((s) => seats.includes(s))) setOwnSeats(k, own.filter((s) => !seats.includes(s)));
  setOwnSeats(key, seats, save);
}
const heldSeats = (key) => [...new Set([...ownSeats(key), getSourceSlot(key)])].sort((a, b) => a - b);
const pickedSeats = (key) => heldSeats(key).filter((s) => s !== learnedSeats.get(key) || !ownSeatList(key).includes(s));

// 패드가 이 자리에서 버튼을 새로 누름: 단축키로 옮겨 온 자리면 떠나온 자리와 함께 맡음. 다른 기기나 그사이 다른 패드가 쓰는 자리는 맡지 않음
function learnSeat(key, seat) {
  const from = leftSeats.get(key);
  leftSeats.delete(key);
  const others = otherPads(key).flatMap(heldSeats);
  if (from === undefined || from === seat || others.length === 0) return;
  if ([from, seat].some((s) => others.includes(s) || otherClaimersCount(slotsInfo[s]) > 0)) return;
  giveSeats(key, [from, seat], false);
  learnedSeats.set(key, seat);
  syncSeatClaim();
  showSlotToast(t('toastSlot', { slot: seatNames(heldSeats(key)) }));
}
const knownPads = new Set(); // 붙은 뒤 자리를 확인한 패드(gpKey)
// 혼자 붙어 있는 동안 다른 자리에 가 있던 패드는, 다른 패드가 붙으면 맡은 자리로 돌아옴(다른 기기가 쓰는 자리는 말고)
function returnToOwnSeats(pads = getPads()) {
  if (!isMultiSlot() || role !== 'admin') return;
  const keys = pads.map(gpKey);
  for (const key of keys) {
    const own = ownSeats(key), free = own.filter((s) => !otherClaimersCount(slotsInfo[s]));
    // 기억한 자리가 없어진 동안에는 저장하지 않음: 돌아오면 그 자리로
    if (free.length > 0 && !own.includes(getSourceSlot(key))) setSourceSlot(key, free[0], { save: Number(readStorage(`slot:${key}`)) < slotCount() });
  }
  // 방금 붙은 패드가 전에 고른 자리에 그사이 다른 패드가 앉았거나 그 자리가 없어졌으면 이번에만 비어 있는 자기 자리나 빈 자리로(기억한 자리는 그대로)
  for (const key of keys) {
    const seat = explicitSlot(key), count = slotCount(), busy = [...knownPads].map(getSourceSlot);
    if (!knownPads.has(key) && seat !== null && (seat >= count || busy.includes(seat))) {
      const own = ownSeatList(key).find((s) => s < count && !busy.includes(s) && !otherClaimersCount(slotsInfo[s]));
      setSourceSlot(key, own ?? freshAutoSeat(key, count), { save: false, toast: true });
    }
    knownPads.add(key);
  }
}
const seatNames = (seats) => seats.map(slotName).join(' · ');

function refreshRumbleForAllPads(pads = getPads()) {
  const now = performance.now();
  for (const gp of pads) applyRumbleToPad(gp, getSourceSlot(gpKey(gp)), now, { force: true });
  syncVisualRumble(pads);
}

function setSourceSlot(key, nextSlot, { save = true, toast = false, follow = false } = {}) {
  const count = slotCount();
  const target = Number.isInteger(nextSlot) && nextSlot >= 0 && nextSlot < count ? nextSlot : 0;
  const prev = getSourceSlot(key);
  seatUsedAt.set(target, performance.now()); // 방금 고른 자리를 차례 따라가기가 바로 되돌리지 않게
  turnSeat = follow ? { key, seat: target } : null;
  leftSeats.delete(key);
  if (!follow) {
    sourceSlots.set(key, target);
    if (save) saveSlot(key, target);
    // 자동으로 그 자리에 있던 다른 패드는 비켜 줌(다음 입력 때 새 자리를 받음). 같이 쓰려면 그 패드도 직접 고르면 됨
    // 기억(저장소)은 두고 지금 자리만 비움: 새 자리는 autoSeat 가 정하고, 자리가 줄어든 동안이면 기억을 건드리지 않음
    if (key !== KBD_TOUCH_KEY) {
      for (const g of getPads()) {
        const k = gpKey(g);
        if (k !== key && explicitSlot(k) === null && autoSlots.get(k) === target) autoSlots.delete(k);
      }
    }
  }
  if (prev !== target) {
    const pads = getPads();
    const gp = pads.find((g) => gpKey(g) === key);
    if (gp) applyRumbleToPad(gp, target, performance.now(), { force: true });
    syncVisualRumble(pads);
    updateSeatBarInPlace(pads);
    wakeSeatBar();
    if (toast) showSlotToast(t('toastSlot', { slot: slotName(target) }));
  }
  syncSeatClaim();
}

function clearSourceSlot(key) {
  const prev = getSourceSlot(key);
  sourceSlots.delete(key);
  removeStorage(`slot:${key}`);
  forgetAutoSeat(key); // 직접 고르기 전의 자동 자리는 그사이 다른 패드가 받았을 수 있음
  const next = getSourceSlot(key);
  if (prev !== next) {
    const pads = getPads();
    const gp = pads.find((g) => gpKey(g) === key);
    if (gp) applyRumbleToPad(gp, next, performance.now(), { force: true });
    syncVisualRumble(pads);
    updateSeatBarInPlace(pads);
  }
  syncSeatClaim();
}

function clearAllSourceOverrides() {
  sourceSlots.clear();
  ownSeatLists.clear();
  leftSeats.clear();
  turnSeat = null;
  clearStoredSeats('slot:');
  clearStoredSeats('own:');
  clearAutoSeats();
}

// 첫 접속 창에서 고른 자리: 패드들은 이 자리부터 다시 받음
function setDeviceDefaultSeat(seat) {
  writeStorage(SEAT_DEFAULT_KEY, String(seat));
  clearAllSourceOverrides();
  const pads = getPads();
  refreshRumbleForAllPads(pads);
  updateSeatBarInPlace(pads);
  syncSeatClaim(false, pads);
}

// 전환 바·상태줄 기준 주 입력 소스: 연결된 패드가 있으면 첫 패드, 없으면 터치·키보드
function barSourceKey(pads = getPads()) {
  const gp = primaryPad(pads);
  return gp ? gpKey(gp) : KBD_TOUCH_KEY;
}

function primarySourceKey(pads) {
  if (lastActiveSource) {
    if (lastActiveSource === KBD_TOUCH_KEY || pads.some((g) => gpKey(g) === lastActiveSource)) {
      return lastActiveSource;
    }
  }
  return barSourceKey(pads);
}

function computeClaimedSeats(pads = getPads()) {
  if (!isMultiSlot()) return [];
  if (role !== 'admin') return role === 'seat' ? [ownSeat] : [];
  if (!hasSavedSeatChoice() && (!document.body.classList.contains('playing') || seatDlg?.open)) {
    return [];
  }
  const set = new Set(pads.flatMap((g) => heldSeats(gpKey(g))));
  // 화면만 켜 둔 기기가 자리를 차지하지 않게, 터치 · 키보드 자리는 화면 버튼이 켜져 있거나 직접 골랐거나 쓰기 시작했을 때만(startKbdTouch)
  if (document.body.classList.contains('tp-on') || hasExplicitSourceSlot(KBD_TOUCH_KEY) || lastActiveSource === KBD_TOUCH_KEY) {
    for (const s of heldSeats(KBD_TOUCH_KEY)) set.add(s);
  }
  return [...set].filter((s) => s >= 0 && s < slotsInfo.length).sort((a, b) => a - b);
}

// 다른 기기가 안 쓰는 가장 앞 자리. 스위치에 붙어 있는 자리부터 보고, 없으면 -1
function firstFreeSeat() {
  const up = slotsInfo.findIndex((s) => s.state === 'connected' && !otherClaimersCount(s));
  return up >= 0 ? up : slotsInfo.findIndex((s) => !otherClaimersCount(s));
}

// 터치 · 키보드를 쓰기 시작함: 차지하지 않은 사이 다른 기기가 앉은 자리면 빈 자리로(직접 고른 자리면 같이 씀). 상태 메시지를 기다리지 않고 바로 알림
// 저절로 받은 자리가 스위치에 안 붙어 있을 때도 붙어 있는 빈 자리로. 첫 접속 창에서 고른 자리와, 쓰던 자리가 잠깐 끊긴 것이면 그대로
function startKbdTouch() {
  lastActiveSource = KBD_TOUCH_KEY;
  const seat = getSourceSlot(KBD_TOUCH_KEY), at = slotsInfo[seat], free = firstFreeSeat();
  const taken = otherClaimersCount(at) > 0 && !at.claimed?.you;
  const off = at?.state !== 'connected' && slotsInfo[free]?.state === 'connected' && readDeviceDefaultSeatRaw() === null && !seatUsedAt.has(seat);
  if (role === 'admin' && free >= 0 && (taken || off) && !hasExplicitSourceSlot(KBD_TOUCH_KEY)) {
    setSourceSlot(KBD_TOUCH_KEY, free, { save: false, toast: true });
  }
  syncSeatClaim();
}

function syncSeatClaim(force = false, pads = getPads()) {
  if (demoSlotsCount > 0 || ws?.readyState !== WebSocket.OPEN) return;
  if (!isMultiSlot()) {
    if (lastSentSeatJson !== null && lastSentSeatJson !== '[]') {
      ws.send(JSON.stringify({ seat: [] }));
      lastSentSeatJson = '[]';
    }
    return;
  }
  const list = computeClaimedSeats(pads);
  const json = JSON.stringify(list);
  if (!force && json === lastSentSeatJson) return;
  ws.send(JSON.stringify({ seat: list }));
  lastSentSeatJson = json;
}

// --- 상단 중앙 자리 전환 바 (2자리 이상일 때만 표시, 플레이 중 무입력 시 자동 옅어짐) ---
const SEAT_BAR_DIM_MS = 4000;
let seatBarDimTimer = null;
let lastSeatBarSig = '';

function isSeatBarKeyFocused() {
  try { return Boolean(seatBar?.querySelector(':focus-visible')); } catch { return false; }
}

function setSeatBarDim(dim) {
  if (!seatBar) return;
  seatBar.classList.toggle('dim', Boolean(dim) && document.body.classList.contains('playing'));
}

function scheduleSeatBarDim() {
  clearTimeout(seatBarDimTimer);
  seatBarDimTimer = null;
  if (!seatBar || seatBar.hidden || !document.body.classList.contains('playing')) {
    setSeatBarDim(false);
    return;
  }
  if (isSeatBarKeyFocused()) return;
  seatBarDimTimer = setTimeout(() => {
    seatBarDimTimer = null;
    if (!isSeatBarKeyFocused()) setSeatBarDim(true);
  }, Math.max(SEAT_BAR_DIM_MS, (wakeChrome.until ?? 0) - performance.now()));
}

function wakeSeatBar(hold = false) {
  setSeatBarDim(false);
  if (hold) {
    clearTimeout(seatBarDimTimer);
    seatBarDimTimer = null;
  } else {
    scheduleSeatBarDim();
  }
}

function syncSeatBarLayout() {
  if (!seatBar || seatBar.hidden) {
    document.documentElement.style.removeProperty('--seat-bar-half');
    document.documentElement.style.removeProperty('--seat-bar-bottom');
    return;
  }
  const rect = seatBar.getBoundingClientRect();
  if (rect.width > 0) {
    document.documentElement.style.setProperty('--seat-bar-half', `${Math.ceil(rect.width / 2)}px`);
  }
  if (rect.bottom > 0) {
    document.documentElement.style.setProperty('--seat-bar-bottom', `${Math.ceil(rect.bottom)}px`);
  }
}

function selectBarSlot(sid) {
  const pads = getPads();
  wakeSeatBar();
  if (pads.length < 2) return moveSource(barSourceKey(pads), sid);
  // 패드가 여럿이면 그 자리를 맡고 다른 자리에 가 있는 패드. 없으면 어느 패드인지 물음
  const key = [...pads.map(gpKey), KBD_TOUCH_KEY].find((k) => ownSeats(k).includes(sid) && getSourceSlot(k) !== sid);
  if (!key) return openPadSeats(sid);
  moveSource(key, sid);
  showSlotToast(`${sourceName(key, pads)} → ${slotName(sid)}`, SEAT_TOAST_MS);
}

function updateSeatBarInPlace(pads = getPads()) {
  if (!seatBar || !isMultiSlot()) return;
  const on = (pads.length > 1 ? pads.map(gpKey) : [barSourceKey(pads)]).map((key) => getSourceSlot(key));
  const btns = (seatRadios ?? seatBar).children;
  let layoutChanged = false;
  for (let i = 0; i < slotsInfo.length && i < btns.length; i++) {
    const info = slotsInfo[i];
    const btn = btns[i];
    const kind = slotStateKind(info);
    btn.className = `seat-btn ${kind}`;
    btn.setAttribute('aria-pressed', String(on.includes(i)));
    const modeEl = btn.querySelector('.seat-mode');
    const modeText = t(`seatModeShort_${info.mode || 'pro'}`);
    if (modeEl && modeEl.textContent !== modeText) {
      modeEl.textContent = modeText;
      layoutChanged = true;
    }
    const others = otherClaimersCount(info);
    const srEl = btn.querySelector('.seat-sr-state');
    const srText = `, ${slotStateText(info)}${others > 0 ? `, ${t('seatOtherDevices', { n: others })}` : ''}`;
    if (srEl && srEl.textContent !== srText) srEl.textContent = srText;
    const game = gameNumber(i);
    const gameEl = btn.querySelector('.seat-game');
    const gameText = game ? t('seatGame', { n: game }) : '';
    if (gameEl.textContent !== gameText) {
      gameEl.hidden = !game;
      gameEl.textContent = gameText;
      layoutChanged = true;
    }
    const othersEl = btn.querySelector('.seat-others');
    if (othersEl.hidden !== others <= 0) {
      othersEl.hidden = others <= 0;
      layoutChanged = true;
    }
  }
  if (layoutChanged) syncSeatBarLayout();
}

function renderSeatBar(force = false, pads = getPads()) {
  if (!seatBar) return;
  const multi = isMultiSlot();
  document.body.classList.toggle('multi-slot', multi);
  seatBar.hidden = !multi;
  if (!multi) {
    lastSeatBarSig = '';
    clearTimeout(seatBarDimTimer);
    seatBarDimTimer = null;
    setSeatBarDim(false);
    syncSeatBarLayout();
    return;
  }
  const count = slotsInfo.length;
  const sig = `${i18n.getLang()}|${count}`;
  if (!force && sig === lastSeatBarSig) {
    updateSeatBarInPlace(pads);
    return;
  }
  lastSeatBarSig = sig;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i++) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'seat-btn';
    btn.dataset.slot = String(i);
    const top = document.createElement('span');
    top.className = 'seat-top';
    const dot = document.createElement('span');
    dot.className = 'seat-dot';
    dot.setAttribute('aria-hidden', 'true');
    const num = document.createElement('span');
    num.className = 'seat-num';
    num.textContent = slotName(i);
    const modeEl = document.createElement('span');
    modeEl.className = 'seat-mode';
    top.append(dot, num, modeEl);
    const srState = document.createElement('span');
    srState.className = 'visually-hidden seat-sr-state';
    const gameEl = document.createElement('span');
    gameEl.className = 'seat-game';
    gameEl.hidden = true;
    const othersEl = document.createElement('span');
    othersEl.className = 'seat-others';
    othersEl.textContent = t('seatOthers'); // 버튼보다 넓으면 ! 버튼이 바 밖으로 밀림: 몇 대인지는 화면 낭독기와 설정에만
    othersEl.setAttribute('aria-hidden', 'true');
    othersEl.hidden = true;
    btn.append(top, srState, gameEl, othersEl);
    btn.addEventListener('click', (e) => {
      // 포인터 탭 후 포커스를 남기면 키보드 입력(화살표/Enter)이 바에 묶이므로 포인터 클릭만 해제. 창이 열리면 닫을 때 돌아오므로 먼저
      if (e.detail > 0) btn.blur();
      selectBarSlot(i);
    });
    frag.appendChild(btn);
  }
  (seatRadios ?? seatBar).replaceChildren(frag);
  updateSeatBarInPlace(pads);
  syncSeatBarLayout();
  scheduleSeatBarDim();
}

if (seatBar) {
  const SEAT_BAR_KEYS = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'Enter', ' ']);
  seatBar.addEventListener('pointerdown', () => wakeSeatBar());
  seatBar.addEventListener('focusin', () => {
    window.resetKeyboardInput?.();
    wakeSeatBar(isSeatBarKeyFocused());
  });
  seatBar.addEventListener('focusout', (e) => {
    if (!seatBar.contains(e.relatedTarget)) scheduleSeatBarDim();
  });
  seatBar.addEventListener('keydown', (e) => {
    if (!SEAT_BAR_KEYS.has(e.key)) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.stopPropagation();
      return;
    }
    const group = seatRadios ?? seatBar;
    if (!group.contains(e.target)) return;
    const btns = [...group.children];
    if (btns.length === 0) return;
    e.preventDefault();
    e.stopPropagation();
    const cur = btns.indexOf(document.activeElement);
    let next = cur >= 0 ? cur : getSourceSlot(barSourceKey());
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (next + 1) % btns.length;
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (next - 1 + btns.length) % btns.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = btns.length - 1;
    if (getPads().length < 2) selectBarSlot(next); // 패드가 여럿이면 물어야 하므로 화살표는 초점만 옮기고 Enter 로 고름
    btns[next]?.focus();
    wakeSeatBar(true);
  });
  seatBar.addEventListener('keyup', (e) => {
    if (SEAT_BAR_KEYS.has(e.key)) e.stopPropagation();
  });
}

// --- 자리 바꾸는 방법 도움말 대화상자 ---
function padKindToHelpTab(kind) {
  return kind === 'xbox' || kind === 'playstation' || kind === 'nintendo' ? kind : 'nintendo';
}

function selectPadTab(tabKey, { focus = false } = {}) {
  const key = tabKey === 'playstation' || tabKey === 'nintendo' ? tabKey : 'xbox';
  let activeTab = null;
  for (const tab of padTabs) {
    const on = tab.dataset.padTab === key;
    tab.setAttribute('aria-selected', String(on));
    tab.tabIndex = on ? 0 : -1;
    if (on) activeTab = tab;
  }
  for (const panel of padPanels) {
    const on = panel.dataset.padPanel === key;
    panel.hidden = !on;
    if (on) panel.tabIndex = 0;
    else panel.removeAttribute('tabindex');
  }
  if (focus && activeTab) {
    activeTab.focus();
    activeTab.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }
}

function openSeatHelp() {
  if (!seatHelpDlg || seatHelpDlg.open) return;
  window.resetKeyboardInput?.();
  window.resetTouchInput?.();
  const gp = primaryPad();
  selectPadTab(gp ? padKindToHelpTab(detectPadKind(gp.id)) : 'xbox');
  seatHelpDlg.showModal();
}

seatHelpBtn?.addEventListener('click', openSeatHelp);
settingsSeatHelpBtn?.addEventListener('click', openSeatHelp);
seatDlgHelpBtn?.addEventListener('click', openSeatHelp);
seatHelpClose?.addEventListener('click', () => seatHelpDlg?.close());
seatHelpDlg?.addEventListener('close', () => wakeSeatBar());
motionHelpBtn?.addEventListener('click', () => {
  if (!motionHelpDlg || motionHelpDlg.open) return;
  window.resetKeyboardInput?.();
  window.resetTouchInput?.();
  motionHelpDlg.showModal();
});
motionHelpClose?.addEventListener('click', () => motionHelpDlg?.close());
for (const tab of padTabs) {
  tab.addEventListener('click', () => selectPadTab(tab.dataset.padTab));
}
padTabList?.addEventListener('keydown', (e) => {
  if (padTabs.length === 0) return;
  const cur = padTabs.indexOf(document.activeElement);
  if (cur < 0) return;
  let next = -1;
  if (e.key === 'ArrowRight') next = (cur + 1) % padTabs.length;
  else if (e.key === 'ArrowLeft') next = (cur - 1 + padTabs.length) % padTabs.length;
  else if (e.key === 'Home') next = 0;
  else if (e.key === 'End') next = padTabs.length - 1;
  if (next < 0) return;
  e.preventDefault();
  selectPadTab(padTabs[next].dataset.padTab, { focus: true });
});

document.addEventListener('pointerdown', (e) => {
  if (!document.body.classList.contains('playing') || !isMultiSlot()) return;
  if (document.querySelector('dialog[open]')) return;
  if (e.target instanceof Element && e.target.closest('#tp')) return;
  wakeSeatBar();
});
window.addEventListener('resize', syncSeatBarLayout);
window.onTouchVisibilityChange = () => {
  syncSeatBarLayout();
  syncSeatClaim();
};

// --- 첫 방문 자리 선택 시트 ('어느 자리로 할까요?') ---
let lastPickSig = '';

function updateSeatPickerInPlace() {
  if (!seatPickGrid || !isMultiSlot()) return;
  const cards = seatPickGrid.children;
  for (let i = 0; i < slotsInfo.length && i < cards.length; i++) {
    const info = slotsInfo[i];
    const card = cards[i];
    const kind = slotStateKind(info);
    card.className = `seat-pick-card ${kind}`;
    const badge = card.querySelector('.slot-badge');
    if (badge) {
      badge.className = `slot-badge ${kind}`;
      badge.textContent = slotStateText(info);
    }
    const modeTxt = card.querySelector('.seat-pick-mode');
    if (modeTxt) modeTxt.textContent = modeLabel(info.mode || 'pro');
    const others = otherClaimersCount(info);
    const claimedEl = card.querySelector('.slot-claimed');
    const freeEl = card.querySelector('.seat-pick-free');
    if (claimedEl) {
      claimedEl.hidden = others <= 0;
      if (others > 0) claimedEl.textContent = t('seatOtherDevices', { n: others });
    }
    if (freeEl) {
      freeEl.hidden = others > 0;
      if (others <= 0) freeEl.textContent = t('seatAvailable');
    }
  }
}

function renderSeatPicker(force = false) {
  if (!seatPickGrid || !isMultiSlot()) return;
  const count = slotsInfo.length;
  const sig = `${i18n.getLang()}|${count}`;
  if (!force && sig === lastPickSig) {
    updateSeatPickerInPlace();
    return;
  }
  lastPickSig = sig;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i++) {
    const card = document.createElement('button');
    card.type = 'submit';
    card.value = String(i);
    card.className = 'seat-pick-card';
    const head = document.createElement('div');
    head.className = 'seat-pick-head';
    const title = document.createElement('span');
    title.className = 'seat-pick-title';
    const dot = document.createElement('span');
    dot.className = 'seat-dot';
    dot.setAttribute('aria-hidden', 'true');
    const name = document.createElement('span');
    name.textContent = slotName(i);
    title.append(dot, name);
    const badge = document.createElement('span');
    badge.className = 'slot-badge';
    head.append(title, badge);
    const meta = document.createElement('div');
    meta.className = 'seat-pick-meta';
    const modeTxt = document.createElement('span');
    modeTxt.className = 'seat-pick-mode';
    const claimedEl = document.createElement('span');
    claimedEl.className = 'slot-claimed';
    claimedEl.hidden = true;
    const freeEl = document.createElement('span');
    freeEl.className = 'seat-pick-free';
    meta.append(modeTxt, claimedEl, freeEl);
    card.append(head, meta);
    frag.appendChild(card);
  }
  seatPickGrid.replaceChildren(frag);
  updateSeatPickerInPlace();
}

function openSeatPicker() {
  if (!seatDlg || !isMultiSlot() || seatDlg.open) return;
  window.resetKeyboardInput?.();
  window.resetTouchInput?.();
  seatPromptDone = true;
  renderSeatPicker(true);
  seatDlg.returnValue = '';
  seatDlg.showModal();
  seatPickGrid?.children[Math.max(0, firstFreeSeat())]?.focus();
}

function maybePromptSeat() {
  if (role !== 'admin' || seatPromptDone || !isMultiSlot() || !document.body.classList.contains('playing')) return;
  if (hasSavedSeatChoice() || document.querySelector('dialog[open]')) return;
  openSeatPicker();
}

if (seatDlg) {
  seatDlg.addEventListener('close', () => {
    const choice = seatDlg.returnValue;
    seatDlg.returnValue = ''; // Esc 닫기 시 이전 값이 남지 않게 초기화
    if (/^\d+$/.test(choice)) {
      const sid = Number(choice);
      if (sid >= 0 && sid < slotCount()) {
        lastActiveSource ??= KBD_TOUCH_KEY; // 방금 고른 자리는 누르기 전이라도 차지함
        setDeviceDefaultSeat(sid);
        wakeSeatBar();
        showSlotToast(t('toastSlot', { slot: slotName(sid) }));
        return;
      }
    }
    syncSeatClaim();
    wakeSeatBar();
  });
}

// --- 자리 정하기 창: 자리를 묻고, L1 + R1 을 함께 누르거나 화면에서 고른 패드가 맡음 ---
// 위쪽 바에서는 그 자리 하나만 묻고 바로 저장, 설정에서는 1P 부터 차례로 묻고 끝날 때 한꺼번에 저장
const padSeatDlg = document.getElementById('padSeatDlg');
const padSeatTitle = document.getElementById('padSeatTitle');
const padSeatHow = document.getElementById('padSeatHow');
const padSeatCards = document.getElementById('padSeatCards');
const padSeatList = document.getElementById('padSeatList');
const padSeatDone = document.getElementById('padSeatDone');
const padSeatSaid = document.getElementById('padSeatSaid');
const PAD_AGAIN_MS = 700; // 방금 받은 패드를 다시 받기까지: 손을 떼다 다음 자리까지 맡지 않게
const PAD_DONE_MS = 1800; // 다 정한 뒤 고칠 틈을 주고 닫음
// 묻는 중: { chain 차례로 묻는지, seat 묻는 자리, picks 자리 → 소스, done 다 정함, said 화면 낭독기에 먼저 말할 결과(null 이면 방금 엶),
//   lastKey · lastAt 마지막에 받은 패드와 때, seen 열 때 보이던 패드, held 버튼을 떼야 다시 받을 패드, lost 방금 다른 기기가 앉은 자리를 알리는 글 }
let padSeat;
let padSeatTimer;
const heldPads = new Set(); // 창에서 버튼을 쥔 패드: 닫힌 뒤에도 손을 다 뗄 때까지 Switch 로 보내지 않음(flushInput)

function openPadSeats(one = null) {
  if (padSeatDlg.open || !isMultiSlot() || role !== 'admin') return;
  window.resetKeyboardInput?.();
  window.resetTouchInput?.();
  hideSlotToast();
  stopAllRumble();
  const pads = getPads();
  padSeat = {
    chain: one === null, picks: new Map(), said: null, lastKey: null, lastAt: 0, seen: new Set(pads.map(gpKey)),
    held: new Set(pads.filter((g) => padIds(g).some((i) => g.buttons[i]?.pressed)).map(gpKey)),
  };
  gpComboState.clear();
  padSeatCards.replaceChildren(...slotsInfo.map((_, i) => {
    const card = document.createElement('button'), num = document.createElement('span');
    card.type = 'button';
    num.append(Object.assign(document.createElement('span'), { className: 'seat-dot' }), slotName(i));
    card.append(num, document.createElement('span'));
    card.addEventListener('click', () => {
      padSeat.said = '';
      askPadSeat(i);
    });
    return card;
  }));
  padSeatCards.hidden = one !== null;
  padSeatList.replaceChildren();
  askPadSeat(one ?? nextPadSeat(-1) ?? 0);
  padSeatDlg.showModal();
  padSeatPoll(); // 바로 봄: 열리자마자 누르기 시작해도 놓치지 않게
}

// from 다음부터 한 바퀴 돌며 아직 안 정했고 다른 기기가 안 쓰는 자리. 없으면 undefined
function nextPadSeat(from) {
  const n = slotsInfo.length;
  return slotsInfo.map((_, i) => (from + 1 + i) % n).find((s) => !padSeat.picks.has(s) && !otherClaimersCount(slotsInfo[s]));
}

function askPadSeat(seat, lost = '') {
  clearTimeout(padSeatTimer);
  padSeat.lost = lost;
  padSeat.done = seat === undefined;
  if (padSeat.done) {
    if (padSeatList.contains(document.activeElement)) padSeatTitle.focus(); // 끝 화면에서는 목록이 숨음
    padSeatTimer = setTimeout(finishPadSeats, lost ? PAD_DONE_MS * 2 : PAD_DONE_MS); // 읽을 글이 늘면 그만큼 더
  } else padSeat.seat = seat;
  renderPadSeats();
  // 처음 열 때는 창의 제목과 설명을 읽으므로 비움
  const who = padSeatTitle.textContent, how = padSeat.done && !lost ? '' : `${who.endsWith('?') ? '' : '.'} ${padSeatHow.textContent}`;
  padSeatSaid.textContent = padSeat.said === null ? '' : padSeat.said + who + how;
}

// 묻거나 정한 자리에 그사이 다른 기기가 앉았으면(before: 앞 상태) 겹쳐 저장하지 않게 뺌. 이미 쓰는 줄 알고 고른 자리는 그대로
function dropTakenPadSeats(before) {
  const { chain, seat, picks, done } = padSeat, others = (slots, s) => otherClaimersCount(slots[s]) > 0;
  const taken = [...slotsInfo.keys()].filter((s) => others(slotsInfo, s) && !others(before, s) && (picks.has(s) || s === seat));
  if (taken.length === 0) return;
  const lost = t('padSeatLost', { slot: seatNames(taken) });
  if (!chain) {
    padSeatDlg.close();
    wakeChrome(6000); // 알림을 읽고 다시 누를 때까지 위쪽 바가 보이게
    wakeSeatBar();
    return showSlotToast(lost, 4000);
  }
  for (const s of taken) picks.delete(s);
  padSeat.said = '';
  const next = done || taken.includes(seat) ? nextPadSeat(seat) : seat;
  askPadSeat(next ?? (picks.size > 0 ? undefined : seat), lost); // 정한 자리가 하나도 없으면 끝내지 않음
}

// 창이 열린 동안 매 프레임 부름: 바뀐 것만 고침
function renderPadSeats(pads = getPads()) {
  const { chain, seat, picks, done, lost } = padSeat;
  const slot = slotName(seat), shared = otherClaimersCount(slotsInfo[seat]) > 0;
  const keys = pads.map(gpKey);
  const kind = ['playstation', 'xbox'].find((k) => pads.length > 0 && pads.every((g) => detectPadKind(g.id) === k)) ?? 'other';

  const who = done ? t('padSeatAll') : t('padSeatWho', { slot });
  if (padSeatTitle.textContent !== who) {
    const [before, after] = who.split(slot);
    const num = Object.assign(document.createElement('span'), { className: 'pad-seat-num', textContent: slot });
    padSeatTitle.replaceChildren(...(done ? [who] : [before, num, after]));
  }
  let more = '';
  if (!chain && keys.some((k) => getSourceSlot(k) === seat)) more = 'padSeatSwap';
  else if (shared) more = 'padSeatShare';
  else if (!chain || (keys.length > 0 && keys.every((k) => [...picks.values()].includes(k)))) more = 'padSeatToo';
  setText(padSeatHow, (lost && `${lost}. `) + (done ? t('padSeatClosing') : t(`padSeatPress_${kind}`) + (more && `. ${t(more, { slot })}`)));

  slotsInfo.forEach((info, i) => {
    const card = padSeatCards.children[i], ask = !done && i === seat, key = picks.get(i);
    const cls = `pad-seat-card ${slotStateKind(info)}${ask ? ' ask' : ''}${key ? ' set' : ''}`;
    if (card.className !== cls) {
      card.className = cls;
      card.setAttribute('aria-current', ask ? 'step' : 'false');
    }
    setText(card.lastChild, ask ? t('padSeatWaiting') : key ? sourceName(key, pads) : t(otherClaimersCount(info) ? 'padSeatOther' : 'padSeatEmpty'));
  });

  const sources = [...keys, KBD_TOUCH_KEY];
  for (const btn of [...padSeatList.children]) {
    if (sources.includes(btn.dataset.key)) continue;
    if (btn === document.activeElement) padSeatTitle.focus();
    btn.remove();
  }
  sources.forEach((key, i) => {
    let btn = padSeatList.children[i];
    if (btn?.dataset.key !== key) { // 새로 붙은 패드
      btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'action-btn';
      btn.dataset.key = key;
      btn.append(document.createElement('span'), document.createElement('span'));
      btn.lastChild.hidden = chain;
      btn.addEventListener('click', () => takePadSeat(key));
      padSeatList.insertBefore(btn, padSeatList.children[i] ?? null);
    }
    btn.classList.toggle('on', Boolean(pads[i]?.buttons.some((b) => b.pressed))); // 누르고 있는 패드를 밝게
    setText(btn.firstChild, sourceName(key, pads));
    if (!chain) setText(btn.lastChild, seatNames(heldSeats(key)));
  });

  padSeatDone.hidden = picks.size === 0;
  padSeatDone.lastChild.hidden = pads.length === 0;
  setText(padSeatDone.lastChild, { playstation: 'Options', xbox: 'Menu', other: '+' }[kind]);
  padSeatDlg.classList.toggle('done', done);
}

function padSeatPoll() {
  if (!padSeatDlg.open) return;
  const pads = getPads(), now = performance.now();
  renderPadSeats(pads);
  for (const g of pads) if (g.buttons.some((b) => b.pressed)) heldPads.add(gpKey(g)); // 아래에서 창이 닫혀도 지금 쥔 것은 안 보냄
  for (const g of pads) {
    const key = gpKey(g), { picks, done, held, lastKey, lastAt } = padSeat;
    const [l, r, , , , plus] = padIds(g).map((i) => Boolean(g.buttons[i]?.pressed));
    if (!l && !r && !plus) held.delete(key);
    if (held.has(key) || !(plus || (l && r && !(key === lastKey && now - lastAt < PAD_AGAIN_MS)))) continue;
    held.add(key); // 다 떼기 전에는 다음 자리를 받지 않음
    if (plus ? picks.size === 0 : done) continue;
    if (plus) finishPadSeats();
    else takePadSeat(key);
    break;
  }
  requestAnimationFrame(padSeatPoll);
}

function takePadSeat(key) {
  const { chain, seat, picks, seen } = padSeat;
  if (!chain) {
    padSeatDlg.close();
    assignSeat(key, seat, seen.has(key));
    return;
  }
  picks.set(seat, key);
  const gp = getPads().find((g) => gpKey(g) === key);
  if (gp) buzzPad(gp, seat + 1);
  Object.assign(padSeat, { lastKey: key, lastAt: performance.now(), said: t('padSeatIs', { slot: slotName(seat), pad: sourceName(key) }) });
  askPadSeat(nextPadSeat(seat), padSeat.lost); // 다른 기기가 앉았다는 글은 끝 화면까지 남김
}

// 물은 자리를 key 가 맡음: 우리 다른 패드가 앉아 있으면 두 패드의 자리를 통째로 맞바꾸고, 아니면 하던 자리에 더해 맡음(창에서 처음 나타난 패드는 그 자리만)
function assignSeat(key, seat, seen) {
  const cur = getSourceSlot(key);
  const other = cur === seat ? undefined : otherPads(key).find((k) => getSourceSlot(k) === seat);
  let kept = [];
  if (other) {
    const mine = heldSeats(key), theirs = heldSeats(other);
    const [mineSaved, theirsSaved] = [key, other].map((k) => readStorage(`own:${k}`) !== null && pickedSeats(k));
    const learned = learnedSeats.get(key);
    learnedSeats.set(key, learnedSeats.get(other)).set(other, learned);
    for (const k of [key, other]) removeStorage(`own:${k}`);
    setOwnSeats(key, theirs, theirsSaved);
    setOwnSeats(other, mine, mineSaved);
  } else if (cur !== seat && key === KBD_TOUCH_KEY) setOwnSeats(key, [], true); // 터치 · 키보드는 옮기기만 함(패드와 같은 자리도 됨)
  else if (cur !== seat) {
    if (seen) kept = heldSeats(key).filter((s) => s !== seat);
    giveSeats(key, [...kept, seat], [...pickedSeats(key).filter((s) => kept.includes(s)), seat]);
  }
  lastActiveSource = key;
  buzzedSeats.delete(key); // 자리가 그대로여도 번호를 알림
  setSourceSlot(key, seat);
  if (other && getSourceSlot(other) !== cur) setSourceSlot(other, cur);
  const pad = sourceName(key), slot = slotName(seat);
  showSlotToast(other ? `${slotName(cur)} ↔ ${slot}` : kept.length > 0 ? t('toastSeatKept', { pad, slot, kept: seatNames(kept) }) : `${pad} → ${slot}`, SEAT_TOAST_MS);
}

// 처음부터 새로 정함: 빠져 있는 패드의 기억과 첫 접속 창에서 고른 자리까지 지우고 고른 대로 한꺼번에 적음. 자리를 못 받은 패드는 남은 자리로, 터치 · 키보드는 1P 로
function finishPadSeats() {
  if (!padSeatDlg.open) return; // 끝 화면을 먼저 닫은 뒤 울린 타이머
  const { picks } = padSeat, pads = getPads();
  padSeatDlg.close();
  clearAllSourceOverrides();
  removeStorage(SEAT_DEFAULT_KEY);
  for (const key of new Set(picks.values())) {
    const own = slotsInfo.map((_, s) => s).filter((s) => picks.get(s) === key);
    sourceSlots.set(key, own[0]);
    seatUsedAt.set(own[0], performance.now()); // 방금 고른 자리를 차례 따라가기가 바로 되돌리지 않게
    setOwnSeats(key, own, true); // 지금 자리도 함께 적음
    if (pads.some((g) => gpKey(g) === key)) buzzedSeats.set(key, own[0]); // 고를 때 번호를 알렸음
  }
  updateSeatBarInPlace(pads);
  wakeSeatBar();
  syncSeatClaim(false, pads);
}

document.getElementById('padSeatBtn').addEventListener('click', () => openPadSeats());
// 묻는 도중에 닫으면 아무것도 안 바꾸고, 다 정한 화면은 어떻게 닫아도 저장함
function leavePadSeats() {
  if (padSeat.done) finishPadSeats();
  else padSeatDlg.close();
}
document.getElementById('padSeatClose').addEventListener('click', leavePadSeats);
padSeatDlg.addEventListener('cancel', leavePadSeats); // Esc · 안드로이드 뒤로 가기
padSeatDone.addEventListener('click', finishPadSeats);

// 이 기기의 다른 패드들. 키보드 · 터치는 패드와 같은 자리도 고를 수 있으므로 비켜 갈 것이 없음
const otherPads = (key) => (key === KBD_TOUCH_KEY ? [] : getPads().map(gpKey).filter((k) => k !== key));

// 소스를 next 자리로. 이 기기의 다른 패드가 맡은 자리면 그 패드와 맞바꿈(맡은 자리 목록에서도)
function moveSource(key, next) {
  const cur = getSourceSlot(key);
  const swap = next === cur ? [] : otherPads(key).filter((k) => heldSeats(k).includes(next));
  const sat = swap.filter((k) => getSourceSlot(k) === next);
  const trade = (s) => (s === cur ? next : s === next ? cur : s);
  if (swap.length > 0) for (const k of new Set([key, ...ownSeatLists.keys()])) {
    learnedSeats.set(k, trade(learnedSeats.get(k)));
    setOwnSeats(k, ownSeatList(k).map(trade));
  }
  lastActiveSource = key;
  setSourceSlot(key, next, { save: true, toast: true });
  for (const k of sat) if (getSourceSlot(k) !== cur) setSourceSlot(k, cur); // 자동 자리인 패드는 위에서 이미 비켜남: 직접 고른 자리로 굳히지 않음
  if (swap.length > 0) showSlotToast(`${slotName(cur)} ↔ ${slotName(next)}`);
}

function cycleSourceSlot(key, delta) {
  const count = slotCount();
  if (count <= 1 || role !== 'admin') return false; // 자리 링크는 서버가 준 자리뿐
  const cur = getSourceSlot(key);
  const order = Array.from({ length: count - 1 }, (_, i) => (cur + delta * (i + 1) + count) % count); // 가는 방향으로 가까운 자리부터
  // 자리를 둘 이상 맡은 패드는 그 사이만. 아니면 빈 자리 → 이 기기의 다른 패드 자리(그 패드와 맞바꿈) → 다른 기기가 하는 자리. 키보드 · 터치에게는 이 기기 패드의 자리도 빈 자리
  const own = ownSeats(key), taken = otherPads(key).flatMap(heldSeats);
  const next = order.find((s) => (own.length > 0 ? own.includes(s) : !taken.includes(s) && !otherClaimersCount(slotsInfo[s]))) ?? order.find((s) => taken.includes(s)) ?? order[0];
  const from = leftSeats.get(key) ?? cur;
  moveSource(key, next);
  if (own.length === 0 && taken.length > 0) leftSeats.set(key, from); // 여기서 버튼을 누르면 두 자리를 함께 맡음(learnSeat)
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
const SEAT_TOAST_MS = 2500; // 어느 패드가 어느 자리로 갔는지
function showSlotToast(text, ms = 1000) {
  if (!slotToast || document.querySelector('dialog[open]')) return;
  clearTimeout(toastTimer);
  if (supportsPopover) {
    try { if (!slotToast.matches(':popover-open')) slotToast.showPopover(); } catch {}
  } else {
    slotToast.classList.add('show');
  }
  slotToast.textContent = text;
  toastTimer = setTimeout(hideSlotToast, ms);
}

function openConfirm({ title, msg, okLabel, action }) {
  window.resetKeyboardInput?.();
  window.resetTouchInput?.();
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

// 페어링 중인 자리는 페어링을 취소
function sendReconnect(...sids) {
  if (ws?.readyState !== WebSocket.OPEN) return;
  for (const sid of sids) {
    const msg = slotsInfo[sid]?.pairing ? { pair: false } : { reconnect: true };
    ws.send(JSON.stringify(isMultiSlot() ? { ...msg, s: sid } : msg));
  }
  if (settingsDlg.open) settingsDlg.close(); // 다시 페어링과 같게: 닫고 결과(상태 줄)를 보게
  showSlotToast(t('reconnecting'));
}
// 끊긴 자리: 첫 화면에 글자로 보이고, 있을 때만 나오는 버튼이 모두 다시 이음
let lostSeats = [];
reconnectBtn.addEventListener('click', () => sendReconnect(...lostSeats));

// 자리마다 한 줄(이름 · 종류 · 상태 · 고치는 버튼 하나)과, 같은 상태를 줄인 첫 화면의 글자 · 버튼. 줄은 새로 만들지 않고 글자만 고침(초점이 남게)
function renderSeatLines() {
  const focused = document.activeElement; // 숨긴 뒤에는 브라우저가 이미 초점을 떼어 놓음
  const multi = isMultiSlot();
  const slot = (i) => (multi ? slotName(i) : '');
  while (seatLines.children.length > slotsInfo.length) seatLines.lastChild.remove();
  slotsInfo.forEach((info, i) => {
    if (!seatLines.children[i]) {
      const el = (tag, className) => Object.assign(document.createElement(tag), { className });
      const li = el('li', 'seat-line'), meta = el('div', 'slot-meta'), btn = el('button', 'action-btn');
      btn.type = 'button';
      btn.addEventListener('click', () => sendReconnect(i));
      meta.append(el('span', 'slot-mode-txt'), el('span', 'slot-badge'), el('span', 'slot-game'));
      li.append(el('span', 'slot-tag'), meta, btn);
      seatLines.append(li);
    }
    const [tag, meta, btn] = seatLines.children[i].children;
    const [modeTxt, badge, gameEl] = meta.children;
    const kind = slotStateKind(info), game = gameNumber(i);
    tag.hidden = modeTxt.hidden = !multi;
    setText(tag, slotName(i));
    setText(modeTxt, modeLabel(info.mode || 'pro'));
    badge.className = `slot-badge ${kind}`;
    const why = info.fail && t(`fail_${info.fail.why}`).split(' (')[0]; // 괄호 설명을 뺀 짧은 이유
    setText(badge, why ? (multi ? why : `${t('slotState_disconnected')} · ${why}`) : slotStateText(info));
    gameEl.hidden = !game;
    setText(gameEl, game ? t('seatNumber', { n: game }) : '');
    const [key, aria] = info.pairing ? ['cancel', 'slotPairCancelAria'] : ['reconnect', 'slotReconnect']; // 거절도 늘 페어링 문제는 아니라 먼저 다시 연결. 다시 페어링은 이 목록 아래에 있음
    btn.hidden = kind === 'connected' || info.mode === 'usb';
    btn.disabled = info.state === 'initializing' && !info.fail; // 이유를 알면 서버가 정한 다음 때(게임이 받지 않는 자리는 몇 분 뒤)를 기다리지 않고 지금 이을 수 있음
    setText(btn, t(key));
    btn.setAttribute('aria-label', t(aria, { slot: slot(i) }).trim());
  });
  numberHint.hidden = !slotsInfo.some((_, i) => gameNumber(i));
  // 게임이 받지 않는 자리는 다시 이어도 그대로라 끊김으로 세지 않음. 이 기기가 쓰는 자리면 종류를 바꿔야 할 수 있어 알림
  const isKicked = (i) => slotsInfo[i]?.fail?.why === 'kicked';
  const kicked = (multi ? computeClaimedSeats() : [0]).filter(isKicked);
  kickedHint.hidden = !kicked.length;
  // 페어링 중인 자리와 다시 연결이 없는 USB 자리도 뺌. 다시 만들거나 차례를 기다리거나(initializing) 부르는 동안은 보이던 대로 두어 버튼이 깜빡이지 않게
  lostSeats = [...slotsInfo.keys()].filter((i) => slotsInfo[i].mode !== 'usb' && !slotsInfo[i].pairing && !isKicked(i)
    && (slotStateKind(slotsInfo[i]) === 'disconnected' || (['initializing', 'reconnecting'].includes(slotsInfo[i].state) && lostSeats.includes(i))));
  const n = lostSeats.length, [first] = lostSeats;
  seatsSum.classList.toggle('bad', kicked.length + n > 0);
  setText(seatsSum, kicked.length > 1 ? t('seatsKicked', { n: kicked.length })
    : kicked.length ? t(multi ? 'seatKicked' : 'switchKicked', { slot: slot(kicked[0]) })
    : n > 1 ? t('seatsLost', { n })
    : n ? t(slotsInfo[first].fail?.why === 'refused' ? 'seatRefused' : 'seatLost', { slot: slot(first) }).trim()
    : t('sumSeats'));
  reconnectBtn.hidden = !n;
  setText(reconnectBtn, n > 1 ? t('slotsReconnect', { n }) : multi && n ? t('slotReconnect', { slot: slot(first) }) : t('reconnectNow'));
  if (focused?.hidden) (settingsBack.offsetParent ? settingsBack : settingsClose).focus(); // 초점이 있던 버튼이 저절로 사라지면 머리줄로
}

// 스위치 깨우기: 서버가 절전(재접속 주소는 있는데 연결 안 됨)으로 보고 깨우기가 등록돼 있으면 버튼을 화면 가운데에 보임
const wakeBtn = document.getElementById('wakeBtn');
const wakeRegBtn = document.getElementById('wakeRegBtn');
const wakeRegVal = document.getElementById('wakeRegVal');
const wakeRegHint = document.getElementById('wakeRegHint');
const WAKE_WAIT_MS = 20000; // 깨운 뒤 서버의 재접속 두 번(바로, 15초 뒤)을 기다리는 시간
let wakeInfo = { reg: false, scan: false, asleep: false };
let wakeSentAt = 0; // 깨우기를 보낸 시각 (0 = 기다리는 것 없음)
let wakeRegKey = 'wakeRegHint';
// 상태는 바뀐 것이 없어도 매초 옴. 누르는 동안 버튼의 글자를 다시 쓰면 사파리가 그 눌림을 버리므로 다를 때만 씀
function setText(el, text) {
  if (el.textContent !== text) el.textContent = text;
}
function setI18n(el, key) {
  if (el.dataset.i18n !== key) { el.dataset.i18n = key; el.textContent = t(key); }
}
function syncWakeUi() {
  const refused = !wakeInfo.asleep && slotsInfo.find((s) => s.fail?.why === 'refused'); // 깨어났지만 거절한 자리: 다시 눌러도 소용없음
  if (wakeSentAt && !wakeInfo.asleep && !refused && slotsInfo.some((s) => s.state === 'connected')) { wakeSentAt = 0; showSlotToast(t('wakeDone'), 3000); }
  if (wakeSentAt && performance.now() - wakeSentAt >= WAKE_WAIT_MS) { wakeSentAt = 0; showSlotToast(refused ? failText(refused.fail) : t('wakeNoConn'), 4000); }
  wakeBtn.hidden = !(wakeInfo.reg && wakeInfo.asleep);
  wakeBtn.disabled = wakeSentAt > 0;
  setI18n(wakeBtn, wakeSentAt ? 'wakeSending' : 'wakeSwitch');
  setText(wakeRegVal, t(wakeInfo.reg ? 'wakeRegOn' : 'wakeRegOff'));
  wakeRegBtn.disabled = wakeInfo.scan;
  setI18n(wakeRegHint, wakeInfo.scan ? 'wakeRegScan' : wakeInfo.reg && wakeRegKey === 'wakeRegHint' ? '' : wakeRegKey); // 방법은 등록 전에만
}
wakeBtn.addEventListener('click', () => {
  if (ws?.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({ wake: true }));
  wakeSentAt = performance.now();
  syncWakeUi();
  setTimeout(syncWakeUi, WAKE_WAIT_MS);
});
wakeRegBtn.addEventListener('click', () => {
  if (ws?.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({ wake_reg: true }));
  wakeInfo = { ...wakeInfo, scan: true };
  syncWakeUi();
});
const wakeHelpDlg = document.getElementById('wakeHelpDlg');
document.getElementById('wakeHelpBtn').addEventListener('click', () => wakeHelpDlg.showModal());
document.getElementById('wakeHelpClose').addEventListener('click', () => wakeHelpDlg.close());
window.addEventListener('langchange', syncWakeUi);
syncWakeUi();

// 설정의 '이 기기의 패드' 단과 자리별 종류: 2자리 이상일 때만 표시, 1자리일 때는 단일 컨트롤러 UI
let lastSourcesSig = '';
let lastCardsSig = '';
const MODE_OPTS = ['pro', 'joycon_l', 'joycon_r'];

const LIVE_ROW_MS = 1500; // 방금 누른 패드의 줄을 밝혀 두는 시간
// 패드마다 한 줄: 이름과 맡은 자리(지금 자리만 굵게)
function renderSlotSources(pads = getPads()) {
  if (!isMultiSlot()) return;
  if (turnFollowOpt) turnFollowOpt.checked = isTurnFollowOn(pads);
  const rows = [...pads.map(gpKey), KBD_TOUCH_KEY].map((key) => ({ key, name: sourceName(key, pads), now: getSourceSlot(key), seats: heldSeats(key) }));
  const sig = JSON.stringify(rows);
  if (sig !== lastSourcesSig) {
    lastSourcesSig = sig;
    slotSourcesEl.replaceChildren(...rows.map(({ name, now, seats }) => {
      const row = Object.assign(document.createElement('li'), { className: 'field' });
      const val = Object.assign(document.createElement('span'), { className: 'slot-seats' });
      val.append(...seats.map((s) => {
        const el = Object.assign(document.createElement(s === now ? 'strong' : 'span'), { textContent: slotName(s) });
        if (s === now) el.setAttribute('aria-current', 'true');
        return el;
      }));
      row.append(Object.assign(document.createElement('span'), { textContent: name }), val);
      return row;
    }));
  }
  rows.forEach(({ key }, i) => slotSourcesEl.children[i].classList.toggle('live', key === lastActiveSource && performance.now() - pressedAt < LIVE_ROW_MS));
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
      badge.textContent = slotStateText(info);
    }
    const modeTxt = card.querySelector('.slot-mode-txt');
    if (modeTxt) modeTxt.textContent = modeLabel(info.mode || 'pro');
    const usersEl = card.querySelector('.slot-users');
    if (usersEl) usersEl.textContent = t('slotUsers', { n: info.users ?? 0 });
    const claimedEl = card.querySelector('.slot-claimed');
    if (claimedEl) {
      const others = otherClaimersCount(info);
      claimedEl.hidden = others <= 0;
      if (others > 0) claimedEl.textContent = t('seatOtherDevices', { n: others });
    }
    const sel = card.querySelector('select[data-slot-mode]'), was = sel?.dataset.was; // '' 는 다시 연결된 뒤(ws.onopen): 초점이 있어도 고침
    if (sel && was !== info.mode) {
      delete sel.dataset.was;
      if (!modeDlg.open && (was === '' || document.activeElement !== sel) && info.mode) sel.value = info.mode;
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
    const claimedEl = document.createElement('span');
    claimedEl.className = 'slot-claimed';
    claimedEl.hidden = true;
    meta.append(badge, modeTxt, usersEl, claimedEl);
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
  padCol.hidden = slotTypes.hidden = !multi;
  setPageName('pageSeats', multi ? 'secSeats' : 'secSwitch');
  renderSeatLines();
  if (singleModeField) singleModeField.hidden = multi;
  if (pairBtn) pairBtn.hidden = multi;
  if (!multi) {
    lastCardsSig = '';
    return;
  }
  renderSlotSources();
  renderSlotCards(force);
}

qualitySel.addEventListener('change', () => {
  if (ws?.readyState !== WebSocket.OPEN) {
    qualitySel.value = quality ?? '1080p60';
    return;
  }
  ws.send(JSON.stringify({ quality: qualitySel.value })); // 영상은 서버가 qualityNow 를 알릴 때 옮김 (다른 기기와 같은 길)
});

// 자동 화질 조절: 서버가 이 기기의 보고(checkNet)를 보고 이 기기의 프리셋을 내리고 올림 (인코더가 화질 하나만 내보내면 모든 기기가 함께).
// 스위치와 고른 프리셋은 서버 설정이라 모든 기기에 같이 적용
function qualityLabel(q) { return t(`qualityOpt_${q.replace('-', '_')}`).split(' (')[0]; }
function syncAutoqUi() {
  autoqOpt.checked = (autoq ?? 'on') === 'on';
  const lowered = autoqOpt.checked && quality && qualityNow && qualityNow !== quality;
  autoqHint.textContent = lowered ? t('autoqNow', { q: qualityLabel(qualityNow) }) : '';
}
autoqOpt.addEventListener('change', () => {
  if (ws?.readyState !== WebSocket.OPEN) { syncAutoqUi(); return; }
  autoq = autoqOpt.checked ? 'on' : 'off';
  ws.send(JSON.stringify({ autoq }));
  syncAutoqUi();
});

lowlatOpt?.addEventListener('change', () => {
  if (ws?.readyState !== WebSocket.OPEN) {
    lowlatOpt.checked = (lowlat ?? 'on') === 'on';
    return;
  }
  const next = lowlatOpt.checked ? 'on' : 'off';
  lowlat = next;
  ws.send(JSON.stringify({ lowlat: next }));
  // 인코더 재시작 직후 새 스트림에 바로 붙도록 한 번 재연결 유도
  pc?.retry();
});

if (avUnsyncOpt) { // 스위치는 "소리와 화면 맞추기": 저장하는 값(맞추지 않으면 1)과 반대
  avUnsyncOpt.checked = !avUnsync;
  avUnsyncOpt.addEventListener('change', () => {
    avUnsync = !avUnsyncOpt.checked;
    writeStorage('avUnsync', avUnsync ? '1' : '0');
    renderStats();
    restartVideo(0);
  });
}

const jbufSel = document.getElementById('jbufSel');
if (jbufSel) {
  jbufSel.value = jbufPref;
  jbufSel.addEventListener('change', () => {
    jbufPref = jbufSel.value;
    writeStorage('jbuf', jbufPref);
    applyJbuf();
  });
}

videoOffOpt.checked = videoOff;
videoOffOpt.addEventListener('change', () => {
  videoOff = videoOffOpt.checked;
  writeStorage('videoOff', videoOff ? '1' : '0');
  restartVideo(0);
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
    const sel = slotCardsEl?.querySelector(`select[data-slot-mode="${sid}"]`);
    if (ok) {
      ws.send(JSON.stringify(isMultiSlot() ? { mode: action.value, s: sid } : { mode: action.value }));
      if (sel) sel.dataset.was = slotsInfo[sid]?.mode; // 서버가 자리를 다시 만들기 전의 상태에 고른 종류가 되돌아가 보이지 않게
    } else if (isMultiSlot()) {
      if (sel) sel.value = slotsInfo[sid]?.mode ?? 'pro';
    } else {
      modeSel.value = mode ?? 'pro';
    }
  } else if (action.type === 'linkDel') {
    if (ok) ws.send(JSON.stringify({ link_del: action.value }));
  } else if (action.type === 'tpReset') {
    if (choice === 'ok') window.resetTouchLayout?.(); // 이 기기 안의 일이라 서버 연결과 무관
  } else if (action.type === 'mlUnpair') {
    if (ok) ws.send(JSON.stringify({ ml: 'unpair', id: action.value }));
  } else if (action.type === 'pair' && ok) {
    ws.send(JSON.stringify(isMultiSlot() ? { pair: true, s: sid } : { pair: true }));
    if (settingsDlg.open) settingsDlg.close();
  }
});

// --- 입력 전용 WebRTC DataChannel (UDP 우선, 불가/끊김 시 자동 WS 폴백) ---
let inputPc = null;
let inputDc = null;
let dcUnavailable = false;
let dcRetryTimer = null;
let inputSeq = 0;

const isDcOpen = () => Boolean(inputDc && inputDc.readyState === 'open');
const currentInputPath = () => t(isDcOpen() ? 'inputPath_dc' : 'inputPath_ws');

function closeInputDc() {
  clearTimeout(dcRetryTimer);
  dcRetryTimer = null;
  const dc = inputDc;
  const dpc = inputPc;
  inputDc = null;
  inputPc = null;
  if (dc) { try { dc.close(); } catch {} }
  if (dpc) { try { dpc.close(); } catch {} }
  syncMotionSendLoop();
  renderStats();
}

function scheduleInputDcRetry() {
  if (dcUnavailable || ws?.readyState !== WebSocket.OPEN || dcRetryTimer) return;
  dcRetryTimer = setTimeout(() => {
    dcRetryTimer = null;
    startInputDc();
  }, 5000);
}

async function startInputDc() {
  if (dcUnavailable || typeof RTCPeerConnection !== 'function' || ws?.readyState !== WebSocket.OPEN) return;
  closeInputDc();
  const turn = { close() {} };
  inputPc = turn;
  const servers = await getIceServers();
  if (inputPc !== turn || ws?.readyState !== WebSocket.OPEN) return;
  const dpc = newPeer(servers);
  inputPc = dpc;
  const dc = dpc.createDataChannel('input', { ordered: false, maxRetransmits: 0 });
  inputDc = dc;
  const onDrop = () => {
    if (inputPc !== dpc) return;
    closeInputDc();
    scheduleInputDcRetry();
  };
  dc.onopen = () => {
    if (inputDc !== dc) return;
    syncMotionSendLoop();
    if (statsOn) sendInputPing();
    renderStats();
  };
  dc.onmessage = (e) => {
    try {
      const m = JSON.parse(e.data);
      handlePong(m);
      handleRumbleMessage(m);
    } catch {}
  };
  dc.onclose = onDrop;
  dc.onerror = onDrop;
  dpc.onconnectionstatechange = () => {
    const s = dpc.connectionState;
    if (s === 'failed' || s === 'disconnected' || s === 'closed') onDrop();
  };
  try {
    await dpc.setLocalDescription(await dpc.createOffer());
    await new Promise((done) => {
      if (dpc.iceGatheringState === 'complete') return done();
      dpc.onicegatheringstatechange = () => dpc.iceGatheringState === 'complete' && done();
      setTimeout(done, 1500);
    });
    if (inputPc !== dpc || ws?.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({
      dc_offer: {
        type: dpc.localDescription.type,
        sdp: dpc.localDescription.sdp,
      },
    }));
  } catch (err) {
    console.warn(err);
    onDrop();
  }
}

// --- 통계 오버레이 (WebRTC inbound-rtp + rVFC 표시 지연 + 입력 경로/RTT) ---
let statsOn = readStorage('stats') === '1';
let statsTimer = null;
let prevStats = null;
const EMPTY_STATS = () => ({
  res: '-', fps: '-', bitrate: '-', dec: '-',
  vrtt: '-', jitter: '-', buf: '-', loss: '-',
  decMs: '-', procMs: '-', dispMs: '-',
  freezes: '-', drop: '-', nack: '-', pli: '-',
});
let lastStats = EMPTY_STATS();
let inputRtt = null;
let rvfcId = null;
let rvfcSum = 0;
let rvfcCount = 0;

// --- 구간별 지연: 통계 오버레이가 켜져 있는 동안 1초마다 모은 값의 최근 60초 p50 · p95 ---
// 캡처 · 인코딩 구간은 브라우저가 잴 수 없어 빠짐 (docs/latency.md)
const SEG_WINDOW_MS = 60000;
let segSamples = {}; // 구간 이름 → [{ t, v }]
function percentile(values, p) { // 가장 가까운 순위 방식. 값이 없으면 NaN
  const s = values.filter(Number.isFinite).sort((a, b) => a - b);
  return s.length ? s[Math.max(0, Math.ceil((p / 100) * s.length) - 1)] : NaN;
}
console.assert(Number.isNaN(percentile([], 50)) && percentile([5], 95) === 5 && percentile([3, 1, NaN, 2, 4], 50) === 2, 'percentile: empty, one, median');
function segPush(key, v, now = performance.now()) {
  if (statsOn && Number.isFinite(v)) (segSamples[key] ??= []).push({ t: now, v });
}
function segValues(key, now = performance.now()) {
  const kept = (segSamples[key] ?? []).filter((s) => now - s.t <= SEG_WINDOW_MS);
  segSamples[key] = kept;
  return kept.map((s) => s.v);
}
// 'p50/p95' 글. 이 브라우저가 주지 않는 값(또는 아직 못 잰 값)은 '—'
function segText(key, now) {
  const vals = segValues(key, now);
  const f = (x) => (x < 10 ? x.toFixed(1) : String(Math.round(x)));
  return vals.length ? `${f(percentile(vals, 50))}/${f(percentile(vals, 95))}` : '—';
}
function segVars(now = performance.now()) {
  const drops = segValues('drop', now);
  return {
    rtt: segText('rtt', now), jitter: segText('jitter', now), buf: segText('buf', now), dec: segText('dec', now),
    input: segText('input', now), drop: drops.length ? drops.reduce((a, b) => a + b, 0) : '—',
  };
}

function stopRvfc() {
  if (rvfcId !== null && typeof video.cancelVideoFrameCallback === 'function') {
    try { video.cancelVideoFrameCallback(rvfcId); } catch {}
  }
  rvfcId = null;
  rvfcSum = 0;
  rvfcCount = 0;
}

function startRvfc() {
  if (!statsOn || document.hidden || rvfcId !== null) return;
  if (typeof video.requestVideoFrameCallback !== 'function') return;
  const onFrame = (_now, meta) => {
    rvfcId = null;
    if (!statsOn || document.hidden) return;
    if (meta && Number.isFinite(meta.expectedDisplayTime) && Number.isFinite(meta.receiveTime)) {
      const d = meta.expectedDisplayTime - meta.receiveTime;
      if (d >= 0 && d < 5000) {
        rvfcSum += d;
        rvfcCount++;
      }
    }
    rvfcId = video.requestVideoFrameCallback(onFrame);
  };
  rvfcId = video.requestVideoFrameCallback(onFrame);
}

function sendInputPing() {
  const payload = JSON.stringify({ ping: performance.now() });
  if (isDcOpen()) {
    try { inputDc.send(payload); return; } catch {}
  }
  if (ws?.readyState === WebSocket.OPEN) ws.send(payload);
}

function handlePong(m) {
  if (m && typeof m.pong === 'number' && Number.isFinite(m.pong)) {
    const rtt = performance.now() - m.pong;
    if (rtt >= 0 && rtt < 10000) {
      inputRtt = rtt;
      segPush('input', rtt);
      renderStats();
    }
  }
}

function formatBitrate(bps) {
  if (!Number.isFinite(bps) || bps < 0) return '-';
  return bps >= 1e6 ? `${(bps / 1e6).toFixed(1)} Mbps` : `${Math.round(bps / 1e3)} kbps`;
}

function intervalAvgMs(same, curSum, curCnt, prevSum, prevCnt) {
  if (same && Number.isFinite(curSum) && Number.isFinite(curCnt) &&
      Number.isFinite(prevSum) && Number.isFinite(prevCnt)) {
    const ds = curSum - prevSum;
    const dc = curCnt - prevCnt;
    if (ds >= 0 && dc > 0) return (ds / dc) * 1000;
  }
  if (Number.isFinite(curSum) && Number.isFinite(curCnt) && curCnt > 0) {
    return (curSum / curCnt) * 1000;
  }
  return NaN;
}

function renderStats() {
  if (!statsOn) return;
  const rtt = Number.isFinite(inputRtt) ? inputRtt.toFixed(1) : '-';
  const path = currentInputPath();
  const avSync = t(avUnsync ? 'avSync_off' : 'avSync_on');
  const netKey = `jbufNet_${netInfo?.type}`;
  const net = i18n.has(netKey) ? t(netKey) : (netInfo?.type || '-');
  statsEl.textContent = [
    t('statsLine1', lastStats),
    t('statsLine2', lastStats),
    t('statsLine3', lastStats),
    t('statsLine5', { ...lastStats, jbuf: jbufMs(), net }),
    t('statsLine4', { path, rtt, avSync }),
    t('statsLine6', segVars()),
    t('statsLine7'),
  ].join('\n');
}

async function sampleStats() {
  if (!statsOn || document.hidden) { prevStats = null; return; }
  startRvfc();
  sendInputPing();
  const dispMs = rvfcCount > 0 ? rvfcSum / rvfcCount : NaN;
  rvfcSum = 0;
  rvfcCount = 0;
  const curPc = pc;
  if (!curPc || curPc.connectionState !== 'connected') {
    prevStats = null;
    lastStats = EMPTY_STATS();
    renderStats();
    return;
  }
  try {
    const report = await curPc.getStats();
    let v = null;
    let selectedPairId = null;
    let fallbackPair = null;
    report.forEach((r) => {
      if (r.type === 'inbound-rtp' && (r.kind ?? r.mediaType) === 'video') v = r;
      else if (r.type === 'transport' && r.selectedCandidatePairId) selectedPairId = r.selectedCandidatePairId;
      else if (r.type === 'candidate-pair' && r.state === 'succeeded' && (r.nominated || r.selected)) fallbackPair = r;
    });
    if (!v || curPc !== pc) return;
    const pair = (selectedPairId && report.get(selectedPairId)) || fallbackPair;
    const vrttMs = Number.isFinite(pair?.currentRoundTripTime) ? pair.currentRoundTripTime * 1000 : NaN;
    const same = prevStats && prevStats.pc === curPc && v.timestamp > prevStats.ts;
    let bps = NaN;
    if (same && Number.isFinite(v.bytesReceived) && v.bytesReceived >= prevStats.bytes) {
      bps = ((v.bytesReceived - prevStats.bytes) * 8) / ((v.timestamp - prevStats.ts) / 1000);
    }
    const bufMs = intervalAvgMs(same, v.jitterBufferDelay, v.jitterBufferEmittedCount, prevStats?.jbDelay, prevStats?.jbCount);
    const decMs = intervalAvgMs(same, v.totalDecodeTime, v.framesDecoded, prevStats?.decodeTime, prevStats?.framesDecoded);
    const procMs = intervalAvgMs(same, v.totalProcessingDelay, v.framesDecoded, prevStats?.procDelay, prevStats?.framesDecoded);
    segPush('rtt', vrttMs);
    segPush('jitter', v.jitter * 1000);
    if (same) { // 첫 값은 연결 뒤 전체 평균이라 60초 창에 넣지 않음
      segPush('buf', bufMs);
      segPush('dec', decMs);
      segPush('drop', Math.max(0, v.framesDropped - prevStats.dropped)); // 이 1초 동안 버린 프레임
    }
    prevStats = {
      pc: curPc,
      ts: v.timestamp,
      bytes: v.bytesReceived ?? 0,
      jbDelay: v.jitterBufferDelay,
      jbCount: v.jitterBufferEmittedCount,
      decodeTime: v.totalDecodeTime,
      procDelay: v.totalProcessingDelay,
      framesDecoded: v.framesDecoded,
      dropped: v.framesDropped,
    };
    const w = v.frameWidth || video.videoWidth;
    const h = v.frameHeight || video.videoHeight;
    const dec = typeof v.decoderImplementation === 'string' && v.decoderImplementation.trim()
      ? v.decoderImplementation.trim() : '-';
    lastStats = {
      res: w && h ? `${w}×${h}` : '-',
      fps: Number.isFinite(v.framesPerSecond) ? Math.round(v.framesPerSecond) : '-',
      bitrate: formatBitrate(bps),
      dec,
      vrtt: Number.isFinite(vrttMs) ? vrttMs.toFixed(1) : '-',
      jitter: Number.isFinite(v.jitter) ? (v.jitter * 1000).toFixed(1) : '-',
      buf: Number.isFinite(bufMs) ? bufMs.toFixed(1) : '-',
      loss: Number.isFinite(v.packetsLost) ? v.packetsLost : '-',
      decMs: Number.isFinite(decMs) ? decMs.toFixed(1) : '-',
      procMs: Number.isFinite(procMs) ? procMs.toFixed(1) : '-',
      dispMs: Number.isFinite(dispMs) ? dispMs.toFixed(1) : '-',
      // 누적 횟수 (연결 후). 브라우저가 주지 않는 값은 '-'
      freezes: v.freezeCount ?? '-',
      drop: v.framesDropped ?? '-',
      nack: v.nackCount ?? '-',
      pli: v.pliCount ?? '-',
    };
    renderStats();
  } catch {}
}

// --- 네트워크 불안정 표시: 통계 창을 켜지 않아도 5초마다 영상 패킷 손실·왕복 시간과 입력 왕복 시간을 봄 ---
const netWarnEl = document.getElementById('netWarn');
const NET_BAD_LOSS = 0.02; // 최근 10초 손실 2% 이상
const NET_BAD_RTT_MS = 150;
// 손실 2% 회선에서도 잰 값은 ±0.3%p 쯤 흔들려 기준을 계속 오르내리므로 % 단위로 반올림
function lossRate(lost, received) { return lost > 0 ? Math.round(100 * lost / (lost + received)) / 100 : 0; }
function isNetBad(lost, received, videoRttMs, inputRttMs) {
  return lossRate(lost, received) >= NET_BAD_LOSS || videoRttMs >= NET_BAD_RTT_MS || inputRttMs >= NET_BAD_RTT_MS;
}
console.assert(!isNetBad(0, 3000, 20, 15) && !isNetBad(0, 0, NaN, null), 'isNetBad: good or unknown');
console.assert(isNetBad(51, 2949, 20, 15) && !isNetBad(42, 2958, 20, 15) && isNetBad(0, 3000, 150, 15) && isNetBad(0, 0, NaN, 200), 'isNetBad: loss, video rtt, input rtt');
async function checkNet(closing = false) { // closing: 화면이 멈춰 곧 끊을 연결
  if (document.hidden) { if (pc) pc.seen = []; return; } // 돌아오면 그때부터 다시 셈
  if (!statsOn) sendInputPing(); // 통계 창이 꺼져 있으면 입력 왕복 시간을 여기서 잼 (다음 검사 때 반영)
  const cur = pc?.connectionState === 'connected' ? pc : null; // 컨트롤러 전용 모드에서는 입력 왕복 시간만
  let lost = 0, received = 0, videoRtt = NaN, twice = 0, video = {};
  const report = cur ? await cur.getStats().catch(() => null) : null;
  report?.forEach((r) => {
    if (r.type === 'inbound-rtp') {
      twice -= r.packetsReceived ?? 0;
      // 다시 받아 메운 패킷은 packetsLost 에서 도로 빠지므로(같은 SSRC 로 다시 옴) 다시 보내 달라고 한 횟수도 손실로 셈
      if ((r.kind ?? r.mediaType) === 'video') { video = r; lost = (r.packetsLost ?? 0) + (r.nackCount ?? 0); received = r.packetsReceived ?? 0; }
    } else if (r.type === 'transport') twice += r.packetsReceived ?? 0;
    else if (r.type === 'remote-outbound-rtp') twice -= r.reportsSent ?? NaN;
    else if (r.type === 'candidate-pair' && r.state === 'succeeded' && (r.nominated || r.selected) && Number.isFinite(r.currentRoundTripTime)) videoRtt = r.currentRoundTripTime * 1000;
  });
  // seen: 이 연결에서 앞서 잰 누적값 [10초 전, 5초 전]. 5초만 보면 낮은 화질은 패킷이 적어 손실 1% 회선도 가끔 2% 로 나오고, 그때마다 화질을 올릴 때가 미뤄짐
  const now = { t: performance.now(), lost, received, rtt: videoRtt, twice, video }, fresh = !cur?.seen, seen = cur?.seen ?? [{ t: now.t - 5000, lost: 0, received: 0, twice: 0, video: {} }];
  // 막 연결한 것은 잰 시간이 짧아 다음 검사부터 셈. 느린 회선에서는 연결이 5초를 못 버티므로 끊기 직전에는 그래도 보고 (보고가 없으면 서버는 좋은 연결로 봄)
  const base = fresh && !closing ? now : seen[0] ?? now;
  const dLost = Math.max(0, lost - base.lost), dRecv = Math.max(0, received - base.received);
  netWarnEl.hidden = !isNetBad(dLost, dRecv, videoRtt, inputRtt);
  // 자동 화질 조절용 보고
  if (cur && dLost + dRecv > 0 && ws?.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ net: { loss: lossRate(dLost, dRecv), rtt: Number.isFinite(videoRtt) ? Math.round(videoRtt) : null } }));
  }
  if (report) cur.seen = [...seen, now].slice(-2);
  if (cur === pc && dRecv > 0) growJbuf(base, now, dLost, Math.min(videoRtt, seen.at(-1).rtt)); // 왕복은 와이파이에서 잠깐씩 튀므로 잇달아 잰 둘 중 작은 값
}
// 수신 버퍼(자동): 늘리면 줄어들 기다림이 잰 시간의 10% 이상이고 화면도 고르지 않으면 늘림. 재 보니 기다림은 손실 없으면 0, 5G 9%까지, LTE 14%부터.
// 늘린 뒤에는 화면이 고르므로 기다림만 보고, 자꾸 오르내리지 않게 5% 까지는 그대로 둠
function growJbuf(base, now, asked, rtt) {
  const d = (key) => now.video[key] - (base.video[key] ?? 0), frames = d('framesDecoded'), mean = d('totalInterFrameDelay') / frames, twice = now.twice - base.twice, grown = jbufNeeds.some(Boolean);
  // 순서만 바뀐 패킷도 바로 다시 보내 달라고 하므로 두 번 옴: 그 수(연결로 온 패킷에서 영상 · 소리 · 보고(RTCP)를 뺀 것)는 뺌. 셀 수 없는 브라우저(파이어폭스는 보고 수를 모름)에서는 빼지 않음
  const late = Math.max(0, asked - (twice > 0 ? twice : 0));
  // 왕복이 길면 다시 온 것을 받기 전에 100ms 남짓마다 또 요청하므로 그만큼 나눔
  const saved = late / Math.ceil(rtt / 110) * (Math.min(rtt, JBUF_MAX_MS) - jbufBase());
  // 화면 간격의 편차(ms): 재 보니 손실 없는 회선은 보통 4~7, 손실 1% 11부터, LTE 15부터
  const rough = 1000 * Math.sqrt(d('totalSquaredInterFrameDelay') / frames - mean ** 2);
  const need = saved >= (grown ? 0.05 : 0.1) * (now.t - base.t) && (grown || rough >= 12);
  jbufNeeds = [...jbufNeeds, need ? Math.round(rtt) : 0].slice(-6);
  applyJbuf();
}
setInterval(checkNet, 5000);

function setStatsEnabled(on, save = true) {
  statsOn = Boolean(on);
  statsOpt.checked = statsOn;
  statsEl.hidden = !statsOn;
  if (save) writeStorage('stats', statsOn ? '1' : '0');
  clearInterval(statsTimer);
  statsTimer = null;
  prevStats = null;
  segSamples = {}; // 끄면 모은 값도 버림
  stopRvfc();
  if (statsOn) {
    startRvfc();
    renderStats();
    sampleStats();
    statsTimer = setInterval(sampleStats, 1000);
  }
}
statsOpt.addEventListener('change', () => setStatsEnabled(statsOpt.checked));
window.addEventListener('langchange', () => {
  renderStats();
  renderSlotsPanel(true);
  renderSeatBar(true);
  syncFullscreenUi();
  syncMotionUi();
  syncAutoqUi();
  syncSettingsSums();
  if (seatDlg?.open) renderSeatPicker(true);
});

// --- 입력: Gamepad API + 터치 + 키보드 → WebSocket ---
// 표준 매핑 인덱스 → Switch 버튼 (기본 위치 기준: 아래=B, 오른쪽=A, 왼쪽=Y, 위=X)
const MAP = ['B', 'A', 'Y', 'X', 'L', 'R', 'ZL', 'ZR', 'MINUS', 'PLUS', 'LS', 'RS',
             'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT', 'HOME', 'CAPTURE'];
// A/B 위치 바꾸기: 라벨 기준(아래=A, 오른쪽=B, 왼쪽=X, 위=Y)
const FACE_SWAP = { A: 'B', B: 'A', X: 'Y', Y: 'X' };
const neutralBase = (sid) => (isMultiSlot() ? { b: [], l: [0, 0], r: [0, 0], s: sid } : { b: [], l: [0, 0], r: [0, 0] });

let swapFace = readStorage('swapAB') === '1';
swapAbOpt.checked = swapFace;
swapAbOpt.addEventListener('change', () => {
  swapFace = swapAbOpt.checked;
  writeStorage('swapAB', swapFace ? '1' : '0');
});

// --- 버튼 재지정 ---
// 패드: gamepad id 별로 표준 인덱스 → Switch 버튼 표(MAP 과 같은 꼴)를 localStorage 'remap:pad:<id>' 에 둠. 없으면 MAP.
// 키보드 표는 keyboard.js(window.keyboardRemap). A/B 위치 바꾸기는 이 표 위에 그대로 얹힘
const PAD_REMAP_PREFIX = 'remap:pad:';
const padMaps = new Map();
function padMap(id) {
  let m = padMaps.get(id);
  if (!m) {
    try { m = JSON.parse(readStorage(PAD_REMAP_PREFIX + id)); } catch {}
    m = Array.isArray(m) ? m.map((b) => (MAP.includes(b) ? b : null)) : MAP;
    padMaps.set(id, m);
  }
  return m;
}
const padActiveMap = (id) => (swapFace ? padMap(id).map((b) => FACE_SWAP[b] ?? b) : padMap(id));
function setPadButton(id, name, idx) {
  const raw = swapFace ? FACE_SWAP[name] ?? name : name;
  const m = [...padMap(id)];
  const old = m.indexOf(raw);
  if (old >= 0) m[old] = m[idx] ?? null; // 그 자리에 있던 버튼과 맞바꿈
  m[idx] = raw;
  padMaps.set(id, m);
  writeStorage(PAD_REMAP_PREFIX + id, JSON.stringify(m));
}
function padRemapKeys() {
  const keys = [];
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && k.startsWith(PAD_REMAP_PREFIX)) keys.push(k);
    }
  } catch {}
  return keys;
}

const remapList = document.getElementById('remapList');
const remapHint = document.getElementById('remapHint');
const remapSum = document.getElementById('remapSum');
const REMAP_LABEL = { LS: 'kbdLS', RS: 'kbdRS', PLUS: 'kbdPlus', MINUS: 'kbdMinus', HOME: 'kbdHome', CAPTURE: 'kbdCapture' };
const DPAD_ARROW = { DPAD_UP: '↑', DPAD_DOWN: '↓', DPAD_LEFT: '←', DPAD_RIGHT: '→' };
const remapName = (b) => (DPAD_ARROW[b] ? `${t('kbdDpad')} ${DPAD_ARROW[b]}` : REMAP_LABEL[b] ? t(REMAP_LABEL[b]) : b);
// 표준 배치(gamepad.mapping === 'standard') 패드는 버튼 번호 대신 그 패드의 버튼 이름을 보임. 12~15 는 방향키
const PAD_NAMES_PS = ['×', '○', '□', '△', 'L1', 'R1', 'L2', 'R2', 'Create', 'Options', 'L3', 'R3', '', '', '', '', 'PS'];
const PAD_NAMES_XBOX = ['A', 'B', 'X', 'Y', 'LB', 'RB', 'LT', 'RT', 'View', 'Menu', 'LS', 'RS', '', '', '', '', 'Xbox'];
function padButtonName(pad, i) {
  if (pad.mapping !== 'standard' || i > 16) return t('remapPadBtn', { n: i + 1 });
  if (i >= 12 && i <= 15) return `${t('kbdDpad')} ${'↑↓←→'[i - 12]}`;
  const kind = detectPadKind(pad.id);
  return kind === 'playstation' ? PAD_NAMES_PS[i] : kind === 'xbox' ? PAD_NAMES_XBOX[i] : `${PAD_NAMES_PS[i]}/${PAD_NAMES_XBOX[i]}`;
}
let remapWait = null;  // 누름을 기다리는 중: { name, held(이미 눌려 있던 패드 버튼) }
let remapBusy = false; // 기다리는 동안과 잡은 패드 버튼을 뗄 때까지 패드 입력을 Switch 로 보내지 않음
let remapPadId = null; // 표에 값을 보일 패드: 마지막으로 버튼을 잡은 패드, 없으면 대표 패드
let remapEatKeyup = '';
function renderRemap(wait = null, hint) {
  remapWait = wait;
  const pad = getPads().find((g) => g.id === remapPadId) ?? primaryPad();
  const map = pad && padActiveMap(pad.id);
  const keep = document.activeElement?.dataset?.remap;
  remapList.replaceChildren(...['A', 'B', 'X', 'Y', ...MAP.slice(4)].map((name) => {
    const row = document.createElement('button');
    row.type = 'button';
    row.className = 'action-btn nav-row';
    row.dataset.remap = name;
    row.setAttribute('aria-pressed', String(wait?.name === name));
    const label = document.createElement('span');
    label.textContent = remapName(name);
    const val = document.createElement('span');
    val.className = 'nav-row-val';
    const parts = [window.keyboardRemap.labels(name).join(' / ')];
    if (map?.includes(name)) parts.push(padButtonName(pad, map.indexOf(name)));
    val.textContent = parts.filter(Boolean).join(' · ');
    row.append(label, val);
    return row;
  }));
  if (keep) remapList.querySelector(`[data-remap="${keep}"]`)?.focus();
  remapHint.textContent = hint ?? (wait ? t('remapWaiting', { name: remapName(wait.name) })
    : t('remapHint') + (pad ? ` ${t('remapPadShown', { pad: gpShortName(pad) })}` : ''));
  remapSum.textContent = t(window.keyboardRemap.custom() || padRemapKeys().length ? 'remapCustom' : 'remapDefault');
}
// 17번(DualSense 터치패드 누름)은 흔들기 전용이라 지정 대상에서 뺌
const pressedPadButtons = () => new Set(getPads().flatMap((p) => p.buttons.map((b, i) => (b.pressed && i !== 17 ? `${p.index}:${i}` : '')).filter(Boolean)));
function remapPoll() {
  const now = pressedPadButtons();
  if (remapWait) {
    const hit = [...now].find((k) => !remapWait.held.has(k));
    remapWait.held = now;
    const [pi, bi] = (hit ?? '').split(':').map(Number);
    const pad = hit && getPads().find((p) => p.index === pi);
    if (pad) {
      setPadButton(pad.id, remapWait.name, bi);
      remapPadId = pad.id;
      renderRemap();
    }
  } else if (now.size === 0) { remapBusy = false; return; }
  requestAnimationFrame(remapPoll);
}
remapList.addEventListener('click', (e) => {
  const name = e.target.closest('[data-remap]')?.dataset.remap;
  if (!name) return;
  if (remapWait?.name === name) { renderRemap(); return; } // 같은 줄을 다시 누르면 취소
  renderRemap({ name, held: pressedPadButtons() });
  if (!remapBusy) { remapBusy = true; requestAnimationFrame(remapPoll); }
});
// 기다리는 동안의 키는 대화상자 단축키(Esc 닫기 · Enter 누름)보다 먼저 가로챔. Tab 은 취소하고 포커스 이동, 브라우저 단축키는 그대로
window.addEventListener('keydown', (e) => {
  if (!remapWait || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.code === 'Tab') { renderRemap(); return; }
  e.preventDefault();
  e.stopImmediatePropagation();
  if (e.repeat) return;
  if (e.code === 'Escape') { renderRemap(); return; }
  remapEatKeyup = e.code; // Space 는 뗄 때 버튼을 눌러 다시 기다리게 되므로 그 뗌도 막음
  if (window.keyboardRemap.set(remapWait.name, e.code)) renderRemap();
  else renderRemap(remapWait, t('remapReserved'));
}, true);
window.addEventListener('keyup', (e) => {
  if (e.code && e.code === remapEatKeyup) { remapEatKeyup = ''; e.preventDefault(); }
}, true);
document.getElementById('remapReset').addEventListener('click', () => {
  window.keyboardRemap.reset();
  padMaps.clear();
  for (const k of padRemapKeys()) removeStorage(k);
  renderRemap();
});
window.addEventListener('langchange', () => renderRemap());
renderRemap();

let deadzonePct = readInt('deadzone', 0, 25, 8);
let deadzone = deadzonePct / 100;
function applyDeadzone(pct, save = true) {
  deadzonePct = Math.max(0, Math.min(25, Math.round(Number(pct) || 0)));
  deadzone = deadzonePct / 100;
  const label = `${deadzonePct}%`;
  deadzoneOpt.value = String(deadzonePct);
  deadzoneOpt.setAttribute('aria-valuetext', label);
  deadzoneVal.textContent = label;
  deadzoneSum.textContent = label;
  if (save) writeStorage('deadzone', String(deadzonePct));
}
deadzoneOpt.addEventListener('input', () => applyDeadzone(deadzoneOpt.value));
// 설정 목록의 한 줄 → 하위 화면(슬라이더). 설정이 다른 경로로 닫히면 함께 닫음
document.getElementById('deadzoneBtn').addEventListener('click', () => deadzoneDlg.showModal());
document.getElementById('deadzoneBack').addEventListener('click', () => deadzoneDlg.close());
settingsDlg.addEventListener('close', () => { if (deadzoneDlg.open) deadzoneDlg.close(); });

const axis = (v) => (!Number.isFinite(v) || Math.abs(v) < deadzone ? 0 : Math.round(v * 100) || 0);
// Android 는 PS 버튼을 시스템이 가로채므로 Create(−) + Options(+) 동시 입력을 HOME 으로 대체
const withHomeCombo = (b) =>
  b.includes('MINUS') && b.includes('PLUS') ? [...b.filter((x) => x !== 'MINUS' && x !== 'PLUS'), 'HOME'] : b;

// 자리 바꾸기 조합: 선택 버튼(−)을 누른 채 L/R. 조합인지 알 수 없는 동안은 − 를 미룸
const SELECT_HOLD_MS = 800; // 이만큼 누르고 있으면 그때부터 − 를 누른 것으로 보냄
const SELECT_TAP_MS = 80;   // 그전에 떼면 이만큼 − 를 누른 것으로 보냄
// 지금 눌린 것: sel 선택 버튼, l · r, ls 왼쪽 스틱, chord 선택 버튼과 다른 조합이 되는 버튼(+ 는 HOME, R3 는 흔들기). 반환값: 옮길 방향 -1 | 0 | 1
// st.sel: '' 안 누름 | 'wait' 미루는 중 | 'held' 길게 눌러 보내는 중 | 'game' 뗄 때까지 게임 조작 | 'combo' 다 뗄 때까지 안 보냄
function seatComboStep(st, { sel, l, r, ls, chord }, now) {
  const newL = l && !st.prevL, newR = r && !st.prevR;
  if (!sel) {
    if (st.sel === 'wait') st.tapUntil = now + SELECT_TAP_MS;
    if (st.sel !== 'combo' || !(l || r || ls)) st.sel = '';
    return 0;
  }
  if (!st.sel) {
    st.at = now;
    st.tapUntil = 0; // 방금 뗀 − 를 아직 보내는 중이면 거기서 끝냄
    st.sel = (l && !newL) || (r && !newR) ? 'game' : 'wait'; // L/R 을 먼저 누르고 있었으면 게임 조작
  }
  const open = st.sel === 'wait' || st.sel === 'held';
  if (ls || (open && (newL || newR))) st.sel = 'combo'; // ls: 왼쪽 스틱까지 누르던 예전 조합도 그대로 됨
  else if (open && chord) st.sel = 'game';
  else if (open && now - st.at >= SELECT_HOLD_MS) st.sel = 'held';
  return st.sel === 'combo' ? newR - newL : 0;
}

// 자리별 진동: 해당 자리로 입력 중인 게임패드/소스에 대해서만 재생 (켜져 있는 동안 60ms 마다 유지)
const slotRumble = new Map(); // slotId -> { amp: [l, r], lh: [strong, weak], at: number, rseq: number | null }
const PAD_RUMBLE_DURATION_MS = 100;
const RUMBLE_KEEPALIVE_MS = 60;
const PAD_RUMBLE_THROTTLE_MS = 16;
const padRumbleState = new Map(); // gpKey -> { at: number, timer: number | null }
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

// ERM 보정 곡선: Eden/Yuzu src/input_common/drivers/sdl_driver.cpp SDLDriver::SetVibration (L1004-L1033)
// Xbox ERM 모터는 저진폭 보정 (a + a^0.35)/2 적용, PlayStation/Nintendo 는 선형 유지
function mapPadAmplitude(a, kind) {
  const v = Math.max(0, Math.min(1, Number(a) || 0));
  if (v <= 0) return 0;
  return kind === 'xbox' ? (v + Math.pow(v, 0.35)) * 0.5 : v;
}
console.assert(mapPadAmplitude(0, 'xbox') === 0 && mapPadAmplitude(1, 'xbox') === 1, 'mapPadAmplitude xbox ends');
console.assert(Math.abs(mapPadAmplitude(0.5, 'xbox') - (0.5 + Math.pow(0.5, 0.35)) / 2) < 1e-6, 'mapPadAmplitude xbox curve');
console.assert(mapPadAmplitude(0.5, 'playstation') === 0.5 && mapPadAmplitude(0.5, 'nintendo') === 0.5, 'mapPadAmplitude linear');

function clearPadRumbleTimer(key) {
  const st = padRumbleState.get(key);
  if (st?.timer) {
    clearTimeout(st.timer);
    st.timer = null;
  }
}

// 패드가 자리를 받거나 옮기면 자리 번호만큼 짧게 떪(1P 한 번 … 4P 네 번). 그동안 게임 진동은 쉼
const BUZZ_MS = 90, BUZZ_GAP_MS = 130, BUZZ_PAUSE_MS = 400;
const buzzUntil = new Map(); // gpKey → 번호 진동이 끝나는 때
// 같은 이름의 패드는 다시 붙을 때 순서(gpKey 의 번호)가 바뀌어 서로의 자리를 받을 수 있음: 붙을 때마다 알림
const buzzedSeats = new Map(); // gpKey → 마지막으로 번호를 알린 자리
function buzzPad(gp, times) {
  if (!gp.vibrationActuator) return;
  const key = gpKey(gp), now = performance.now();
  const wait = now < buzzUntil.get(key) ? BUZZ_PAUSE_MS : 0; // 알리는 중에 또 옮김: 이어서 떨면 횟수를 잘못 세므로 쉬었다가 새 번호만
  const end = now + wait + times * (BUZZ_MS + BUZZ_GAP_MS);
  buzzUntil.set(key, end);
  for (let i = 0; i < times; i++) {
    setTimeout(() => {
      if (buzzUntil.get(key) !== end) return; // 그사이 다른 번호로 바뀜
      gp.vibrationActuator.playEffect('dual-rumble', { duration: BUZZ_MS, strongMagnitude: 0.7, weakMagnitude: 0.7 }).catch(() => {});
    }, wait + i * (BUZZ_MS + BUZZ_GAP_MS));
  }
}

function buzzMovedPads(pads) {
  if (!isMultiSlot() || role !== 'admin' || padSeatDlg.open) return;
  for (const gp of pads) {
    const key = gpKey(gp), seat = getSourceSlot(key);
    if (buzzedSeats.get(key) === seat) continue;
    buzzedSeats.set(key, seat);
    buzzPad(gp, seat + 1);
  }
}

function applyRumbleToPad(gp, sid, now = performance.now(), { force = false } = {}) {
  const act = gp.vibrationActuator;
  if (!act) return;
  const key = gpKey(gp);
  if (now < buzzUntil.get(key)) return;
  const [rawLf, rawHf] = slotRumble.get(sid)?.lh ?? [0, 0];
  const kind = detectPadKind(gp.id);
  const lf = mapPadAmplitude(rawLf, kind);
  const hf = mapPadAmplitude(rawHf, kind);
  // 0 정지는 스로틀 없이 즉시 reset
  if (lf <= 0 && hf <= 0) {
    clearPadRumbleTimer(key);
    padRumbleState.delete(key);
    act.reset?.().catch(() => {});
    return;
  }
  let st = padRumbleState.get(key);
  if (!st) {
    st = { at: -Infinity, timer: null };
    padRumbleState.set(key, st);
  }
  // 비영 갱신 16ms 스로틀 (마지막 값은 스로틀 종료 시 한 번 반영)
  const elapsed = now - st.at;
  if (!force && elapsed < PAD_RUMBLE_THROTTLE_MS) {
    if (!st.timer) {
      st.timer = setTimeout(() => {
        st.timer = null;
        const cur = getPads().find((g) => gpKey(g) === key);
        if (cur) applyRumbleToPad(cur, getSourceSlot(key), performance.now(), { force: true });
      }, Math.max(1, Math.ceil(PAD_RUMBLE_THROTTLE_MS - elapsed)));
    }
    return;
  }
  if (st.timer) {
    clearTimeout(st.timer);
    st.timer = null;
  }
  st.at = now;
  // 강한 모터 = 저주파(묵직한 충격), 약한 모터 = 고주파(잘게 떨림): HD 진동의 두 대역을 근사
  act.playEffect('dual-rumble', { duration: PAD_RUMBLE_DURATION_MS, strongMagnitude: lf, weakMagnitude: hf }).catch(() => {});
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

function playSlotRumble(sid, pads = getPads(), now = performance.now()) {
  const entry = slotRumble.get(sid);
  const [lf, hf] = entry ? entry.lh : [0, 0];
  if (entry) entry.at = now;
  const targetPads = pads.filter((g) => getSourceSlot(gpKey(g)) === sid);
  targetPads.forEach((g) => applyRumbleToPad(g, sid, now));
  if (getSourceSlot(KBD_TOUCH_KEY) === sid && document.body.classList.contains('tp-on') && !targetPads.some((g) => Boolean(g.vibrationActuator))) {
    navigator.vibrate?.(phoneRumblePattern(lf, hf));
  }
  syncVisualRumble(pads);
}

// 폰 진동은 세기 조절 불가: strength>=0.5 연속 100ms, 0.15~0.5 단발 20ms, 미만은 무시/정지
function phoneRumblePattern(lf, hf) {
  const s = Math.min(1, Math.max(Number(lf) || 0, Number(hf) || 0));
  if (s >= 0.5) return 100;
  if (s >= 0.15) return 20;
  return 0;
}
console.assert(phoneRumblePattern(0, 0) === 0 && phoneRumblePattern(0.14, 0) === 0, 'phoneRumblePattern low');
console.assert(phoneRumblePattern(0.15, 0) === 20 && phoneRumblePattern(0.49, 0) === 20, 'phoneRumblePattern mid');
console.assert(phoneRumblePattern(0.5, 0) === 100 && phoneRumblePattern(0, 0.8) === 100, 'phoneRumblePattern high');

function handleRumbleMessage(m) {
  if (!m || !Array.isArray(m.rumble)) return;
  const sid = Number.isInteger(m.s) && m.s >= 0 ? m.s : 0;
  const rseq = Number.isInteger(m.rseq) && m.rseq >= 0 ? m.rseq : null;
  const prev = slotRumble.get(sid);
  // UDP DataChannel 역전·중복 및 0 정지 WS 동시 전송 중복 무시
  if (rseq !== null && prev && prev.rseq !== null && rseq <= prev.rseq) return;
  const amp = [Number(m.rumble[0]) || 0, Number(m.rumble[1]) || 0];
  // 예전 서버(lh 없음)는 왼쪽·오른쪽을 그대로 강·약 모터에
  const lh = Array.isArray(m.lh) ? [Number(m.lh[0]) || 0, Number(m.lh[1]) || 0] : amp;
  const now = performance.now();
  slotRumble.set(sid, { amp, lh, at: now, rseq });
  if (slotsInfo[sid]?.state === 'connected' && now - (seatJoinedAt.get(sid) ?? -Infinity) >= TURN_JOIN_MS) noteTurnRumble(turnRumbles, sid, Math.max(...amp), now);
  if (padSeatDlg.open) return stopSlotRumble(sid); // 자리 정하기 창에서는 번호를 알리는 진동만. rseq 는 남겨야 닫힌 뒤 늦게 온 옛 진동을 거름
  playSlotRumble(sid, getPads(), now);
}

function stopSlotRumble(sid) {
  const entry = slotRumble.get(sid);
  if (entry && (entry.amp[0] > 0 || entry.amp[1] > 0 || entry.lh[0] > 0 || entry.lh[1] > 0)) {
    entry.amp = [0, 0];
    entry.lh = [0, 0];
    playSlotRumble(sid);
  }
}

function stopAllRumble() {
  for (const sid of slotRumble.keys()) stopSlotRumble(sid);
  for (const key of padRumbleState.keys()) clearPadRumbleTimer(key);
  padRumbleState.clear();
  slotRumble.clear();
  turnRumbles.clear();
  clearVisualRumble();
}

function applySlotsInfo(nextSlots) {
  const before = slotsInfo, had = before.length, count = nextSlots.length;
  nextSlots.forEach((s, i) => { if (performance.now() < oldSeats.get(i)) s.claimed.claimers = Number(s.claimed.you); }); // 그동안은 나만 쓰는 것으로 봄
  slotsInfo = nextSlots;
  if (count !== had) { // 자리 수가 바뀜: 남은 자리에서 하던 패드는 두고, 없어진 자리의 패드와 돌아온 자리를 기억하는 패드만 다시 받음
    if (count > had) { // 자리가 모자라 겹쳐 앉았던 패드도 다시 봄
      autoSlots.clear();
      knownPads.clear();
    }
    for (const [key, seat] of autoSlots) if (seat >= count) autoSlots.delete(key);
    for (const [key, seat] of sourceSlots) {
      const saved = Number(readStorage(`slot:${key}`));
      if (key === KBD_TOUCH_KEY || (seat < count && (saved < had || saved >= count))) continue; // 터치 · 키보드가 비켜 앉은 자리는 저장하지 않으므로 둠(startKbdTouch)
      sourceSlots.delete(key);
      knownPads.delete(key);
    }
    if (turnSeat?.seat >= count) turnSeat = null;
    padSeatDlg.close(); // 묻던 자리가 없어졌을 수 있음
    if (!turnSeat) returnToOwnSeats(); // 차례를 따라가 있는 패드(하나뿐)는 원래 자리가 없어져도 그대로
  }
  if (padSeatDlg.open) dropTakenPadSeats(before);
  slotsInfo.forEach((s, i) => {
    if (s.state !== 'connected') stopSlotRumble(i);
    else if (had > 0 && before[i]?.state !== 'connected') seatJoinedAt.set(i, performance.now());
  });
  renderSlotsPanel(false);
  renderSeatBar(false);
  if (seatDlg?.open) {
    if (isMultiSlot()) renderSeatPicker(false);
    else seatDlg.close();
  }
  syncSeatClaim();
  maybePromptSeat();
}

let wsHeardAt = 0;
const oldSeats = new Map(); // 혼자 쓰던 자리 → 서버에 끊긴 내 옛 연결이 남아 다른 기기처럼 세어질 수 있는 때까지(서버는 7.5초쯤 조용하면 지움)
function onWsClosed() {
  slotsInfo.forEach((s, i) => { if (s.claimed?.you && !otherClaimersCount(s)) oldSeats.set(i, wsHeardAt + 10000); });
  lastSentSeatJson = null;
  switchState = accessDenied ? 'denied' : 'bridge_closed';
  inputRtt = null;
  closeInputDc();
  renderStats();
  stopAllRumble();
  if (!accessDenied) setTimeout(connectWs, 1000);
}
// 서버는 1초마다 상태를 보냄: 4초 넘게 조용하면 죽은 연결(망 전환 등)로 보고 버린 뒤 새로 연결.
// 죽은 소켓은 close() 해도 onclose 가 한참 뒤에 오므로 기다리지 않고 바로 정리
setInterval(() => {
  if (document.hidden || ws?.readyState !== WebSocket.OPEN || performance.now() - wsHeardAt <= 4000) return;
  const dead = ws;
  dead.onopen = dead.onmessage = dead.onclose = null;
  try { dead.close(); } catch {}
  onWsClosed();
}, 1000);

function connectWs() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${withToken('/ws', `d=${deviceId}`)}`);
  ws.onopen = () => {
    wsHeardAt = performance.now();
    lastSentSeatJson = null;
    inputSeq = 0;
    dcUnavailable = false;
    // 끊기기 전에 바꾸라고 보낸 종류가 닿았는지 모름: 첫 상태에 온 종류로 보임
    mode = null;
    slotCardsEl?.querySelectorAll('[data-was]').forEach((sel) => { sel.dataset.was = ''; });
    startInputDc();
    if (statsOn) sendInputPing();
    syncSeatClaim(true);
  };
  ws.onmessage = (e) => {
    wsHeardAt = performance.now();
    const m = JSON.parse(e.data);
    if (m.denied) { accessDenied = true; restartVideo(0); return; } // 곧 서버가 닫음 → onWsClosed
    handlePong(m);
    if (m.dc_unavailable) {
      dcUnavailable = true;
      closeInputDc();
    }
    if (m.dc_error) {
      closeInputDc();
      scheduleInputDcRetry();
    }
    if (m.dc_answer && inputPc && inputPc.signalingState === 'have-local-offer') {
      inputPc.setRemoteDescription(m.dc_answer).catch(() => {
        closeInputDc();
        scheduleInputDcRetry();
      });
    }
    if (typeof m.you === 'number') youId = m.you;
    if (m.role && (m.role !== role || (m.own ?? 0) !== ownSeat)) {
      role = m.role;
      ownSeat = m.own ?? 0;
      document.body.dataset.role = role; // 쓸 수 없는 설정 · 버튼은 CSS 가 숨김
      if (role !== 'admin') showSettingsPage('');
    }
    if (Array.isArray(m.slots)) renderLinks(m.links);
    if (Array.isArray(m.slots)) {
      if (m.moonlight && mlCol.hidden && settingsDlg.open) mlSend({ ml: 'list' }); // 설정을 열어 둔 채 첫 상태가 와도 "PIN 대기" 를 보이게
      mlCol.hidden = !m.moonlight;
      syncShareRow();
      renderMlMap(m.mlmap ?? {});
    }
    if (m.ml) renderMoonlight(m.ml);
    if (typeof m.wake === 'string' && m.wake !== 'sent') { wakeSentAt = 0; showSlotToast(t(`wake_${m.wake}`, { page: seatsPageName() }), 4000); syncWakeUi(); }
    if (typeof m.wake_reg === 'string') { wakeRegKey = `wakeReg_${m.wake_reg}`; syncWakeUi(); }
    if (Array.isArray(m.slots)) {
      applySlotsInfo(demoSlotsCount > 0 ? makeDemoSlots(demoSlotsCount) : m.slots);
    }
    if (m.wake && typeof m.wake === 'object') { wakeInfo = m.wake; syncWakeUi(); } // 방금 받은 자리 상태(slotsInfo)를 봄
    if (m.state) {
      switchState = m.state;
      if (!Array.isArray(m.slots) && m.state !== 'connected') stopAllRumble();
    }
    if (m.mode && m.mode !== mode) { mode = m.mode; if (!modeDlg.open) modeSel.value = mode; }
    const picked = Boolean(m.quality) && m.quality !== quality; // 누군가 프리셋을 직접 고름
    if (picked) { quality = m.quality; qualitySel.value = quality; syncAutoqUi(); }
    if ((m.autoq === 'on' || m.autoq === 'off') && m.autoq !== autoq) { autoq = m.autoq; syncAutoqUi(); }
    if (m.qualityNow && m.qualityNow !== qualityNow) {
      const first = qualityNow === null;
      qualityNow = m.qualityNow;
      syncAutoqUi();
      if (!first) {
        // ladder: 인코더가 모든 화질을 함께 내보내는 중이라 끊김 없이 옮겨 감. 아니면 인코더가 다시 시작하므로 바로 다시 연결
        if (m.ladder) switchVideo(); else pc?.retry();
        // 자동으로 바뀐 경우만 알림 (직접 고른 프리셋으로 바뀐 것은 알리지 않음)
        if (!picked) showSlotToast(t('toastAutoq', { q: qualityLabel(qualityNow) }), 3000);
      } else if (m.ladder && pc?.q === null && qualityNow !== quality) {
        // 영상을 첫 상태보다 먼저 고른 화질로 열었음: 낮춰 두었던 기기(페이지를 다시 연 경우)면 그 화질로 옮김
        if (pc.connectionState === 'connected') switchVideo(); else restartVideo(0);
      }
    }
    if ((m.lowlat === 'on' || m.lowlat === 'off') && m.lowlat !== lowlat) {
      lowlat = m.lowlat;
      if (lowlatOpt) lowlatOpt.checked = lowlat === 'on';
    }
    handleRumbleMessage(m);
  };
  ws.onclose = onWsClosed;
}

let padEvents = 0;
let padsGoneAt = Infinity; // 패드가 모두 빠진 때. 기기가 잠든 동안도 세도록 Date.now
let lastBarSourceKey = KBD_TOUCH_KEY;
window.addEventListener('gamepadconnected', () => {
  padEvents++;
  if (Date.now() - padsGoneAt >= SEAT_FORGET_MS) { // 새로고침과 같게: 저장해 둔 것만 다시 읽음
    ownSeatLists.clear();
    sourceSlots.clear();
    hadTwoPads = false;
  }
  padsGoneAt = Infinity;
  turnSeat = null; // 차례 따라가기로 잠시 옮긴 자리는 패드 구성이 바뀌면 끝
  const pads = getPads();
  hadTwoPads ||= pads.length > 1;
  returnToOwnSeats(pads);
  syncInputLoop(pads.length > 0);
  syncRumbleVisOpt();
  renderSlotSources(pads);
  updateSeatBarInPlace(pads);
  syncSeatClaim(false, pads);
});
window.addEventListener('gamepaddisconnected', () => {
  const pads = getPads();
  const liveKeys = new Set(pads.map(gpKey));
  for (const key of padRumbleState.keys()) {
    if (!liveKeys.has(key)) {
      clearPadRumbleTimer(key);
      padRumbleState.delete(key);
    }
  }
  for (const m of [gpComboState, buzzedSeats, leftSeats, knownPads, autoSlots]) { // autoSlots: 다시 붙으면 기억한 자리가 비어 있는지부터 봄
    for (const key of m.keys()) if (!liveKeys.has(key)) m.delete(key);
  }
  if (pads.length === 0) padsGoneAt = Date.now();
  turnSeat = null;
  syncInputLoop(pads.length > 0);
  syncRumbleVisOpt();
  renderSlotSources(pads);
  updateSeatBarInPlace(pads);
  syncSeatClaim(false, pads);
});

const lastSlotInput = new Map(); // slotId -> { sig, bKey, shake, sentAt, keepaliveAt, neutral }
const nonZero = (s) => s[0] !== 0 || s[1] !== 0;
const pickAbs = (a, b) => (Math.abs(b) > Math.abs(a) ? b : a);
const STICK_MIN_INTERVAL_MS = 4;
let inputLoopTimer = null;
let inputLoopMs = 0;
let pendingStickTimer = null;

// --- 기기 모션(IMU) 모드: DeviceMotionEvent → 화면 회전 보정 → Pro 컨트롤러 축 매핑 → 별도 60Hz(DC)/30Hz(WS) 전송 ---
// 축 정의 (기기를 평평히 놓고 화면 위쪽을 컨트롤러 앞쪽=L/R·USB-C 방향이라 가정):
//   화면 기준(회전 보정 후): sx = 화면 오른쪽, sy = 화면 위(앞쪽), sz = 화면 수직 위쪽(정지 시 +1G)
//   Pro 컨트롤러 IMU (SDL_hidapi_switch.c / nxbt protocol.py 실측 기준):
//     ax = 앞쪽(USB-C/트리거) = +sy,  ay = 왼쪽(십자키/왼그립) = -sx,  az = 위쪽(정지 +1G) = +sz
//     gx = 앞축 회전(우측 롤+) = +gsy, gy = 왼축 회전(앞숙임+) = -gsx, gz = 위축 회전(좌회전+) = +gsz
const G_ACCEL = 9.80665;
const IMU_REST_SAMPLE = [0, 0, 1, 0, 0, 0];
const canUseMotion = () => Boolean(window.isSecureContext) && typeof DeviceMotionEvent !== 'undefined';

let motionOn = false;
let motionZero = null; // { vx, vy, k, flip, bgx, bgy, bgz }
let rawMotionSample = null;
let latestMotionSample = null;
let latestMotionAt = 0;
let motionSendTimer = null;
let motionSendMs = 0;
let motionStatusKey = '';

function getScreenAngle() {
  const raw = typeof screen?.orientation?.angle === 'number'
    ? screen.orientation.angle
    : (typeof window.orientation === 'number' ? window.orientation : 0);
  return (((Math.round(raw / 90) * 90) % 360) + 360) % 360;
}

function rotateForScreen(x, y, angle) {
  if (angle === 90) return [-y, x];
  if (angle === 180) return [-x, -y];
  if (angle === 270) return [y, -x];
  return [x, y];
}

function clampMotionVal(v, lim) {
  if (!Number.isFinite(v)) return 0;
  return Math.max(-lim, Math.min(lim, v));
}

function deviceMotionToPro(acc, rot, angle, accSign = 1) {
  const hasAcc = Boolean(acc) && (Number.isFinite(acc.x) || Number.isFinite(acc.y) || Number.isFinite(acc.z));
  const hasRot = Boolean(rot) && (Number.isFinite(rot.alpha) || Number.isFinite(rot.beta) || Number.isFinite(rot.gamma));
  if (!hasAcc && !hasRot) return null;
  const axRaw = hasAcc ? (Number.isFinite(acc.x) ? acc.x * accSign : 0) / G_ACCEL : 0;
  const ayRaw = hasAcc ? (Number.isFinite(acc.y) ? acc.y * accSign : 0) / G_ACCEL : 0;
  const azRaw = hasAcc ? (Number.isFinite(acc.z) ? acc.z * accSign : G_ACCEL) / G_ACCEL : 1;
  const [sx, sy] = rotateForScreen(axRaw, ayRaw, angle);
  const sz = azRaw;
  // W3C rotationRate: beta=기기 X축(deg/s), gamma=기기 Y축(deg/s), alpha=기기 Z축(deg/s)
  const gxRaw = hasRot && Number.isFinite(rot.beta) ? rot.beta : 0;
  const gyRaw = hasRot && Number.isFinite(rot.gamma) ? rot.gamma : 0;
  const gzRaw = hasRot && Number.isFinite(rot.alpha) ? rot.alpha : 0;
  const [gsx, gsy] = rotateForScreen(gxRaw, gyRaw, angle);
  const gsz = gzRaw;
  return [
    clampMotionVal(sy, 8),
    clampMotionVal(-sx, 8),
    clampMotionVal(sz, 8),
    clampMotionVal(gsy, 2000),
    clampMotionVal(-gsx, 2000),
    clampMotionVal(gsz, 2000),
  ];
}

// 영점 맞추기: 현재 중력 벡터 u 를 (0, 0, +1)로 보내는 최단 회전(Rodrigues) + 정지 자이로 오프셋
function makeZeroCal(sample) {
  const [ax, ay, az, gx, gy, gz] = sample;
  const mag = Math.hypot(ax, ay, az);
  if (mag < 0.2) return null;
  const ux = ax / mag, uy = ay / mag, uz = az / mag;
  if (uz <= -0.9999) return { vx: 0, vy: 0, k: 0, flip: true, bgx: gx, bgy: gy, bgz: gz };
  // v = u × (0, 0, 1) = (uy, -ux, 0), c = u · (0, 0, 1) = uz
  return { vx: uy, vy: -ux, k: 1 / (1 + uz), flip: false, bgx: gx, bgy: gy, bgz: gz };
}

function rotateByCal(x, y, z, cal) {
  if (cal.flip) return [x, -y, -z];
  const { vx, vy, k } = cal;
  // v × p (vz=0): (vy*z, -vx*z, vx*y - vy*x)
  const c1x = vy * z;
  const c1y = -vx * z;
  const c1z = vx * y - vy * x;
  // v × (v × p): (vy*c1z, -vx*c1z, vx*c1y - vy*c1x)
  const c2x = vy * c1z;
  const c2y = -vx * c1z;
  const c2z = vx * c1y - vy * c1x;
  return [x + c1x + k * c2x, y + c1y + k * c2y, z + c1z + k * c2z];
}

function applyZeroCal(sample, cal) {
  if (!cal) return sample;
  const [ax, ay, az] = rotateByCal(sample[0], sample[1], sample[2], cal);
  const [gx, gy, gz] = rotateByCal(sample[3] - cal.bgx, sample[4] - cal.bgy, sample[5] - cal.bgz, cal);
  return [
    clampMotionVal(ax, 8),
    clampMotionVal(ay, 8),
    clampMotionVal(az, 8),
    clampMotionVal(gx, 2000),
    clampMotionVal(gy, 2000),
    clampMotionVal(gz, 2000),
  ];
}

function roundMotionSample(s) {
  return [
    Math.round(s[0] * 10000) / 10000,
    Math.round(s[1] * 10000) / 10000,
    Math.round(s[2] * 10000) / 10000,
    Math.round(s[3] * 100) / 100,
    Math.round(s[4] * 100) / 100,
    Math.round(s[5] * 100) / 100,
  ];
}

function setMotionStatus(key) {
  motionStatusKey = key || '';
  if (!motionStatus) return;
  motionStatus.hidden = !motionStatusKey;
  motionStatus.textContent = motionStatusKey ? t(motionStatusKey) : '';
}

function syncMotionUi() {
  if (!motionOpt) return;
  const secure = Boolean(window.isSecureContext);
  const supported = typeof DeviceMotionEvent !== 'undefined';
  const avail = secure && supported;
  motionOpt.disabled = !avail;
  if (!avail && motionOn) stopMotion({ sendRest: false });
  motionOpt.checked = avail && motionOn;
  if (motionHint) {
    const hKey = !secure ? 'motionNeedHttps' : !supported ? 'motionUnsupported' : 'motionHint';
    motionHint.textContent = t(hKey);
  }
  if (motionIosNote) motionIosNote.hidden = !(motionOn && isIOS);
  if (motionZeroBtn) motionZeroBtn.hidden = !motionOn;
  if (motionStatus) {
    motionStatus.hidden = !motionStatusKey;
    motionStatus.textContent = motionStatusKey ? t(motionStatusKey) : '';
  }
}

function lockAndroidLandscape() {
  if (!isAndroid || !motionOn) return;
  try { screen.orientation?.lock?.('landscape')?.catch?.(() => {}); } catch {}
}

function sendMotionFrame(sample = latestMotionSample, { force = false, sid = getSourceSlot(barSourceKey()), fresh = performance.now() - latestMotionAt <= 300 } = {}) {
  if (!sample || role === 'watch' || padSeatDlg.open) return;
  if (!force && !fresh) return;
  const dcOpen = isDcOpen();
  const wsOpen = ws?.readyState === WebSocket.OPEN;
  if (!dcOpen && !wsOpen) return;
  const payload = isMultiSlot() ? { m: sample, s: sid } : { m: sample };
  const wire = JSON.stringify(payload);
  // m 은 DC 열려 있으면 DC 에만 전송(60Hz), DC 없으면 WS(30Hz)
  if (dcOpen) {
    try {
      inputDc.send(wire);
      if (!force) return;
    } catch {
      if (!force) return;
    }
  }
  if (wsOpen) ws.send(wire);
}

function stopMotionSendLoop() {
  clearInterval(motionSendTimer);
  motionSendTimer = null;
  motionSendMs = 0;
}

function syncMotionSendLoop() {
  if ((!motionOn && !hidPads.size) || document.hidden) {
    stopMotionSendLoop();
    return;
  }
  const targetMs = isDcOpen() ? 16 : 33; // DC: ~60Hz, WS 폴백: ~30Hz
  if (motionSendTimer && motionSendMs === targetMs) return;
  clearInterval(motionSendTimer);
  motionSendMs = targetMs;
  motionSendTimer = setInterval(() => { if (motionOn) sendMotionFrame(); sendPadMotion(); }, targetMs);
}

function handleDeviceMotion(e) {
  if (!motionOn || document.hidden) return;
  const now = performance.now();
  // 센서 이벤트가 60Hz 초과로 들어와도 16ms 이하 간격은 간략 스킵
  if (now - latestMotionAt < 14) return;
  // iOS Safari 의 accelerationIncludingGravity 는 Android/W3C 와 부호가 반대
  const pro = deviceMotionToPro(e.accelerationIncludingGravity, e.rotationRate, getScreenAngle(), isIOS ? -1 : 1);
  if (!pro) return;
  rawMotionSample = pro;
  latestMotionSample = roundMotionSample(applyZeroCal(pro, motionZero));
  latestMotionAt = now;
}

function startMotion() {
  if (motionOn || !canUseMotion()) return;
  motionOn = true;
  motionZero = null;
  rawMotionSample = null;
  latestMotionSample = null;
  latestMotionAt = 0;
  setMotionStatus('');
  window.addEventListener('devicemotion', handleDeviceMotion);
  lockAndroidLandscape();
  syncMotionSendLoop();
  syncMotionUi();
}

function stopMotion({ sendRest = true } = {}) {
  const was = motionOn;
  motionOn = false;
  window.removeEventListener('devicemotion', handleDeviceMotion);
  syncMotionSendLoop(); // 게임패드 자이로가 켜져 있으면 전송은 계속 돎
  motionZero = null;
  rawMotionSample = null;
  latestMotionSample = null;
  latestMotionAt = 0;
  if (isAndroid) {
    try { screen.orientation?.unlock?.(); } catch {}
  }
  if (was && sendRest) sendMotionFrame(IMU_REST_SAMPLE, { force: true });
  setMotionStatus('');
  syncMotionUi();
}

motionOpt?.addEventListener('change', async () => {
  if (!motionOpt.checked) {
    stopMotion();
    return;
  }
  if (!canUseMotion()) {
    motionOpt.checked = false;
    syncMotionUi();
    return;
  }
  // iOS 13+: 반드시 사용자 제스처 핸들러 안에서 동기적으로 requestPermission 호출
  if (typeof DeviceMotionEvent.requestPermission === 'function') {
    try {
      const res = await DeviceMotionEvent.requestPermission();
      if (res !== 'granted') {
        motionOpt.checked = false;
        setMotionStatus('motionDenied');
        syncMotionUi();
        return;
      }
    } catch {
      motionOpt.checked = false;
      setMotionStatus('motionDenied');
      syncMotionUi();
      return;
    }
  }
  startMotion();
});

motionZeroBtn?.addEventListener('click', () => {
  if (!motionOn) return;
  if (!rawMotionSample) {
    setMotionStatus('motionZeroNoSample');
    return;
  }
  const cal = makeZeroCal(rawMotionSample);
  if (!cal) {
    setMotionStatus('motionZeroNoSample');
    return;
  }
  motionZero = cal;
  latestMotionSample = roundMotionSample(applyZeroCal(rawMotionSample, motionZero));
  latestMotionAt = performance.now();
  sendMotionFrame(latestMotionSample, { force: true });
  setMotionStatus('motionZeroDone');
});

// --- 게임패드 자체 자이로(WebHID, PC · Mac 의 Chrome · Edge): 리포트 해석과 0점은 padmotion.js, 전송은 위 모션 경로 ---
const padMotionBtn = document.getElementById('padMotionBtn');
const padMotionOffBtn = document.getElementById('padMotionOffBtn');
const padMotionHint = document.getElementById('padMotionHint');
const padMotionStatus = document.getElementById('padMotionStatus');
const hidPads = new Map(); // HIDDevice → { kind, cal, bias, a, g, n, at, askAt }

function syncPadMotionUi() {
  if (!padMotionBtn) return;
  const ok = 'hid' in navigator;
  padMotionBtn.hidden = !ok;
  padMotionOffBtn.hidden = !ok || !hidPads.size;
  // iPad · iPhone 은 어느 브라우저에도 WebHID 가 없음: Moonlight 쪽 DualSense 모션으로 안내
  padMotionHint.textContent = t('hid' in navigator ? 'padMotionHint' : isIOS ? 'padMotionIos' : 'padMotionUnsupported');
  padMotionStatus.hidden = !ok || !hidPads.size;
  padMotionStatus.textContent = t('padMotionOn', { pads: [...hidPads.keys()].map((d) => d.productName || t('padKind_generic')).join(', ') });
}

// Chrome 의 게임패드 드라이버는 Pro 컨트롤러 IMU 를 켜지 않음: 서브커맨드 0x40(IMU 켜기)을 진동 없음 값과 함께 보냄
function proImuOn(dev, st) {
  st.askAt = performance.now();
  dev.sendReport(0x01, new Uint8Array([st.seq++ & 0xf, 0x00, 0x01, 0x40, 0x40, 0x00, 0x01, 0x40, 0x40, 0x40, 0x01])).catch(() => {});
}

async function openHidPad(dev) {
  const kind = padMotionKind(dev.vendorId, dev.productId);
  if (!kind || hidPads.has(dev)) return;
  const st = { kind, cal: PS_CAL_DEFAULT, bias: newGyroBias(), a: null, g: [0, 0, 0], n: 0, at: 0, askAt: 0, seq: 0 };
  hidPads.set(dev, st);
  try {
    if (!dev.opened) await dev.open();
  } catch {
    hidPads.delete(dev);
    return;
  }
  if (hidPads.get(dev) !== st) return; // 여는 사이에 뽑혔거나 끊기를 누름
  dev.oninputreport = (e) => {
    const m = parsePadMotion(kind, e.reportId, e.data, st.cal);
    const now = performance.now();
    if (!m) {
      if (kind === 'pro' && e.reportId === 0x30 && now - st.askAt > 2000) proImuOn(dev, st);
      return;
    }
    // 패드는 초당 수백 번 보냄: 가속도는 최신 값, 자이로는 전송 주기 사이의 평균을 보냄
    const g = gyroBiasStep(st.bias, m.slice(3), now);
    st.a = m.slice(0, 3);
    for (let i = 0; i < 3; i++) st.g[i] += g[i];
    st.n++;
    st.at = now;
  };
  syncMotionSendLoop();
  syncPadMotionUi();
  if (kind === 'pro') {
    proImuOn(dev, st);
    return;
  }
  try {
    // 보정 리포트를 읽으면 블루투스 패드가 모션이 든 리포트(DualSense 0x31, DualShock 4 0x11)로 바뀜
    const bt4 = kind === 'ds4' && dev.collections.some((c) => c.inputReports?.some((r) => r.reportId === 0x11));
    st.cal = psCalibration(await dev.receiveFeatureReport(kind === 'ds4' && !bt4 ? 0x02 : 0x05), bt4);
  } catch {}
}

function closeHidPad(dev, forget) {
  if (!hidPads.delete(dev)) return;
  dev.oninputreport = null;
  if (forget) (dev.forget?.() ?? dev.close()).catch(() => {});
  syncMotionSendLoop();
  syncPadMotionUi();
}

function sendPadMotion() {
  const now = performance.now();
  const devs = [...hidPads.keys()];
  const pads = getPads();
  for (const [dev, st] of hidPads) {
    if (!st.n || now - st.at > 300) continue;
    const m = roundMotionSample([...st.a, st.g[0] / st.n, st.g[1] / st.n, st.g[2] / st.n]);
    st.g = [0, 0, 0];
    st.n = 0;
    // 버튼을 아직 안 눌러 Gamepad API 에 안 보이는 패드: 이 기기에 패드가 그것 하나뿐일 때만 이 기기의 자리로, 아니면 자리를 알 때까지 안 보냄
    const gp = padMotionGamepad(dev, devs, pads);
    if (!gp && (devs.length > 1 || pads.length > 1)) continue;
    sendMotionFrame(m, { fresh: true, sid: getSourceSlot(gp ? gpKey(gp) : barSourceKey(pads)) });
  }
}

padMotionBtn?.addEventListener('click', async () => {
  try {
    for (const dev of await navigator.hid.requestDevice({ filters: PAD_MOTION_FILTERS })) openHidPad(dev);
  } catch {}
});
padMotionOffBtn?.addEventListener('click', () => { for (const dev of [...hidPads.keys()]) closeHidPad(dev, true); });
if ('hid' in navigator) {
  // 한 번 허용한 패드는 다시 열거나 다시 꽂았을 때 묻지 않고 이어 씀
  navigator.hid.getDevices().then((devs) => devs.forEach(openHidPad)).catch(() => {});
  navigator.hid.addEventListener('connect', (e) => openHidPad(e.device));
  navigator.hid.addEventListener('disconnect', (e) => closeHidPad(e.device, false));
}
window.addEventListener('langchange', syncPadMotionUi);
syncPadMotionUi();

function getBucket(buckets, sid) {
  let b = buckets.get(sid);
  if (!b) {
    b = { buttons: new Set(), tl: [0, 0], tr: [0, 0], kl: [0, 0], kr: [0, 0], pl: [0, 0], pr: [0, 0], shake: false };
    buckets.set(sid, b);
  }
  return b;
}

function sendInputPacket(baseObj, { forceWs = false, alsoWs = false } = {}) {
  const wsOpen = ws?.readyState === WebSocket.OPEN;
  const dcOpen = isDcOpen();
  if ((!wsOpen && !dcOpen) || role === 'watch') return null;
  const wire = JSON.stringify({ ...baseObj, seq: ++inputSeq });
  let sentVia = null;
  if (!forceWs && dcOpen) {
    try {
      inputDc.send(wire);
      sentVia = 'dc';
    } catch {}
  }
  if ((forceWs || alsoWs || sentVia === null) && wsOpen) {
    ws.send(wire);
    sentVia = sentVia === 'dc' ? 'both' : 'ws';
  }
  return sentVia;
}

function scheduleTrailingInput() {
  if (pendingStickTimer || document.hidden) return;
  pendingStickTimer = setTimeout(() => {
    pendingStickTimer = null;
    flushInput();
  }, STICK_MIN_INTERVAL_MS);
}

// 그 패드의 L · R · − · 왼쪽 스틱 · 오른쪽 스틱 · + 버튼 번호. 표준 배치가 아닌 패드는 번호가 제각각: 버튼 재지정에서 그 버튼으로 정한 번호를 씀
const padIds = (pad) => (pad.mapping === 'standard' ? [4, 5, 8, 10, 11, 9] : ['L', 'R', 'MINUS', 'LS', 'RS', 'PLUS'].map((b) => padMap(pad.id).indexOf(b)));

// 소스가 누른 버튼을 그 자리에 더하고, 이번에 새로 누른 것이 있는지 돌려줌. st: 직전에 누르고 있던 버튼(sent)과 그것을 누른 자리(on, 누른 채 다른 자리에서 옮겨 왔으면 null)
function addButtons(bucket, st, seat, btns) {
  const fresh = [...btns].some((b) => !st.sent.has(b));
  st.on = fresh || st.on === seat ? seat : null;
  st.sent = btns;
  btns.forEach((b) => bucket.buttons.add(b));
  if (btns.size > 0 && st.on !== null) bucket.pressed = true;
  return fresh;
}
const kbdTouchState = { sent: new Set(), on: null };

function flushInput(tNow = performance.now()) {
  if (document.hidden) return;
  const pads = getPads();
  const ti = window.touchInput ?? { buttons: new Set(), l: [0, 0], r: [0, 0], shake: false };
  const ki = window.keyboardInput ?? { buttons: new Set(), l: [0, 0], r: [0, 0], shake: false };
  const touching = ti.buttons.size > 0 || Boolean(ti.shake) || nonZero(ti.l) || nonZero(ti.r);
  const keying = ki.buttons.size > 0 || Boolean(ki.shake) || nonZero(ki.l) || nonZero(ki.r);

  const buckets = new Map();
  const multi = isMultiSlot();

  // 연결된 게임패드마다 자기 자리 버킷에 적재
  // - 자리 순환 조합(seatComboStep): 선택 버튼(−) + L/R → Switch 미전송
  // - 흔들기 트리거: buttons[17](DualSense 터치패드 클릭, 존재 시) 또는 −(8) + R3(11) 조합(Switch 미전송)
  for (const pad of pads) {
    if (remapBusy) break;
    const key = gpKey(pad);
    if (!pad.buttons.some((b) => b.pressed)) heldPads.delete(key);
    else if (padSeatDlg.open) heldPads.add(key);
    if (padSeatDlg.open || heldPads.has(key)) continue;
    const activeMap = padActiveMap(pad.id);
    const btns = new Set(activeMap.filter((b, i) => b && pad.buttons[i]?.pressed));
    let st = gpComboState.get(key);
    if (!st) { st = { sel: '', at: 0, tapUntil: 0, prevL: false, prevR: false, shakeSuppress: false, sent: btns, on: getSourceSlot(key) }; gpComboState.set(key, st); }
    const ids = padIds(pad);
    const [iL, iR, iSel, iLS, iRS] = ids;
    const [hasL, hasR, hasMinus, hasLS, hasRS] = ids.map((i) => Boolean(pad.buttons[i]?.pressed));
    if (multi && role === 'admin') { // 자리가 하나이거나 자리 링크로 고정이면 조합이 없으므로 − 를 미루지 않음
      const home = activeMap.some((b, i) => i !== iSel && (b === 'PLUS' || b === 'MINUS') && pad.buttons[i]?.pressed); // 선택 버튼을 + 로 바꾼 패드는 − 인 버튼
      const dir = seatComboStep(st, { sel: hasMinus, l: hasL, r: hasR, ls: hasLS, chord: hasRS || home }, tNow);
      if (dir) cycleSourceSlot(key, dir);
      if (st.sel === 'wait') btns.delete(activeMap[iSel]);
      if (st.sel === 'combo') for (const i of [iL, iR, iSel, iLS]) btns.delete(activeMap[i]);
      if (home) st.tapUntil = 0; // − 와 겹치면 HOME 이 됨
      if (tNow < st.tapUntil && activeMap[iSel]) btns.add(activeMap[iSel]);
    } else st.sel = '';
    st.prevL = hasL;
    st.prevR = hasR;
    let padShake = false;
    if (pad.buttons.length > 17 && pad.buttons[17]?.pressed) {
      padShake = true;
      btns.delete(activeMap[17]);
    }
    if (hasMinus && hasRS && !hasLS) {
      padShake = true;
      st.shakeSuppress = true;
      btns.delete(activeMap[iSel]); btns.delete(activeMap[iRS]);
    } else if (st.shakeSuppress) {
      if (!hasMinus && !hasRS) st.shakeSuppress = false;
      else { btns.delete(activeMap[iSel]); btns.delete(activeMap[iRS]); }
    }
    const seat = getSourceSlot(key);
    const gl = [axis(pad.axes[0]), -axis(pad.axes[1])]; // Gamepad API 는 아래가 +, Switch 는 위가 +
    const gr = [axis(pad.axes[2]), -axis(pad.axes[3])];
    if (btns.size > 0 || padShake || nonZero(gl) || nonZero(gr) || hasMinus) {
      lastActiveSource = key;
      seatUsedAt.set(seat, pressedAt = tNow);
    }
    const bucket = getBucket(buckets, seat);
    if (addButtons(bucket, st, seat, btns)) learnSeat(key, seat); // 누른 채 지나가는 자리는 세지 않음
    if (padShake) bucket.shake = true;
    bucket.pl = [pickAbs(bucket.pl[0], gl[0]), pickAbs(bucket.pl[1], gl[1])];
    bucket.pr = [pickAbs(bucket.pr[0], gr[0]), pickAbs(bucket.pr[1], gr[1])];
  }

  // 화면 컨트롤러 + 키보드 묶음 소스
  if (touching || keying) {
    if (lastActiveSource !== KBD_TOUCH_KEY) startKbdTouch();
    const seat = getSourceSlot(KBD_TOUCH_KEY);
    seatUsedAt.set(seat, pressedAt = tNow);
    const bucket = getBucket(buckets, seat);
    addButtons(bucket, kbdTouchState, seat, new Set([...ti.buttons, ...ki.buttons]));
    if (ti.shake || ki.shake) bucket.shake = true;
    bucket.tl = ti.l;
    bucket.tr = ti.r;
    bucket.kl = ki.l;
    bucket.kr = ki.r;
  } else kbdTouchState.sent.clear();

  if (ws?.readyState === WebSocket.OPEN || isDcOpen()) {
    for (const [sid, bucket] of buckets) {
      // 같은 자리에 묶인 소스끼리는 스틱 터치 → 키보드 → 패드 순 우선
      const l = nonZero(bucket.tl) ? bucket.tl : nonZero(bucket.kl) ? bucket.kl : bucket.pl;
      const r = nonZero(bucket.tr) ? bucket.tr : nonZero(bucket.kr) ? bucket.kr : bucket.pr;
      const b = withHomeCombo([...bucket.buttons]).sort();
      const shake = bucket.shake;
      const isNeu = b.length === 0 && !nonZero(l) && !nonZero(r) && !shake;
      const baseObj = multi ? { b, l, r, s: sid } : { b, l, r };
      if (shake) baseObj.shake = true;
      if (b.length > 0 && !bucket.pressed) baseObj.held = true; // 다른 자리에서 누른 채 옮겨 온 버튼뿐임: 서버는 끊긴 자리에서 새로 누른 때만 스위치를 부름
      const sig = JSON.stringify(baseObj);
      const bKey = b.join(',');
      const prev = lastSlotInput.get(sid);
      const changed = !prev || sig !== prev.sig;
      const urgent = !prev || bKey !== prev.bKey || shake !== prev.shake || isNeu !== prev.neutral;
      if (changed) {
        if (urgent || tNow - prev.sentAt >= STICK_MIN_INTERVAL_MS) {
          // 버튼 구성·중립 여부가 바뀐 패킷(urgent)과 100ms 주기 도달 시 WS 동시 전송(동일 seq 로 서버가 중복 무시):
          // DC 는 재전송이 없어 누름 패킷 하나가 유실되면 짧은 탭이 통째로 사라짐
          const alsoWs = urgent || tNow - prev.keepaliveAt >= 100;
          const via = sendInputPacket(baseObj, { alsoWs });
          if (via) {
            const kaAt = (via === 'ws' || via === 'both') ? tNow : (prev ? prev.keepaliveAt : tNow);
            lastSlotInput.set(sid, { sig, bKey, shake, sentAt: tNow, keepaliveAt: kaAt, neutral: isNeu });
          }
        } else {
          scheduleTrailingInput();
        }
      } else if (tNow - prev.keepaliveAt >= 100) {
        // 100ms 마다 WS 로도 유지 신호(DC 유실 시 복구 + 서버 300ms stale 방지)
        const via = sendInputPacket(baseObj, { forceWs: true });
        if (via) {
          lastSlotInput.set(sid, { ...prev, sentAt: tNow, keepaliveAt: tNow });
        }
      }
    }
    for (const [sid, prev] of lastSlotInput) {
      if (!buckets.has(sid) && !prev.neutral) {
        // 손을 떼거나 자리를 옮긴 순간 중립을 DC+WS 로 전송해 버튼 해제 유실 방지
        const baseObj = neutralBase(sid);
        const sig = JSON.stringify(baseObj);
        const via = sendInputPacket(baseObj, { alsoWs: true });
        if (via) {
          lastSlotInput.set(sid, { sig, bKey: '', shake: false, sentAt: tNow, keepaliveAt: tNow, neutral: true });
        }
      }
    }
  }
}

function stopInputLoop() {
  clearInterval(inputLoopTimer);
  inputLoopTimer = null;
  inputLoopMs = 0;
  clearTimeout(pendingStickTimer);
  pendingStickTimer = null;
}

function syncInputLoop(hasPads = getPads().length > 0) {
  if (document.hidden) {
    stopInputLoop();
    return;
  }
  // 게임패드 연결 시 4ms(250Hz) 폴링, 미연결 시 키보드/터치는 이벤트 즉시 전송 + 50ms keepalive 타이머
  const targetMs = hasPads ? 4 : 50;
  if (inputLoopTimer && inputLoopMs === targetMs) return;
  clearInterval(inputLoopTimer);
  inputLoopMs = targetMs;
  inputLoopTimer = setInterval(() => flushInput(), targetMs);
}

window.notifyInputChange = () => {
  if (!document.hidden) flushInput();
};

function renderFrame(tNow) {
  const pads = getPads();
  const gp = primaryPad(pads);
  syncInputLoop(pads.length > 0);
  for (const [sid, entry] of slotRumble) {
    if ((entry.amp[0] > 0 || entry.amp[1] > 0 || entry.lh[0] > 0 || entry.lh[1] > 0) && tNow - entry.at >= RUMBLE_KEEPALIVE_MS) {
      playSlotRumble(sid, pads, tNow);
    }
  }
  window.updateTouchVisibility?.(pads.length > 0);
  followTurn(pads, tNow);
  buzzMovedPads(pads);
  padStart(pads);

  const multi = isMultiSlot();
  if (multi) {
    const curBarSrc = barSourceKey(pads);
    if (curBarSrc !== lastBarSourceKey) {
      lastBarSourceKey = curBarSrc;
      updateSeatBarInPlace(pads);
      syncSeatClaim(false, pads);
    }
  }
  if (settingsDlg.open) renderSlotSources(pads);

  // 패드가 안 잡힐 때 원인 구분용: 보안 컨텍스트 / API 존재 / 연결 이벤트 수
  const diag = t('diag', {
    sec: window.isSecureContext ? t('yes') : t('no'),
    api: 'getGamepads' in navigator ? t('yes') : t('no'),
    n: padEvents,
  });
  const videoText = i18n.has(videoStateKey) ? t(videoStateKey) : videoStateKey.replace(/^video_/, '');
  const path = currentInputPath();
  let sw, padText, text;
  if (multi) {
    const mySeat = slotName(getSourceSlot(barSourceKey(pads)));
    const fails = slotsInfo.map((s) => s.fail && failText(s.fail)); // 같은 이유가 이어지는 자리는 이름만 모음: 함께 자는 자리마다 되풀이하면 길어져 버튼을 덮음
    sw = switchState === 'bridge_closed' && demoSlotsCount === 0
      ? t('sw_bridge_closed')
      : slotsInfo.map((s, i) => (fails[i] && fails[i] === fails[i + 1] ? slotName(i) : `${slotName(i)} ${fails[i] || t(`slotShort_${slotStateKind(s)}`)}`)).join(' · ');
    if (pads.length > 0) {
      padText = pads.map((g) => `${slotName(getSourceSlot(gpKey(g)))} ${gpShortName(g)}`).join(' · ');
    } else if (document.body.classList.contains('tp-on')) {
      padText = `${t('touchpad')} (${slotName(getSourceSlot(KBD_TOUCH_KEY))})`;
    } else {
      padText = `${t('padNone', { diag })} (${slotName(getSourceSlot(KBD_TOUCH_KEY))})`;
    }
    text = t('statusLineMulti', { seat: mySeat, sw, video: videoText, path, pad: padText });
  } else {
    padText = gp ? gpShortName(gp)
      : document.body.classList.contains('tp-on') ? t('touchpad') : t('padNone', { diag });
    const fail = slotsInfo[0]?.state === switchState && slotsInfo[0].fail; // 브리지가 끊기면 switchState 만 바뀜: 그때는 옛 이유를 보이지 않음
    const swText = fail ? failText(fail) : i18n.has(`sw_${switchState}`) ? t(`sw_${switchState}`) : switchState;
    sw = `${swText}${mode && mode !== 'pro' ? ` (${modeLabel(mode)})` : ''}`;
    text = t('statusLine', { sw, video: videoText, path, pad: padText });
  }
  if (role === 'watch') text = t('statusLineWatch', { sw, video: videoText });
  if (statusEl.textContent !== text) { statusEl.textContent = text; wakeChrome(); }
  requestAnimationFrame(renderFrame);
}

const sendNeutral = () => {
  if (ws?.readyState !== WebSocket.OPEN && !isDcOpen()) return;
  const now = performance.now();
  for (const [sid, prev] of lastSlotInput) {
    if (!prev.neutral) {
      const baseObj = neutralBase(sid);
      const sig = JSON.stringify(baseObj);
      const via = sendInputPacket(baseObj, { alsoWs: true });
      if (via) {
        lastSlotInput.set(sid, { sig, bKey: '', shake: false, sentAt: now, keepaliveAt: now, neutral: true });
      }
    }
  }
};
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    stopInputLoop();
    stopMotionSendLoop();
    sendNeutral();
    for (const st of gpComboState.values()) { st.tapUntil = 0; if (st.sel === 'wait') st.sel = 'game'; } // 숨겨진 사이에 뗀 − 를 돌아와서 보내지 않게
    if (motionOn) sendMotionFrame(IMU_REST_SAMPLE, { force: true });
    clearVisualRumble();
    prevStats = null;
    stopRvfc();
  } else {
    wsHeardAt = performance.now(); // 숨겨진 동안 멈춘 타이머 때문에 살아 있는 연결을 버리지 않게
    // 재생 중 앱 전환에서 돌아왔을 때 영상이 붙어 있지 않으면 기다리지 않고 바로 다시 연결
    if (document.body.classList.contains('playing') && pc?.connectionState !== 'connected') restartVideo(0);
    // 화면 꺼짐 방지는 페이지가 숨겨질 때 브라우저가 풀어 버리므로 돌아오면 다시 요청
    if (document.body.classList.contains('playing')) navigator.wakeLock?.request('screen').catch(() => {});
    syncInputLoop();
    syncMotionSendLoop();
    if (statsOn) startRvfc();
  }
});
window.addEventListener('blur', sendNeutral);

// --- PC 창모드 · 전체 화면 전환 · 시작 시 전체화면 설정 ---
// PC(포인터 fine + hover, 모바일 OS 제외)에서는 창모드가 기본, 모바일/터치는 시작 시 전체화면 기본
const isDesktopEnv = () => Boolean(window.matchMedia?.('(hover: hover) and (pointer: fine)')?.matches) && !isIOS && !isAndroid;
const canFullscreen = () => Boolean(
  (document.fullscreenEnabled ?? document.webkitFullscreenEnabled ?? true) &&
  (typeof document.documentElement.requestFullscreen === 'function' ||
   typeof document.documentElement.webkitRequestFullscreen === 'function')
);
const isFullscreen = () => Boolean(document.fullscreenElement || document.webkitFullscreenElement);

let autoFullscreenPref = readStorage('autoFullscreen'); // '1' | '0' | null(기기 기본)
if (autoFullscreenPref !== '1' && autoFullscreenPref !== '0') autoFullscreenPref = null;

function isAutoFullscreenOn() {
  if (autoFullscreenPref === '1') return true;
  if (autoFullscreenPref === '0') return false;
  return !isDesktopEnv();
}

function syncStartBtnLabel() {
  if (!startBtn) return;
  const key = isAutoFullscreenOn() && canFullscreen() ? 'start' : 'startWindowed';
  startBtn.dataset.i18n = key;
  startBtn.textContent = t(key);
}

function syncFullscreenUi() {
  const supported = canFullscreen();
  if (fsToggle) {
    fsToggle.hidden = !supported;
    fsToggle.setAttribute('aria-pressed', String(isFullscreen()));
  }
  if (autoFullscreenOpt) {
    autoFullscreenOpt.disabled = !supported;
    autoFullscreenOpt.checked = supported && isAutoFullscreenOn();
  }
  syncStartBtnLabel();
}

async function enterFullscreen() {
  if (!canFullscreen() || isFullscreen()) return false;
  try {
    if (typeof document.documentElement.requestFullscreen === 'function') {
      await document.documentElement.requestFullscreen();
      return true;
    }
    if (typeof document.documentElement.webkitRequestFullscreen === 'function') {
      document.documentElement.webkitRequestFullscreen();
      return true;
    }
  } catch {}
  return false;
}

function toggleFullscreen() {
  if (!canFullscreen()) return false;
  try {
    if (isFullscreen()) {
      const p = document.exitFullscreen?.() ?? document.webkitExitFullscreen?.();
      Promise.resolve(p).catch(() => {});
    } else {
      const p = document.documentElement.requestFullscreen?.() ?? document.documentElement.webkitRequestFullscreen?.();
      Promise.resolve(p).catch(() => {});
    }
    return true;
  } catch {
    return false;
  }
}
window.toggleFullscreen = toggleFullscreen;

fsToggle?.addEventListener('click', (e) => {
  toggleFullscreen();
  // 포인터 클릭 후 포커스가 남으면 Enter(Switch A)가 전체화면 버튼을 다시 누르므로 포인터 클릭만 해제
  if (e.detail > 0) fsToggle.blur();
});
autoFullscreenOpt?.addEventListener('change', () => {
  autoFullscreenPref = autoFullscreenOpt.checked ? '1' : '0';
  writeStorage('autoFullscreen', autoFullscreenPref);
  syncStartBtnLabel();
});
document.addEventListener('fullscreenchange', syncFullscreenUi);
document.addEventListener('webkitfullscreenchange', syncFullscreenUi);

// --- 도구 버튼·상태 줄 자동 숨김 (CSS 가 영상이 화면을 채우는 모양에서만 적용) ---
function wakeChrome(ms = 3000) {
  const now = performance.now();
  document.body.classList.remove('chrome-idle');
  clearTimeout(wakeChrome.timer); // 함수 속성: 이 줄보다 먼저 도는 renderFrame 에서 불려도 안전
  wakeChrome.until = Math.max(wakeChrome.until ?? 0, now + ms); // 더 오래 보이기로 했으면 줄이지 않음
  wakeChrome.timer = setTimeout(() => document.body.classList.add('chrome-idle'), wakeChrome.until - now);
}
// pointerdown 이 아니라 click: 숨은 버튼 자리를 탭했을 때 그 탭이 버튼까지 누르지 않게. 화면 컨트롤러 조작으로는 깨우지 않음
document.addEventListener('click', (e) => { if (!e.target.closest?.('#tp button, #tp .stick, #tp .dpad')) wakeChrome(); });
document.addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') wakeChrome(); });

// 시작 화면을 패드 버튼으로 넘김. Chromium 은 패드 버튼을 사용자 조작으로 쳐서 소리 재생 · 전체 화면이 허용됨.
// 그렇지 않은 브라우저는 isActive 가 false 라 화면을 누르라는 안내만 보임
let padStartPrev = false;
function padStart(pads) {
  const pressed = pads.some((g) => g.buttons.some((b) => b.pressed));
  if (pressed && !padStartPrev && !document.body.classList.contains('playing') && !document.querySelector('dialog[open]')) {
    if (navigator.userActivation?.isActive) startBtn.click();
    else if (startHint) { // 보일 때 글을 넣어야 화면 낭독기가 읽음
      startHint.dataset.i18n = 'startPadHint'; // 언어를 바꾸면 따라 바뀌게
      startHint.textContent = t('startPadHint');
    }
  }
  padStartPrev = pressed;
}

if (turnFollowOpt) {
  turnFollowOpt.checked = isTurnFollowOn();
  turnFollowOpt.addEventListener('change', () => {
    writeStorage(TURN_FOLLOW_KEY, turnFollowPref = turnFollowOpt.checked ? '1' : '0');
    if (turnFollowPref === '0' && turnSeat) { // 끄면 잠시 옮겼던 패드는 원래 자리로
      turnSeat = null;
      const pads = getPads();
      refreshRumbleForAllPads(pads);
      updateSeatBarInPlace(pads);
      syncSeatClaim(false, pads);
    }
  });
}

startBtn.addEventListener('click', async () => {
  video.muted = false;
  if (audio) audio.muted = false;
  video.play().catch(() => {});
  if (audio?.srcObject) audio.play().catch(() => {});
  document.body.classList.add('playing');
  wakeSeatBar();
  if (isAutoFullscreenOn()) await enterFullscreen();
  lockAndroidLandscape();
  await navigator.wakeLock?.request('screen').catch(() => {});
  maybePromptSeat();
  syncSeatClaim();
});

applyDeadzone(deadzonePct, false);
syncFullscreenUi();
syncMotionUi();
syncRumbleVisOpt();
setStatsEnabled(statsOn, false);
if (demoSlotsCount > 0) applySlotsInfo(makeDemoSlots(demoSlotsCount));
else {
  renderSlotsPanel(false);
  renderSeatBar(false);
}
// 패드 종류 감지 자기검사
console.assert(detectPadKind('Xbox Wireless Controller (STANDARD GAMEPAD Vendor: 045e Product: 0b13)') === 'xbox', 'detectPadKind: xbox wireless');
console.assert(detectPadKind('Xbox 360 Controller (XInput STANDARD GAMEPAD)') === 'xbox', 'detectPadKind: xinput');
console.assert(detectPadKind('Microsoft Pad (Vendor: 045E Product: 02EA)') === 'xbox', 'detectPadKind: 045e');
console.assert(detectPadKind('DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)') === 'playstation', 'detectPadKind: dualsense');
console.assert(detectPadKind('DUALSHOCK 4 Wireless Controller') === 'playstation', 'detectPadKind: dualshock');
console.assert(detectPadKind('Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 09cc)') === 'playstation', 'detectPadKind: 054c');
console.assert(detectPadKind('Wireless Controller') === 'playstation', 'detectPadKind: wireless controller');
console.assert(detectPadKind('Pro Controller (STANDARD GAMEPAD Vendor: 057e Product: 2009)') === 'nintendo', 'detectPadKind: pro controller');
console.assert(detectPadKind('057E-200E-Joy-Con') === 'nintendo', 'detectPadKind: 057e');
console.assert(detectPadKind('Generic USB Gamepad') === 'generic', 'detectPadKind: generic');
console.assert(detectPadKind('') === 'generic', 'detectPadKind: empty');
// answer SDP audio msid 분리 자기검사
(() => {
  const sampleSdp = [
    'v=0',
    'o=- 1 2 IN IP4 127.0.0.1',
    's=-',
    't=0 0',
    'a=group:BUNDLE 0 1',
    'a=msid-semantic: WMS *',
    'm=video 9 UDP/TLS/RTP/SAVPF 96',
    'a=mid:0',
    'a=msid:mediamtx video-track',
    'a=ssrc:1111 cname:pion',
    'a=ssrc:1111 msid:mediamtx video-track',
    'm=audio 9 UDP/TLS/RTP/SAVPF 111',
    'a=mid:1',
    'a=msid:mediamtx audio-track',
    'a=ssrc:2222 cname:pion',
    'a=ssrc:2222 msid:mediamtx audio-track',
    '',
  ].join('\r\n');
  const out = unsyncAudioMsid(sampleSdp);
  const [vSec, aSec] = [out.slice(out.indexOf('m=video'), out.indexOf('m=audio')), out.slice(out.indexOf('m=audio'))];
  console.assert(vSec.includes('a=msid:mediamtx video-track\r\n'), 'unsyncAudioMsid: video a=msid preserved');
  console.assert(vSec.includes('a=ssrc:1111 msid:mediamtx video-track\r\n'), 'unsyncAudioMsid: video ssrc msid preserved');
  console.assert(aSec.includes('a=msid:av-unsync-audio audio-track\r\n'), 'unsyncAudioMsid: audio a=msid changed');
  console.assert(aSec.includes('a=ssrc:2222 msid:av-unsync-audio audio-track\r\n'), 'unsyncAudioMsid: audio ssrc msid changed');
  console.assert(aSec.includes('a=ssrc:2222 cname:pion\r\n'), 'unsyncAudioMsid: audio cname preserved');

  const noAudioMsid = [
    'v=0',
    'a=msid-semantic: WMS stream0',
    'm=video 9 UDP/TLS/RTP/SAVPF 96',
    'a=msid:stream0 v0',
    'm=audio 9 UDP/TLS/RTP/SAVPF 111',
    'a=rtpmap:111 opus/48000/2',
    '',
  ].join('\r\n');
  const out2 = unsyncAudioMsid(noAudioMsid);
  console.assert(out2.includes('a=msid-semantic: WMS stream0 av-unsync-audio\r\n'), 'unsyncAudioMsid: msid-semantic updated');
  console.assert(out2.includes('a=msid:stream0 v0\r\n'), 'unsyncAudioMsid: video msid untouched when audio lacked msid');
  console.assert(out2.slice(out2.indexOf('m=audio')).includes('a=msid:av-unsync-audio av-unsync-audio-track\r\n'), 'unsyncAudioMsid: audio a=msid added');

  const collideSdp = 'v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=msid:av-unsync-audio v0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\na=msid:av-unsync-audio a0\r\n';
  const out3 = unsyncAudioMsid(collideSdp);
  console.assert(out3.includes('a=msid:av-unsync-audio v0\r\n'), 'unsyncAudioMsid: colliding video msid untouched');
  console.assert(out3.slice(out3.indexOf('m=audio')).includes('a=msid:av-unsync-audio-1 a0\r\n'), 'unsyncAudioMsid: colliding audio msid disambiguated');
})();
// 모션 좌표 회전·영점 보정 자기검사
(() => {
  const flat = deviceMotionToPro({ x: 0, y: 0, z: G_ACCEL }, { alpha: 0, beta: 0, gamma: 0 }, 0, 1);
  console.assert(flat && Math.abs(flat[0]) < 1e-6 && Math.abs(flat[1]) < 1e-6 && Math.abs(flat[2] - 1) < 1e-6, 'motion: flat rest');
  const flatIos = deviceMotionToPro({ x: 0, y: 0, z: -G_ACCEL }, { alpha: 0, beta: 0, gamma: 0 }, 0, -1);
  console.assert(flatIos && Math.abs(flatIos[2] - 1) < 1e-6, 'motion: iOS flat rest');
  const rot90 = rotateForScreen(1, 0, 90);
  console.assert(rot90[0] === 0 && rot90[1] === 1, 'motion: rotateForScreen 90');
  const tilted = [Math.SQRT1_2, 0, Math.SQRT1_2, 1.5, -2.0, 0.5];
  const cal = makeZeroCal(tilted);
  const leveled = applyZeroCal(tilted, cal);
  console.assert(Math.abs(leveled[0]) < 1e-5 && Math.abs(leveled[1]) < 1e-5 && Math.abs(leveled[2] - 1) < 1e-5, 'motion: zero cal gravity');
  console.assert(Math.abs(leveled[3]) < 1e-5 && Math.abs(leveled[4]) < 1e-5 && Math.abs(leveled[5]) < 1e-5, 'motion: zero cal gyro');
})();

// --- 진단 화면: 서버(/diag)가 읽어 준 상태 + 이 기기에서만 아는 것(입력 경로 · HTTPS)을 한 줄씩 정상/주의/문제로 보임 ---
const diagList = document.getElementById('diagList');
const diagSum = document.getElementById('diagSum');
const diagText = document.getElementById('diagText');
const diagCopyMsg = document.getElementById('diagCopyMsg');
let diagData = null; // 마지막 /diag 응답 (못 받았으면 null)
let diagTimer = 0;

function diagRows(d) {
  const rows = [];
  const add = (key, level, val, hint, name) => rows.push({ key, level, val, hint: level === 'ok' ? '' : hint, name: name || t(`diag_${key}`) });
  const join = (...parts) => parts.filter(Boolean).join(' · ');
  if (!d) add('server', 'bad', t('diagNoServer'), 'server');
  else {
    const { capture: c, bluetooth: b, encoder: e, stream: s } = d;
    const fps = e.fps != null && `${e.fps} fps`;
    const slow = e.fps != null && e.fps < (/p30$/.test(e.preset || '') ? 30 : 60) * 0.9;
    if (!c.devices.length) add('capture', 'bad', t('diagNone'), 'capture');
    else add('capture', slow ? 'warn' : 'ok', join(c.devices.join(', '), c.format, fps), 'fps');
    if (b.blocked || !b.adapters) add('bluetooth', 'bad', t(b.blocked ? 'diagBlocked' : 'diagNone'), 'bluetooth');
    else add('bluetooth', 'ok', t('diagAdapters', { n: b.adapters }));
    d.slots.forEach((sl, i) => {
      const name = t('diag_slot', { slot: slotName(i) });
      const mode = t(`mode_${sl.mode}`);
      if (sl.state === 'connected') add(`slot${i}`, 'ok', join(t('slotState_connected'), mode), '', name);
      else if (sl.state === 'crashed') add(`slot${i}`, 'bad', t('diagCrashed'), 'crashed', name);
      else if (sl.fail) add(`slot${i}`, 'warn', join(t(`fail_${sl.fail.why}`, sl.fail), mode), sl.fail.why === 'refused' ? 'pair' : `fail_${sl.fail.why}`, name);
      else add(`slot${i}`, 'warn', join(slotStateText(sl), mode), slotStateKind(sl) === 'waiting' && !sl.pairing ? '' : 'pair', name); // 서버가 다시 잇는 중이면 사용자가 할 일이 없음
    });
    if (!e.running) add('encoder', 'bad', t('diagStopped'), 'encoder');
    else add('encoder', 'ok', join((s.codecs || []).join(' + '), e.preset, e.backend, fps, s.kbps != null && `${(s.kbps / 1000).toFixed(1)} Mbps`));
    if (!s.api) add('stream', 'warn', t('diagUnknown'), 'mtxapi');
    else if (!s.ready) add('stream', 'bad', t('diagNotLive'), 'stream');
    else add('stream', 'ok', t('diagLive', { n: s.viewers }));
  }
  if (isDcOpen()) add('input', 'ok', t('diagInputDc'));
  else if (ws && ws.readyState === WebSocket.OPEN) add('input', 'warn', t('diagInputWs'), 'input');
  else add('input', 'bad', t('diagInputNone'), 'server');
  const https = location.protocol === 'https:';
  add('access', https ? 'ok' : 'warn', join(https ? 'HTTPS' : 'HTTP', d && t(d.token ? 'diagTokenOn' : 'diagTokenOff')), 'https');
  if (d?.autoq) { // 고른 프리셋보다 낮춰 쓰는 중이면 네트워크가 나쁘다는 뜻
    const q = d.autoq;
    const levels = Object.entries((q.on && q.levels) || {}); // 기기마다 따로 조절하는 중: [단계, 기기 수]. 이름 중간에서 줄이 끊기지 않는 하이픈으로 보임
    const lowered = q.on && (q.quality !== q.picked || levels.some(([level]) => level !== q.picked));
    const state = lowered && !levels.length ? t('diagAutoqLowered', q) : t(q.on ? 'valOn' : 'valOff');
    add('autoq', lowered ? 'warn' : 'ok', join(state, ...levels.map(([level, n]) => t('diagAutoqLevel', { q: level.replace('-', '\u2011'), n }))), 'autoq');
  }
  // 잴 수 있을 때만 보임 (영상이 꺼져 있거나 아직 답이 없으면 줄 없음)
  if (diagLat) add('latVideo', 'ok', t('diagLatVideo', diagLat));
  const sharp = window.sharpenTiming?.();
  if (sharp) add('sharpen', 'ok', t('diagSharpen', sharp));
  if (Number.isFinite(inputRtt)) add('latInput', 'ok', `${Math.round(inputRtt / 2)} ms`);
  if (statsOn) add('latSeg', 'ok', t('statsLine6', segVars())); // 통계 오버레이와 같은 숫자 ("진단 내용 복사"에도 들어감)
  if (d) add('ice', 'ok', d.ice ? d.ice.toUpperCase() : t('diagIceNone'));
  if (d) add('version', 'ok', d.version);
  return rows;
}

// 값이 2초마다 바뀌어도 줄을 새로 만들지 않고 글자만 바꿈 (힌트 링크의 포커스가 유지되게)
function renderDiag() {
  const rows = diagRows(diagData);
  const seen = new Set(rows.map((r) => r.key));
  for (const li of [...diagList.children]) if (!seen.has(li.dataset.key)) li.remove();
  rows.forEach((r, i) => {
    let li = diagList.querySelector(`[data-key="${r.key}"]`);
    if (!li) {
      li = document.createElement('li');
      li.className = 'diag-row';
      li.dataset.key = r.key;
      li.append(...['diag-mark', 'diag-name', 'diag-val'].map((c) => Object.assign(document.createElement('span'), { className: c })));
    }
    if (diagList.children[i] !== li) diagList.insertBefore(li, diagList.children[i] || null);
    const hintText = r.hint ? t(`diagHint_${r.hint}`, { page: seatsPageName() }) : '';
    if (li.dataset.hint !== hintText) {
      li.dataset.hint = hintText;
      li.querySelector('.diag-hint')?.remove();
      if (hintText) {
        const p = Object.assign(document.createElement('p'), { className: 'diag-hint', textContent: `${hintText} ` });
        p.append(Object.assign(document.createElement('a'), { href: t('diagDocsUrl'), target: '_blank', rel: 'noopener', textContent: t('diagDocs') }));
        li.append(p);
      }
    }
    li.dataset.level = r.level;
    [t({ ok: 'diagOk', warn: 'diagWarn', bad: 'diagBad' }[r.level]), r.name, r.val].forEach((text, n) => {
      if (li.children[n].textContent !== text) li.children[n].textContent = text;
    });
  });
  const count = (level) => rows.filter((r) => r.level === level).length;
  const bad = count('bad'), warn = count('warn');
  setText(diagSum, bad ? `${t('diagBad')} ${bad}` : warn ? t('diagWarnN', { n: warn }) : t('diagOk')); // 심한 것 하나만
  diagSum.classList.toggle('bad', bad > 0); // 주의는 고칠 것이 없어도 늘 뜰 수 있어(http 주소 등) 끊긴 자리처럼 눈에 띄지 않게
  return rows;
}

// 지연 줄: 영상 = 수신 버퍼 + 디코드 + 왕복 시간 절반 (서버를 떠난 뒤부터 디코드까지), 입력 = 서버까지 왕복 시간 절반.
// 캡처 · 인코딩 · 화면 표시 · 블루투스 구간은 브라우저가 알 수 없어 빠짐 (docs/latency.md)
let diagLat = null; // { total, buf, dec, net } ms, 영상이 없으면 null
let diagLatPrev = null;
function videoLatency(bufMs, decMs, rttMs) {
  if (!Number.isFinite(bufMs)) return null;
  const r = (x) => (Number.isFinite(x) ? Math.round(x) : 0);
  const p = { buf: r(bufMs), dec: r(decMs), net: r(rttMs / 2) };
  return { ...p, total: p.buf + p.dec + p.net };
}
console.assert(videoLatency(NaN, 4, 20) === null && videoLatency(20.4, 3.6, 21).total === 35 && videoLatency(20, NaN, NaN).total === 20, 'videoLatency');
async function sampleDiagLatency() {
  sendInputPing(); // 답은 다음 새로 고침(2초 뒤) 때 반영
  const cur = pc?.connectionState === 'connected' ? pc : null;
  const report = cur ? await cur.getStats().catch(() => null) : null;
  let v = null, rtt = NaN;
  report?.forEach((r) => {
    if (r.type === 'inbound-rtp' && (r.kind ?? r.mediaType) === 'video') v = r;
    else if (r.type === 'candidate-pair' && r.state === 'succeeded' && (r.nominated || r.selected) && Number.isFinite(r.currentRoundTripTime)) rtt = r.currentRoundTripTime * 1000;
  });
  const prev = diagLatPrev, same = prev?.pc === cur;
  diagLatPrev = v ? { pc: cur, jd: v.jitterBufferDelay, jc: v.jitterBufferEmittedCount, dt: v.totalDecodeTime, fd: v.framesDecoded } : null;
  diagLat = v ? videoLatency(
    intervalAvgMs(same, v.jitterBufferDelay, v.jitterBufferEmittedCount, prev?.jd, prev?.jc),
    intervalAvgMs(same, v.totalDecodeTime, v.framesDecoded, prev?.dt, prev?.fd), rtt) : null;
}

async function refreshDiag() {
  await sampleDiagLatency();
  try {
    const res = await fetch(withToken('diag'), { cache: 'no-store', signal: AbortSignal.timeout(4000) });
    diagData = res.ok ? await res.json() : null;
  } catch { diagData = null; }
  try { renderDiag(); } catch { diagData = null; renderDiag(); } // 모양이 다른 응답(옛 서버 · 프록시)은 응답 없음으로
}

// 버그 신고용 글: 화면에 보이는 줄 그대로. 서버는 주소 · MAC · 토큰을 보내지 않지만, 장치 이름 등에 섞여 들어와도 가림
function redactPrivate(text) {
  let out = text.replace(/\b(?:\d{1,3}\.){3}\d{1,3}\b|\b(?:[0-9a-f]{1,4}:+){1,7}[0-9a-f]{1,4}\b/gi, '[hidden]');
  for (const secret of [location.hostname, accessToken]) if (secret) out = out.split(secret).join('[hidden]');
  return out;
}
function diagReportText() {
  const mark = { ok: '[OK]  ', warn: '[WARN]', bad: '[FAIL]' };
  const lines = renderDiag().map((r) => `${mark[r.level]} ${r.name}: ${r.val}`);
  return `${redactPrivate(['switch2-remote diagnostics', ...lines].join('\n'))}\nBrowser: ${navigator.userAgent}`;
}

settingsBtn.addEventListener('click', refreshDiag); // 홈의 진단 줄에 요약(정상 / 문제 n)을 보이려고 한 번
settingsDlg.addEventListener('click', (e) => {
  if (!e.target.closest('[data-page="pageDiag"]')) return;
  diagText.hidden = true;
  diagCopyMsg.textContent = '';
  refreshDiag();
  clearInterval(diagTimer);
  diagTimer = setInterval(() => { // 진단 화면이 열려 있는 동안만 2초마다
    if (settingsDlg.open && document.getElementById('pageDiag').classList.contains('on')) refreshDiag();
    else clearInterval(diagTimer);
  }, 2000);
});
document.getElementById('diagCopyBtn').addEventListener('click', async () => {
  const text = diagReportText();
  try {
    await navigator.clipboard.writeText(text);
    diagCopyMsg.textContent = t('diagCopied');
  } catch { // 평문 http 에서는 클립보드 API 가 없음: 글을 보여 주고 골라 둠
    diagText.value = text;
    diagText.hidden = false;
    diagText.select();
    diagCopyMsg.textContent = t('diagCopyManual');
  }
});
// 로그 묶음: 서버가 가린 zip 을 받아 저장 (주소에 토큰이 붙어 링크 대신 fetch 로 받음: 실패를 화면에 알릴 수 있음)
document.getElementById('diagBundleBtn').addEventListener('click', async (e) => {
  const btn = e.currentTarget, msg = document.getElementById('diagBundleMsg');
  btn.disabled = true;
  msg.textContent = t('diagBundleBusy');
  try {
    const res = await fetch(withToken('diag/bundle'), { cache: 'no-store', signal: AbortSignal.timeout(15000) });
    if (!res.ok) throw new Error(res.status);
    const url = URL.createObjectURL(await res.blob());
    Object.assign(document.createElement('a'), { href: url, download: 'switch2-remote-logs.zip' }).click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    msg.textContent = t('diagBundleDone');
  } catch {
    msg.textContent = t('diagBundleFail');
  }
  btn.disabled = false;
});
window.addEventListener('langchange', renderDiag);

// --- 링크 공유 (서버에 TOKEN 이 있고 관리자일 때만 서버가 목록을 보냄): 관전 · 자리별 링크 만들기 · 복사 · 지우기 ---
const linkCol = document.getElementById('linkCol');
const linkList = document.getElementById('linkList');
const linkKindSel = document.getElementById('linkKindSel');
const linkMsg = document.getElementById('linkMsg');
const linkText = document.getElementById('linkText');
let linksNow = null;
let linksSig = null;
// 남은 시간은 서버가 센 초(left)로만 보임: 이 기기의 시계는 쓰지 않음
const linkLeft = (ln) => (typeof ln.left !== 'number' ? t('linkNoExp')
  : ln.left >= 172800 ? t('linkLeftDays', { n: Math.floor(ln.left / 86400) })
  : ln.left >= 7200 ? t('linkLeftHours', { n: Math.floor(ln.left / 3600) })
  : t('linkLeftMins', { n: Math.max(1, Math.ceil(ln.left / 60)) }));
const linkName = (ln) => (ln.role === 'watch' ? t('linkWatch') : t('linkSeat', { slot: slotName(ln.slot) }));
function renderLinks(links = linksNow) {
  linksNow = Array.isArray(links) ? links : null;
  linkCol.hidden = !linksNow;
  if (!linksNow) return;
  // 남은 시간은 매초 바뀌므로 줄을 다시 만들지 않고 글자만 고침 (다시 만들면 초점을 잃음)
  const sig = `${i18n.getLang()}|${slotCount()}|${linksNow.map((ln) => ln.k)}`;
  if (sig === linksSig) {
    linksNow.forEach((ln, i) => { const el = linkList.children[i].children[1], text = linkLeft(ln); if (el.textContent !== text) el.textContent = text; });
    return;
  }
  linksSig = sig;
  const kind = linkKindSel.value || 'watch';
  linkKindSel.replaceChildren(new Option(t('linkWatch'), 'watch'),
    ...Array.from({ length: slotCount() }, (_, i) => new Option(t('linkSeat', { slot: slotName(i) }), String(i))));
  linkKindSel.value = kind;
  const hadFocus = linkList.contains(document.activeElement);
  linkList.replaceChildren(...linksNow.map((ln) => {
    const li = document.createElement('li');
    li.className = 'link-row';
    const name = document.createElement('span');
    name.textContent = `${linkName(ln)} · …${ln.k.slice(-4)}`; // 끝 4글자: 같은 종류의 링크를 가려내는 표시
    li.append(name, Object.assign(document.createElement('span'), { className: 'link-left', textContent: linkLeft(ln) }));
    for (const [act, key] of [['copy', 'linkCopy'], ['del', 'linkDel']]) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'action-btn';
      b.dataset.linkAct = act;
      b.dataset.k = ln.k;
      b.textContent = t(key);
      b.setAttribute('aria-label', `${t(key)}: ${name.textContent}`);
      li.append(b);
    }
    return li;
  }));
  if (hadFocus) document.getElementById('linkAddBtn').focus(); // 지운 줄에 있던 초점
}
document.getElementById('linkAddBtn').addEventListener('click', () => {
  if (ws?.readyState !== WebSocket.OPEN) return;
  const ttl = Number(document.getElementById('linkTtlSel').value);
  ws.send(JSON.stringify({ link_add: linkKindSel.value === 'watch' ? 'watch' : Number(linkKindSel.value), ...(ttl && { ttl }) }));
});
linkList.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-link-act]');
  const ln = b && linksNow.find((l) => l.k === b.dataset.k);
  if (!ln) return;
  if (b.dataset.linkAct === 'del') {
    openConfirm({ title: t('linkDelTitle', { name: linkName(ln) }), msg: t('linkDelMsg'), okLabel: t('linkDel'), action: { type: 'linkDel', value: ln.k } });
    return;
  }
  const url = `${location.origin}${location.pathname}?k=${encodeURIComponent(ln.k)}`;
  try {
    await navigator.clipboard.writeText(url);
    linkText.hidden = true;
    linkMsg.textContent = t('linkCopied', { name: linkName(ln) });
  } catch { // 평문 http 에서는 클립보드 API 가 없음: 주소를 보여 주고 골라 둠
    linkText.value = url;
    linkText.hidden = false;
    linkText.select();
    linkMsg.textContent = t('linkCopyManual');
  }
});
window.addEventListener('langchange', () => { linksSig = null; renderLinks(); });

// --- Moonlight 페어링 (서버가 moonlight 를 알린 관리자만): PIN 넣기 · 페어링된 기기 보기 · 해제 ---
const mlCol = document.getElementById('mlCol');
const mlPending = document.getElementById('mlPending');
const mlList = document.getElementById('mlList');
const mlMsg = document.getElementById('mlMsg');
let mlNow = null; // { pending: [{ secret, ip }], clients: [{ id, ip }] }
let mlSig = null;
let mlBad = false; // 직전 응답이 실패였음
let mlStuck = false; // PIN 을 보냈는데 기기가 늘지 않음
let mlWait = 0;
const ML_PAIR_WAIT_MS = 10000;
// 링크(TOKEN)와 Moonlight 는 켠 서버에만 있음: 켠 것만 이름에 담고, 둘 다 없으면 줄을 숨김. PIN 을 기다리는 요청은 첫 화면에도 알림
function syncShareRow() {
  document.getElementById('navShare').hidden = linkCol.hidden && mlCol.hidden;
  setPageName('pageShare', mlCol.hidden ? 'secLinks' : linkCol.hidden ? 'secMlOnly' : 'secShare');
  setText(document.getElementById('shareSum'), !mlCol.hidden && mlNow?.pending.length ? t('mlWaiting') : '');
}
function mlSend(msg) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
}
const mlName = (c, i) => t('mlDevice', { n: i + 1, id: c.id.slice(-4) }); // 끝 4글자: 기기를 가려내는 표시
function mlRow(text) {
  const li = document.createElement('li');
  li.className = 'slot-hint';
  li.textContent = text;
  return li;
}
function renderMoonlight(data = mlNow) {
  if (!data) return;
  const bad = data.ok === false;
  if (!bad && mlNow && data.clients.length !== mlNow.clients.length) { mlStuck = false; clearTimeout(mlWait); }
  mlMsg.classList.toggle('err', bad || mlStuck);
  if (bad) mlMsg.textContent = t('mlFailed');
  else if (mlBad) mlMsg.textContent = ''; // 실패 뒤 첫 정상 응답: 늘어난 것으로 보지 않음
  else if (mlNow && data.clients.length !== mlNow.clients.length) mlMsg.textContent = data.clients.length > mlNow.clients.length ? t('mlPaired') : '';
  mlBad = bad;
  if (bad && mlNow) return; // 실패 응답의 빈 목록으로 덮지 않고 마지막 목록을 둠
  mlNow = data;
  syncShareRow();
  const sig = `${i18n.getLang()}|${JSON.stringify([mlNow.pending, mlNow.clients])}`;
  if (sig === mlSig) return; // 2초마다 오는 같은 목록으로 다시 그리지 않음
  mlSig = sig;
  const typed = new Map([...mlPending.querySelectorAll('input')].map((el) => [el.dataset.secret, el.value]));
  const focused = mlCol.contains(document.activeElement) ? document.activeElement : null;
  const focusKey = focused?.dataset.secret ?? focused?.dataset.id;
  mlPending.replaceChildren(...(mlNow.pending.length ? mlNow.pending.map((req, i) => {
    const li = document.createElement('li');
    li.className = 'link-row';
    const form = document.createElement('form');
    form.className = 'ml-pin';
    const label = document.createElement('label');
    label.htmlFor = `mlPin${i}`;
    label.textContent = t('mlPinLabel', { ip: req.ip }) + (mlNow.pending.length > 1 ? ` (${i + 1})` : ''); // 같은 주소의 요청을 가려냄
    const input = document.createElement('input');
    Object.assign(input, { id: `mlPin${i}`, name: 'pin', inputMode: 'numeric', autocomplete: 'one-time-code', enterKeyHint: 'go', maxLength: 4, pattern: '[0-9]{4}', required: true, spellcheck: false });
    input.title = t('mlPinFormat'); // 형식이 틀렸을 때 브라우저 안내에 붙음
    input.dataset.secret = req.secret;
    input.value = typed.get(req.secret) ?? '';
    const b = document.createElement('button');
    b.type = 'submit';
    b.className = 'action-btn';
    b.textContent = t('mlPair');
    form.append(label, input, b);
    li.append(form);
    return li;
  }) : [mlRow(t('mlNoPending'))]));
  mlList.replaceChildren(...(mlNow.clients.length ? mlNow.clients.map((c, i) => {
    const li = document.createElement('li');
    li.className = 'link-row';
    const name = document.createElement('span');
    name.textContent = mlName(c, i) + (c.ip ? ` · ${t('mlLive', { ip: c.ip })}` : '');
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'action-btn';
    b.dataset.id = c.id;
    b.textContent = t('mlUnpair');
    b.setAttribute('aria-label', `${t('mlUnpair')}: ${mlName(c, i)}`);
    li.append(name, b);
    return li;
  }) : [mlRow(t('mlNoDevices'))]));
  // 다시 그리면서 사라진 초점: 같은 줄이 남아 있으면 거기로, 없으면 뒤로 가기 버튼으로
  if (focusKey) (mlCol.querySelector(`[data-secret="${CSS.escape(focusKey)}"], [data-id="${CSS.escape(focusKey)}"]`) || settingsBack).focus();
}
mlPending.addEventListener('submit', (e) => {
  e.preventDefault();
  const input = e.target.elements.pin;
  mlSend({ ml: 'pair', secret: input.dataset.secret, pin: input.value });
  mlMsg.textContent = t('mlPinSent');
  // Moonlight 가 이미 기다리기를 그만둔 요청에 PIN 을 넣으면 끝나지 않고, 다음 시도는 한 번 400 으로 거절됨: 무엇을 할지 알림
  mlStuck = false;
  clearTimeout(mlWait);
  mlWait = setTimeout(() => {
    mlStuck = true;
    mlMsg.textContent = t('mlPinNoPair');
    mlMsg.classList.add('err');
  }, ML_PAIR_WAIT_MS);
});
mlList.addEventListener('click', (e) => {
  const i = mlNow ? mlNow.clients.findIndex((c) => c.id === e.target.closest('[data-id]')?.dataset.id) : -1;
  if (i < 0) return;
  openConfirm({ title: t('mlUnpairTitle', { name: mlName(mlNow.clients[i], i) }), msg: t('mlUnpairMsg'), okLabel: t('mlUnpair'), action: { type: 'mlUnpair', value: mlNow.clients[i].id } });
});
// Moonlight 쪽에서 시작한 요청이 뜨고 페어링이 끝나는 것을 보려면 물어봐야 함: 이 화면을 보는 동안만
setInterval(() => { if (settingsDlg.open && !mlCol.hidden && settingsDlg.querySelector('#pageShare.on, #pageMlMap.on')) mlSend({ ml: 'list' }); }, 2000);
window.addEventListener('langchange', () => { mlSig = null; renderMoonlight(); });

// --- Moonlight 버튼 재지정 (관리자): 컨트롤러 번호별 표를 서버가 저장하고 moonlight-bridge 가 적용 ---
// 표는 패드 재지정(padMap)과 같은 꼴: MAP 순서의 버튼 자리 → 보낼 Switch 버튼. 상태의 mlmap 은 { 번호: 표 }, 없으면 MAP
const mlPadSel = document.getElementById('mlPadSel');
const mlMapList = document.getElementById('mlMapList');
const mlMapSwap = document.getElementById('mlMapSwap');
let mlMaps = {};
let mlMapSig = null;
const mlTable = () => mlMaps[mlPadSel.value] ?? MAP;
const mlPadButton = (i) => (i === 17 ? t('kbdCapture') : padButtonName({ mapping: 'standard', id: '' }, i));
function renderMlMap(maps = mlMaps) {
  mlMaps = maps;
  const pad = mlPadSel.value || '0';
  const table = mlMaps[pad] ?? MAP;
  const sig = `${i18n.getLang()}|${pad}|${table}`;
  if (sig === mlMapSig) return; // 1초마다 오는 같은 상태로 다시 그리지 않음(열어 둔 선택 상자가 닫히지 않게)
  mlMapSig = sig;
  mlPadSel.replaceChildren(...[0, 1, 2, 3].map((n) => new Option(t('mlMapPadN', { n: n + 1 }), n)));
  mlPadSel.value = pad;
  const keep = document.activeElement?.dataset?.mlBtn;
  mlMapList.replaceChildren(...['A', 'B', 'X', 'Y', ...MAP.slice(4)].map((name) => {
    const row = document.createElement('div');
    row.className = 'field';
    const label = document.createElement('label');
    label.htmlFor = `mlMap_${name}`;
    label.textContent = remapName(name);
    const sel = document.createElement('select');
    sel.id = sel.name = `mlMap_${name}`;
    sel.dataset.mlBtn = name;
    sel.append(...MAP.map((_, i) => new Option(mlPadButton(i), i)));
    sel.value = table.indexOf(name);
    row.append(label, sel);
    return row;
  }));
  if (keep) mlMapList.querySelector(`[data-ml-btn="${keep}"]`)?.focus();
  mlMapSwap.setAttribute('aria-pressed', String(table.slice(0, 4).join() === 'A,B,X,Y')); // 아래=A, 오른쪽=B, 왼쪽=X, 위=Y
}
function mlMapSend(table) {
  const custom = table && table.join() !== MAP.join() ? table : null;
  mlSend({ mlmap: custom, n: Number(mlPadSel.value) });
  // 답을 기다리지 않고 화면에 먼저 반영(이어서 고쳐도 앞의 변경이 남음). 전송이 안 됐으면 다음 상태가 되돌림
  renderMlMap({ ...mlMaps, [mlPadSel.value]: custom ?? undefined });
}
mlPadSel.addEventListener('change', () => renderMlMap());
mlMapList.addEventListener('change', (e) => {
  const name = e.target.dataset.mlBtn;
  if (!name) return;
  const m = [...mlTable()];
  const idx = Number(e.target.value);
  const old = m.indexOf(name);
  if (old >= 0) m[old] = m[idx] ?? null; // 그 자리에 있던 버튼과 맞바꿈 (setPadButton 과 같음)
  m[idx] = name;
  mlMapSend(m);
});
mlMapSwap.addEventListener('click', () => mlMapSend(mlTable().map((b) => FACE_SWAP[b] ?? b))); // 프리셋: A↔B · X↔Y 만 맞바꾸고 나머지는 둠
document.getElementById('mlMapReset').addEventListener('click', () => mlMapSend(null));
window.addEventListener('langchange', () => renderMlMap());
renderMlMap();

startVideo();
connectWs();
syncInputLoop();
requestAnimationFrame(renderFrame);
