import { useEffect, useState, type FormEvent } from 'react';
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate, useOutletContext } from 'react-router-dom';
import { ApiError, adminApi, apiErrorMessage, request } from './api';
import { useAuth } from './auth';
import { DataTable, PageHeading, Pagination, StatePanel, display, responseItems } from './components';
import type { AdminUserRecord, ContentDraft, ContentDraftDetail, ContentWorkflowHistory, PageResult, RecordItem } from './types';

const navGroups = [
  { label: 'TỔNG QUAN', items: [['/admin', 'Tổng quan', '◫'], ['/admin/data-quality', 'Chất lượng dữ liệu', '◇']] },
  { label: 'QUẢN LÝ TƯ LIỆU', items: [['/admin/events', 'Sự kiện', '✳'], ['/admin/figures', 'Nhân vật', '◉'], ['/admin/places', 'Địa danh', '⌖'], ['/admin/sources', 'Nguồn tư liệu', '▤'], ['/admin/map', 'Bản đồ', '⌖']] },
  { label: 'VẬN HÀNH', items: [['/admin/review', 'Duyệt nội dung', '✓'], ['/admin/etl', 'ETL & nhật ký', '↻'], ['/admin/users', 'Tài khoản', '♙'], ['/admin/audit-logs', 'Nhật ký kiểm toán', '≡']] },
] as const;

export type AdminRole = 'super_admin' | 'admin' | 'editor' | 'viewer';

export function isAdminRouteAllowed(path: string, role: AdminRole | null): boolean {
  if (role === null || role === 'viewer') {
    return false;
  }
  if (path === '/admin/users' || path.startsWith('/admin/users/')) {
    return role === 'super_admin';
  }
  if (path === '/admin/audit-logs' || path.startsWith('/admin/audit-logs/')) {
    return role === 'super_admin' || role === 'admin';
  }
  return true;
}

export function ProtectedRoute() {
  const { isAuthenticated, role, setRole } = useAuth();
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState('');
  const [unauthorized, setUnauthorized] = useState(false);
  const [reload, setReload] = useState(0);
  const location = useLocation();
  useEffect(() => {
    if (!isAuthenticated) return;
    let alive = true;
    setError('');
    setUnauthorized(false);
    setVerified(false);
    request<{ role: 'super_admin' | 'admin' | 'editor' | 'viewer' }>('/admin/auth/me').then((user) => {
      if (!alive) return;
      setRole(user.role);
      setVerified(true);
    }).catch((e: unknown) => {
      if (!alive) return;
      if (e instanceof ApiError && e.kind === 'unauthorized') setUnauthorized(true);
      else setError(apiErrorMessage(e));
    });
    return () => { alive = false; };
  }, [isAuthenticated, reload, setRole]);
  if (!isAuthenticated) return <Navigate to="/admin/login" replace state={{ from: location }} />;
  if (unauthorized) return <Navigate to="/admin/login" replace state={{ from: location }} />;
  if (error) return <main className="admin-verifying"><StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} /></main>;
  if (!verified) return <main className="admin-verifying"><StatePanel kind="loading" title="Đang xác thực phiên" message="Quyền truy cập được xác nhận bởi máy chủ." /></main>;
  if (role === 'viewer') return <Navigate to="/" replace />;
  if (!isAdminRouteAllowed(location.pathname, role)) return <Navigate to="/admin" replace />;
  return <AdminLayout />;
}

