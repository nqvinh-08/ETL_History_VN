import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { apiErrorMessage, getItem, getPage, request } from './api';
import { Metric, PageHeading, Pagination, RecordGrid, StatePanel, display, text } from './components';
import type { DashboardStats, HistoricalPeriod, MapMarker, PageResult, RecordItem, SearchItem } from './types';

type ResourceConfig = {
  endpoint: string; singular: string; plural: string; eyebrow: string; detail?: (item: RecordItem) => string;
};

const configs: Record<string, ResourceConfig> = {
  events: { endpoint: '/events', singular: 'Sự kiện', plural: 'Sự kiện lịch sử', eyebrow: 'Dòng chảy lịch sử', detail: (x) => `/events/${encodeURIComponent(text(x.code ?? x.id))}` },
  figures: { endpoint: '/figures', singular: 'Nhân vật', plural: 'Nhân vật lịch sử', eyebrow: 'Những con người làm nên lịch sử', detail: (x) => `/figures/${encodeURIComponent(text(x.id ?? x.code))}` },
  places: { endpoint: '/places', singular: 'Địa danh', plural: 'Địa danh lịch sử', eyebrow: 'Dấu tích trên đất Việt', detail: (x) => `/places/${encodeURIComponent(text(x.id ?? x.code))}` },
  sources: { endpoint: '/sources', singular: 'Nguồn tư liệu', plural: 'Nguồn tư liệu', eyebrow: 'Dấu vết tư liệu', detail: (x) => `/sources/${encodeURIComponent(text(x.id ?? x.code))}` },
  periods: { endpoint: '/periods', singular: 'Thời kỳ', plural: 'Các thời kỳ', eyebrow: 'Niên đại & thời kỳ' },
  dynasties: { endpoint: '/dynasties', singular: 'Triều đại', plural: 'Các triều đại', eyebrow: 'Niên đại & triều đại' },
  timeline: { endpoint: '/timeline', singular: 'Mốc thời gian', plural: 'Dòng thời gian', eyebrow: 'Biên niên sử' },
};

export function HomePage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [events, setEvents] = useState<PageResult<RecordItem> | null>(null);
  const [statsError, setStatsError] = useState('');
  const [eventsError, setEventsError] = useState('');
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let alive = true;
    setStatsError('');
    setEventsError('');
    request<DashboardStats>('/dashboard/stats').then((value) => { if (alive) setStats(value); }).catch((error: unknown) => { if (alive) setStatsError(apiErrorMessage(error)); });
    getPage<RecordItem>(configs.events.endpoint, { page: 1, page_size: 4, sort: 'newest' }).then((value) => { if (alive) setEvents(value); }).catch((error: unknown) => { if (alive) setEventsError(apiErrorMessage(error)); });
    return () => { alive = false; };
  }, [nonce]);
  return (
    <>
      <section className="hero">
        <div className="hero-copy"><p className="eyebrow light">KHO TƯ LIỆU LỊCH SỬ VIỆT NAM</p>
          <h1>Chạm vào<br /><em>dòng chảy</em><br />lịch sử.</h1>
          <p className="hero-description">Một hành trình khám phá những sự kiện, con người và vùng đất đã góp nên câu chuyện Việt Nam.</p>
          <Link to="/events" className="button button-light">Khám phá tư liệu <span>↗</span></Link>
        </div>
        <div className="hero-art" aria-hidden="true"><div className="art-sun" /><div className="art-ring ring-one" /><div className="art-ring ring-two" /><div className="art-seal">史<br /><small>VIỆT</small></div><div className="art-caption">TỪ TƯ LIỆU<br />ĐẾN KÝ ỨC</div></div>
        <div className="hero-bottom"><span>Gìn giữ ký ức — mở lối tương lai</span><span>01 / KHÁM PHÁ</span></div>
      </section>
      <main className="container home-content">
        <section className="intro-row"><div><p className="eyebrow">KHO LƯU TRỮ SỐ</p><h2>Lịch sử được kể<br />từ những tư liệu.</h2></div><p className="intro-text">Kết nối sự kiện, nhân vật, địa danh và nguồn tham khảo trong một không gian tra cứu mở. Mỗi bản ghi được cung cấp từ kho dữ liệu của dự án.</p></section>
        <section className="metrics-section" aria-label="Thống kê kho tư liệu">
          {stats ? <div className="metric-grid"><Metric label="Sự kiện" value={stats.events} mark="✳" /><Metric label="Nhân vật" value={stats.figures} mark="◉" /><Metric label="Địa danh" value={stats.places} mark="⌖" /><Metric label="Nguồn tư liệu" value={stats.sources} mark="▤" /></div>
            : statsError ? <div className="inline-error"><span>{statsError}</span><button onClick={() => setNonce((n) => n + 1)}>Thử lại</button></div>
              : <div className="metric-skeleton" aria-label="Đang tải thống kê"><span /><span /><span /><span /></div>}
        </section>
        <section className="section-block"><div className="section-heading"><div><p className="eyebrow">TỪ KHO TƯ LIỆU</p><h2>Sự kiện đáng chú ý</h2></div><Link className="text-link" to="/events">Xem tất cả <span>→</span></Link></div>
          {eventsError ? <StatePanel kind="error" message={eventsError} onRetry={() => setNonce((n) => n + 1)} />
            : !events ? <StatePanel kind="loading" />
              : events.items.length === 0 ? <StatePanel kind="empty" message="Hiện chưa có sự kiện đã được duyệt và xuất bản." />
                : <RecordGrid items={events.items} type="SỰ KIỆN" href={(x) => configs.events.detail!(x)} />}
        </section>
        <section className="explore-band"><p className="eyebrow light">MỞ RỘNG KHÁM PHÁ</p><h2>Tìm kiếm những mối liên kết<br />trong lịch sử.</h2><div className="explore-links"><Link to="/figures">Nhân vật <span>↗</span></Link><Link to="/places">Địa danh <span>↗</span></Link><Link to="/timeline">Dòng thời gian <span>↗</span></Link><Link to="/map">Bản đồ tư liệu <span>↗</span></Link></div></section>
      </main>
    </>
  );
}

