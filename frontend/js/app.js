import {makePattern} from './encoder.js';
import {Questionnaire} from './questionnaire.js';
import {focusHeading, enterScreen, questionTransition, cancelMotion, reducedMotion, motionTiming, openingEye, machineSequence} from './motion.js';
import {createRecord, saveRecord} from './document.js';
import {json, post} from '../api.js';

const $ = id => document.getElementById(id);
const panels = ['standby', 'intro', 'questionnaire', 'awaiting', 'processing', 'result', 'document'];
let config, questionnaire, sessionId, screen = 'standby', ready = false, pending = false;
let epoch = 0, renderedRecord = null, preparing = false, needsPrepare = false;
let mode = 'device', lastSessionState = null;
let confirmedResult = null, admissionRecord = null, presentation = 0;
const channel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('stm-questionnaire-debug') : null;
if (channel) channel.onmessage = event => {
  if (event.data?.type === 'request-answers' && event.data.session === sessionId) {
    channel.postMessage({type: 'answers', session: sessionId, bits: questionnaire?.bits ?? null});
  }
};

function show(name) {
  const changed = screen !== name;
  screen = name;
  document.body.dataset.screen = name;
  for (const panel of panels) $(panel).hidden = panel !== name;
  if (changed) {
    enterScreen(name, $(name));
    window.scrollTo(0, 0);
    if (name === 'questionnaire') focusHeading($('question'));
    if (name === 'result') focusHeading($('resultLabel'));
    if (name === 'document') focusHeading($('documentTitle'));
  }
}

function setError(text = '') { $('error').textContent = text; }
function setButtons() {
  for (const button of document.querySelectorAll('button')) button.disabled = pending || !ready;
  $('back').disabled = pending || !ready || !questionnaire?.index;
  $('retry').hidden = !needsPrepare;
  $('exhibition').setAttribute('aria-busy', String(pending || !ready));
}
async function action(work) {
  if (pending || !ready) return;
  pending = true;
  epoch += 1;
  presentation += 1;
  cancelMotion();
  setButtons();
  try { setError(); await work(); }
  catch { setError('The procedure could not be completed. Please try again.'); }
  finally { pending = false; setButtons(); }
}

function renderQuestion() {
  $('progress').textContent = `${String(questionnaire.index + 1).padStart(2, '0')} / 08`;
  $('question').textContent = questionnaire.current.text;
  $('questionProgress').setAttribute('aria-valuenow', questionnaire.index);
  $('questionProgress').replaceChildren(...Array.from({length: 8}, (_, index) => {
    const segment = document.createElement('span');
    segment.classList.toggle('complete', index < questionnaire.index);
    return segment;
  }));
  $('back').style.visibility = questionnaire.index ? 'visible' : 'hidden';
  show('questionnaire');
  questionTransition($('question'));
  focusHeading($('question'));
}

function clearLocal() {
  questionnaire?.reset();
  renderedRecord = null;
  confirmedResult = null; admissionRecord = null; presentation += 1;
  $('recordPreview').replaceChildren(); $('exportStatus').textContent = '';
  preparing = false; needsPrepare = false;
  $('pattern').replaceChildren();
  for (const id of ['resultLabel', 'description', 'dimensions', 'decision', 'remark', 'profile', 'recordId']) $(id).replaceChildren();
  setError();
}

async function begin() {
  const session = await post('/api/session/start');
  clearLocal(); sessionId = session.id; lastSessionState = 'questionnaire';
  await openingEye($('welcomeEye'), $('welcome-title'), $('start'));
  if (!reducedMotion.matches) {
    show('intro');
    const words = ['Initializing assessment.', 'Establishing protocol.', 'Awaiting responses.'];
    const completed = await machineSequence($('intro'), {duration:motionTiming.introduction, words,
      onStage:index => { $('introTitle').textContent = words[index]; }});
    if (!completed) return;
  }
  const current = await json('/api/session');
  if (current.id !== sessionId || current.state !== 'questionnaire') {
    clearLocal(); sessionId = current.id; show('standby');
    setError('This application has changed. Please begin again.'); return;
  }
  renderQuestion();
}
async function reset() {
  const session = await post('/api/session/reset');
  clearLocal(); sessionId = session.id; lastSessionState = 'standby';
  show('standby');
}

