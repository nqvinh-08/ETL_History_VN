# Sử Việt — website lịch sử Việt Nam

Ứng dụng gồm API FastAPI, giao diện React/Vite, PostgreSQL, pipeline PDF ETL và mô hình dbt. Dữ liệu lịch sử công khai được lọc theo trạng thái xác minh và nguồn dẫn; không tự tạo ranh giới bản đồ lịch sử hay tọa độ để lấp chỗ trống.

> **Trạng thái hiện tại:** migration 001–010 và backend integration đã chạy trên PostgreSQL disposable; Docker runtime/browser smoke checks cũng đã chạy trong môi trường cô lập. Database chính không được truy cập trong lần kiểm tra này. Lần kiểm tra chỉ-đọc live gần nhất được ghi nhận là init + migration 001–004 và readiness mismatch; trạng thái live chưa được xác minh lại, cần DBA kiểm tra trước khi triển khai.

## Kiến trúc

- `backend/`: FastAPI, JWT/refresh token, RBAC, API nội dung và quản trị; cổng container mặc định 8000.
- `frontend/`: React, TypeScript, Vite; proxy phát triển mặc định chuyển `/api` tới `127.0.0.1:8011`.
- `sql/`: `init.sql` và các migration được áp dụng theo thứ tự tên.
- `etl/`, `data/`, `dbt/`: đọc PDF, trích xuất/chia đoạn, kiểm tra dữ liệu, nạp PostgreSQL và mô hình dbt.
- `docker-compose.yml`: chạy frontend và backend, **không** tạo PostgreSQL container hoặc volume; kết nối PostgreSQL hiện có trên host.

Quiz không thuộc phạm vi nghiệm thu hiện tại. Giữ nguyên bảng/dữ liệu đã có; không xóa hoặc sửa dữ liệu Quiz.

## Yêu cầu

- Python 3.12; PostgreSQL 16+ (môi trường đã kiểm tra là PostgreSQL 17).
- Node.js phù hợp với `frontend/package-lock.json` và npm.
- Docker Engine + Compose nếu chạy bằng Docker.
- Poppler cho thao tác PDF; Pycairo và Cairo runtime cho test tạo PDF fixture. Máy host trước đó thiếu header Cairo/pkg-config cho Python 3.12. Backend image đã xác minh Pycairo/PDFSurface; ETL integration đã nạp một PDF repository vào PostgreSQL test và xác nhận rerun skip file không đổi. Đây không xác nhận độ chính xác lịch sử hay dữ liệu production.

## Cấu hình môi trường

```bash
git clone <repository-url>
cd ETL_History_VN
cp .env.example .env
```

Điền `.env` cục bộ bằng editor riêng; không commit, in hoặc chia sẻ file này. Trỏ `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` tới PostgreSQL đã được phê duyệt. Mặc định mẫu nhắm `su_viet` trên cổng 5432; không dùng ví dụ đó nếu môi trường của bạn khác.

Các biến quan trọng:

| Biến | Mục đích |
|---|---|
| `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` | Kết nối PostgreSQL qua libpq |
| `DB_URL` | URL PostgreSQL tùy chọn; ưu tiên hơn cấu hình `PG*` khi được đặt |
| `JWT_SECRET_KEY` | Khóa ký JWT; tự sinh ngẫu nhiên, tối thiểu 32 bytes; không dùng giá trị mẫu |
| `CORS_ORIGINS` | Danh sách origin frontend, phân tách bằng dấu phẩy |
| `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS` | Thời hạn token |
| `LOGIN_ACCOUNT_MAX_ATTEMPTS`, `LOGIN_IP_MAX_ATTEMPTS`, `LOGIN_WINDOW_SECONDS`, `LOGIN_BLOCK_SECONDS` | Giới hạn đăng nhập |
| `ADMIN_BOOTSTRAP_PASSWORD` | Mật khẩu bootstrap một lần; không đặt mật khẩu mặc định đã biết trong source |
| `WEB_API_PORT`, `WEB_PORT` | Cổng backend/frontend khi chạy Compose |
| `VITE_API_PROXY_TARGET` | Tùy chọn đổi upstream API khi phát triển frontend |