export function ListingPage({ resource }: { resource: string }) {
  const config = configs[resource];
  const [searchParams, setSearchParams] = useSearchParams();
  const [data, setData] = useState<PageResult<RecordItem> | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const page = Math.max(1, Number(searchParams.get('page') ?? 1));
  const query = searchParams.get('q') ?? '';
  const [draft, setDraft] = useState(query);
  const yearFrom = searchParams.get('year_from') ?? '';
  const yearTo = searchParams.get('year_to') ?? '';
  const sort = searchParams.get('sort') ?? '';
  useEffect(() => setDraft(query), [query]);
  useEffect(() => {
    let alive = true;
    setData(null); setError('');
    getPage<RecordItem>(config.endpoint, { page, page_size: 12, q: query, year_from: yearFrom, year_to: yearTo, sort }).then((value) => { if (alive) setData(value); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); });
    return () => { alive = false; };
  }, [config.endpoint, page, query, yearFrom, yearTo, sort, reload]);
  const showFilters = ['events', 'timeline'].includes(resource);
  function submit(event: FormEvent) {
    event.preventDefault();
    setSearchParams((current) => { const next = new URLSearchParams(current); next.set('q', draft.trim()); next.delete('page'); return next; });
  }
  function changePage(value: number) { setSearchParams((current) => { const next = new URLSearchParams(current); next.set('page', String(value)); return next; }); }
  function changeFilter(key: string, value: string) {
    setSearchParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value); else next.delete(key);
      next.delete('page');
      return next;
    });
  }
  return <main className="container page-content">
    <PageHeading eyebrow={config.eyebrow} title={config.plural} subtitle={resource === 'timeline' ? 'Theo dõi các mốc lịch sử theo trình tự thời gian.' : `Tra cứu ${config.plural.toLocaleLowerCase('vi-VN')} trong kho tư liệu.`} />
    {resource === 'timeline' && <nav className="chronology-links" aria-label="Khám phá niên đại"><span>KHÁM PHÁ THEO NIÊN ĐẠI</span><Link to="/periods">Thời kỳ <b>↗</b></Link><Link to="/dynasties">Triều đại <b>↗</b></Link></nav>}
    <form className="filter-panel" onSubmit={submit}>
      <label className="search-input"><span>⌕</span><input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={`Tìm ${config.plural.toLocaleLowerCase('vi-VN')}…`} aria-label="Từ khóa" /><button type="submit">Tìm kiếm</button></label>
      {showFilters && <div className="filter-options"><label>Từ năm<input inputMode="numeric" value={yearFrom} onChange={(e) => changeFilter('year_from', e.target.value)} placeholder="—" /></label><label>Đến năm<input inputMode="numeric" value={yearTo} onChange={(e) => changeFilter('year_to', e.target.value)} placeholder="—" /></label></div>}
      {resource === 'events' && <label className="sort-select">Sắp xếp<select value={sort} onChange={(e) => changeFilter('sort', e.target.value)}><option value="">Mới nhất</option><option value="oldest">Cũ nhất</option><option value="title">Tên sự kiện</option></select></label>}
    </form>
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} />
      : !data ? <StatePanel kind="loading" />
        : !data.items.length ? <StatePanel
          kind="empty"
          title={query || yearFrom || yearTo
            ? `Không tìm thấy ${config.singular.toLocaleLowerCase('vi-VN')} phù hợp.`
            : resource === 'events' ? 'Chưa có sự kiện được xuất bản' : 'Không tìm thấy tư liệu'}
          message={query || yearFrom || yearTo
            ? 'Thử thay đổi từ khóa hoặc bộ lọc.'
            : resource === 'events'
              ? 'Dữ liệu sự kiện hiện chưa có bản ghi công khai đã được duyệt.'
              : 'Thử thay đổi từ khóa hoặc bộ lọc.'}
        />
          : <><div className="result-caption">{data.total.toLocaleString('vi-VN')} kết quả</div><RecordGrid items={data.items} type={config.singular.toLocaleUpperCase('vi-VN')} href={(x) => config.detail?.(x)} /><Pagination page={data.page || page} pageSize={data.page_size || 12} total={data.total} onChange={changePage} /></>}
  </main>;
}