async function prepareInspection() {
  if (!questionnaire.complete) return;
  const form = makePattern(questionnaire.bits, config);
  form.setAttribute('aria-label', 'Eight-bit optical inspection form');
  preparing = true; needsPrepare = false;
  $('pattern').replaceChildren(); $('preparing').hidden = false;
  $('preparing').textContent = 'Preparing inspection.';
  $('inspectionStatus').textContent = 'Preparing inspection.';
  show('awaiting');
  try {
    const session = await post('/api/session/ready');
    if (session.id !== sessionId) {
      clearLocal(); sessionId = session.id; show('standby');
      setError('This application has changed. Please begin again.');
      return;
    }
    // One insertion after the backend baseline is armed. Nothing animates this subtree.
    $('pattern').replaceChildren(form);
    $('preparing').hidden = true;
    $('inspectionStatus').textContent = 'Awaiting device scan.';
    lastSessionState = 'awaiting_scan';
  } catch {
    needsPrepare = true;
    $('inspectionStatus').textContent = 'Inspection temporarily unavailable.';
    $('preparing').textContent = 'Please try again.';
    setError('Inspection is temporarily unavailable. Please try again.');
  } finally { preparing = false; }
}

function renderResult(result) {
  if (renderedRecord === result.record_id) return;
  $('profile').textContent = `Profile ${result.profile_code}`;
  $('resultLabel').textContent = result.classification + '.';
  $('description').textContent = result.behavioral_description;
  $('dimensions').replaceChildren();
  for (const dimension of result.dimensions) {
    const block = document.createElement('div'); block.className = 'dimension';
    const name = document.createElement('h3'); name.textContent = dimension.name;
    const meter = document.createElement('div'); meter.className = 'score-meter';
    meter.setAttribute('role', 'meter'); meter.setAttribute('aria-label', dimension.name);
    meter.setAttribute('aria-valuemin', '0'); meter.setAttribute('aria-valuemax', '2');
    meter.setAttribute('aria-valuenow', dimension.score);
    for (let i = 0; i < 2; i++) {
      const segment = document.createElement('span'); segment.classList.toggle('filled', i < dimension.score); meter.append(segment);
    }
    const status = document.createElement('p'); status.className = 'dimension-status'; status.textContent = dimension.status;
    block.append(name, meter, status); $('dimensions').append(block);
  }
  const permitted = result.decision === 'ENTRY PERMITTED';
  $('decisionBlock').className = `judgment-column ${permitted ? 'permitted' : 'denied'}`;
  $('decisionSymbol').textContent = permitted ? '↗' : '×';
  $('decision').textContent = permitted ? 'ENTRY\nPERMITTED' : 'ENTRY\nDENIED';
  $('remark').textContent = result.administrative_remark;
  $('recordId').textContent = `Record ${result.record_id}`;
  renderedRecord = result.record_id;
  confirmedResult = structuredClone(result);
}

async function presentResult(result) {
  const token = ++presentation, snapshot = epoch;
  renderResult(result);
  if (!reducedMotion.matches) {
    show('processing');
    $('processingBinary').textContent = result.binary.split('').join(' ');
    const words = ['Image verified.', 'Profile matched.', 'Assessment complete.'];
    await machineSequence($('processing'), {duration:motionTiming.verification, words,
      onStage:index => {
        $('processingTitle').textContent = words[index];
        $('processingStep').textContent = `${String(index + 1).padStart(2,'0')} / 03`;
      }});
  }
  if (token === presentation && snapshot === epoch) show('result');
}

