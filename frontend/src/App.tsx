import { useState, type FormEvent } from 'react';
import { Link, NavLink, Outlet, Route, Routes, useNavigate } from 'react-router-dom';
import { useAuth } from './auth';
import { AdminDashboard, AdminDataPage, AdminEtlPage, AdminLoginPage, AdminRecordsPage, AdminReviewPage, AdminUsersPage, ProtectedRoute } from './admin';
import { DetailPage, HomePage, ListingPage, MapPage, RouteScrollReset, SearchPage } from './public';

function PublicLayout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [search, setSearch] = useState('');
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  function submit(event: FormEvent) {
    event.preventDefault();
    navigate(`/search?q=${encodeURIComponent(search.trim())}`);
    setMenuOpen(false);
  }
  const links = [['/events', 'Sự kiện'], ['/figures', 'Nhân vật'], ['/places', 'Địa danh'], ['/timeline', 'Dòng thời gian'], ['/sources', 'Tư liệu'], ['/map', 'Bản đồ']];
  return <div className="public-shell">
    <header className="site-header"><div className="header-inner">
      <Link to="/" className="brand"><span className="brand-seal">史</span><span><strong>Sử Việt</strong><small>KHO TƯ LIỆU LỊCH SỬ</small></span></Link>
      <button className="mobile-menu public-menu-button" aria-label="Mở menu" onClick={() => setMenuOpen((value) => !value)}>☰</button>
      <nav className={`public-nav ${menuOpen ? 'nav-open' : ''}`}>{links.map(([path, label]) => <NavLink key={path} to={path} onClick={() => setMenuOpen(false)} className={({ isActive }) => isActive ? 'active' : ''}>{label}</NavLink>)}</nav>
      <div className="header-actions"><form className="header-search" onSubmit={submit}><input aria-label="Tìm kiếm" placeholder="Tìm trong kho…" value={search} onChange={(e) => setSearch(e.target.value)} /><button aria-label="Tìm kiếm">⌕</button></form><Link className="admin-entry" to={isAuthenticated ? '/admin' : '/admin/login'} aria-label="Khu vực quản trị">↗</Link></div>
    </div></header>
    <Outlet />
    <footer className="site-footer"><div className="footer-main"><Link to="/" className="brand footer-brand"><span className="brand-seal">史</span><span><strong>Sử Việt</strong><small>KHO TƯ LIỆU LỊCH SỬ</small></span></Link><p>Một không gian tra cứu mở, kết nối những bản ghi lịch sử Việt Nam.</p><div className="footer-nav"><Link to="/events">Sự kiện</Link><Link to="/figures">Nhân vật</Link><Link to="/places">Địa danh</Link><Link to="/sources">Nguồn tư liệu</Link></div></div><div className="footer-bottom"><span>© Sử Việt — Kho tư liệu lịch sử</span><span>Dữ liệu được tải trực tiếp từ API của dự án</span></div></footer>
  </div>;
}

function NotFound() {
  return <main className="container page-content not-found"><p className="eyebrow">404 — KHÔNG TÌM THẤY</p><h1>Trang này chưa có<br />trong kho tư liệu.</h1><Link className="button button-primary" to="/">Trở về trang chủ</Link></main>;
}

export default function App() {
  return <>
    <RouteScrollReset />
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/events" element={<ListingPage resource="events" />} />
        <Route path="/events/:code" element={<DetailPage resource="events" />} />
        <Route path="/figures" element={<ListingPage resource="figures" />} />
        <Route path="/figures/:id" element={<DetailPage resource="figures" />} />
        <Route path="/places" element={<ListingPage resource="places" />} />
        <Route path="/places/:id" element={<DetailPage resource="places" />} />
        <Route path="/timeline" element={<ListingPage resource="timeline" />} />
        <Route path="/periods" element={<ListingPage resource="periods" />} />
        <Route path="/dynasties" element={<ListingPage resource="dynasties" />} />
        <Route path="/sources" element={<ListingPage resource="sources" />} />
        <Route path="/sources/:id" element={<DetailPage resource="sources" />} />
        <Route path="/map" element={<MapPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
      <Route path="/admin/login" element={<AdminLoginPage />} />
      <Route path="/admin" element={<ProtectedRoute />}>
        <Route index element={<AdminDashboard />} />
        <Route path="data-quality" element={<AdminDataPage screen="quality" />} />
        <Route path="events" element={<AdminRecordsPage resource="events" />} />
        <Route path="figures" element={<AdminRecordsPage resource="figures" />} />
        <Route path="places" element={<AdminRecordsPage resource="places" />} />
        <Route path="sources" element={<AdminDataPage screen="sources" />} />
        <Route path="map" element={<AdminDataPage screen="map" />} />
        <Route path="review" element={<AdminReviewPage />} />
        <Route path="etl" element={<AdminEtlPage />} />
        <Route path="users" element={<AdminUsersPage />} />
        <Route path="audit-logs" element={<AdminDataPage screen="audit" />} />
      </Route>
    </Routes>
  </>;
}
