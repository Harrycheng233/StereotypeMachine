// Independent artifact generator: accepts a completed classification, never answers.
export const admissionRecordCapability = Object.freeze({available: true, formats: ['svg', 'png', 'pdf']});
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
let resources;
async function loadResources() {
  if (!resources) resources = (async () => {
    const template = await fetch('/static/templates/admission-card.svg').then(r => {if (!r.ok) throw Error('Template unavailable'); return r.text();});
    const fonts = await Promise.all([['Sans','Regular',400],['Sans','SemiBold',600],['Mono','Regular',400]].map(async ([family, weight, number]) => {
      const response = await fetch(`/static/assets/fonts/IBMPlex${family}-${weight}.woff2`);
      if (!response.ok) throw Error('Font unavailable');
      const bytes = new Uint8Array(await response.arrayBuffer());
      let raw = ''; for (const byte of bytes) raw += String.fromCharCode(byte);
      return `@font-face{font-family:'IBM Plex ${family}';font-weight:${number};src:url(data:font/woff2;base64,${btoa(raw)}) format('woff2')}`;
    }));
    return {template, fonts: fonts.join('')};
  })().catch(error => { resources = null; throw error; });
  return resources;
}
function lines(text, max) {
  const result = [''];
  for (const word of text.split(/\s+/)) {
    const index = result.length - 1;
    if (result[index] && (result[index] + ' ' + word).length > max) result.push(word);
    else result[index] += (result[index] ? ' ' : '') + word;
  }
  return result;
}
export function validateRecord(result) {
  if (!result || !/^[01]{8}$/.test(result.binary) || !/^[01]{4}$/.test(result.profile_code)
    || !/^BE08-[A-Z0-9]+-\d+$/.test(result.record_id ?? '')
    || !['ENTRY PERMITTED','ENTRY DENIED'].includes(result.decision)
    || !['mock','device'].includes(result.source?.mode)
    || !Number.isInteger(result.source?.revision) || result.source.revision < 1
    || !/^[a-f0-9]{64}$/.test(result.source?.photo_sha256 ?? '')
    || typeof result.classification !== 'string' || typeof result.administrative_remark !== 'string') {
    throw Error('A verified classification is required.');
  }
}
export async function createRecord(result, issuedAt = new Date()) {
  validateRecord(result);
  const {template, fonts} = await loadResources();
  const permitted = result.decision === 'ENTRY PERMITTED';
  const labelLines = lines(result.classification.toUpperCase() + '.', 27);
  const labelSize = labelLines.length > 2 ? 33 : 41;
  const label = labelLines.map((line, i) => `<text x="30" y="${156 + i * (labelSize + 3)}" font-size="${labelSize}" font-weight="600">${escape(line)}</text>`).join('');
  const remark = lines(result.administrative_remark, 72).map((line, i) => `<text x="30" y="${330 + i * 24}" font-size="19">${escape(line)}</text>`).join('');
  const pattern = result.binary.split('').map((bit, i) => `<rect x="${566+i*32}" y="449" width="25" height="27" fill="${bit === '1' ? '#111' : '#F4F4EF'}" stroke="#111"/>`).join('');
  const values = {fonts, label, remark, pattern, color: permitted ? '#C6FF00' : '#D82C20', decisionInk: permitted ? '#111' : '#F4F4EF', decision: escape(result.decision), recordId: escape(result.record_id), date: issuedAt.toISOString().slice(0,10), time: issuedAt.toISOString().slice(11,19) + ' UTC', binary: result.binary, profile: result.profile_code, status: result.source.mode === 'mock' ? 'MOCK PREVIEW / NOT AN ISSUED RECORD' : 'OPTICALLY VERIFIED / EXHIBITION RECORD'};
  const svg = template.replace(/\{\{(\w+)\}\}/g, (_, key) => values[key]);
  return Object.freeze({svg, filename: result.record_id, issuedAt: issuedAt.toISOString()});
}
export async function rasterize(record, dpi = 600) {
  const url = URL.createObjectURL(new Blob([record.svg], {type:'image/svg+xml'}));
  try {
    const image = new Image(); image.src = url; await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(85.6 / 25.4 * dpi); canvas.height = Math.round(54 / 25.4 * dpi);
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas;
  } finally { URL.revokeObjectURL(url); }
}
// One standard PDF image/XObject page; exact card-size MediaBox and 600 dpi image.
export function imagePDF(jpeg, width, height) {
  const encoder = new TextEncoder(), chunks = [], offsets = [0]; let length = 0;
  const append = value => {const bytes = typeof value === 'string' ? encoder.encode(value) : value; chunks.push(bytes); length += bytes.length;};
  const object = (id, content) => {offsets[id] = length; append(`${id} 0 obj\n${content}\nendobj\n`);};
  const w = 85.6 / 25.4 * 72, h = 54 / 25.4 * 72;
  append('%PDF-1.4\n');
  object(1, '<< /Type /Catalog /Pages 2 0 R >>');
  object(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
  object(3, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>`);
  offsets[4] = length;
  append(`4 0 obj\n<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`);
  append(jpeg); append('\nendstream\nendobj\n');
  const stream = `q ${w} 0 0 ${h} 0 0 cm /Im0 Do Q\n`;
  object(5, `<< /Length ${encoder.encode(stream).length} >>\nstream\n${stream}endstream`);
  const xref = length;
  append(`xref\n0 6\n0000000000 65535 f \n${offsets.slice(1).map(n => String(n).padStart(10,'0') + ' 00000 n \n').join('')}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  return new Blob(chunks, {type:'application/pdf'});
}
export async function recordBlob(record, format) {
  if (format === 'svg') return new Blob([record.svg], {type:'image/svg+xml'});
  if (!['png','pdf'].includes(format)) throw Error('Unsupported format');
  const canvas = await rasterize(record);
  if (format === 'png') return new Promise((resolve,reject) => canvas.toBlob(blob => blob ? resolve(blob) : reject(Error('Export unavailable')), 'image/png'));
  const raw = atob(canvas.toDataURL('image/jpeg', .98).split(',')[1]);
  return imagePDF(Uint8Array.from(raw, c => c.charCodeAt(0)), canvas.width, canvas.height);
}
export async function saveRecord(record, format) {
  const blob = await recordBlob(record, format), url = URL.createObjectURL(blob);
  const link = document.createElement('a'); link.href = url; link.download = `${record.filename}.${format}`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