function detailFields(item: RecordItem) {
  const excluded = new Set(['id', 'title', 'name', 'summary', 'description', 'content', 'password_hash']);
  return Object.entries(item).filter(([key, value]) => !excluded.has(key) && value !== null && value !== '');
}

export function DetailPage({ resource }: { resource: 'events' | 'figures' | 'places' | 'sources' }) {
  const config = configs[resource];
  const params = useParams();
  const id = params.code ?? params.id ?? '';
  const [item, setItem] = useState<RecordItem | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let alive = true;
    setItem(null); setError('');
    getItem<RecordItem>(`${config.endpoint}/${encodeURIComponent(id)}`).then((value) => { if (alive) setItem(value); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); });
    return () => { alive = false; };
  }, [config.endpoint, id, reload]);
  if (error) return <main className="container page-content"><StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} /><Link className="text-link" to={`/${resource}`}>← Quay lại {config.plural.toLowerCase()}</Link></main>;
  if (!item) return <main className="container page-content"><StatePanel kind="loading" /></main>;
  const title = text(item.title ?? item.name ?? item.ten) || config.singular;
  const summary = text(item.summary ?? item.description ?? item.mo_ta);
  const content = text(item.content ?? item.body ?? item.noi_dung);
  return <main className="container page-content detail-page">
    <Link className="back-link" to={`/${resource}`}>← Tất cả {config.plural.toLowerCase()}</Link>
    <article className="detail-article"><p className="eyebrow">{config.eyebrow}</p><h1>{title}</h1>{summary && <p className="detail-summary">{summary}</p>}
      {content && <div className="detail-content">{content.split('\n').map((line, index) => <p key={index}>{line}</p>)}</div>}
      <div className="detail-rule" /><dl className="detail-fields">{detailFields(item).map(([key, value]) => <div key={key}><dt>{key.replace(/_/g, ' ')}</dt><dd>{display(value)}</dd></div>)}</dl>
    </article>
  </main>;
}