function AdminLayout() {
  const { logout, role } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();
  const visibleNavGroups = navGroups.map((group) => ({
    ...group,
    items: group.items.filter(([path]) =>
      path !== '/admin/users' || role === 'super_admin'
    ).filter(([path]) =>
      path !== '/admin/audit-logs' || role === 'super_admin' || role === 'admin'
    ),
  })).filter((group) => group.items.length > 0);
  async function leave() {
    try { await logout(); }
    finally { navigate('/admin/login', { replace: true }); }
  }
  return <div className="admin-shell">
    <aside className={`admin-sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
      <Link to="/" className="brand admin-brand"><span className="brand-seal">史</span><span><strong>Sử Việt</strong><small>QUẢN TRỊ KHO TƯ LIỆU</small></span></Link>
      {visibleNavGroups.map((group) => <div className="admin-nav-group" key={group.label}><p>{group.label}</p>{group.items.map(([path, title, icon]) => <NavLink end={path === '/admin'} to={path} key={path} onClick={() => setMobileOpen(false)} className={({ isActive }) => `admin-nav-link ${isActive ? 'active' : ''}`}><span>{icon}</span>{title}</NavLink>)}</div>)}
      <div className="admin-sidebar-bottom"><span className="admin-status-dot" /> Hệ thống quản trị</div>
    </aside>
    {mobileOpen && <button className="sidebar-scrim" aria-label="Đóng menu" onClick={() => setMobileOpen(false)} />}
    <div className="admin-main"><header className="admin-topbar"><button className="mobile-menu" aria-label="Mở menu" onClick={() => setMobileOpen((value) => !value)}>☰</button><span>Không gian quản trị</span><div><Link to="/" className="admin-public-link">Xem trang công khai ↗</Link><button className="button button-outline button-small" onClick={leave}>Đăng xuất</button></div></header><div className="admin-content"><Outlet context={{ role }} /></div></div>
  </div>;
}

export function AdminLoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setError(''); setBusy(true);
    try {
      await login(username, password);
      const destination = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname ?? '/admin';
      navigate(destination, { replace: true });
    } catch (e) {
      setError(e instanceof ApiError && e.status === 401
        ? 'Tên đăng nhập hoặc mật khẩu không đúng.'
        : apiErrorMessage(e));
    }
    finally { setBusy(false); }
  }
  return <div className="login-screen"><Link to="/" className="brand"><span className="brand-seal">史</span><span><strong>Sử Việt</strong><small>KHO TƯ LIỆU LỊCH SỬ</small></span></Link><section className="login-card"><p className="eyebrow">KHU VỰC QUẢN TRỊ</p><h1>Chào mừng<br />trở lại.</h1><p>Đăng nhập để quản lý kho tư liệu lịch sử.</p><form onSubmit={submit}><label>Tên đăng nhập<input autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Tên đăng nhập" /></label><label>Mật khẩu<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" /></label>{error && <div role="alert" className="form-error">{error}</div>}<button className="button button-primary login-submit" disabled={busy}>{busy ? 'Đang xác thực…' : 'Đăng nhập'} <span>→</span></button></form><div className="login-note">Phiên đăng nhập được xác thực bởi API quản trị.</div></section><span className="login-side-note">GÌN GIỮ KÝ ỨC<br />MỞ LỐI TƯƠNG LAI</span></div>;
}

export function AdminDashboard() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => { let alive = true; setData(null); setError(''); request<Record<string, unknown>>('/admin/dashboard').then((x) => { if (alive) setData(x); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); }); return () => { alive = false; }; }, [reload]);
  return <><PageHeading eyebrow="KHÔNG GIAN QUẢN TRỊ" title="Tổng quan" subtitle="Theo dõi kho tư liệu và tình trạng vận hành." action={<span className="admin-live"><i /> DỮ LIỆU TRỰC TIẾP</span>} />
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} /> : !data ? <StatePanel kind="loading" /> : <AdminObject data={data} />}
    <div className="admin-shortcuts"><Link to="/admin/events"><span>✳</span><div><strong>Quản lý sự kiện</strong><small>Tra cứu và cập nhật tư liệu sự kiện</small></div><b>→</b></Link><Link to="/admin/data-quality"><span>◇</span><div><strong>Chất lượng dữ liệu</strong><small>Xem báo cáo kiểm tra dữ liệu</small></div><b>→</b></Link><Link to="/admin/etl"><span>↻</span><div><strong>ETL & nhật ký</strong><small>Theo dõi các lần nạp dữ liệu</small></div><b>→</b></Link></div>
  </>;
}

function AdminObject({ data }: { data: Record<string, unknown> }) {
  const metricEntries = Object.entries(data).filter(([, value]) => typeof value === 'number' || typeof value === 'string');
  return <div className="admin-overview">{metricEntries.length > 0 && <div className="admin-metric-grid">{metricEntries.map(([label, value]) => <div className="admin-metric" key={label}><span>{label.replace(/_/g, ' ')}</span><strong>{display(value)}</strong></div>)}</div>}<div className="admin-data-card"><div className="admin-card-heading"><h2>Thông tin hệ thống</h2><span>API quản trị</span></div><DataTable items={[data]} /></div></div>;
}

const dataScreens: Record<string, { title: string; endpoint: string; subtitle: string }> = {
  quality: { title: 'Chất lượng dữ liệu', endpoint: '/admin/data-quality', subtitle: 'Báo cáo chất lượng và các vấn đề cần rà soát.' },
  sources: { title: 'Nguồn tư liệu', endpoint: '/admin/sources', subtitle: 'Danh mục nguồn đang được ghi nhận trong hệ thống.' },
  map: { title: 'Dữ liệu bản đồ', endpoint: '/admin/map', subtitle: 'Thông tin bản đồ và địa điểm do API quản trị cung cấp.' },
  audit: { title: 'Nhật ký kiểm toán', endpoint: '/admin/audit-logs', subtitle: 'Các hoạt động được API quản trị ghi nhận.' },
};

export function AdminDataPage({ screen }: { screen: keyof typeof dataScreens }) {
  const config = dataScreens[screen];
  const [data, setData] = useState<unknown>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => { let alive = true; setData(null); setError(''); adminApi.get<unknown>(config.endpoint).then((x) => { if (alive) setData(x); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); }); return () => { alive = false; }; }, [config.endpoint, reload]);
  const items = responseItems<RecordItem>(data);
  return <><PageHeading eyebrow="QUẢN TRỊ" title={config.title} subtitle={config.subtitle} />{error ? <StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} /> : data === null ? <StatePanel kind="loading" /> : items.length ? <div className="admin-data-card"><div className="admin-card-heading"><h2>{config.title}</h2><span>{items.length} bản ghi</span></div><DataTable items={items} /></div> : <AdminObject data={data && typeof data === 'object' && !Array.isArray(data) ? data as Record<string, unknown> : { value: data }} />}</>;
}

export function AdminReviewPage() {
  const { role } = useOutletContext<{ role: 'super_admin' | 'admin' | 'editor' | 'viewer' | null }>();
  const [data, setData] = useState<PageResult<ContentDraft> | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  const [page, setPage] = useState(1);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [history, setHistory] = useState<Record<number, ContentWorkflowHistory[] | null>>({});
  const [details, setDetails] = useState<Record<number, ContentDraftDetail>>({});
  const [expandedDraftId, setExpandedDraftId] = useState<number | null>(null);
  const [loadingDetailId, setLoadingDetailId] = useState<number | null>(null);
  const canDecide = role === 'admin' || role === 'super_admin';

  useEffect(() => {
    let alive = true;
    setData(null);
    setError('');
    adminApi.get<PageResult<ContentDraft>>('/admin/content-drafts', { page, page_size: 20 })
      .then((result) => { if (alive) setData(result); })
      .catch((cause: unknown) => { if (alive) setError(apiErrorMessage(cause)); });
    return () => { alive = false; };
  }, [page, reload]);

  async function transition(draft: ContentDraft, targetState: ContentDraft['workflow_state']) {
    const note = notes[draft.id]?.trim() ?? '';
    if (targetState === 'Rejected' && !note) {
      setNotice('Cần ghi lý do trước khi từ chối bản nháp.');
      return;
    }
    setBusyId(draft.id);
    setNotice('');
    try {
      await adminApi.create(`/admin/content-drafts/${draft.id}/transitions`, {
        target_state: targetState,
        note: note || undefined,
      });
      setNotice(`Đã chuyển bản nháp ${draft.id} sang trạng thái ${targetState}.`);
      setReload((value) => value + 1);
    } catch (cause) {
      setNotice(apiErrorMessage(cause));
    } finally {
      setBusyId(null);
    }
  }

  async function toggleHistory(draftId: number) {
    if (history[draftId]) {
      setHistory((value) => ({ ...value, [draftId]: null }));
      return;
    }
    setHistory((value) => ({ ...value, [draftId]: null }));
    try {
      const entries = await adminApi.get<ContentWorkflowHistory[]>(`/admin/content-drafts/${draftId}/history`);
      setHistory((value) => ({ ...value, [draftId]: entries }));
    } catch (cause) {
      setNotice(apiErrorMessage(cause));
    }
  }

  async function toggleDetail(draftId: number) {
    if (expandedDraftId === draftId) {
      setExpandedDraftId(null);
      return;
    }
    setExpandedDraftId(draftId);
    if (details[draftId]) return;
    setLoadingDetailId(draftId);
    try {
      const detail = await adminApi.get<ContentDraftDetail>(`/admin/content-drafts/${draftId}`);
      setDetails((value) => ({ ...value, [draftId]: detail }));
    } catch (cause) {
      setNotice(apiErrorMessage(cause));
    } finally {
      setLoadingDetailId(null);
    }
  }

  function actionsFor(draft: ContentDraft): [ContentDraft['workflow_state'], string][] {
    switch (draft.workflow_state) {
      case 'Draft': return [['Submitted', 'Gửi duyệt']];
      case 'Submitted': return [['In review', 'Bắt đầu review']];
      case 'In review': return canDecide ? [['Approved', 'Phê duyệt'], ['Rejected', 'Từ chối']] : [];
      case 'Approved': return canDecide ? [['Published', 'Xuất bản']] : [];
      case 'Rejected': return [['Draft', 'Mở lại bản nháp']];
      case 'Published': return canDecide ? [['Archived', 'Lưu trữ']] : [];
      case 'Archived': return [];
    }
  }

  return <>
    <PageHeading eyebrow="QUẢN TRỊ NỘI DUNG" title="Hàng chờ duyệt" subtitle="Mọi thay đổi trạng thái được kiểm quyền và ghi vào lịch sử kiểm toán." />
    {notice && <p className="admin-notice" role="status">{notice}</p>}
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((value) => value + 1)} />
      : !data ? <StatePanel kind="loading" />
        : !data.items.length ? <StatePanel kind="empty" title="Chưa có bản nháp" message="Bản nháp được tạo từ pipeline ETL sẽ xuất hiện trong hàng chờ." />
          : <div className="admin-data-card">
            {data.items.map((draft) => <article className="review-draft" key={draft.id}>
              <div className="review-draft-heading">
                <div><p className="eyebrow">{draft.target_type === 'event' ? 'SỰ KIỆN' : 'NHÂN VẬT'} · #{draft.id}</p><h2>{draft.target_key}</h2>
                  {draft.source_chapter && <p>{draft.source_chapter}</p>}</div>
                <span className="workflow-state">{draft.workflow_state}</span>
              </div>
              {draft.workflow_state === 'In review' && canDecide && <label className="review-note">Ghi chú / lý do từ chối
                <textarea value={notes[draft.id] ?? ''} onChange={(event) => setNotes((value) => ({ ...value, [draft.id]: event.target.value }))} rows={2} maxLength={2000} />
              </label>}
              <div className="review-draft-actions">
                <button className="button button-outline button-small" onClick={() => void toggleDetail(draft.id)}>{expandedDraftId === draft.id ? 'Ẩn nội dung' : 'Xem nội dung & nguồn'}</button>
                {actionsFor(draft).map(([target, label]) => <button key={target} className="button button-outline button-small" disabled={busyId === draft.id} onClick={() => void transition(draft, target)}>{busyId === draft.id ? 'Đang lưu…' : label}</button>)}
                <button className="button button-outline button-small" onClick={() => void toggleHistory(draft.id)}>Lịch sử</button>
              </div>
              {expandedDraftId === draft.id && (loadingDetailId === draft.id
                ? <p className="review-loading">Đang tải nội dung và dẫn chứng…</p>
                : details[draft.id] && <div className="review-detail">
                  <h3>Nội dung bản nháp</h3>
                  <pre>{JSON.stringify(details[draft.id].content_json, null, 2)}</pre>
                  <h3>Claims và trích dẫn nguyên văn</h3>
                  {details[draft.id].claims.map((claim, index) => <section className="review-claim" key={`${claim.section}-${claim.sequence_no}-${index}`}>
                    <strong>{claim.section} · {claim.sequence_no}</strong>
                    <p>{claim.claim_text}</p>
                    {claim.citations.map((citation, citationIndex) => <blockquote key={`${citation.source_id}-${citation.file_page}-${citationIndex}`}>
                      <span>{citation.source_title} · file_page {citation.file_page}{citation.printed_page ? ` · printed_page ${citation.printed_page}` : ''}</span>
                      <p>“{citation.source_quote}”</p>
                    </blockquote>)}
                  </section>)}
                </div>)}
              {history[draft.id] && <ol className="workflow-history">{history[draft.id]?.map((entry) => <li key={entry.id}>
                <strong>{entry.from_state ?? 'Bản nháp mới'} → {entry.to_state}</strong>
                <span>{entry.username ?? 'Tài khoản đã xóa'} · {new Date(entry.created_at).toLocaleString('vi-VN')}</span>
                {entry.note && <p>{entry.note}</p>}
              </li>)}</ol>}
            </article>)}
            <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
          </div>}
  </>;
}

export function AdminUsersPage() {
  const [data, setData] = useState<PageResult<AdminUserRecord> | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  const [page, setPage] = useState(1);
  const [saving, setSaving] = useState(false);
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<'admin' | 'editor' | 'viewer'>('viewer');
  const [passwordEditor, setPasswordEditor] = useState<{ id: number; value: string } | null>(null);

  useEffect(() => {
    let alive = true;
    setData(null);
    setError('');
    adminApi.get<PageResult<AdminUserRecord>>('/admin/users', { page, page_size: 20 })
      .then((result) => { if (alive) setData(result); })
      .catch((cause: unknown) => { if (alive) setError(apiErrorMessage(cause)); });
    return () => { alive = false; };
  }, [page, reload]);

  async function createUser(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setNotice('');
    try {
      await adminApi.create('/admin/users', {
        username,
        display_name: displayName,
        email: email || undefined,
        password,
        role,
      });
      setUsername('');
      setDisplayName('');
      setEmail('');
      setPassword('');
      setNotice('Đã tạo tài khoản. Mật khẩu chỉ được lưu dưới dạng băm.');
      setPage(1);
      setReload((value) => value + 1);
    } catch (cause) {
      setNotice(apiErrorMessage(cause));
    } finally {
      setSaving(false);
    }
  }

  async function updateUser(userId: number, patch: Partial<AdminUserRecord>) {
    setNotice('');
    try {
      await adminApi.update('/admin/users', userId, patch);
      setNotice(`Đã cập nhật tài khoản #${userId}.`);
      setReload((value) => value + 1);
    } catch (cause) {
      setNotice(apiErrorMessage(cause));
    }
  }

  async function resetPassword(event: FormEvent) {
    event.preventDefault();
    if (!passwordEditor) return;
    setSaving(true);
    setNotice('');
    try {
      await adminApi.create(`/admin/users/${passwordEditor.id}/password`, { password: passwordEditor.value });
      setPasswordEditor(null);
      setNotice('Đã đổi mật khẩu và thu hồi các refresh session hiện có.');
    } catch (cause) {
      setNotice(apiErrorMessage(cause));
    } finally {
      setSaving(false);
    }
  }

  return <>
    <PageHeading eyebrow="QUẢN TRỊ TÀI KHOẢN" title="Người dùng & phân quyền" subtitle="Chỉ super_admin được tạo tài khoản, thay đổi vai trò hoặc đặt lại mật khẩu." />
    {notice && <p className="admin-notice" role="status">{notice}</p>}
    <form className="admin-user-create" onSubmit={(event) => void createUser(event)}>
      <h2>Tạo tài khoản</h2>
      <div className="admin-user-form-grid">
        <label>Tên đăng nhập<input required minLength={3} maxLength={254} autoComplete="off" value={username} onChange={(event) => setUsername(event.target.value)} /></label>
        <label>Tên hiển thị<input required maxLength={120} value={displayName} onChange={(event) => setDisplayName(event.target.value)} /></label>
        <label>Email<input type="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} /></label>
        <label>Mật khẩu tạm thời<input required type="password" minLength={12} maxLength={1024} autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
        <label>Vai trò<select value={role} onChange={(event) => setRole(event.target.value as typeof role)}><option value="viewer">viewer</option><option value="editor">editor</option><option value="admin">admin</option></select></label>
      </div>
      <button className="button button-primary button-small" disabled={saving}>{saving ? 'Đang tạo…' : 'Tạo tài khoản'}</button>
    </form>
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((value) => value + 1)} />
      : !data ? <StatePanel kind="loading" />
        : !data.items.length ? <StatePanel kind="empty" title="Chưa có tài khoản" message="Tạo tài khoản quản trị đầu tiên sau khi migration được duyệt và áp dụng." />
          : <div className="admin-user-list">
            {data.items.map((user) => <article className="admin-user-card" key={user.id}>
              <div className="admin-user-heading"><div><p className="eyebrow">#{user.id} · {user.username}</p><h2>{user.display_name}</h2><p>{user.email || 'Chưa có email'} · {user.is_active ? 'Đang hoạt động' : 'Đã khóa'}</p></div>
                <label>Vai trò<select value={user.role} disabled={user.role === 'super_admin'} onChange={(event) => void updateUser(user.id, { role: event.target.value as AdminUserRecord['role'] })}><option value="super_admin">super_admin</option><option value="admin">admin</option><option value="editor">editor</option><option value="viewer">viewer</option></select></label>
              </div>
              <div className="admin-user-actions">
                <button className="button button-outline button-small" disabled={user.role === 'super_admin' && user.is_active} onClick={() => void updateUser(user.id, { is_active: !user.is_active })}>{user.is_active ? 'Khóa tài khoản' : 'Mở khóa'}</button>
                <button className="button button-outline button-small" onClick={() => setPasswordEditor(passwordEditor?.id === user.id ? null : { id: user.id, value: '' })}>Đặt lại mật khẩu</button>
              </div>
              {passwordEditor?.id === user.id && <form className="admin-user-password" onSubmit={(event) => void resetPassword(event)}>
                <label>Mật khẩu mới<input type="password" autoComplete="new-password" minLength={12} maxLength={1024} required value={passwordEditor.value} onChange={(event) => setPasswordEditor({ id: user.id, value: event.target.value })} /></label>
                <button className="button button-primary button-small" disabled={saving}>{saving ? 'Đang lưu…' : 'Lưu mật khẩu mới'}</button>
              </form>}
            </article>)}
            <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
          </div>}
  </>;
}

