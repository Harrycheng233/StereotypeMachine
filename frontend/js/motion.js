export const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
export const motionTiming = Object.freeze({page:300, question:220, binary:70, matching:400, assessment:350, decision:400, document:600, eyeTravel:800, eyeBlink:420, eyeFade:400, introduction:4800, verification:5200, glitchTick:260});
const active = new Set();
const sequences = new Set();
export function cancelMotion() {
  for (const stop of sequences) stop();
  sequences.clear();
  for (const animation of active) animation.cancel(); active.clear();
}

// Decorative display faults, separate from actual device/decoder state.
export function machineSequence(panel, {duration, words, onStage = () => {}}) {
  if (reducedMotion.matches) { onStage(words.length - 1); return Promise.resolve(true); }
  return new Promise(resolve => {
    const layer = document.createElement('div'); layer.className = 'machine-noise'; layer.setAttribute('aria-hidden','true');
    const tiles = document.createElement('div'); tiles.className = 'machine-tiles';
    const cells = Array.from({length:64}, () => {const cell = document.createElement('i'); tiles.append(cell); return cell;});
    const ghosts = document.createElement('div'); ghosts.className = 'machine-ghosts';
    const copies = Array.from({length:10}, (_, i) => {
      const text = document.createElement('span');
      text.style.left = `${8 + (i * 19) % 67}%`; text.style.top = `${15 + (i * 13) % 65}%`;
      text.style.setProperty('--copy-size', `${18 + (i % 3) * 12}px`);
      ghosts.append(text); return text;
    });
    layer.append(tiles,ghosts); panel.append(layer); panel.classList.add('machine-running');
    let timer, finished = false, lastStage = -1, frame = 0;
    const total = Math.ceil(duration / motionTiming.glitchTick);
    const finish = completed => {
      if (finished) return; finished = true; clearTimeout(timer);
      layer.remove(); panel.classList.remove('machine-running','machine-settled');
      sequences.delete(stop); resolve(completed);
    };
    const stop = (completed = false) => finish(completed);
    sequences.add(stop);
    const tick = () => {
      if (reducedMotion.matches) { onStage(words.length - 1); finish(true); return; }
      const stage = Math.min(words.length - 1, Math.floor(frame / total * words.length));
      if (stage !== lastStage) { onStage(stage); lastStage = stage; }
      const settled = frame >= total - 3;
      panel.classList.toggle('machine-settled', settled);
      cells.forEach((cell, i) => {
        const value = (i * 17 + frame * 23) % 37;
        cell.className = settled ? '' : value < 4 ? 'pixel-lit' : value < 12 ? 'pixel-dead' : value === 18 ? 'pixel-split' : '';
      });
      copies.forEach((copy, i) => {
        copy.hidden = settled || frame < 2 || i > 3 + frame % 7;
        copy.textContent = `${words[stage].toUpperCase()}\n${i % 2 ? 'FORM BE–08 / ' : ''}${words[stage].toUpperCase()}`;
        copy.style.transform = `translate(${((frame+i)%3-1)*12}px,${((frame*i)%3-1)*6}px)`;
      });
      if (++frame >= total) { finish(true); return; }
      timer = setTimeout(tick, duration / total);
    };
    tick();
  });
}
function reveal(element, delay = 0, duration = motionTiming.page) {
  if (!element || reducedMotion.matches) return;
  const animation = element.animate([
    {opacity: 0, transform: 'translateY(16px)', clipPath: 'inset(0 0 100% 0)'},
    {opacity: 1, transform: 'translateY(0)', clipPath: 'inset(0)'}
  ], {duration, delay, easing: 'cubic-bezier(.2,0,.2,1)', fill: 'backwards'});
  active.add(animation);
  animation.finished.catch(() => {}).finally(() => active.delete(animation));
}
export function enterScreen(name, panel) {
  cancelMotion();
  // No optical form or ancestor animations, even during entrance.
  if (name === 'awaiting') return;
  if (name === 'result') {
    reveal(panel.querySelector('.classification-column'), 0, 350);
    reveal(panel.querySelector('.judgment-column'), motionTiming.page, motionTiming.decision);
    reveal(panel.querySelector('.result-bottom'), 650, 250);
  } else if (name === 'document') reveal(panel.querySelector('.record-preview'), 0, motionTiming.document);
  else reveal(panel.querySelector('h1'), 0, 250);
}
export function questionTransition(element) { reveal(element, 0, motionTiming.question); }
async function animateOpening(element, frames, duration) {
  const animation = element.animate(frames, {duration, easing:'cubic-bezier(.2,0,.2,1)', fill:'forwards'});
  active.add(animation);
  try { await animation.finished; return true; }
  catch { return false; }
  finally { active.delete(animation); }
}
export async function openingEye(source, title, button) {
  if (reducedMotion.matches) return;
  const rect = source.getBoundingClientRect();
  const targetWidth = Math.min(360, window.innerWidth * .32);
  const targetHeight = targetWidth * .75;
  const overlay = document.createElement('div');
  overlay.className = 'opening-eye'; overlay.setAttribute('aria-hidden','true');
  overlay.append(source.querySelector('svg').cloneNode(true));
  document.body.append(overlay);
  document.body.classList.add('opening-active');
  const x = rect.left + rect.width/2 - window.innerWidth/2;
  const y = rect.top + rect.height/2 - window.innerHeight/2;
  const frames = [
    {transform:`translate(${x}px,${y}px) scale(${rect.width/targetWidth},${rect.height/targetHeight})`},
    {transform:'translate(0,0) scale(1)'}
  ];
  try {
    // Fade the welcome copy while the original punctuation eye travels forward.
    revealExit(title); revealExit(button);
    if (!await animateOpening(overlay, frames, motionTiming.eyeTravel)) return;
    const eye = overlay.querySelector('svg');
    if (!await animateOpening(eye, [{transform:'scaleY(1)'},{transform:'scaleY(.04)',offset:.48},{transform:'scaleY(1)'}], motionTiming.eyeBlink)) return;
    await animateOpening(overlay, [{opacity:1},{opacity:0}], motionTiming.eyeFade);
  } finally {
    overlay.remove(); document.body.classList.remove('opening-active');
    // Fill-forwards effects are removed before returning to another screen.
    cancelMotion();
  }
}
function revealExit(element) {
  const animation = element.animate([{opacity:1},{opacity:0}], {duration:300,fill:'forwards'});
  animation.finished.catch(() => {});
  active.add(animation);
}
export function focusHeading(element) {
  if (element) element.focus({preventScroll: true});
}
reducedMotion.addEventListener('change', () => {
  if (reducedMotion.matches) {
    for (const stop of sequences) stop(true);
    cancelMotion();
  }
});
