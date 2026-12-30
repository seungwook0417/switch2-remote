// 선명하게: 영상 프레임을 WebGL2 캔버스에 그리며 AMD FidelityFX CAS(대비 적응 선명화)를 적용.
// CAS 부분: Copyright (c) 2017-2019 Advanced Micro Devices, Inc., MIT. 고지 전문은 nxbt/THIRD_PARTY_NOTICES.md
// 캔버스는 <video> 와 같은 자리에 겹쳐 놓고(<video> 는 그대로 재생) 끄거나 실패하면 숨김 → 원래 화면 그대로
(() => {
  const canvas = document.getElementById('sharpCanvas');
  const opt = document.getElementById('sharpenOpt');
  const hint = document.getElementById('sharpenHint');
  const field = document.getElementById('sharpenField');
  const range = document.getElementById('sharpenAmt');
  const out = document.getElementById('sharpenVal');
  if (!canvas || !opt) return;

  const VS = `#version 300 es
in vec2 p;
void main() { gl_Position = vec4(p, 0.0, 1.0); }`;
  // CAS: 위 · 아래 · 왼쪽 · 오른쪽 이웃의 최소 · 최대로 그 자리의 대비를 보고, 이미 대비가 큰 곳은 덜 선명하게 함(링잉 방지).
  // amt 0..1 은 AMD 원본의 sharpness 와 같음(가장 센 이웃 가중치 -1/8 .. -1/5)
  const FS = `#version 300 es
precision highp float;
uniform sampler2D tex;
uniform float amt;
out vec4 o;
vec3 px(ivec2 c, ivec2 sz) { return texelFetch(tex, clamp(c, ivec2(0), sz - 1), 0).rgb; }
void main() {
  ivec2 sz = textureSize(tex, 0);
  ivec2 c = ivec2(gl_FragCoord.x, float(sz.y) - gl_FragCoord.y); // 영상은 위가 0, 캔버스는 아래가 0
  vec3 e = px(c, sz);
  vec3 b = px(c + ivec2(0, -1), sz), d = px(c + ivec2(-1, 0), sz), f = px(c + ivec2(1, 0), sz), h = px(c + ivec2(0, 1), sz);
  vec3 mn = min(min(min(d, e), min(f, b)), h);
  vec3 mx = max(max(max(d, e), max(f, b)), h);
  vec3 w = sqrt(clamp(min(mn, 1.0 - mx) / max(mx, 1e-4), 0.0, 1.0)) * (-1.0 / mix(8.0, 5.0, amt));
  o = vec4(clamp(((b + d + f + h) * w + e) / (1.0 + 4.0 * w), 0.0, 1.0), 1.0);
}`;

  const supported = typeof video.requestVideoFrameCallback === 'function' && 'WebGL2RenderingContext' in window;
  let on = false;
  let failed = false;
  let gl = null;
  let amtLoc = null;
  let rid = null;
  let drawMs = NaN; // 프레임 하나를 올리고 그리는 데 든 시간
  let lateMs = NaN; // 브라우저가 프레임을 화면에 넘긴 때부터 선명하게 한 그림을 넘길 때까지(= <video> 보다 늦는 정도)

  function setup() {
    // desynchronized: 지원하는 곳에서는 캔버스가 화면 합성을 한 번 덜 거쳐 덜 늦음
    gl ??= canvas.getContext('webgl2', { alpha: false, antialias: false, depth: false, desynchronized: true });
    if (!gl) throw new Error('no webgl2');
    const prog = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      gl.attachShader(prog, sh);
    }
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog) || 'link');
    gl.useProgram(prog);
    amtLoc = gl.getUniformLocation(prog, 'amt');
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); // 화면을 덮는 삼각형 하나
    const loc = gl.getAttribLocation(prog, 'p');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST);
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
  }

  function onFrame(_now, meta) {
    rid = null;
    if (!on) return;
    rid = video.requestVideoFrameCallback(onFrame);
    // 그래픽 컨텍스트가 되살아나기 전이거나 영상이 막 비워졌으면 그리지 않음(캔버스는 숨은 채로)
    if (!amtLoc || gl.isContextLost() || video.readyState < 2 || !meta.width) return;
    const t0 = performance.now();
    try {
      // 캔버스는 영상 원본 크기: 화면 크기로 늘리는 것은 <video> 와 같이 브라우저가 함(object-fit)
      if (canvas.width !== meta.width || canvas.height !== meta.height) {
        canvas.width = meta.width;
        canvas.height = meta.height;
        gl.viewport(0, 0, meta.width, meta.height);
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, video);
      gl.uniform1f(amtLoc, range.value / 100);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } catch {
      stop(true);
      return;
    }
    const t1 = performance.now();
    drawMs = Number.isFinite(drawMs) ? drawMs * 0.9 + (t1 - t0) * 0.1 : t1 - t0;
    const late = Math.max(0, t1 - meta.presentationTime);
    lateMs = Number.isFinite(lateMs) ? lateMs * 0.9 + late * 0.1 : late;
    canvas.hidden = false;
  }

  function stop(fail = false) {
    on = false;
    failed ||= fail;
    canvas.hidden = true;
    drawMs = lateMs = NaN;
    if (rid !== null) video.cancelVideoFrameCallback(rid);
    rid = null;
    sync();
  }

  function start() {
    if (on || failed || !supported) return;
    try {
      if (!amtLoc && !gl?.isContextLost()) setup(); // 잃은 동안 켜면 되살아날 때(webglcontextrestored) 준비됨
    } catch {
      stop(true);
      return;
    }
    on = true;
    rid = video.requestVideoFrameCallback(onFrame);
    sync();
  }

  function sync() {
    const ok = supported && !failed;
    opt.disabled = !ok;
    opt.checked = on;
    hint.textContent = t(ok ? 'sharpenHint' : 'sharpenUnsupported');
    field.hidden = !on;
    const label = `${range.value}%`;
    range.setAttribute('aria-valuetext', label);
    out.textContent = label;
  }

  opt.addEventListener('change', () => {
    writeStorage('sharpen', opt.checked ? '1' : '0');
    if (opt.checked) start();
    else stop();
  });
  range.addEventListener('input', () => {
    writeStorage('sharpenAmt', range.value);
    sync();
  });
  // 영상이 끊기거나 바뀌면 마지막 그림이 남지 않게 숨기고, 새 프레임이 오면 다시 보임
  video.addEventListener('emptied', () => { canvas.hidden = true; });
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault(); // 막아야 브라우저가 나중에 되살려 줌
    canvas.hidden = true;
    amtLoc = null;
  });
  canvas.addEventListener('webglcontextrestored', () => {
    try { setup(); } catch { stop(true); }
  });
  window.addEventListener('langchange', sync);
  // 진단 화면용: 켜져 있고 잰 값이 있을 때만
  window.sharpenTiming = () => (on && Number.isFinite(drawMs) ? { draw: drawMs.toFixed(1), late: Math.round(lateMs) } : null);

  range.value = String(readInt('sharpenAmt', 0, 100, 50));
  if (readStorage('sharpen') === '1') start();
  sync();
})();