export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const query = params.get('q') ?? '';
  const page = Math.max(1, Number(params.get('page') ?? 1));
  const [draft, setDraft] = useState(query);
  const [result, setResult] = useState<PageResult<SearchItem> | null>(null);
  const [error, setError] = useState('');
  const [nonce, setNonce] = useState(0);
  useEffect(() => setDraft(query), [query]);
  useEffect(() => {
    let alive = true;
    if (!query.trim()) { setResult(null); return () => { alive = false; }; }
    setResult(null); setError('');
    request<PageResult<SearchItem>>(`/search?${new URLSearchParams({ q: query, page: String(page), page_size: '12' })}`).then((value) => { if (alive) setResult(value); }).catch((e: unknown) => { if (alive) setError(apiErrorMessage(e)); });
    return () => { alive = false; };
  }, [query, page, nonce]);
  const href = (item: SearchItem) => {
    const type = item.type.toLowerCase();
    if (type.includes('event') || type.includes('sự kiện')) return `/events/${encodeURIComponent(String(item.id))}`;
    if (type.includes('figure') || type.includes('nhân vật')) return `/figures/${encodeURIComponent(String(item.id))}`;
    if (type.includes('place') || type.includes('địa danh')) return `/places/${encodeURIComponent(String(item.id))}`;
    if (type.includes('source') || type.includes('nguồn')) return `/sources/${encodeURIComponent(String(item.id))}`;
    return '/events';
  };
  function submit(e: FormEvent) { e.preventDefault(); setParams({ q: draft.trim() }); }
  return <main className="container page-content"><PageHeading eyebrow="TRA CỨU TOÀN KHO" title="Tìm kiếm tư liệu" subtitle="Tìm trong sự kiện, nhân vật, địa danh và nguồn tư liệu." />
    <form className="filter-panel" onSubmit={submit}><label className="search-input"><span>⌕</span><input autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Nhập từ khóa…" aria-label="Từ khóa tìm kiếm" /><button type="submit">Tìm kiếm</button></label></form>
    {!query.trim() ? <StatePanel kind="empty" title="Bắt đầu tra cứu" message="Nhập từ khóa để tìm trong kho tư liệu." />
      : error ? <StatePanel kind="error" message={error} onRetry={() => setNonce((n) => n + 1)} />
        : !result ? <StatePanel kind="loading" />
          : !result.items.length ? <StatePanel kind="empty" title="Không tìm thấy kết quả" message="Thử từ khóa khác để tiếp tục tra cứu." />
            : <><p className="result-caption">{result.total.toLocaleString('vi-VN')} kết quả cho “{query}”</p><div className="record-grid">{result.items.map((item) => <Link className="record-card" key={`${item.type}-${item.id}`} to={href(item)}><div className="record-card-top"><span className="record-kind">{item.type}</span></div><h3>{item.title}</h3>{item.summary && <p>{item.summary}</p>}<span className="card-arrow">↗</span></Link>)}</div><Pagination page={result.page || page} pageSize={result.page_size || 12} total={result.total} onChange={(next) => setParams({ q: query, page: String(next) })} /></>}
  </main>;
}

export function MapPage() {
  const [markers, setMarkers] = useState<MapMarker[] | null>(null);
  const [error, setError] = useState('');
  const [periodError, setPeriodError] = useState('');
  const [periods, setPeriods] = useState<HistoricalPeriod[] | null>(null);
  const [year, setYear] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let alive = true;
    setPeriodError('');
    request<HistoricalPeriod[]>('/periods').then((items) => {
      if (!alive) return;
      setPeriods(items);
      if (items.length) setYear((value) => value ?? items[0].start_year);
    }).catch((cause: unknown) => { if (alive) setPeriodError(apiErrorMessage(cause)); });
    return () => { alive = false; };
  }, []);
  useEffect(() => {
    let alive = true;
    setMarkers(null); setError('');
    const query = year === null ? '' : `?year=${encodeURIComponent(String(year))}`;
    request<{ items: MapMarker[] }>(`/map/markers${query}`).then((data) => { if (alive) setMarkers(data.items); }).catch((cause: unknown) => { if (alive) setError(apiErrorMessage(cause)); });
    return () => { alive = false; };
  }, [reload, year]);
  const minYear = periods?.length ? Math.min(...periods.map((period) => period.start_year)) : 0;
  const maxYear = periods?.length ? Math.max(...periods.map((period) => period.end_year)) : 0;
  const selectedPeriod = periods?.find((period) => year !== null && period.start_year <= year && period.end_year >= year);
  useEffect(() => {
    if (!playing || minYear >= maxYear) return;
    const timer = window.setInterval(() => {
      setYear((value) => value === null || value >= maxYear ? minYear : value + 1);
    }, 850);
    return () => window.clearInterval(timer);
  }, [playing, minYear, maxYear]);
  return <main className="container page-content"><PageHeading eyebrow="ĐỊA LÝ LỊCH SỬ" title="Bản đồ tư liệu" subtitle="Các địa điểm được hiển thị theo tọa độ có trong cơ sở dữ liệu." />
    <div className="map-disclaimer">Chỉ hiển thị địa điểm đã xác minh, có tọa độ và trích dẫn nguồn. Ranh giới lịch sử chưa có dữ liệu GeoJSON được dẫn nguồn nên không được vẽ.</div>
    {periodError && <p className="inline-error" role="alert">{periodError}</p>}
    {periods?.length ? <section className="map-timeline" aria-label="Điều khiển thời gian bản đồ">
      <div className="map-timeline-heading"><strong>{year === null ? 'Chọn năm' : `Năm ${year}`}</strong><span>{selectedPeriod?.name ?? 'Không có giai đoạn được ghi nhận cho năm này'}</span></div>
      <label className="map-period-select">Giai đoạn có trong cơ sở dữ liệu
        <select value={selectedPeriod?.id ?? ''} onChange={(event) => {
          const period = periods.find((item) => String(item.id) === event.target.value);
          if (period) setYear(period.start_year);
        }}>
          <option value="">Chọn giai đoạn</option>
          {periods.map((period) => <option key={period.id} value={period.id}>{period.name} ({period.start_year}–{period.end_year})</option>)}
        </select>
      </label>
      <div className="map-timeline-controls">
        <button className="button button-outline button-small" disabled={year === null || year <= minYear} onClick={() => setYear((value) => value === null ? minYear : value - 1)}>Trước</button>
        <input aria-label="Chọn năm lịch sử" type="range" min={minYear} max={maxYear} step={1} value={year ?? minYear} onChange={(event) => setYear(Number(event.target.value))} />
        <button className="button button-outline button-small" disabled={year === null || year >= maxYear} onClick={() => setYear((value) => value === null ? minYear : value + 1)}>Sau</button>
        <button className="button button-primary button-small" onClick={() => setPlaying((value) => !value)}>{playing ? 'Tạm dừng' : 'Phát'}</button>
      </div>
      <div className="map-timeline-range"><span>{minYear}</span><span>{maxYear}</span></div>
    </section> : periods && <p className="map-disclaimer">Cơ sở dữ liệu chưa có danh mục giai đoạn để điều khiển thời gian.</p>}
    {error ? <StatePanel kind="error" message={error} onRetry={() => setReload((n) => n + 1)} />
      : !markers ? <StatePanel kind="loading" />
        : !markers.some((marker) => Number.isFinite(marker.latitude) && Number.isFinite(marker.longitude) && Math.abs(marker.latitude) <= 90 && Math.abs(marker.longitude) <= 180) ? <StatePanel kind="empty" title="Chưa có địa điểm được định vị" message="Bản đồ sẽ hiển thị khi kho tư liệu có tọa độ địa lý hợp lệ." />
          : <MapResults markers={markers.filter((marker) => Number.isFinite(marker.latitude) && Number.isFinite(marker.longitude) && Math.abs(marker.latitude) <= 90 && Math.abs(marker.longitude) <= 180)} year={year} />}
  </main>;
}

