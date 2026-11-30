export class ApiError extends Error {
  constructor(status, code) {
    super('BankSaathi request failed');
    this.status = status;
    this.code = code;
  }
}

export function errorKey(error, fallback = 'unavailable') {
  return ({
    400: 'invalid', 401: 'expired', 404: 'expired', 409: 'conflict', 413: 'tooLarge',
    422: 'invalid', 429: 'limit', 502: fallback, 503: fallback, 504: fallback,
  })[error.status] ?? fallback;
}

async function request(path, { body, auth, signal, method = 'GET', sessionHeader, pdf } = {}) {
  const headers = new Headers();
  if (auth) headers.set('Authorization', `Bearer ${auth.token}`);
  if (sessionHeader) headers.set('X-Session-ID', auth.id);
  const multipart = body instanceof FormData;
  if (body !== undefined && !multipart) headers.set('Content-Type', 'application/json');
  const response = await fetch(`/api${path}`, {
    method, headers, signal, cache: 'no-store', credentials: 'same-origin',
    body: multipart || body === undefined ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new ApiError(response.status, error?.detail?.code);
  }
  const type = response.headers.get('Content-Type')?.split(';', 1)[0];
  if (pdf && type === 'application/pdf') return response.blob();
  if (!pdf && type === 'application/json') return response.json();
  throw new ApiError(502);
}

const post = (path, body, options) => request(path, { ...options, method: 'POST', body });
const sessionPath = (auth) => `/sessions/${encodeURIComponent(auth.id)}`;

export const api = {
  workflows: (signal) => request('/workflows?include_simulations=true', { signal }),
  capabilities: (signal) => request('/speech/capabilities', { signal }),
  create: (values, signal) => post('/sessions', values, { signal }),
  intent: (body, signal) => post('/intents', body, { signal }),
  get: (auth, signal) => request(sessionPath(auth), { auth, signal }),
  message: (auth, message, review_revision, signal) => post(`${sessionPath(auth)}/message`, { message, review_revision }, { auth, signal }),
  action: (auth, action, signal) => post(`${sessionPath(auth)}/action`, action, { auth, signal }),
  review: (auth, signal) => request(`${sessionPath(auth)}/review`, { auth, signal }),
  pdf: (auth, signal) => post(`/forms/${encodeURIComponent(auth.id)}/generate`, undefined, { auth, signal, pdf: true }),
  transcribe(auth, audio, language, signal) {
    const body = new FormData();
    body.append('file', audio, 'recording.wav');
    body.append('language', language);
    return post('/speech/transcribe', body, { auth, sessionHeader: true, signal });
  },
};

export function downloadPdf(blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'banksaathi-deposit-slip.pdf';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