async function issueDocument() {
  // Re-check the session before issuing; never reuse a previous participant's result.
  const session = await json('/api/session');
  if (session.id !== sessionId || session.state !== 'result' || session.result?.record_id !== confirmedResult?.record_id) {
    clearLocal(); sessionId = session.id; show('standby');
    setError('This application has changed. Please begin again.'); return;
  }
  const record = await createRecord(session.result);
  const latest = await json('/api/session');
  if (latest.id !== sessionId || latest.result?.record_id !== session.result.record_id || latest.state !== 'result') {
    clearLocal(); sessionId = latest.id; show('standby');
    setError('This application has changed. Please begin again.'); return;
  }
  admissionRecord = record;
  const svg = new DOMParser().parseFromString(admissionRecord.svg, 'image/svg+xml').documentElement;
  $('recordPreview').replaceChildren(document.importNode(svg, true));
  $('document').querySelector('.document-heading .mono').textContent = mode === 'mock' ? 'FORM BE–08 / Preview only' : 'FORM BE–08 / Record issued';
  show('document');
}

async function refresh() {
  const snapshotEpoch = epoch;
  const [session, device] = await Promise.all([json('/api/session'), json('/api/status')]);
  if (snapshotEpoch !== epoch) return;
  mode = device.mode;
  $('previewMark').hidden = mode !== 'mock';
  document.title = `${mode === 'mock' ? '[MOCK] Preview — ' : ''}Bureau of Classification — FORM BE–08`;
  if (sessionId && sessionId !== session.id) {
    clearLocal(); show('standby');
    setError('This application has changed. Please begin again.');
  }
  sessionId = session.id;
  if (session.state === 'result' && session.result) {
    setError();
    if (renderedRecord !== session.result.record_id) await presentResult(session.result);
  } else if (session.state === 'decoding' || session.state === 'classification') {
    $('processingTitle').textContent = session.state === 'decoding' ? 'Decoding input.' : 'Matching profile.';
    $('processingStep').textContent = session.state === 'decoding' ? '01 / 03' : '02 / 03';
    $('processingBinary').textContent = session.decode?.ok ? session.decode.bits.split('').join(' ') : '— — — — — — — —';
    show('processing'); setError();
  } else if (session.state === 'awaiting_scan' && !preparing) {
    if (questionnaire.complete && $('pattern').firstChild) {
      show('awaiting');
      $('inspectionStatus').textContent = session.error ? 'Please present for inspection again.' : 'Awaiting device scan.';
      setError(session.error ? 'The image could not be verified. Please scan again.' :
        !device.connected ? 'Inspection is temporarily unavailable. Please wait.' : '');
    } else {
      show('standby'); setError('This application must be restarted. Please begin again.');
    }
  } else if (session.state === 'standby' && lastSessionState !== 'standby') {
    clearLocal(); show('standby');
  }
  lastSessionState = session.state;
}

$('start').onclick = () => action(begin);
$('reset').onclick = () => action(reset);
$('next').onclick = () => action(reset);
$('issue').onclick = () => action(issueDocument);
$('print').onclick = () => { if (admissionRecord && !pending) window.print(); };
for (const button of document.querySelectorAll('[data-format]')) {
  button.onclick = () => action(async () => {
    if (!admissionRecord) return;
    $('exportStatus').textContent = 'Preparing export.';
    try { await saveRecord(admissionRecord, button.dataset.format); $('exportStatus').textContent = 'Record saved.'; }
    catch { $('exportStatus').textContent = 'Export unavailable. Please try again.'; }
  });
}
$('back').onclick = () => action(() => { questionnaire.previous(); renderQuestion(); });
$('retry').onclick = () => action(prepareInspection);
for (const [id, bit] of [['yes', '1'], ['no', '0']]) {
  $(id).onclick = () => action(async () => {
    questionnaire.answer(bit);
    if (questionnaire.complete) await prepareInspection();
    else renderQuestion();
  });
}

async function boot() {
  try {
    const [pattern, questions] = await Promise.all([json('/api/config/optical'), json('/api/questions')]);
    config = pattern; questionnaire = new Questionnaire(questions.questions);
    $('pattern').style.setProperty('--optical-aspect', (config.width + 2 * config.quiet_zone) / (config.height + 2 * config.quiet_zone));
    await refresh(); ready = true;
  } catch { setError('This station is temporarily unavailable. Please refresh to try again.'); }
  setButtons();
}
setButtons();
await boot();
async function tick() {
  try { if (ready && !pending) await refresh(); }
  catch { setError('This station is temporarily unavailable. Please wait.'); }
  setTimeout(tick, 450);
}
tick();
