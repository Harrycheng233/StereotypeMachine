import {diagnosticText} from './js/copy.js';

export async function request(url, options = {}) {
  const response = await fetch(url, {cache: 'no-store', ...options});
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = new Error(typeof body.detail === 'string' ? diagnosticText(body.detail) : `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return response;
}
export async function json(url, options) { return (await request(url, options)).json(); }
export const post = (url, body) => json(url, {method: 'POST', ...(body === undefined ? {} : {
  headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
})});
export async function showImage(element, url) {
  const blob = await (await request(url)).blob();
  const previous = element.src;
  element.src = URL.createObjectURL(blob);
  element.hidden = false;
  if (previous.startsWith('blob:')) URL.revokeObjectURL(previous);
}