Sinh khóa JWT cục bộ mà không in secret lên terminal:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Chép giá trị trực tiếp vào `.env` bằng editor. Cấu hình placeholder hoặc thiếu secret phải được thay trước khi chạy môi trường thật.

## Cài đặt chạy local

### Backend

```bash
python3.12 -m venv .venv312
./.venv312/bin/python -m pip install --upgrade pip
./.venv312/bin/pip install -r backend/requirements.txt -r requirements.txt
```

Sau khi đã cấu hình database và được phép chạy backend:

```bash
set -a
. ./.env
set +a
PYTHONPATH=backend ./.venv312/bin/uvicorn app.main:app \
  --host 127.0.0.1 --port 8011 --reload
```

- Health liveness: `http://127.0.0.1:8011/health/live`
- Health readiness: `http://127.0.0.1:8011/health/ready`
- OpenAPI: `http://127.0.0.1:8011/api/docs`

Readiness kiểm tra schema; liveness không chứng minh database hoặc API nghiệp vụ hoạt động.

### Frontend

Trong terminal khác:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Mở `http://127.0.0.1:5173`. Vite chuyển nguyên prefix `/api` tới `http://127.0.0.1:8011`; đặt `VITE_API_PROXY_TARGET` nếu backend chạy nơi khác.

## PostgreSQL, migration và bootstrap Admin

Các lệnh bên dưới **ghi vào database**. Trước khi chạy phải xác nhận đúng host/database, có backup kiểm tra được và được người vận hành phê duyệt. Không chạy lên `su_viet` hiện tại theo hướng dẫn này khi các điều kiện đó chưa hoàn tất.

Thiết lập kết nối cho `psql` trong terminal hiện tại mà không in biến môi trường:

```bash
set -a
. ./.env
set +a
```

Kiểm tra chỉ-đọc trước khi làm việc:

```bash
PGOPTIONS='-c default_transaction_read_only=on' \
  psql -X -v ON_ERROR_STOP=1 -c \
  "select current_database(), current_setting('transaction_read_only'), version();"
```

Trạng thái migration:

```bash
PGOPTIONS='-c default_transaction_read_only=on' \
  psql -X -v ON_ERROR_STOP=1 -c \
  "select migration_name, checksum, applied_at from raw.schema_migrations order by migration_name;"
```

Khởi tạo schema/migrate bằng CLI dự án (tất cả migration chưa áp dụng theo thứ tự, không phải lệnh chỉ-đọc):

```bash
PYTHONPATH=backend ./.venv312/bin/python -m app.cli migrate \
  --confirm-database su_viet
```

Lệnh này chạy `init.sql` và mọi migration còn thiếu, có thể gồm cả migration Quiz đã tồn tại trong repository. Nó không có chế độ chọn migration riêng. Đừng chạy trên database có dữ liệu nếu chưa review từng migration, xác minh backup và phê duyệt.

Sau khi migration thành công, có thể bootstrap Admin bằng mật khẩu do operator cấu hình riêng trong `ADMIN_BOOTSTRAP_PASSWORD`:

```bash
PYTHONPATH=backend ./.venv312/bin/python -m app.cli seed-admin \
  --confirm-database su_viet
```

Lệnh bootstrap không ghi đè mật khẩu của tài khoản Admin đã tồn tại. Không dùng mật khẩu mặc định cố định trong source hoặc Git.

**Phân quyền tài khoản:** `seed-admin` tạo đúng user development `admin` với role `admin`; role này không có quyền quản lý tài khoản. API/trang `/admin/users` chỉ dành cho `super_admin`. Trên database mới, nếu cần quản lý user qua giao diện, hãy tạo một tài khoản chủ sở hữu riêng bằng `create-admin` khi bảng chưa có user (lệnh gán `super_admin` cho user đầu tiên), rồi chạy `seed-admin` để tạo `admin` thông thường. Lệnh `create-admin` hỏi password tương tác; không truyền password trên command line. Nếu DB đã có user nhưng chưa có `super_admin`, dừng và dùng quy trình cấp quyền được DBA/owner phê duyệt; không tự sửa role trong SQL.