function MapResults({ markers, year }: { markers: MapMarker[]; year: number | null }) {
  const [mapModule, setMapModule] = useState<typeof import('./mapView') | null>(null);
  const [mapError, setMapError] = useState('');
  useEffect(() => {
    let alive = true;
    import('./mapView').then((module) => { if (alive) setMapModule(module); }).catch((cause: unknown) => {
      if (alive) setMapError(apiErrorMessage(cause));
    });
    return () => { alive = false; };
  }, []);
  const center = useMemo(() => [markers[0].latitude, markers[0].longitude] as [number, number], [markers]);
  return <div className="map-layout"><div className="map-results"><p className="result-caption">{markers.length} địa điểm có tọa độ cho {year === null ? 'mọi năm' : `năm ${year}`}</p>{markers.map((marker) =>
    <article className="place-marker" key={marker.place_id}><span className="marker-pin">⌖</span><div><h3>{marker.name}</h3>{marker.region && <p>{marker.region}</p>}{marker.location_note && <p>{marker.location_note}</p>}<p>{marker.event_count} sự kiện đã xác minh liên quan</p>
      {marker.citations?.map((citation, index) => <small className="map-citation" key={`${citation.source_id}-${citation.file_page}-${index}`}>{citation.title}{citation.printed_page ? ` · tr. in ${citation.printed_page}` : ''}{citation.file_page ? ` · file_page ${citation.file_page}` : ''}{citation.quote_text ? ` · “${citation.quote_text}”` : ''}</small>)}
      <a href={`https://www.openstreetmap.org/?mlat=${marker.latitude}&mlon=${marker.longitude}#map=12/${marker.latitude}/${marker.longitude}`} target="_blank" rel="noreferrer">Mở tọa độ <span>↗</span></a></div></article>)}</div>
    <div className="map-frame">{mapModule ? <mapModule.MapView key={year ?? 'all'} markers={markers} center={center} /> : mapError ? <StatePanel kind="error" message={mapError} /> : <div className="map-loading">Đang tải bản đồ…</div>}</div>
  </div>;
}

export function RouteScrollReset() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}