export function AdminEtlPage() {
  const [tab, setTab] = useState<'runs' | 'logs'>('runs');
  const [data, setData] = useState<unknown>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => { let alive = true; setData(null); setError(''); adminApi.get<unknown>(`/admin/etl/${tab}`).then((x) => { if (alive) setData(x); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); }); return () => { alive = false; }; }, [tab, reload]);
  const items = responseItems<RecordItem>(data);
  return <><PageHeading eyebrow="VẬN HÀNH DỮ LIỆU" title="ETL & nhật ký" subtitle="Theo dõi các lần xử lý dữ liệu và nhật ký vận hành." />
    <div className="admin-tabs"><button className={tab === 'runs' ? 'selected' : ''} onClick={() => setTab('runs')}>Lần chạy ETL</button><button className={tab === 'logs' ? 'selected' : ''} onClick={() => setTab('logs')}>Nhật ký</button></div>
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} /> : data === null ? <StatePanel kind="loading" /> : items.length ? <div className="admin-data-card"><div className="admin-card-heading"><h2>{tab === 'runs' ? 'Lần chạy gần đây' : 'Nhật ký xử lý'}</h2><span>{items.length} bản ghi</span></div><DataTable items={items} /></div> : <AdminObject data={data && typeof data === 'object' && !Array.isArray(data) ? data as Record<string, unknown> : { value: data }} />}
  </>;
}

