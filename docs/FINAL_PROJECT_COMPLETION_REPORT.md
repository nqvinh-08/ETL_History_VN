# Báo cáo trạng thái dự án Sử Việt

Cập nhật 2026-12-29. Đây là báo cáo trạng thái có bằng chứng hiện có, không phải tuyên bố nghiệm thu toàn dự án.

## Trạng thái tổng thể

| Tiêu chí | Trạng thái | Căn cứ |
|---|---|---|
| SOURCE COMPLETE | **PARTIAL** | Có API workflow/admin, timeline, ETL, frontend và các migration source; còn thiếu dữ liệu GIS có nguồn và chưa xác minh toàn bộ chức năng |
| INTEGRATION VERIFIED | **PARTIAL** | Đã chạy migration 001–010, API/Auth/workflow/ETL integration trên PostgreSQL cô lập; Docker runtime và một số hành trình browser pass. Dữ liệu GIS/lịch sử xác minh và E2E toàn bộ vẫn thiếu |
| PRODUCTION READY | **NO** | Live schema chưa cập nhật, backup/rollback chưa được nghiệm thu, secret thật và vận hành production chưa được phê duyệt |

## Hạng mục và bằng chứng

- **Database migration — PASS trên môi trường kiểm thử:** PostgreSQL 17 cô lập, database `su_viet`, loopback port `55439`, `tmpfs`, không gắn volume. `app.cli migrate --confirm-database su_viet` chạy từ DB rỗng; lần chạy lại không làm tăng ledger (11 dòng: `init.sql` + migration 001–010). Catalog: 58 FK, 24 CHECK, 20 UNIQUE, 76 index trong schema `app`. Không có down migration được xác nhận.
- **Backend/Auth/RBAC/workflow — PASS trong integration scope:** create/login, password hash/reset, revoke refresh session khi đổi role/reset mật khẩu, audit thay đổi user, role authorization, event publication/draft filtering, workflow transitions/history, citations, figure/place verification and relations đã chạy trên PostgreSQL test.
- **ETL — PASS cho smoke integration, không phải nghiệm thu độ chính xác lịch sử:** PDF `data/pdf/Lich-su-Viet-Nam-tap-1.pdf` đã chạy qua pipeline nạp PostgreSQL; lần chạy thứ hai skip tài liệu không đổi; hash trùng và trích dẫn sai trang được kiểm tra. Bản ghi được giữ `draft / needs_review`, không có bản ghi lịch sử nào được xuất bản bởi test.
- **Frontend — PASS source/build; PARTIAL E2E:** 9 unit tests và ESLint pass; Vite/TypeScript build pass. Browser đã mở trang chủ, đăng nhập Admin, tải dashboard, đăng xuất, mở Map/Timeline và dùng nút đổi năm. Map trả empty state vì không có địa điểm đã xác minh có tọa độ.
- **Docker — PASS build/runtime test, Compose chưa chạy:** backend/frontend images build; chạy riêng trên test network, backend `/health/ready` trả ready, frontend HTTP 200 và reverse proxy gọi được API. Không khởi chạy `docker-compose.yml`.
- **Cairo — PASS smoke/runtime:** trong backend image, Pycairo 1.29.2 / Cairo 1.18.4 tạo PDFSurface thật; ETL integration với fixture PDF chạy pass. Cairo không được dùng để trích xuất PDF trong pipeline production.
- **Dữ liệu/GIS — PARTIAL/BLOCKED:** database test có 12 periods và kết quả ETL ở trạng thái review; 0 event published/verified. Chưa có bằng chứng tọa độ/trích dẫn đáng tin cậy cho Hoàng Sa, Trường Sa hoặc dữ liệu biên giới lịch sử.
- **Live PostgreSQL:** không đọc `.env`, không kết nối hoặc ghi vào PostgreSQL chính cổng 5432; không chạy migration, seed hay ETL trên live.

## Kiểm thử đã chạy

