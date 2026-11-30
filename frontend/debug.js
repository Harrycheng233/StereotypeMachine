import {makePattern, validateBits} from './encoder.js';
import {json, post, request, showImage} from './api.js';
import {englishData, diagnosticText} from './js/copy.js';
const $ = id => document.getElementById(id);
let config, mode, source = 'scan', revision = -1, busy = false, renderedBits;
let currentSessionId, originalBits = null, currentResult = null;
const debugChannel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('stm-questionnaire-debug') : null;
if (debugChannel) debugChannel.onmessage = event => {
  const data = event.data;
  if (data?.type === 'answers' && data.session === currentSessionId && /^[01]{8}$/.test(data.bits)) {
    originalBits = data.bits; renderClassification(currentResult);
  }
};
function renderClassification(result) {
  $('originalAnswers').textContent = originalBits ? `Original questionnaire answers: ${originalBits} (comparison only)` : 'Original answers unavailable. Keep the Exhibition page open in this browser.';
  $('originalAnswers').className = result && originalBits && originalBits !== result.binary ? 'source-mismatch' : '';
  if (result && originalBits && originalBits !== result.binary) $('originalAnswers').textContent += ' / Mismatch: classification still uses the decoded photograph.';
  $('questionScores').replaceChildren();
  if (!result) { $('classificationSummary').textContent = 'Awaiting a session scan. Manual input cannot issue an assessment record.'; $('classificationTrace').textContent = ''; return; }
  $('classificationSummary').textContent = `${result.binary} → ${result.profile_code} / ${result.classification} / ${result.decision}`;
  for (const [index, question] of result.debug.question_scores.entries()) {
    const row = document.createElement('tr');
    const original = originalBits ? (originalBits[index] === '1' ? 'Yes' : 'No') : 'Unavailable';
    for (const text of [`${question.question_id}: ${question.question}`, original, `${question.decoded_answer} (${question.decoded_bit})`, question.dimension, question.preferred_answer, question.score]) {
      const cell = document.createElement('td'); cell.textContent = text; row.append(cell);
    }
    $('questionScores').append(row);
  }
  $('classificationTrace').textContent = JSON.stringify({record_id:result.record_id, scores:result.scores,
    dimensions:result.dimensions, total_score:result.total_score, aligned_dimensions:result.aligned_dimensions,
    decision_text:result.decision_text, rules_version:result.rules_version, source:result.source,
    basis:result.debug, original_matches_decoded:originalBits ? originalBits === result.binary : null},null,2);
}
function generate() {
  renderedBits = validateBits($('testBits').value);
  const form = makePattern(renderedBits, config);
  form.setAttribute('aria-label', 'Eight-bit optical inspection form');
  $('samplePattern').replaceChildren(form);
}
async function action(work) {
  if (busy) return;
  busy = true; document.querySelectorAll('button').forEach(b => b.disabled = true);
  try { $('error').textContent = ''; await work(); }
  catch (error) { $('error').textContent = diagnosticText(error.message); }
  finally { busy = false; document.querySelectorAll('button').forEach(b => b.disabled = !config); }
}
async function diagnostics(result) {
  $('decodeStatus').textContent = !result ? 'No scan available' : result.ok ? `Decoded successfully: ${result.bits}` : `Rescan required: ${diagnosticText(result.error)}`;
  $('quality').textContent = JSON.stringify(result?.quality || {}, null, 2);
  $('cells').replaceChildren();
  for (const cell of result?.cells || []) {
    const row = document.createElement('tr');
    for (const text of [cell.index, `${(cell.black_ratio * 100).toFixed(1)}%`, cell.darkness.toFixed(3), cell.bit ?? 'Uncertain']) {
      const td = document.createElement('td'); td.textContent = text; row.append(td);
    }
    $('cells').append(row);
  }
  for (const kind of ['original', 'threshold', 'warped', 'overlay']) {
    $(kind).hidden = true;
    if (result) {
      try { await showImage($(kind), `/api/debug/image/${kind}?source=${source}`); }
      catch (error) { if (error.status !== 404) throw error; }
    }
  }
}
async function refresh() {
  const [state, session] = await Promise.all([json('/api/status'), json('/api/session')]);
  mode = state.mode;
  $('mode').textContent = mode === 'mock' ? 'MOCK / Synthetic scan' : 'DEVICE / Physical scanner';
  $('mockScan').hidden = mode !== 'mock';
  $('status').textContent = JSON.stringify(englishData({device: state, session}), null, 2);
  if (currentSessionId !== session.id) {
    currentSessionId = session.id; originalBits = null; source = 'scan'; revision = -1;
    for (const kind of ['original', 'threshold', 'warped', 'overlay', 'live']) {
      const element = $(kind);
      if (element.src.startsWith('blob:')) URL.revokeObjectURL(element.src);
      element.removeAttribute('src'); element.hidden = true;
    }
  }
  currentResult = session.result;
  renderClassification(currentResult);
  debugChannel?.postMessage({type:'request-answers',session:session.id});
  if (source === 'scan' && revision !== state.revision && session.state !== 'decoding') {
    await diagnostics(await json('/api/debug/decode')); revision = state.revision;
  }
}
for (const button of document.querySelectorAll('[data-action]')) {
  button.onclick = () => action(async () => { await post(`/api/${button.dataset.action}`); source = 'scan'; revision = -1; await refresh(); });
}
$('liveButton').onclick = () => action(() => showImage($('live'), '/api/live.jpg'));
$('generate').onclick = () => action(generate);
$('useOriginal').onclick = () => action(async () => {
  await refresh();
  if (!debugChannel) throw new Error('Current questionnaire answers are unavailable. Keep the Exhibition page open.');
  // Ask the current session instead of copying a cached previous participant.
  const expectedSession = currentSessionId;
  const bits = await new Promise((resolve, reject) => {
    const finish = value => {
      clearTimeout(timeout); debugChannel.removeEventListener('message', receive);
      if (/^[01]{8}$/.test(value) && currentSessionId === expectedSession) resolve(value);
      else reject(new Error('Current questionnaire answers are unavailable. Keep the Exhibition page open.'));
    };
    const receive = event => {
      if (event.data?.type === 'answers' && event.data.session === expectedSession) finish(event.data.bits);
    };
    const timeout = setTimeout(() => finish(null), 1500);
    debugChannel.addEventListener('message', receive);
    debugChannel.postMessage({type:'request-answers', session:expectedSession});
  });
  $('testBits').value = bits;
  generate();
});
$('mockScan').onclick = () => action(async () => { generate(); await post('/api/mock/scan', {bits: renderedBits}); source = 'scan'; revision = -1; await refresh(); });
$('scanSource').onclick = () => action(async () => { source = 'scan'; revision = -1; await refresh(); });
$('upload').onchange = () => action(async () => {
  const file = $('upload').files[0];
  if (!file) return;
  if (file.size > 5 * 1024 * 1024) throw new Error('The file exceeds 5 MB.');
  const result = await (await request('/api/debug/decode', {method: 'POST', headers: {'Content-Type': 'image/jpeg'}, body: file})).json();
  source = 'upload'; await diagnostics(result);
});
$('download').onclick = () => action(() => {
  generate();
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString($('samplePattern').firstChild)], {type:'image/svg+xml'}));
  const link = document.createElement('a'); link.href = url; link.download = 'stm-optical-test.svg'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
document.querySelectorAll('button').forEach(b => b.disabled = true);
try {
  const [optical, classification] = await Promise.all([json('/api/config/optical'),json('/api/debug/classification')]);
  config = optical;
  $('config').textContent = JSON.stringify(config, null, 2);
  $('classificationConfig').textContent = JSON.stringify(classification.config,null,2);
  generate(); await refresh(); document.querySelectorAll('button').forEach(b => b.disabled = false);
}
catch (error) { $('error').textContent = `Initialization failed: ${diagnosticText(error.message)} Refresh to retry.`; }
async function tick() {
  try { if (!busy && config) await refresh(); } catch (error) { $('error').textContent = diagnosticText(error.message); }
  setTimeout(tick, 1000);
}
tick();
