export class ApiError extends Error {
  constructor(message, { status = 0, code = 'request_failed' } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function requestJson(path, options = {}, timeoutMs = 10000) {
  const controller = new AbortController();
  let timedOut = false;
  let cancelled = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const externalSignal = options.signal;
  const abortFromExternal = () => {
    cancelled = true;
    controller.abort();
  };
  externalSignal?.addEventListener('abort', abortFromExternal, { once: true });

  try {
    const response = await fetch(path, {
      ...options,
      credentials: 'same-origin',
      signal: controller.signal,
      headers: { Accept: 'application/json', ...(options.headers || {}) },
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const errorPayload = payload.error && typeof payload.error === 'object' ? payload.error : {};
      throw new ApiError(errorPayload.message || payload.error || payload.detail || 'A solicitação não pôde ser concluída.', {
        status: response.status,
        code: errorPayload.code || payload.code || 'request_failed',
      });
    }
    return payload;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (cancelled || externalSignal?.aborted) {
      throw new ApiError('Solicitação substituída por uma consulta mais recente.', { code: 'cancelled' });
    }
    if (timedOut || error.name === 'AbortError') {
      throw new ApiError('A consulta demorou mais que o esperado.', { code: 'timeout' });
    }
    throw new ApiError('Não foi possível conectar ao servidor local.', { code: 'network' });
  } finally {
    window.clearTimeout(timeout);
    externalSignal?.removeEventListener('abort', abortFromExternal);
  }
}

export const api = {
  getSellers: ({ signal } = {}) => requestJson('/api/sellers', { signal }),
  getSellerDashboard: (seller, scenario, { signal } = {}) => requestJson(`/api/consignments?seller=${encodeURIComponent(seller)}&scenario=${encodeURIComponent(scenario)}`, { signal }),
  getAdminDashboard: (scenario, { signal } = {}) => requestJson(`/api/admin/consignments?scenario=${encodeURIComponent(scenario)}`, { signal }),
  login: (username, password) => requestJson('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  }),
  logout: () => requestJson('/api/auth/logout', { method: 'POST' }),
};