| Lệnh | Kết quả |
|---|---|
| `PYTHONPATH=backend:. PYTHON_DOTENV_DISABLED=1 DB_URL=postgresql://postgres@127.0.0.1:55439/su_viet JWT_SECRET_KEY=<test-only> .venv312/bin/pytest -q backend/tests --ignore=backend/tests/test_postgres_integration.py --ignore=backend/tests/test_quiz.py` | **PASS** — 93 passed |
| `... pytest -q backend/tests/test_postgres_integration.py -k 'not quiz'` with explicit isolated DB approval flags | **PASS** — 12 passed, 4 Quiz tests deselected |
| `... pytest -q backend/tests/test_postgres_integration.py::test_etl_idempotency_and_source_quote_on_postgres` | **PASS** — 1 passed (also included in the full 12-test run) |
| `cd frontend && npm test -- --run` | **PASS** — 9 passed |
| `cd frontend && npm run build` / `npm run lint` | **PASS** — TypeScript/Vite build và ESLint |
| `JWT_SECRET_KEY=compose-validation-only-placeholder-32bytes PGPORT=55439 PGUSER=postgres PGPASSWORD=compose-validation-only PGDATABASE=su_viet docker compose --env-file .env.example config --quiet` | **PASS** — Compose interpolation/config validation; không kết nối database |
| Docker build backend + frontend test images; isolated container runtime | **PASS** — readiness, frontend HTTP 200, API proxy, Pycairo PDFSurface |
| Browser checks | **PARTIAL PASS** — homepage, admin login/dashboard/logout, map empty state, Timeline route/year control |

Database writes chỉ xảy ra trong PostgreSQL container cô lập, trên `tmpfs`, port host `55439`; container đã được dọn. Không đọc/in `.env`, không kết nối/ghi PostgreSQL live, không gọi LLM/OCR trả phí.

Lệnh integration đã dùng (thay JWT bằng một key test-only dài ít nhất 32 bytes; không dùng secrets thật):

```bash
PYTHONPATH=backend:. PYTHON_DOTENV_DISABLED=1 \
DB_URL=postgresql://postgres@127.0.0.1:55439/su_viet \
WEB_TEST_DB_URL=postgresql://postgres@127.0.0.1:55439/su_viet \
WEB_TEST_DB_CONFIRM=su_viet \
WEB_TEST_DB_DISPOSABLE=I_HAVE_VERIFIED_THIS_DATABASE_IS_ISOLATED \
WEB_TEST_DB_WRITE_APPROVAL=I_APPROVE_TEST_DATA_WRITES \
JWT_SECRET_KEY='<test-only-key-at-least-32-bytes>' \
  .venv312/bin/pytest -q backend/tests/test_postgres_integration.py -k 'not quiz'
```

## Thay đổi chính

Trong lần tiếp tục này: `backend/app/api/admin.py` lưu `source_quote` đã được xác thực vào event-source relation; `backend/app/api/public.py` ép kiểu tham số year nullable để truy vấn map không trả SQLSTATE 42P18; integration tests thêm vòng đời user, hash/password/session/audit, figure/place/source relations, draft filtering và unfiltered map; `frontend/nginx.conf` CSP cho phép Google Fonts mà `index.html` đang khai báo. README và các báo cáo cập nhật theo bằng chứng test cô lập.

## API/migration cần lưu ý

- Admin: endpoint workflow drafts/history/transition, quản lý user/email, reset password, event/figure/place và audit theo RBAC; 12 PostgreSQL integration tests pass.
- Public: nội dung workflow `Published` và đã xác minh; `/map/markers` kiểm thử được cả filter year và không truyền year.
- Migration 001–010 đã chạy trong test container; **chưa áp dụng live**. Migration CLI chạy toàn bộ file còn thiếu theo thứ tự, không có chế độ chọn một migration.

## Chưa hoàn thành / cần phê duyệt

- Backup/restore được xác minh và phê duyệt áp dụng migration live 005–010.
- Secret live, TLS/network, giám sát, khôi phục và bootstrap tài khoản.
- `seed-admin` tạo role `admin`, không phải `super_admin`; quản lý user yêu cầu tài khoản super_admin được tạo riêng theo quy trình đã ghi trong README.
- Dữ liệu nguồn lịch sử đủ giai đoạn và các bản ghi Hoàng Sa/Trường Sa có tọa độ/trích dẫn đã xác minh; không tự tạo.
- E2E toàn bộ từ clone/setup tới quản lý người dùng, dữ liệu đã xuất bản và bản đồ có dữ liệu; chỉ một phần UI/runtime đã được kiểm tra.
- ETL chạy được trong test nhưng độ chính xác nội dung lịch sử cần biên tập/nguồn học thuật xác nhận trước khi xuất bản.

Quiz không thuộc tiêu chí nghiệm thu; giữ nguyên code/schema/dữ liệu sẵn có, không xóa.
