// Keymap demo: a key held on the focused stage, or a tapped chip, lights the Switch button it sends.
// Without this script the chips still list every key and its button.
(() => {
  const stage = document.querySelector('[data-stage]');
  const box = document.querySelector('[data-keys]');
  if (!stage || !box) return;
  const out = box.querySelector('[data-out]');
  const chips = new Map([...box.querySelectorAll('[data-code]')].map((c) => [c.dataset.code, c]));

  const set = (code, on) => {
    const chip = chips.get(code);
    if (!chip) return false;
    const [b, dir = 'on'] = chip.dataset.to.split(' ');
    stage.querySelector(`[data-b="${b}"]`)?.classList.toggle(dir, on);
    if (dir !== 'on') stage.querySelector(`[data-b="${b}"]`)?.classList.toggle('on', on);
    chip.classList.toggle('on', on);
    if (on) out.textContent = `${chip.querySelector('kbd').textContent} → ${chip.querySelector('span').textContent}`;
    return true;
  };
  const releaseAll = () => chips.forEach((_, code) => set(code, false));

  out.hidden = false;
  out.textContent = out.dataset.hint;
  stage.tabIndex = 0;
  stage.addEventListener('click', () => stage.focus());
  // Keys act only while the stage has focus, so arrows, Home and End still scroll the page elsewhere.
  stage.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.code === 'Tab') return;
    if (chips.has(e.code)) { e.preventDefault(); if (!e.repeat) set(e.code, true); }
  });
  stage.addEventListener('keyup', (e) => set(e.code, false));
  stage.addEventListener('blur', releaseAll);
  chips.forEach((chip, code) => {
    chip.addEventListener('pointerdown', () => set(code, true));
    for (const t of ['pointerup', 'pointerleave', 'pointercancel']) chip.addEventListener(t, () => set(code, false));
    // Enter or Space on a focused chip: show it briefly.
    chip.addEventListener('click', (e) => { if (e.detail === 0) { set(code, true); setTimeout(() => set(code, false), 300); } });
  });
})();