## ETL và dữ liệu nguồn

ETL đầy đủ **ghi database**: `run_etl` gọi `ensure_schema()`, nạp seed period và ghi run/source/chunk/entity. Chỉ chạy sau khi cấu hình đúng PostgreSQL và phê duyệt thao tác:

```bash
PYTHONPATH=backend ./.venv312/bin/python -m etl.cli --help
PYTHONPATH=backend ./.venv312/bin/python -m etl.cli --file /duong-dan/tai-lieu.pdf
```

Có thể trích xuất PDF ra JSON cục bộ mà không kết nối database:

```bash
PYTHONPATH=backend ./.venv312/bin/python -m etl.cli \
  --file /duong-dan/tai-lieu.pdf \
  --export-only --export-dir /tmp/su-viet-extract
```

Kết quả export không đồng nghĩa ETL đã transform/load, provenance đã được nghiệm thu, hoặc dữ liệu đã hiển thị trên API. Chỉ nạp tài liệu có quyền sử dụng; giữ nguyên provenance và kiểm tra quote trước khi duyệt nội dung.

## Docker Compose

Compose chỉ khởi chạy ứng dụng; PostgreSQL phải có sẵn và truy cập được từ container. Trên Docker Desktop, `host.docker.internal` thường trỏ tới host; Linux Compose khai báo host-gateway. PostgreSQL host cần lắng nghe trên giao diện phù hợp và `pg_hba.conf` phải cho phép kết nối Docker; không mở database ra mạng công cộng.

```bash
docker compose --env-file .env config --quiet
docker compose --env-file .env up --build
```

Giao diện mặc định: `http://localhost:4173`; API nội bộ container: cổng 8000. Cả hai image đã build thành công, nhưng chưa chạy Compose end-to-end vì cần cấu hình PostgreSQL đã được phê duyệt. Compose không khởi tạo database, không tạo volume PostgreSQL và không tự động bảo đảm schema migration đã được duyệt. Nếu schema thiếu, backend readiness sẽ không healthy.

Dừng các service do Compose khởi chạy:

```bash
docker compose --env-file .env down
```

Không thêm `-v`; lệnh đó không cần thiết và có thể xóa volume của môi trường triển khai khác.

## Kiểm thử

Các lệnh sau là kiểm thử source/unit, không chạy migration:

```bash
PYTHONPATH=backend:. ./.venv312/bin/pytest -q backend/tests \
  --ignore=backend/tests/test_postgres_integration.py
```

Không chạy integration test khi `TEST_DB_URL`/`WEB_TEST_DB_URL` trỏ tới database thật. Chỉ cấu hình chúng tới PostgreSQL test cô lập đã xác nhận trước khi chạy bộ integration.

Frontend:

```bash
cd frontend
npm test -- --run
npm run build
npm run lint
```

`dbt parse` chỉ kiểm tra project; `dbt run` và `dbt seed` ghi database và không được chạy nếu chưa xác nhận target.

### Kết quả kiểm thử cô lập gần nhất

Migration 001–010 đã chạy từ database test rỗng trong PostgreSQL 17 container tên `su_viet`, bind host `127.0.0.1:55439`, dùng `tmpfs` và không mount volume. CLI replay giữ nguyên 11 dòng migration ledger. Backend integration: 12 passed, 4 Quiz tests deselected; backend unit suite: 93 passed. Một PDF repository được nạp vào test DB, lần chạy ETL lại skip tài liệu không đổi; nội dung không được duyệt/xuất bản. Test container đã được dọn. Đây không phải kết quả kiểm thử trên database chính.

Không đặt `WEB_TEST_DB_URL`/`DB_URL` vào database thật. Integration suite có guard yêu cầu cùng một target disposable, database `su_viet`, loopback port khác 5432, và xác nhận rõ quyền ghi test.

## API và chức năng