const CRUD_CONFIG = {
  events: { path: '/admin/events', title: 'Sự kiện' },
  figures: { path: '/admin/figures', title: 'Nhân vật' },
  places: { path: '/admin/places', title: 'Địa danh' },
} as const;

const UPDATE_FIELDS = {
  events: [
    'title', 'summary', 'content', 'start_year', 'start_month', 'start_day', 'end_year',
    'end_month', 'end_day', 'date_text', 'date_certainty', 'other_names', 'event_type',
    'location_text', 'context', 'root_cause', 'direct_cause', 'objectives', 'forces',
    'direct_result', 'long_term_impact', 'historical_significance', 'historical_lessons',
    'period_text',
  ],
  figures: [
    'description', 'birth_name', 'courtesy_name', 'aliases', 'birth_year', 'death_year',
    'hometown', 'origin', 'family_background', 'biography', 'titles_positions',
    'dynasty_or_period', 'historical_role', 'contributions',
  ],
  places: ['source_name', 'latitude', 'longitude', 'location_note', 'region', 'historical_description'],
} satisfies Record<keyof typeof CRUD_CONFIG, string[]>;

const CREATE_FIELDS = {
  ...UPDATE_FIELDS,
  figures: ['name', ...UPDATE_FIELDS.figures],
} satisfies Record<keyof typeof CRUD_CONFIG, string[]>;

