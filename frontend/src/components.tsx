import { Link } from 'react-router-dom';
import type { ReactNode } from 'react';
import type { PageResult, RecordItem } from './types';

export function PageHeading({ eyebrow, title, subtitle, action }: {
  eyebrow?: string; title: string; subtitle?: string; action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h1>{title}</h1>{subtitle && <p className="heading-subtitle">{subtitle}</p>}</div>
      {action && <div className="heading-action">{action}</div>}
    </div>
  );
}

export function StatePanel({ kind, title, message, onRetry }: {
  kind: 'loading' | 'error' | 'empty'; title?: string; message?: string; onRetry?: () => void;
}) {
  const defaults = {
    loading: ['Đang tải dữ liệu', 'Đang kết nối kho tư liệu…'],
    error: ['Chưa thể tải dữ liệu', 'Máy chủ chưa phản hồi như mong đợi.'],
    empty: ['Chưa có dữ liệu', 'Hiện chưa có tư liệu phù hợp với lựa chọn này.'],
  }[kind];
  return (
    <section className={`state-panel state-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <span className={`state-symbol ${kind === 'loading' ? 'spin' : ''}`}>{kind === 'loading' ? '◌' : kind === 'error' ? '!' : '⌕'}</span>
      <h3>{title ?? defaults[0]}</h3><p>{message ?? defaults[1]}</p>
      {kind === 'error' && onRetry && <button className="button button-outline button-small" onClick={onRetry}>Thử lại</button>}
    </section>
  );
}

export function Pagination({ page, pageSize, total, onChange }: {
  page: number; pageSize: number; total: number; onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages <= 1) return null;
  return (
    <nav className="pagination" aria-label="Phân trang">
      <span>{Math.min((page - 1) * pageSize + 1, total)}–{Math.min(page * pageSize, total)} / {total}</span>
      <div>
        <button className="button button-outline button-small" onClick={() => onChange(page - 1)} disabled={page <= 1}>← Trước</button>
        <span className="page-count">{page} / {pages}</span>
        <button className="button button-outline button-small" onClick={() => onChange(page + 1)} disabled={page >= pages}>Sau →</button>
      </div>
    </nav>
  );
}

export function RecordCard({ item, type, to }: { item: RecordItem; type: string; to: string }) {
  const title = text(item.title ?? item.name ?? item.ten ?? item.label) || 'Tư liệu chưa có tiêu đề';
  const summary = text(item.summary ?? item.description ?? item.mo_ta ?? item.content);
  const date = text(item.date ?? item.event_date ?? item.year ?? item.nam);
  const location = text(item.place_name ?? item.location ?? item.dia_diem);
  return (
    <Link to={to} className="record-card">
      <div className="record-card-top"><span className="record-kind">{type}</span>{date && <span className="record-date">{date}</span>}</div>
      <h3>{title}</h3>
      {summary && <p>{summary}</p>}
      {location && <span className="record-location">⌖ {location}</span>}
      <span className="card-arrow" aria-hidden="true">↗</span>
    </Link>
  );
}

export function RecordGrid({ items, type, href }: { items: RecordItem[]; type: string; href: (item: RecordItem) => string | undefined }) {
  return <div className="record-grid">{items.map((item, index) => {
    const key = String(item.id ?? item.code ?? index);
    return href(item)
      ? <RecordCard key={key} item={item} type={type} to={href(item)!} />
      : <RecordSummary key={key} item={item} type={type} />;
  })}</div>;
}

function RecordSummary({ item, type }: { item: RecordItem; type: string }) {
  const title = text(item.title ?? item.name ?? item.ten ?? item.label) || 'Tư liệu chưa có tiêu đề';
  const summary = text(item.summary ?? item.description ?? item.mo_ta ?? item.content);
  const date = text(item.date ?? item.event_date ?? item.year ?? item.nam);
  return <article className="record-card"><div className="record-card-top"><span className="record-kind">{type}</span>{date && <span className="record-date">{date}</span>}</div><h3>{title}</h3>{summary && <p>{summary}</p>}</article>;
}

export function Metric({ label, value, mark }: { label: string; value: number | string; mark: string }) {
  return <div className="metric-card"><span className="metric-mark">{mark}</span><strong>{value.toLocaleString('vi-VN')}</strong><span>{label}</span></div>;
}

export function DataTable({ items }: { items: RecordItem[] }) {
  if (!items.length) return null;
  const preferred = ['title', 'name', 'code', 'year', 'date', 'status', 'type', 'created_at', 'updated_at'];
  const keys = [...new Set(items.flatMap(Object.keys))].filter((key) => !key.startsWith('_') && !['id', 'password_hash'].includes(key));
  const columns = [...preferred.filter((key) => keys.includes(key)), ...keys.filter((key) => !preferred.includes(key))].slice(0, 6);
  return <div className="table-wrap"><table><thead><tr>{columns.map((key) => <th key={key}>{humanize(key)}</th>)}</tr></thead><tbody>{items.map((item, index) =>
    <tr key={String(item.id ?? index)}>{columns.map((key) => <td key={key}>{display(item[key])}</td>)}</tr>)}</tbody></table></div>;
}

export function responseItems<T>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[];
  if (value && typeof value === 'object' && 'items' in value && Array.isArray((value as PageResult<T>).items)) return (value as PageResult<T>).items;
  return [];
}

export function text(value: unknown): string {
  if (value === null || value === undefined) return '';
  if (typeof value === 'string' || typeof value === 'number') return String(value);
  return '';
}

export function display(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Có' : 'Không';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

export function humanize(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}
