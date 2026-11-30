// Run: node --test tests/test_document.mjs (Node 22+).
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRecord, validateRecord, imagePDF} from '../frontend/js/document.js';

const labels = JSON.parse(await readFile(new URL('../data/labels.json', import.meta.url)));
globalThis.fetch = async path => new Response(await readFile(new URL('../frontend/' + path.replace('/static/',''), import.meta.url)));
const fixture = (profile, label, decision = 'ENTRY DENIED') => ({
  ...label, binary:'10100011', profile_code:profile, decision, record_id:'BE08-TEST00000001-0001',
  source:{mode:'mock',revision:1,photo_sha256:'a'.repeat(64)}
});
test('every profile exports exact source data, both decisions, offline fonts and preview provenance', async () => {
  for (const [profile,label] of Object.entries(labels.profiles)) {
    for (const decision of ['ENTRY PERMITTED','ENTRY DENIED']) {
      const result = fixture(profile,label,decision), before = JSON.stringify(result);
      const record = await createRecord(result, new Date('2026-11-30T12:00:00Z'));
      assert.equal(JSON.stringify(result),before);
      for (const value of [decision,result.record_id,result.binary,profile,'2026-11-30','FICTIONAL DOCUMENT','MOCK PREVIEW']) assert.ok(record.svg.includes(value),value);
      assert.ok(record.svg.includes('data:font/woff2;base64,'));
      assert.ok(!record.svg.includes('{{'));
      assert.match(record.svg,/width="85.6mm" height="54mm"/);
    }
  }
});
test('rejects unverified, malformed and answer-only inputs', () => {
  const source = fixture('0000',Object.values(labels.profiles)[0]);
  for (const patch of [{source:null},{record_id:''},{binary:'101'},{profile_code:'2'},{decision:'MAYBE'}]) {
    assert.throws(() => validateRecord({...source,...patch}));
  }
  assert.throws(() => validateRecord({answers:'10101001'}));
});
test('escapes source text and distinguishes device records', async () => {
  const result = fixture('0000',{classification:'<script> & "example"',administrative_remark:'<image onload="bad">'});
  result.source.mode = 'device';
  const record = await createRecord(result);
  assert.ok(record.svg.includes('&lt;SCRIPT&gt; &amp;'));
  assert.ok(!record.svg.includes('<script>'));
  assert.ok(record.svg.includes('OPTICALLY VERIFIED'));
  assert.ok(!record.svg.includes('MOCK PREVIEW'));
});
test('PDF xref byte offsets and card MediaBox are valid', async () => {
  const bytes = new Uint8Array(await imagePDF(new Uint8Array([255,216,255,217]),2022,1276).arrayBuffer());
  const text = new TextDecoder().decode(bytes);
  const start = Number(text.match(/startxref\n(\d+)/)[1]);
  assert.equal(new TextDecoder().decode(bytes.slice(start,start+4)),'xref');
  const entries = text.slice(text.indexOf('0000000000 65535 f')).split('\n').slice(1,6);
  entries.forEach((entry,i) => assert.equal(new TextDecoder().decode(bytes.slice(Number(entry.slice(0,10)),Number(entry.slice(0,10))+7)),`${i+1} 0 obj`));
  const box = text.match(/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/);
  assert.ok(Math.abs(Number(box[1])/72*25.4-85.6)<.001);
  assert.ok(Math.abs(Number(box[2])/72*25.4-54)<.001);
});
