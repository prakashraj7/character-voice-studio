// Thin client for the FastAPI backend. Vite proxies /api, /audio and /previews to :8000.

async function call(method, path, body) {
  const opts = { method };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) {
    opts.headers = { 'Content-Type': 'application/json' };
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new Error('Backend not reachable. Is it running on port 8000?');
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const j = await res.json();
      msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* non-JSON error, e.g. proxy failure */
      if (res.status >= 500) msg = 'Backend not reachable. Is it running on port 8000?';
    }
    throw new Error(msg);
  }
  return res.json();
}

const form = (fields) => {
  const f = new FormData();
  Object.entries(fields).forEach(([k, v]) => v !== undefined && v !== null && f.append(k, v));
  return f;
};

export const api = {
  health: () => call('GET', '/api/health'),
  loadPlanner: (file, reset = false) => call('POST', '/api/planner', form({ file, reset })),
  saveAnalysis: (chars, lines) => call('PUT', '/api/analysis', { chars, lines }),

  setVoice: (id, v) => call('PUT', `/api/voices/${id}`, v),
  uploadSample: (id, blob, filename, mode) => call('POST', `/api/voices/${id}/sample`, (() => {
    const f = new FormData();
    f.append('file', blob, filename);
    f.append('mode', mode);
    return f;
  })()),
  approveVoice: (id, v) => call('POST', `/api/voices/${id}/approve`, v),
  previewVoice: (id, v) => call('POST', `/api/voices/${id}/preview`, v),

  lines: () => call('GET', '/api/lines'),
  generate: (id, opts = {}) => call('POST', `/api/lines/${id}/generate`, opts),
  generateAll: () => call('POST', '/api/generate-all'),
  approveLine: (id, approved) => call('POST', `/api/lines/${id}/approve`, { approved }),
  manifest: () => call('GET', '/api/manifest'),
  exportUrl: '/api/export',
};
