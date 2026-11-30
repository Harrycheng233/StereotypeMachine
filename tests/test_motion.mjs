import test from 'node:test';
import assert from 'node:assert/strict';
const media = {matches:false, addEventListener(type,listener) {this.listener = listener;}};
globalThis.window = {matchMedia: () => media};
const {enterScreen,questionTransition,cancelMotion,openingEye,machineSequence} = await import('../frontend/js/motion.js');
let calls = 0, cancellations = 0;
const element = {animate() {calls++; return {finished:new Promise(() => {}), cancel() {cancellations++;}};}};
const panel = {querySelector() {return element;}};
test('inspection never animates; entering inspection cancels previous effects', () => {
  enterScreen('result',panel);
  assert.equal(calls,3);
  enterScreen('awaiting',panel);
  assert.equal(calls,3);
  assert.equal(cancellations,3);
});
test('reduced motion suppresses all entrances and question animations', () => {
  media.matches = true; const before = calls;
  for (const name of ['standby','questionnaire','awaiting','processing','result','document']) enterScreen(name,panel);
  questionTransition(element);
  assert.equal(calls,before);
  cancelMotion();
});
test('reduced motion skips the opening eye without creating an overlay', async () => {
  media.matches = true;
  await openingEye(null,null,null);
});
test('reduced motion skips machine faults and reports the final stage', async () => {
  media.matches = true; let stage;
  assert.equal(await machineSequence(null,{words:['Start','Ready'],onStage:index => {stage=index;}}),true);
  assert.equal(stage,1);
});
function fakePanel() {
  const classes = new Set();
  return {children:[], style:{setProperty(){}}, classList:{add(...names){names.forEach(n=>classes.add(n));},remove(...names){names.forEach(n=>classes.delete(n));},toggle(name,on){on?classes.add(name):classes.delete(name);},contains(name){return classes.has(name);}},
    setAttribute(){},append(...children){this.children.push(...children);},remove(){this.removed=true;}};
}
test('reset cancels machine timers and removes the noise layer', async () => {
  media.matches = false; globalThis.document = {createElement:fakePanel};
  const panel = fakePanel();
  const sequence = machineSequence(panel,{duration:5000,words:['Start','Ready']});
  assert.equal(panel.classList.contains('machine-running'),true);
  cancelMotion();
  assert.equal(await sequence,false);
  assert.equal(panel.children[0].removed,true);
  assert.equal(panel.classList.contains('machine-running'),false);
});
test('enabling reduced motion mid-sequence finishes cleanly rather than stalling', async () => {
  media.matches = false; globalThis.document = {createElement:fakePanel};
  const panel = fakePanel();
  const sequence = machineSequence(panel,{duration:5000,words:['Start','Ready']});
  media.matches = true; media.listener();
  assert.equal(await sequence,true);
  assert.equal(panel.children[0].removed,true);
});
