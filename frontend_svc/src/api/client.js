// Single fetch wrapper for the V1 API (spec section 11).
// Adds the bearer token from sessionStorage, turns the error envelope into ApiError,
// and supports JSON, multipart upload and blob download.

const TOKEN_KEY = 'mse_token';
const PLATFORM = '/api/platform/v1';

export class ApiError extends Error {
  constructor(code, message, { status = 0, requestId, traceId, details } = {}) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.requestId = requestId;
    this.traceId = traceId;
    this.details = details;
  }
}

let unauthorizedHandler = null;

// App registers a handler that drops the session when an authenticated call returns 401.
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

async function send(path, { method = 'GET', body, form, auth = true, accept = 'application/json' } = {}) {
  const headers = { Accept: accept };
  const token = auth ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload;
  if (form) {
    payload = form; // the browser sets the multipart boundary
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let res;
  try {
    res = await fetch(path, { method, headers, body: payload });
  } catch {
    throw new ApiError('NETWORK_ERROR', 'The server could not be reached. Check that the backend is running.');
  }

  if (!res.ok) {
    const err = await readError(res);
    if (res.status === 401 && token && unauthorizedHandler) unauthorizedHandler();
    throw err;
  }
  return res;
}

async function readError(res) {
  let envelope = null;
  try {
    const data = await res.json();
    envelope = data?.error ?? null;
  } catch {
    envelope = null;
  }
  return new ApiError(
    envelope?.code ?? `HTTP_${res.status}`,
    envelope?.message ?? 'The request failed. Try again.',
    {
      status: res.status,
      requestId: envelope?.request_id,
      traceId: envelope?.trace_id,
      details: envelope?.details,
    }
  );
}

async function json(path, options) {
  const res = await send(path, options);
  return res.status === 204 ? null : res.json();
}

const enc = encodeURIComponent;
const runPath = (service, runId) => `/api/${service}/v1/runs/${enc(runId)}`;

// Reads the file name from Content-Disposition. Falls back to final_plan.xlsx.
function fileNameFrom(disposition) {
  const fallback = 'final_plan.xlsx';
  if (!disposition) return fallback;
  let name = null;
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  if (encoded) {
    try {
      name = decodeURIComponent(encoded[1].trim());
    } catch {
      name = null;
    }
  } else if (plain) {
    name = plain[1].trim();
  }
  return name ? name.replace(/[\\/:*?"<>|]/g, '_') : fallback;
}

export function saveBlob(blob, fileName) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  async login(username, password) {
    const data = await json(`${PLATFORM}/auth/login`, {
      method: 'POST',
      body: { username, password },
      auth: false,
    });
    sessionStorage.setItem(TOKEN_KEY, data.token);
    return data;
  },

  async logout() {
    try {
      await send(`${PLATFORM}/auth/logout`, { method: 'POST' });
    } finally {
      clearToken();
    }
  },

  me: () => json(`${PLATFORM}/me`),
  environments: () => json(`${PLATFORM}/environments`),

  switchEnvironment: (environmentId) =>
    json(`${PLATFORM}/session/environment`, {
      method: 'POST',
      body: { environment_id: environmentId },
    }),

  useCases: () => json(`${PLATFORM}/use-cases`),

  upload(file, useCaseId) {
    const form = new FormData();
    form.append('file', file);
    form.append('use_case_id', useCaseId);
    return json(`${PLATFORM}/uploads`, { method: 'POST', form });
  },

  campaignFolders: (service) => json(`/api/${service}/v1/campaign-folders`),
  selectFolder: (service, folderId) =>
    json(`/api/${service}/v1/campaign-folders/${enc(folderId)}/select`, { method: 'POST' }),

  startRun: (service, body) => json(`/api/${service}/v1/runs`, { method: 'POST', body }),
  getRun: (service, runId) => json(runPath(service, runId)),

  getPlan(service, runId, version) {
    const query = version ? `?version=${enc(version)}` : '';
    return json(`${runPath(service, runId)}/plan${query}`);
  },

  getVersions: (service, runId) => json(`${runPath(service, runId)}/versions`),
  getChat: (service, runId) => json(`${runPath(service, runId)}/chat`),

  sendChat: (service, runId, message) =>
    json(`${runPath(service, runId)}/chat`, { method: 'POST', body: { message } }),

  previewApproval: (service, runId) =>
    json(`${runPath(service, runId)}/approval/preview`, { method: 'POST' }),

  approve: (service, runId, planVersion) =>
    json(`${runPath(service, runId)}/approval`, {
      method: 'POST',
      body: { plan_version: planVersion, decision: 'approve' },
    }),

  async downloadExport(service, runId) {
    const res = await send(`${runPath(service, runId)}/export`, { accept: '*/*' });
    const blob = await res.blob();
    return { blob, fileName: fileNameFrom(res.headers.get('Content-Disposition')) };
  },

  sendFeedback: (body) => json(`${PLATFORM}/feedback`, { method: 'POST', body }),

  adminAnalytics: () => json(`${PLATFORM}/admin/analytics`),
  adminAiOps: (limit = 200) => json(`${PLATFORM}/admin/ai-ops?limit=${limit}`),
  adminGovernance: (limit = 200) => json(`${PLATFORM}/admin/governance?limit=${limit}`),
  adminUsers: () => json(`${PLATFORM}/admin/users`),
  createUser: (body) => json(`${PLATFORM}/admin/users`, { method: 'POST', body }),
};
