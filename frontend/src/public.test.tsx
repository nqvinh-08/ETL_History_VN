import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { configureAuth, apiErrorMessage, request } from './api';
import { HomePage, ListingPage } from './public';
import { isAdminRouteAllowed } from './admin';

const emptyPage = { items: [], total: 0, page: 1, page_size: 12 };
const stats = { events: 0, figures: 0, places: 0, sources: 0 };

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function mockPublicApi(eventsResponse: () => Response) {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    return Promise.resolve(
      url.includes('/dashboard/stats') ? jsonResponse(stats) : eventsResponse(),
    );
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('public event list states', () => {
  it('keeps privileged admin routes aligned with frontend role guards', () => {
    expect(isAdminRouteAllowed('/admin/users', 'super_admin')).toBe(true);
    expect(isAdminRouteAllowed('/admin/users', 'admin')).toBe(false);
    expect(isAdminRouteAllowed('/admin/audit-logs', 'admin')).toBe(true);
    expect(isAdminRouteAllowed('/admin/audit-logs', 'editor')).toBe(false);
    expect(isAdminRouteAllowed('/admin/events', 'viewer')).toBe(false);
  });

  it('coalesces concurrent admin refresh requests', async () => {
    configureAuth({ access: 'expired-access', refresh: 'refresh-token' });
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/admin/auth/refresh')) {
        return Promise.resolve(jsonResponse({
          access_token: 'new-access',
          refresh_token: 'new-refresh',
          token_type: 'bearer',
        }));
      }
      if (init?.headers && new Headers(init.headers).get('Authorization') === 'Bearer expired-access') {
        return Promise.resolve(jsonResponse({ error: { message: 'Expired.' } }, 401));
      }
      return Promise.resolve(jsonResponse({ ok: true }));
    });
    vi.stubGlobal('fetch', fetchMock);

    await Promise.all([request('/admin/dashboard'), request('/admin/data-quality')]);
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/admin/auth/refresh'))).toHaveLength(1);
    configureAuth({ access: null, refresh: null });
  });

  it('classifies database, schema, and authorization responses', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(
      jsonResponse({ error: { code: 'database_unavailable', status: 503, message: 'Database hiện không khả dụng.' } }, 503),
    )));
    await expect(request('/events')).rejects.toMatchObject({ kind: 'database' });

    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(
      jsonResponse({ error: { code: 'database_schema_mismatch', status: 503, message: 'Thiếu migration cần thiết.' } }, 503),
    )));
    await expect(request('/events')).rejects.toMatchObject({ kind: 'schema' });

    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(
      jsonResponse({ error: { code: 'backend_unavailable', status: 503, message: 'Backend API hiện không khả dụng.' } }, 503),
    )));
    await expect(request('/events')).rejects.toMatchObject({ kind: 'network' });

    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(
      jsonResponse({ error: { status: 403, message: 'Forbidden.' } }, 403),
    )));
    await expect(request('/events')).rejects.toMatchObject({ kind: 'forbidden' });
    expect(apiErrorMessage(new Error('network failure'))).toContain('không xác định');
  });

  it('shows an unpublished-data empty state instead of a loading error', async () => {
    mockPublicApi(() => jsonResponse(emptyPage));
    render(<MemoryRouter><HomePage /></MemoryRouter>);

    expect(await screen.findByText('Hiện chưa có sự kiện đã được duyệt và xuất bản.')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('shows the database error and retries the event request', async () => {
    let eventRequests = 0;
    const fetchMock = mockPublicApi(() => {
      eventRequests += 1;
      return eventRequests === 1
        ? jsonResponse({ error: { status: 503, message: 'Database hiện không khả dụng.' } }, 503)
        : jsonResponse(emptyPage);
    });
    render(<MemoryRouter><HomePage /></MemoryRouter>);

    expect(await screen.findByText('Backend không kết nối được Database.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Thử lại' }));
    expect(await screen.findByText('Hiện chưa có sự kiện đã được duyệt và xuất bản.')).toBeTruthy();
    expect(fetchMock.mock.calls.filter(([url]) => String(url).includes('/events'))).toHaveLength(2);
  });

  it('identifies a missing API endpoint as a routing error and retries', async () => {
    let eventRequests = 0;
    const fetchMock = mockPublicApi(() => {
      eventRequests += 1;
      return eventRequests === 1
        ? jsonResponse({ detail: 'Not Found' }, 404)
        : jsonResponse(emptyPage);
    });
    render(<MemoryRouter><HomePage /></MemoryRouter>);

    expect(await screen.findByText(/API endpoint không tồn tại \(HTTP 404\)/)).toBeTruthy();
    expect(screen.queryByText('Backend không kết nối được Database.')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Thử lại' }));
    expect(await screen.findByText('Hiện chưa có sự kiện đã được duyệt và xuất bản.')).toBeTruthy();
    expect(fetchMock.mock.calls.filter(([url]) => String(url).includes('/events'))).toHaveLength(2);
  });

  it('distinguishes an empty event catalog from a search with no matches', async () => {
    mockPublicApi(() => jsonResponse(emptyPage));
    render(
      <MemoryRouter initialEntries={['/events']}><ListingPage resource="events" /></MemoryRouter>,
    );
    expect(await screen.findByText('Dữ liệu sự kiện hiện chưa có bản ghi công khai đã được duyệt.')).toBeTruthy();

    fireEvent.change(screen.getByRole('textbox', { name: 'Từ khóa' }), {
      target: { value: 'missing' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Tìm kiếm' }));
    expect(await screen.findByText('Không tìm thấy sự kiện phù hợp.')).toBeTruthy();
  });

  it('sends the selected event sort to the shared list endpoint', async () => {
    const fetchMock = mockPublicApi(() => jsonResponse(emptyPage));
    render(
      <MemoryRouter initialEntries={['/events?year_from=10']}><ListingPage resource="events" /></MemoryRouter>,
    );

    expect(await screen.findByText('Không tìm thấy sự kiện phù hợp.')).toBeTruthy();
    fireEvent.change(screen.getByRole('combobox', { name: 'Sắp xếp' }), {
      target: { value: 'oldest' },
    });

    await waitFor(() => {
      expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/events?') && String(url).includes('sort=oldest'))).toBe(true);
    });
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('year_from=10'))).toBe(true);
  });

  it('reports an invalid HTML API response clearly and provides retry', async () => {
    mockPublicApi(() => new Response('<!doctype html>', {
      status: 200,
      headers: { 'Content-Type': 'text/html' },
    }));
    render(
      <MemoryRouter initialEntries={['/events']}><ListingPage resource="events" /></MemoryRouter>,
    );

    expect(await screen.findByText('Backend trả về phản hồi không hợp lệ; hãy kiểm tra cấu hình API.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Thử lại' })).toBeTruthy();
  });
});