Tài liệu endpoint được phục vụ tại `/api/docs` khi backend khởi động. Endpoint dữ liệu công khai chỉ nên trả nội dung đã xác minh/phát hành; workflow quản trị và audit cần schema migration tương ứng. Timeline lọc sự kiện đã xác minh theo năm, nhưng bản đồ chỉ hiển thị địa điểm có tọa độ và nguồn hợp lệ.

Test database có 12 periods và kết quả ETL ở trạng thái draft/needs_review; không có event published/verified để hiển thị. Dữ liệu đủ nguồn cho mọi giai đoạn và Hoàng Sa/Trường Sa chưa được xác minh trong lần này. Không thể tuyên bố các lớp đảo, biên giới lịch sử hoặc độ phủ timeline đã hoàn thành.

## Trạng thái nghiệm thu và vấn đề đã biết

| Hạng mục | Trạng thái thực tế |
|---|---|
| Kết nối live | PostgreSQL chính không được truy cập lần này; lần chỉ-đọc trước đó ghi nhận `su_viet`/17.10 |
| Schema live | Trạng thái gần nhất là init + migration 001–004; cần precheck lại |
| Migration test | 001–010 PASS trên PostgreSQL disposable; 58 FK, 24 CHECK, 20 UNIQUE, 76 index trong schema `app` |
| Migration live | Chưa chạy; chưa có backup/restore được xác minh hoặc phê duyệt |
| Backend readiness | Test container `/health/ready` PASS; không suy rộng sang live |
| Workflow/Admin | PostgreSQL integration 12 passed trên DB cô lập; production chưa nghiệm thu |
| ETL | PDF pipeline→PostgreSQL test PASS, rerun skip; nội dung draft/needs_review |
| Quiz | Ngoài phạm vi nghiệm thu; không xóa dữ liệu/bảng |
| GIS/timeline | Period catalog và slider hoạt động; không có marker đã xác minh. Hoàng Sa/Trường Sa và ranh giới lịch sử có nguồn chưa được nghiệm thu |
| Cairo | Backend image Pycairo/PDFSurface PASS; ETL fixture test PASS. Host binding chưa được xác minh |
| Docker/browser | Test images/runtime và một phần browser flow PASS; Compose/full E2E chưa thực hiện |

Browser test tìm và sửa hai lỗi: CSP chặn Google Fonts đã khai báo; `/api/v1/map/markers` không có year gây SQLSTATE 42P18. Build/runtime và endpoint đã kiểm tra lại trong môi trường cô lập. Không khắc phục schema live bằng cách bỏ kiểm tra, sửa dữ liệu thủ công, hoặc chạy migration không có backup/phê duyệt.

## Xử lý sự cố

- `database_schema_mismatch` hoặc `/health/ready` 503: kiểm tra host/database read-only, migration ledger và backup/phê duyệt; không tự chạy migration live.
- Frontend báo backend không khả dụng: xác nhận backend trên 8011 và `VITE_API_PROXY_TARGET`; Compose dùng upstream backend riêng trên 8000.
- Docker không kết nối PostgreSQL: xác nhận `PGHOST` trong container là địa chỉ host có thể truy cập, cổng/firewall và rule `pg_hba.conf`; không đổi `.env` production để thử mò.
- Cài Pycairo lỗi: cần Python headers, `pkg-config` và Cairo development library để build; backend image đã xác minh import và tạo PDFSurface. Không cài thư viện hệ thống host khi chưa được duyệt.
- PDF không đọc được: xác nhận file PDF hợp lệ, `pdfinfo`/Poppler sẵn có, quyền sử dụng tài liệu và log ETL; không gửi nội dung tới dịch vụ OCR/LLM trả phí nếu chưa được phê duyệt.


- Username: admin
- Email: admin@suviet.local
- Role: admin
- Password development mặc định: Admin@SuViet2026

- Username: user (id: 1)
- Email: user@suviet.local
- Role: viewer
- Password: User@SuViet2026

- duyệt sự kiện (admin): 
app.event_versions.status: từ 'draft' → 'published'
app.event_versions.verification_status: từ 'needs_review' → 'verified'