export function AdminRecordsPage({ resource }: { resource: keyof typeof CRUD_CONFIG }) {
  const config = CRUD_CONFIG[resource];
  const { role } = useOutletContext<{ role: 'super_admin' | 'admin' | 'editor' | 'viewer' | null }>();
  const canWrite = role === 'super_admin' || role === 'admin' || role === 'editor';
  const canArchive = role === 'super_admin' || role === 'admin';
  const [data, setData] = useState<PageResult<RecordItem> | null>(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [editor, setEditor] = useState<{ key?: string | number; value: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  useEffect(() => { let alive = true; setData(null); setError(''); adminApi.get<PageResult<RecordItem>>(config.path, { page, page_size: 20 }).then((x) => { if (alive) setData(x); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); }); return () => { alive = false; }; }, [config.path, page, reload]);
  async function edit(item?: RecordItem) {
    setNotice('');
    const key = item ? (resource === 'events' ? item.code : item.id) : undefined;
    if (item && key === undefined) {
      setNotice('Bản ghi thiếu mã định danh mà API yêu cầu.');
      return;
    }
    if (item && resource === 'events') {
      try {
        const detail = await adminApi.get<RecordItem>(`${config.path}/${encodeURIComponent(String(key))}`);
        setEditor({ key: key as string | number, value: JSON.stringify(detail, null, 2) });
        return;
      } catch (e) {
        setNotice(apiErrorMessage(e));
      }
    }
    setEditor({ key: key as string | number | undefined, value: JSON.stringify(item ?? {}, null, 2) });
  }
  async function publishEvent(item: RecordItem) {
    if (resource !== 'events' || item.code === undefined || item.version_id === undefined) return;
    setNotice('');
    try {
      await adminApi.create(`/admin/events/${encodeURIComponent(String(item.code))}/versions/${encodeURIComponent(String(item.version_id))}/publish`, {});
      setNotice(`Đã duyệt và xuất bản sự kiện ${String(item.code)} (published · verified).`);
      setReload((n) => n + 1);
    } catch (e) {
      setNotice(apiErrorMessage(e));
    }
  }
  async function verifyRecord(item: RecordItem) {
    if (resource === 'events' || item.id === undefined) return;
    setNotice('');
    try {
      await adminApi.create(`${config.path}/${encodeURIComponent(String(item.id))}/verify`, {});
      setNotice(`Đã duyệt ${config.title.toLowerCase()} #${String(item.id)} (verified).`);
      setReload((n) => n + 1);
    } catch (e) {
      setNotice(apiErrorMessage(e));
    }
  }
  async function save(event: FormEvent) {
    event.preventDefault(); if (!editor) return;
    let parsed: unknown;
    try { parsed = JSON.parse(editor.value); } catch { setNotice('JSON không hợp lệ. Vui lòng kiểm tra cú pháp.'); return; }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      setNotice('Dữ liệu phải là một đối tượng JSON.');
      return;
    }
    const fields = editor.key === undefined ? CREATE_FIELDS[resource] : UPDATE_FIELDS[resource];
    const body = Object.fromEntries(Object.entries(parsed).filter(([field]) => fields.includes(field)));
    if (!Object.keys(body).length) {
      setNotice('Không có trường được API chấp nhận để lưu.');
      return;
    }
    setSaving(true); setNotice('');
    try {
      if (editor.key === undefined) await adminApi.create(config.path, body);
      else await adminApi.update(config.path, editor.key, body);
      setEditor(null); setNotice('Đã lưu thay đổi.'); setReload((n) => n + 1);
    } catch (e) { setNotice(apiErrorMessage(e)); }
    finally { setSaving(false); }
  }
  async function remove(item: RecordItem) {
    const key = resource === 'events' ? item.code : item.id;
    if (key === undefined || !window.confirm('Lưu trữ bản ghi này khỏi nội dung công khai?')) return;
    setNotice('');
    try { await adminApi.remove(config.path, key); setNotice('Đã lưu trữ bản ghi.'); setReload((n) => n + 1); }
    catch (e) { setNotice(apiErrorMessage(e)); }
  }
  return <><PageHeading eyebrow="QUẢN LÝ TƯ LIỆU" title={`Quản lý ${config.title.toLowerCase()}`} subtitle={`Tra cứu, tạo mới và cập nhật bản ghi ${config.title.toLowerCase()}.`} action={canWrite ? <button className="button button-primary" onClick={() => edit()}>＋ Thêm bản ghi</button> : undefined} />
    {notice && <div className="admin-notice" role="status">{notice}<button onClick={() => setNotice('')}>×</button></div>}
    {editor && <form className="editor-card" onSubmit={save}><div className="admin-card-heading"><h2>{editor.key === undefined ? 'Thêm bản ghi' : `Chỉnh sửa #${editor.key}`}</h2><button type="button" className="close-button" onClick={() => setEditor(null)} aria-label="Đóng">×</button></div><p>Nhập dữ liệu theo cấu trúc được API quản trị chấp nhận.</p><textarea spellCheck={false} value={editor.value} onChange={(e) => setEditor({ ...editor, value: e.target.value })} rows={12} aria-label="JSON bản ghi" /><div className="editor-actions"><button type="button" className="button button-outline" onClick={() => setEditor(null)}>Hủy</button><button className="button button-primary" disabled={saving}>{saving ? 'Đang lưu…' : 'Lưu bản ghi'}</button></div></form>}
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} /> : !data ? <StatePanel kind="loading" /> : !data.items.length ? <StatePanel kind="empty" title="Chưa có bản ghi" message="Chưa có dữ liệu cho danh mục này." /> : <><div className="admin-data-card"><div className="admin-card-heading"><h2>{config.title}</h2><span>{data.total} bản ghi</span></div><div className="table-wrap"><table><thead><tr><th>Tiêu đề</th><th>Mã / ID</th><th>Thông tin</th><th>Thao tác</th></tr></thead><tbody>{data.items.map((item, index) => <tr key={String(item.id ?? index)}><td>{String(item.title ?? item.name ?? item.ten ?? '—')}</td><td>{String(item.code ?? item.id ?? '—')}</td><td>{resource === 'events' ? `${item.start_year ?? '—'} · ${String(item.status ?? 'draft')} · ${String(item.verification_status ?? 'needs_review')}` : String(item.verification_status ?? item.year ?? item.date ?? item.status ?? '—')}</td><td><div className="table-actions">{canWrite && <button onClick={() => void edit(item)}>Sửa</button>}{canArchive && resource === 'events' && (item.status !== 'published' || item.verification_status !== 'verified') && <button onClick={() => void publishEvent(item)}>Duyệt & Xuất bản</button>}{canArchive && resource !== 'events' && item.verification_status !== 'verified' && <button onClick={() => void verifyRecord(item)}>Duyệt</button>}{canArchive && <button className="danger-link" onClick={() => remove(item)}>Xóa</button>}</div></td></tr>)}</tbody></table></div></div><Pagination page={data.page || page} pageSize={data.page_size || 20} total={data.total} onChange={setPage} /></>}
  </>;
}
