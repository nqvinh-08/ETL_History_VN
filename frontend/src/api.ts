import type { PageResult, Query, RecordItem, TokenResponse } from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');
const API_ROOT = `${API_BASE}/api/v1`;

export class ApiError extends Error {
  status: number;
  code?: string;
  kind: 'network' | 'database' | 'schema' | 'unauthorized' | 'forbidden' | 'not-found' | 'invalid-response' | 'server' | 'http';

  constructor(
    message: string,
    status = 0,
    kind?: ApiError['kind'],
    code?: string,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.kind = kind ?? classifyApiError(status, message, code);
    this.code = code;
  }
}

function classifyApiError(status: number, message: string, code?: string): ApiError['kind'] {
  if (status === 0) return 'network';
  if (status === 401) return 'unauthorized';
  if (status === 403) return 'forbidden';
  if (status === 404) return 'not-found';
  if (code === 'backend_unavailable') return 'network';
  if (code === 'database_schema_mismatch') return 'schema';
  if (['database_unavailable', 'database_unconfigured'].includes(code ?? '')) return 'database';
  if (code === 'database_query_failed') return 'server';
  if (status === 503 && /migration|thiếu (?:cột|bảng)|schema/i.test(message)) return 'schema';
  if (status === 503 && /database|postgres|cơ sở dữ liệu/i.test(message)) return 'database';
  if (status >= 500) return 'server';
  return 'http';
}

export function apiErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Không thể tải dữ liệu do lỗi không xác định.';
  switch (error.kind) {
    case 'network': return 'Không thể kết nối Backend. Vui lòng kiểm tra kết nối và thử lại.';
    case 'database': return 'Backend không kết nối được Database.';
    case 'schema': return 'Database schema chưa được cập nhật. Hãy kiểm tra migration cần thiết.';
    case 'unauthorized': return 'Phiên đăng nhập không hợp lệ hoặc đã hết hạn.';
    case 'forbidden': return 'Bạn không có quyền truy cập chức năng này.';
    case 'not-found':
      return error.code === 'endpoint_not_found' || error.message.trim().toLowerCase() === 'not found'
        ? 'API endpoint không tồn tại (HTTP 404). Kiểm tra địa chỉ Backend, prefix /api/v1 và router.'
        : error.message;
    case 'invalid-response': return 'Backend trả về phản hồi không hợp lệ; hãy kiểm tra cấu hình API.';
    case 'server': return 'Backend gặp lỗi khi xử lý yêu cầu.';
    case 'http': return error.message;
  }
}

let accessToken: string | null = null;
let refreshToken: string | null = null;
let onSessionExpired: (() => void) | undefined;
let refreshPromise: Promise<boolean> | null = null;

export function configureAuth(tokens: { access?: string | null; refresh?: string | null; expired?: () => void }) {
  accessToken = tokens.access ?? null;
  refreshToken = tokens.refresh ?? null;
  onSessionExpired = tokens.expired;
  refreshPromise = null;
}

function queryString(query?: Query): string {
  if (!query) return '';
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== '') params.set(key, String(value));
  });
  const value = params.toString();
  return value ? `?${value}` : '';
}

async function performRefresh(): Promise<boolean> {
  if (!refreshToken) return false;
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const response = await fetch(`${API_ROOT}/admin/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!response.ok) return false;
      const tokens = (await response.json()) as TokenResponse;
      accessToken = tokens.access_token;
      refreshToken = tokens.refresh_token;
      window.dispatchEvent(new CustomEvent('su-viet:tokens', { detail: tokens }));
      return true;
    } catch {
      return false;
    }
  })();
  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

export async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  if (accessToken && !/^\/admin\/auth\/(login|refresh)$/.test(path)) headers.set('Authorization', `Bearer ${accessToken}`);
  let response: Response;
  try {
    response = await fetch(`${API_ROOT}${path}`, { ...init, headers });
  } catch {
    throw new ApiError('Không thể kết nối Backend.', 0, 'network');
  }

  if (response.status === 401 && retry && refreshToken && await performRefresh()) {
    return request<T>(path, init, false);
  }
  if (response.status === 401 && path.startsWith('/admin/')) {
    onSessionExpired?.();
  }
  if (response.status === 204) return undefined as T;
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new ApiError('Backend trả về phản hồi không phải JSON.', response.status, 'invalid-response');
  }
  if (!response.ok) {
    const envelope = body && typeof body === 'object' && 'error' in body
      ? (body as { error?: { code?: unknown; message?: unknown } }).error
      : undefined;
    const detail = body && typeof body === 'object' && 'detail' in body
      ? (body as { detail?: unknown }).detail
      : undefined;
    const structuredDetail = detail && typeof detail === 'object'
      ? detail as { code?: unknown; message?: unknown }
      : undefined;
    const code = typeof envelope?.code === 'string'
      ? envelope.code
      : typeof structuredDetail?.code === 'string'
        ? structuredDetail.code
        : undefined;
    const message = typeof envelope?.message === 'string'
      ? envelope.message
      : typeof structuredDetail?.message === 'string'
        ? structuredDetail.message
        : typeof detail === 'string'
          ? detail
          : `Yêu cầu không thành công (${response.status}).`;
    throw new ApiError(message, response.status, undefined, code);
  }
  return body as T;
}

export const getPage = <T extends RecordItem>(path: string, query: Query = {}) =>
  request<PageResult<T>>(`${path}${queryString(query)}`);

export const getItem = <T extends RecordItem>(path: string) => request<T>(path);

export const adminApi = {
  get: <T>(path: string, query?: Query) => request<T>(`${path}${queryString(query)}`),
  create: <T>(path: string, body: unknown) => request<T>(path, { method: 'POST', body: JSON.stringify(body) }),
  update: <T>(path: string, id: string | number, body: unknown) =>
    request<T>(`${path}/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(body) }),
  remove: (path: string, id: string | number) =>
    request<void>(`${path}/${encodeURIComponent(id)}`, { method: 'DELETE' }),
};

export const quizApi = {
  list: () => request<PageResult<import('./types').QuizSummary>>('/quizzes'),
  detail: (id: number) => request<import('./types').QuizDetail>(`/quizzes/${encodeURIComponent(id)}`),
  start: (id: number) =>
    request<import('./types').QuizAttemptStart>(`/quizzes/${encodeURIComponent(id)}/attempts`, { method: 'POST' }),
  submit: (attemptId: number, attemptToken: string, answers: import('./types').QuizAttemptAnswer[]) =>
    request<unknown>(`/quiz-attempts/${encodeURIComponent(attemptId)}/submit`, {
      method: 'POST',
      body: JSON.stringify({ attempt_token: attemptToken, answers }),
    }),
  result: (attemptId: number, attemptToken: string) =>
    request<unknown>(`/quiz-attempts/${encodeURIComponent(attemptId)}/result`, {
      method: 'POST',
      body: JSON.stringify({ attempt_token: attemptToken }),
    }),
};
