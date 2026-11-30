const NS = 'http://www.w3.org/2000/svg';
export function validateBits(bits) {
  if (!/^[01]{8}$/.test(bits)) throw new Error('编码需要八位 0/1');
  return bits;
}
export function makePattern(bits, config) {
  validateBits(bits);
  const q = config.quiet_zone, w = config.width, h = config.height, b = config.border;
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${w + q * 2} ${h + q * 2}`);
  svg.setAttribute('xmlns', NS);
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', '八位屏幕光学编码');
  svg.setAttribute('shape-rendering', 'crispEdges');
  function rect(x, y, width, height, black) {
    const element = document.createElementNS(NS, 'rect');
    for (const [key, value] of Object.entries({x, y, width, height, fill: black ? '#000' : '#fff'})) element.setAttribute(key, value);
    svg.append(element);
  }
  rect(0, 0, w + q * 2, h + q * 2, false);
  rect(q, q, w, h, true);
  rect(q + b, q + b, w - b * 2, h - b * 2, false);
  for (const m of config.markers) rect(q + m.x, q + m.y, m.width, m.height, m.bit === 1);
  const c = config.cells;
  for (let i = 0; i < c.count; i++) rect(q + c.x + i * (c.width + c.gap), q + c.y, c.width, c.height, bits[i] === '1');
  return svg;
}
