# Production Readiness Audit — Sử Việt

**Thời điểm:** 2026-12-28  
**Branch:** `fix/quality-and-postgres-schema`  
**Kết luận:** **Chưa sẵn sàng production.** API công khai phần lớn lỗi do database đang được cấu hình thiếu migration web 005; chưa có dữ liệu lịch sử verified/published để phục vụ công khai; tài khoản kết nối database có quyền superuser; JWT secret cấu hình hiện tại không đạt yêu cầu tối thiểu.

## 1. Phạm vi và phương pháp

Đã đọc README, [CSDL.md](../CSDL.md), [WEB_IMPLEMENTATION_PLAN.md](WEB_IMPLEMENTATION_PLAN.md), SQL bootstrap/migrations, dbt models/seeds, cấu hình Compose/Docker, backend FastAPI/security/schema/CLI/tests và frontend React/API/styles. Không có ORM; backend truy vấn PostgreSQL trực tiếp bằng psycopg.

Các bước kiểm tra database chỉ dùng truy vấn metadata và aggregate trên session PostgreSQL có `default_transaction_read_only=on`. API chỉ được gọi bằng GET; không gọi login, CRUD, migration, ETL, dbt build hoặc evaluation. Không khởi động Compose, không thay đổi volume, không đọc/in giá trị secret. Đã đổi quyền file `.env` local từ `664` sang `600`; nội dung không đổi và file vẫn bị Git ignore.

### Hai PostgreSQL target không được nhầm lẫn

| Target | Quan sát |
| --- | --- |
| Database mà `.env` đang trỏ tới | `su_viet`, PostgreSQL `17.10`, role `superset`, cổng host `5432`; kết nối thành công và session audit ở read-only. Đây là PostgreSQL do dịch vụ Superset cung cấp, không phải container PostgreSQL của Compose dự án. |
| PostgreSQL trong `docker-compose.yml` | Compose ánh xạ host port `5433`, image PostgreSQL 16, volume `su-viet-etl_pgdata`; container dự án đang dừng, cấu hình khởi tạo là database `suviet`, user `postgres`. Không start container/Compose và không truy cập/thay đổi volume này. |

README và implementation plan còn ghi trạng thái database “chưa xác minh” từ lần audit trước. Kết quả hiện tại trong tài liệu này thay thế nhận định đó cho database `su_viet` do `.env` cấu hình; không thể suy rộng sang volume Compose.

## 2. Database thực tế và schema

### 2.1. Đối chiếu DDL

- SQL dự kiến **34 bảng** trong `app`/`raw`: 26 `app` và 8 `raw`.
- Database hiện có **31/34 bảng**: 23 `app`, 8 `raw`.
- Thiếu toàn bộ bảng do migration 005 tạo: `app.admin_users`, `app.admin_refresh_tokens`, `app.admin_audit_logs`.
- `raw.schema_migrations` có 5 bản ghi: `init.sql` và migrations 001–004. Migration `005_web_admin_security.sql` chưa được áp dụng.
- Catalog cho thấy **35/35 foreign key được validated**. Không chạy anti-join độc lập để dò orphan.
- Không có bảng `app.citations`; citation hiện được lưu trong các bảng nối nguồn/sự kiện/nhân vật/địa danh/triều đại và `raw.source_passages`.
- `CSDL.md` là thiết kế sản phẩm 37 bảng, gồm tài khoản người học, bài học/quiz và địa giới; đó không phải schema đã triển khai. Không thấy các bảng này trong DDL `sql/`.

### 2.2. Tất cả 34 bảng app/raw được khai báo

| Schema.table | Số dòng | Vai trò / nguồn và quan hệ chính | Trạng thái |
| --- | ---: | --- | --- |
| `app.content_draft_claim_sources` | 0 | Offset bằng chứng nối claim với passage nguồn; LLM/review. | Có, rỗng |
| `app.content_draft_claims` | 0 | Các ý trong nội dung draft; thuộc `content_drafts`. | Có, rỗng |
| `app.content_drafts` | 0 | Nội dung AI chờ duyệt; không phải dữ kiện sự kiện đã xuất bản. | Có, rỗng |
| `app.dynasties` | 38 | Danh mục triều đại; ETL, nối nguồn và event versions. | Có, chưa verified |
| `app.dynasty_sources` | 455 | Citation triều đại tới nguồn/trang. | Có, chưa verified |
| `app.event_aliases` | 3 | Tên khác của event; có bảng nhưng chưa dùng để merge/tìm tự động. | Có |
| `app.event_relations` | 0 | Quan hệ giữa event; loader hiện chưa ghi. | Có, chưa dùng |
| `app.event_timelines` | 4.777 | Các giai đoạn/diễn biến của event version, có trang và trạng thái duyệt. | Có, chưa verified |
| `app.event_version_dynasties` | 533 | Bảng nối event version–triều đại. | Có |
| `app.event_version_figures` | 315 | Bảng nối event version–nhân vật. | Có |
| `app.event_version_places` | 579 | Bảng nối event version–địa danh. | Có |
| `app.event_version_sources` | 783 | Nguồn/trang của event version, gồm `verified`. | Có, 0 citation verified |
| `app.event_versions` | 779 | Nội dung, niên đại và trạng thái từng phiên bản event. | Có, tất cả draft/needs_review |
| `app.events` | 779 | Danh tính/mã ổn định của event; cha của versions. | Có |
| `app.extraction_conflicts` | 319 | Chênh lệch ETL cần đối chiếu thủ công. | Có |
| `app.figure_aliases` | 9 | Alias nhân vật và nguồn. | Có |
| `app.figure_sources` | 907 | Citation nhân vật tới nguồn/trang. | Có, 0 verified |
| `app.figures` | 458 | Nhân vật và thông tin tiểu sử. | Có, tất cả needs_review |
| `app.periods` | 12 | Danh mục thời kỳ; API trả được 12 dòng. | Có |
| `app.place_names` | 3 | Tên khác của địa danh; hiện chỉ 3 địa danh có record này. | Có |
| `app.place_sources` | 1.809 | Citation địa danh tới nguồn/trang. | Có, 0 verified |
| `app.places` | 761 | Địa danh và tọa độ/region tùy chọn. | Có, tất cả needs_review |
| `app.sources` | 6 | Metadata sáu PDF/source. | Có |
| `app.admin_users` | — | Tài khoản quản trị, role và password hash; auth/API admin. | **Thiếu — migration 005** |
| `app.admin_refresh_tokens` | — | Hash refresh token, hết hạn/thu hồi; auth API. | **Thiếu — migration 005** |
| `app.admin_audit_logs` | — | Nhật ký thao tác admin; audit API. | **Thiếu — migration 005** |
| `raw.document_pages` | 1.372 | Body/footnotes/bảng từng trang PDF; loader ETL. | Có |
| `raw.etl_file_logs` | 44 | Log/counter từng file trong một ETL run. | Có |
| `raw.etl_runs` | 9 | Log aggregate các lần chạy ETL. | Có |
| `raw.llm_generation_cache` | 0 | Cache kết quả Gemini theo input/model/prompt. | Có, rỗng |
| `raw.pdf_documents` | 6 | File/hash/source và trạng thái ingest; cha của pages/passages. | Có |
| `raw.pdf_pages` | 0 | Bảng legacy; không có dữ liệu hiện tại. | Có, rỗng |
| `raw.schema_migrations` | 5 | Ledger/checksum migration, do `etl/db.py` quản lý. | Có; mới tới 004 |
| `raw.source_passages` | 2.564 | Đoạn body theo document/page/heading/hash; LLM/dbt/review đọc. | Có |

### 2.3. Các relation dbt thực tế

Source khai báo 12 models + 5 seeds = 17 relation dự kiến. PostgreSQL hiện có **14/17**:

| Schema.relation | Số dòng/view | Vai trò |
| --- | ---: | --- |
| `dbt_intermediate.int_events_matched` | 80 | Candidate event khớp năm/keyword. |
| `dbt_intermediate.int_sentences` | 18.495 | Câu tách từ body trang. |
| `dbt_intermediate.int_year_mentions` | 1.729 | Câu có năm được nhận dạng. |
| `dbt_marts.publish_event_figures` | 38 | Mart nối figure dự kiến chỉ cho event/figure verified; hiện stale so với `app`. |
| `dbt_marts.publish_event_places` | 20 | Mart nối place dự kiến chỉ cho event/place verified; hiện stale so với `app`. |
| `dbt_marts.publish_event_sources` | 88 | Mart nguồn/trang dự kiến chỉ citation verified; hiện stale so với `app`. |
| `dbt_marts.publish_events` | 23 | Mart publish vật lý; không còn dòng nào khớp event version đủ điều kiện hiện tại. |
| `dbt_marts.review_queue` | 51 | Candidate chờ review. |
| `dbt_seeds.chapters` | 9 | Danh mục chương/tập và khoảng trang. |
| `dbt_seeds.event_catalog` | 24 | Danh mục event dùng cho candidate matching/coverage. |
| `dbt_seeds.figures` | 18 | Seed candidate nhân vật. |
| `dbt_seeds.periods` | 12 | Seed thời kỳ. |
| `dbt_seeds.places` | 24 | Seed candidate địa danh. |
| `dbt_staging.stg_pdf__pages` | 1.366 | View chuẩn hóa pages/chapter từ raw pages. |

Không có `dbt_marts.coverage_report`, `dbt_marts.publish_content_claims`, `dbt_marts.verified_content_quality` trong database, dù source model tồn tại. Các mart hiện tại không được public API tiêu thụ; API truy vấn `app` trực tiếp.

**P0 — publish mart không nhất quán:** model `publish_events.sql` yêu cầu `status='published'`, `verification_status='verified'`, `has_conflict=false`; truy vấn lại trên `app.event_versions` cho kết quả 0, nhưng bảng vật lý `dbt_marts.publish_events` đang có 23 dòng và **0/23** dòng nối được với version đủ điều kiện hiện tại. Các mart con cũng có 38 figures, 20 places, 88 source rows trong khi số figure/place/citation verified ở `app` đều bằng 0. Đây là dữ liệu mart stale hoặc chưa được refresh từ nguồn hiện tại; catalog không lưu thời điểm refresh để phân biệt nguyên nhân. API hiện không đọc các mart này, nhưng tuyệt đối không coi các dòng đó là nội dung public đã xác minh.

## 3. Chất lượng dữ liệu và lineage

Các số dưới đây là aggregate tại database `su_viet`, không phải số liệu của volume Compose:

| Hạng mục | Quan sát |
| --- | --- |
| PDF ingestion | 6/6 document ở trạng thái completed; tổng 1.372 trang; 6/6 đường dẫn file trên máy hiện tại tồn tại. |
| Trang/đoạn nguồn | 6 trang không có body; 402 trang không có footnotes (có thể là trang không có chú thích); 2.564 passages có text và file_page hợp lệ. |
| Events | 779 versions; 0 thiếu title, summary, content hoặc start_year; 636 thiếu end_year, 487 thiếu location_text, 779 thiếu period_text; 125 có conflict. Không version nào published + verified + conflict-free. |
| Citation events | 783/783 source-page trỏ tới PDF page có thật; 0 verified. |
| Figures | 458, tất cả `needs_review`; 429 thiếu birth year, 430 thiếu death year; toàn bộ thiếu `historical_role` và `contributions`. Biography không rỗng ở 458 bản ghi. |
| Citation figures | 907/907 source-page tồn tại; 0 verified. |
| Places | 761, tất cả `needs_review`; 761 thiếu ít nhất một tọa độ (thực tế toàn bộ thiếu latitude/longitude) và region. Có historical description ở cả 761. |
| Citation places/dynasties | Place 1.809/1.809 và dynasty 455/455 source-page hợp lệ; cả hai nhóm đều 0 verified. |
| Dynasties/timeline | 38 dynasties và 4.777 timeline rows đều chưa verified. |
| Sources | 6 source; thiếu authors 6, publisher 5, published_year 5, URL 6; file hash có đủ 6. |
| Duplicate candidates | Có 3 nhóm `source_name` địa danh trùng sau lowercase/trim; 0 nhóm trùng normalized figure name/source title theo phép đếm tương tự. Chưa gộp tự động. |
| FK | 35/35 FK validated theo catalog; không chạy riêng anti-join. |
| Search/index | Có 45 index trong `app`, 14 trong `raw`, không có GIN index; không thấy extension `pg_trgm`/PostGIS. API search dùng ILIKE, chưa có full-text/trigram hay benchmark. |
| dbt publish marts | 23 mart events không khớp bất kỳ version published/verified hiện tại nào; các junction mart còn dữ liệu dù nguồn verified bằng 0. Không dùng làm feed production cho tới khi được đối chiếu/refresh có phê duyệt. |

`app.periods` có 12 dòng và API công khai trả được. `app.dynasties` có 38 dòng nhưng API trả 0 vì filter verified-only; đây là kết quả rỗng đúng theo status hiện tại, không phải mock. Có data nguồn/trang trong database nhưng citation chưa được reviewer xác minh.

## 4. API và kiểm tra với database thật

Đã gọi **32 GET routes** bằng ASGI với connection read-only. Không gửi POST/PUT/PATCH/DELETE. Kết quả sau khi cập nhật health readiness:

| Nhóm | Kết quả |
| --- | --- |
| `GET /health/live` | 200 |
| `GET /health/ready` | 503 có thông báo migration web 005 chưa có |
| Public: `/api/v1/periods` | 200, 12 items |
| Public: `/api/v1/dynasties` | 200, 0 items (tất cả 38 dòng chưa verified) |
| Public: `/api/v1/sources` | 200, 6 items |
| Public: dashboard stats, event list/detail, figure list/detail, place list/detail, timeline, source detail, map markers, map regions, region events, search | **13 routes trả 503** |
| Admin GET: auth/me, dashboard, data-quality, map, events/detail, figures, places, sources/page, ETL runs/logs, users, audit logs | **14 routes trả 401** vì không gửi token |

13 lỗi public 503 khớp với các cột do migration 005 bổ sung nhưng thiếu trong database (`admin_archived_at`, `admin_overrides`, `admin_override_status`). Public source listing và period listing không dùng các cột đó nên vẫn chạy được. Không thử login vì `app.admin_users` chưa tồn tại, không có credential admin được cung cấp, và POST login có thể ghi metadata/token nếu thành công. Không kiểm CRUD/audit log bằng write requests.

**Readiness false-positive đã được sửa an toàn:** trước sửa, `/health/ready` trả 200 chỉ với `SELECT 1` trong khi API nghiệp vụ trả 503. Nay readiness xác nhận `005_web_admin_security.sql` trong migration ledger và trả 503 cho target hiện tại. Test tái hiện trước khi sửa.

## 5. Frontend, admin, bản đồ và PDF

### Frontend

- React/TypeScript gọi API thật qua `frontend/src/api.ts`; không thấy mock/demo dataset trong `frontend/src`.
- Browser dùng frontend local và API read-only đang trỏ vào database thật. Trang sự kiện hiển thị lỗi database từ API, không thay thế bằng dữ liệu mẫu.
- Responsive smoke check trên trang home, events, map và admin login tại viewport 320, 390, 768, 1280 px: không có document horizontal overflow sau khi bỏ `body min-width: 320px`.
- Đây không phải kiểm thử accessibility đầy đủ; không xác minh keyboard/screen-reader hoặc browser/device matrix rộng hơn.

### Admin

- Source có Argon2 password hashing, JWT access token, refresh token opaque lưu dạng SHA-256 digest, RBAC, event versioning, figure/place overrides và audit-log writes.
- Thực tế chưa kiểm được đăng nhập, quyền role, CRUD hay audit trail: thiếu 3 bảng migration 005, JWT secret trong `.env` dài **14 bytes** (code yêu cầu ít nhất 32), không có credential admin.
- Admin API source-page reader trả body/footnotes theo quyền; frontend hiện chưa có trải nghiệm duyệt trang nguồn đầy đủ. Các endpoint user/audit protected cũng chưa được gọi sâu hơn 401.
- Đã sửa hợp đồng FE an toàn: event update/archive dùng `code` thay vì `id`; request body được lọc theo write fields trước khi gửi, tránh các cột chỉ đọc bị Pydantic `extra="forbid"` từ chối. Chưa thể xác minh mutation thật trên DB.

### Bản đồ

- Map hiện là Leaflet + OpenStreetMap và marker theo tọa độ; không có GeoJSON/TopoJSON/shapefile hay extension PostGIS.
- 761/761 địa danh thiếu tọa độ và region, nên hiện không thể có marker thực. Không có ranh giới tỉnh, click tỉnh để tải events, hoặc geometry Hoàng Sa/Trường Sa. Không được tự tạo polygon/marker để bù dữ liệu.

### Nguồn và trang PDF

- Database giữ 6 PDF, 1.372 pages, 2.564 passages; tất cả 6 file local còn tồn tại và các citation source-page aggregate đều trỏ tới trang có thật.
- Public source list trả bibliographic metadata; source detail hiện 503. Không có endpoint public tải PDF. Có endpoint admin đọc body/footnotes nhưng chưa truy cập vì thiếu auth/migration.
- `usage_scope`/quyền hiển thị cần được kiểm soát trước khi đưa nội dung PDF dài lên website; trang nguồn hiện chưa được duyệt cho 783/907/1.809/455 citation tương ứng.

## 6. Rủi ro bảo mật

| Mức độ | Phát hiện | Hành động an toàn cần thiết |
| --- | --- | --- |
| **P0** | `.env` chứa database password và Gemini key; người dùng thông báo các credential đã từng bị lộ. File hiện không tracked, bị ignore và mode `600`; giá trị không được in/ghi vào báo cáo. | Thu hồi/rotate Gemini key tại provider ngay; cập nhật `.env` sau khi xác nhận. Không thể thu hồi bằng repository tool hiện có. |
| **P0** | Database user đang dùng là `superset`; PostgreSQL catalog xác nhận `rolsuper=true`, `rolcreatedb=true`, `rolcreaterole=true`; role sở hữu cả 23 bảng `app` và 8 bảng `raw`. | Không đổi password đột ngột. Trước tiên lập danh sách service phụ thuộc; sau đó tách role runtime tối thiểu quyền (API read/write theo nhu cầu, ETL riêng) và lên lịch rotate password đồng bộ. |
| **P0** | `JWT_SECRET_KEY` hiện dài 14 bytes, trong khi code từ chối ký token dưới 32 bytes. | Tạo secret ngẫu nhiên tối thiểu 32 bytes qua secret manager/environment; không đưa vào Git/log. |
| **P1** | Migration 005 thiếu, khiến auth/admin table chưa tồn tại và phần lớn public API lỗi. | Xác nhận target/backup/dependency trước; chỉ áp dụng migration trong maintenance đã duyệt, không trỏ nhầm sang volume Compose hoặc Superset. |
| **P1** | Access/refresh token được lưu trong `localStorage`; có rủi ro nếu frontend bị XSS. Login không thấy rate limit. | Đánh giá CSP/XSS, chuyển token sang cookie HttpOnly/SameSite nếu phù hợp; thêm rate limit/lockout và kiểm thử. |
| **P1** | Nginx chỉ cấu hình `X-Content-Type-Options` và `Referrer-Policy`; chưa thấy CSP/HSTS hoặc TLS termination trong repository. | Chốt reverse proxy/TLS, security headers, CSP và quản lý proxy/network trước production. |

Secret-pattern scan trên tracked HEAD không tìm thấy Gemini key dạng `AIza...`; URL credential matches chỉ nằm trong workflow/README dạng test hoặc placeholder. Điều này **không** chứng minh secret chưa từng xuất hiện trong Git history, chat/log hoặc hệ thống ngoài repository; credential đã lộ vẫn cần coi là compromised.

## 7. Sửa lỗi an toàn trong lần audit

Không thay đổi database/schema, không migrate và không chạy ETL/evaluation.

1. `backend/app/core/config.py`: dùng `psycopg.conninfo.make_conninfo` thay cho f-string khi ghép biến `PG*`; test với password có khoảng trắng/dấu nháy tái hiện lỗi trước sửa.
2. `backend/app/main.py`: readiness yêu cầu migration 005; tránh báo healthy giả.
3. `frontend/src/admin.tsx`: dùng event `code` cho API path và chỉ gửi field được schema write chấp nhận; archive copy phản ánh soft archive.
4. `frontend/src/api.ts`: đọc đúng envelope lỗi `{error: {message}}` của backend.
5. `frontend/src/styles.css`: bỏ `min-width: 320px` gây horizontal overflow khi viewport 320 px có scrollbar.

## 8. Kiểm thử đã chạy và giới hạn

| Kiểm tra | Kết quả |
| --- | --- |
| Backend config, API contract/readiness, security unit tests | 9 passed |
| Frontend `npm --prefix frontend run build` | TypeScript + Vite build passed |
| 32 API GET routes trên database thật | Hoàn thành trong read-only; status chi tiết ở mục 4 |
| Browser responsive smoke | 16 tổ hợp route/viewport; không tràn ngang |
| PostgreSQL integration tests | Không chạy: suite ghi dữ liệu vào database test; không có test DB đã được xác nhận an toàn trong lượt audit này |
| Login/admin CRUD/audit log | Chưa xác minh vì thiếu migration 005 và credential; không gửi request ghi |
| ETL/evaluation/dbt build/Compose | Không chạy theo giới hạn an toàn; không có kết quả mới được suy diễn từ log cũ |
| Backup/restore, tải PDF từ web, browser accessibility | Chưa xác minh |

## 9. Trạng thái production theo thành phần

| Thành phần | Trạng thái | Vấn đề chính | Ưu tiên |
| --- | --- | --- | --- |
| PostgreSQL target và dữ liệu | **PARTIAL** | Database thật đọc được nhưng target khác Compose; role superuser; 31/34 bảng app/raw. | P0 |
| Migration/schema web | **BROKEN** | Migration 005 chưa áp dụng; thiếu 3 bảng và cột archive/override. | P0 |
| ETL pages/passages/logs | **PARTIAL** | Có 6 PDF/1.372 trang/2.564 passages; chưa đánh giá lại độ đúng toàn tập. | P1 |
| Verified historical content | **BROKEN for public release** | 0 event published+verified; figure/place/dynasty/timeline đều chưa verified. | P0 |
| Public API | **BROKEN** | 13 route 503 do schema mismatch; 3 catalog/list routes hoạt động. | P0 |
| Authentication/RBAC/admin | **UNVERIFIED / unavailable** | Thiếu admin tables, JWT secret ngắn, chưa có credential đăng nhập. | P0 |
| Frontend API integration | **PARTIAL** | Dùng API thật, build và responsive smoke pass; dữ liệu phụ thuộc API đang lỗi. | P1 |
| Map/geographic interactions | **MISSING** | Không tọa độ/region, polygon, province click hoặc đảo. | P1 |
| Source/page provenance | **PARTIAL** | Trang/citation map hợp lệ theo aggregate nhưng chưa verified; không có PDF download public. | P1 |
| Data quality/ETL monitoring UI | **UNVERIFIED** | Có endpoint/code và log data nhưng admin GET chưa qua auth. | P1 |
| Search/performance | **PARTIAL** | Query ILIKE, chưa có full-text/trigram index/benchmark. | P2 |
| dbt publish/coverage marts | **BROKEN** | 3/17 relation dự kiến thiếu; mart publish hiện chứa 23 events không còn eligible theo source và junction marts có rows stale. | P0 |
| Backup/restore/observability | **UNVERIFIED** | Chưa có bằng chứng restore rehearsal hoặc production alerting. | P1 |

## 10. Roadmap triển khai production

### P0 — Chặn rủi ro và khôi phục API

1. Thu hồi Gemini key đã lộ; tạo key mới qua provider/secret manager. Lập inventory service phụ thuộc DB trước khi rotate password; thay `superset` superuser bằng role ứng dụng least-privilege theo kế hoạch bảo trì.
2. Cấp `JWT_SECRET_KEY` đủ entropy/độ dài và cấu hình HTTPS/TLS trước login.
3. Chốt rõ database đích (`su_viet` hay volume Compose `suviet`); so khớp owner, backup và consumers. Không start Compose hoặc apply migration vào bất kỳ target nào trước khi owner duyệt.
4. Trên target đã được duyệt và có backup/rollback plan, áp dụng migration 005; sau đó xác nhận `/health/ready`, chạy public/admin contract trên bản sao/test DB và xác minh không có thay đổi dữ liệu lịch sử ngoài schema.
5. Cô lập việc tiêu thụ `dbt_marts.publish_*` cho tới khi kiểm tra freshness; trên DB clone, chạy lại model từ nguồn hiện tại và xác nhận tất cả output publish tương ứng bằng 0 khi không có source rows đủ điều kiện. Không xóa/refresh mart production trong bước audit.
6. Mở workflow review để có bản ghi event/source/page được con người xác minh. Chưa đưa nội dung hiện có lên public API/quiz khi verified count vẫn bằng 0.

### P1 — Hoàn thiện dữ liệu và vận hành

1. Duyệt/cải thiện bibliographic metadata, year/biography completeness và mọi citation; giải quyết 3 nhóm địa danh trùng bằng review, không merge tự động.
2. Chốt quyền sử dụng PDF/source; thiết kế trải nghiệm mở trang nguồn an toàn, có attribution và page mapping nhưng không phát tán toàn văn trái quyền.
3. Chọn nguồn GeoJSON có provenance/license, chuẩn hóa tọa độ/region; chỉ sau đó triển khai polygon/click province và kiểm tra địa danh biển đảo.
4. Chạy dbt build/test trong DB clone để xử lý chênh lệch 3 mart; quyết định API có đọc marts hay giữ `app` là serving contract.
5. Bổ sung integration/e2e tests cho login, RBAC, event versioning, figure/place override, audit log, reload preservation và restore trên database cô lập.

### P2 — Tăng độ bền và trải nghiệm

1. Bổ sung full-text/trigram search có benchmark tiếng Việt và chỉ lập chỉ mục dữ liệu được phép công khai.
2. Thêm rate limit login, CSP/HSTS/TLS, token storage review và browser accessibility tests.
3. Thiết lập backup/restore rehearsal, migration monitoring, ETL failure alert và dashboard có kiểm chứng.

### P3 — Mở rộng sau khi P0/P1 đạt

Chỉ sau khi corpus, rights, provenance, search và review ổn định mới xem xét Geo analytics, LLM/RAG, lesson/quiz, tài khoản người học hoặc cá nhân hóa. Các bảng thiết kế trong `CSDL.md` không được coi là đã triển khai.

## 11. Chưa thể xác minh

- Đăng nhập thật, phân quyền từng role, CRUD và audit log end-to-end.
- Mọi mutation/migration trên database đã cấu hình; không có thao tác ghi nào được thực hiện trong audit.
- Tính chính xác lịch sử/OCR của toàn bộ trang PDF; chỉ kiểm đếm lineage và trạng thái dữ liệu.
- Tải/mở PDF từ website, quyền tác giả/licensing từng nguồn.
- Map tương tác với dữ liệu địa giới thật; hiện thiếu tọa độ và geometry.
- Backup/restore, load/performance dưới tải, TLS/deployment proxy và accessibility.
- Gemini key đã được provider revoke/rotate hay chưa.

## 12. Root-cause follow-up: database target và marts

Read-only recheck xác nhận `.env` đang trỏ tới database `su_viet` trên PostgreSQL 17.10, role `superset`, cổng 5432; `DB_URL` và các biến `PG*` khớp nhau. Docker metadata xác nhận đây là container `superset-db-1` với volume `superset_db_home`. Đây không phải container/volume riêng `su-viet-etl-postgres-1` / `su-viet-etl_pgdata`, vốn đang dừng. Volume dự án không được khởi động, mount hoặc sửa; credentials ban đầu và nội dung của nó chưa xác minh.

Trong target đọc được: 31 bảng `app`/`raw`; migration ledger có `init.sql` và 001–004, chưa có 005; 779 event versions, 0 bản publishable; `dbt_marts.publish_events` có 23 dòng nhưng 0 dòng khớp event version publishable hiện tại. Root cause và ranh giới an toàn được ghi tại [DATABASE_CONNECTION_ROOT_CAUSE.md](DATABASE_CONNECTION_ROOT_CAUSE.md) và [DATA_INTEGRITY_ROOT_CAUSE.md](DATA_INTEGRITY_ROOT_CAUSE.md).

Đã sửa an toàn cấu hình ETL để tránh ghép connection string thủ công/default credentials, bỏ profile mặc định của dbt, từ chối ETL/dbt khi `DB_URL` và `PG*` khác target, và tách biến credentials Compose khỏi `PG*` của host. Kiểm tra mới: ETL config 3 passed; Stage 4 unit tests 8 passed; backend 9 passed/2 PostgreSQL integration skipped; dbt parse, Compose config và shell syntax pass. Toàn bộ ETL `unittest discover` chưa chạy xong trong môi trường này: test collection thiếu `cairo`, cần `libcairo2-dev`; cài đặt hệ thống bị từ chối quyền. Không có `TEST_DB_URL`/`WEB_TEST_DB_URL`, nên không thử integration test ghi DB. Không chạy Compose, ETL thực, dbt build, migration, evaluation hay API write. Không thể kết luận nội dung/cấu hình xác thực của volume Compose nếu chưa xác nhận credentials và có phương án backup/clone.

## 13. Follow-up: lỗi tải danh sách sự kiện (2026-12-28)

Đã tái hiện hai lỗi độc lập. Trước khi sửa, Vite không proxy `/api`, trả SPA HTML HTTP 200 khiến FE parse JSON lỗi. GET trực tiếp tới backend kết nối được database đã cấu hình nhưng SQL truy vấn `app.events.admin_archived_at` thất bại với PostgreSQL SQLSTATE `42703`; migration 005 chưa có trên target. Sau sửa, Vite proxy trên cổng kiểm thử riêng trả đúng JSON 503 schema/migration thay vì HTML. Không migrate vì database canonical và backup chưa được xác nhận.

Đã phân loại lỗi schema/connection/query riêng trong backend; thêm response model và regression tests cho empty page, populated page, filter/pagination/sort, undefined table/column, lỗi kết nối và unauthenticated Admin route. FE giờ phân biệt API/database/schema/permission, empty published data và kết quả tìm kiếm rỗng; có retry. Các dbt publish models loại trừ bản ghi archived và có equality tests cho event và relation marts. Các model/test dbt phụ thuộc migration 005 và chưa được chạy trên DB. Kiểm tra mới: toàn backend 16 passed, 5 integration skipped do không có `WEB_TEST_DB_URL`; frontend 5 passed và build pass; dbt parse pass. Browser error-state smoke test trên 4 viewport không tràn ngang.

Các báo cáo cụ thể:

- [EVENT_LIST_API_ROOT_CAUSE.md](EVENT_LIST_API_ROOT_CAUSE.md)
- [CANONICAL_DATABASE_ASSESSMENT.md](CANONICAL_DATABASE_ASSESSMENT.md)
- [EVENT_PUBLICATION_WORKFLOW_AUDIT.md](EVENT_PUBLICATION_WORKFLOW_AUDIT.md)
- [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md)

Kết quả hiện tại vẫn **BLOCKED / chưa production-ready**: canonical database chưa xác nhận; API trên target thật vẫn trả schema-mismatch 503; admin integration, migration và dbt tests chờ database test/canonical clone. Không có migration, ETL, dbt build, Compose startup, DB write, commit hoặc push trong follow-up này.

## 14. Follow-up: Event API 404 and acceptance (2026-12-28)

### Root cause and current request flow

Browser evidence for the later incident:

```text
GET http://127.0.0.1:5173/api/v1/events?page=1&page_size=4&sort=newest
404 {"detail":"Not Found"}
```

The frontend constructed the correct `/api/v1/events` URL. Vite forwarded it unchanged to `127.0.0.1:8000`, where `/openapi.json` identified an unrelated **Stock Web App** with no Sử Việt Event route. The request did not reach Sử Việt FastAPI or PostgreSQL; therefore this 404 was not caused by the publication filter, event data, or migration.

The checked-in Sử Việt backend registers public routes under `/api/v1`; `GET /api/v1/events` and `GET /api/v1/events/{code}` exist. The list accepts `page`, `page_size`, `q`, `year_from`, `year_to`, `place_id`, `figure_id`, and `sort`. The detail path uses `code`. Search returns that code as the event result ID.

`frontend/vite.config.ts` now defaults to the local Sử Việt backend at port 8011, keeps `VITE_API_PROXY_TARGET` as an override, and does not rewrite `/api/v1`. A proxy connection failure now returns JSON 503 `backend_unavailable`. Backend and frontend errors distinguish endpoint 404, resource 404, unavailable backend, unavailable database, and missing schema.

### Read-only end-to-end check

A temporary Sử Việt backend was bound only to `127.0.0.1:8011`, with PostgreSQL sessions forced read-only using `PGOPTIONS=-c default_transaction_read_only=on`. Browser and direct GETs reached Sử Việt FastAPI. Its OpenAPI document identified `Sử Việt API`, listed both Event routes and their response contracts, and showed all list query parameters.

The actual Event list returned:

```http
503 Service Unavailable
{"error":{"code":"database_schema_mismatch","status":503,"message":"Cơ sở dữ liệu thiếu cột hoặc bảng cần thiết; hãy kiểm tra migration."}}
```

Backend logs recorded SQLSTATE `42703`, `column e.admin_archived_at does not exist`. The public list query first executes a count built from `CURRENT_VERSIONS` and an active-event filter; that column is supplied by migration 005. Thus the routing 404 is fixed, but the live event list remains **BLOCKED** before rows are returned. After the temporary API stopped, Vite returned `503 backend_unavailable`; the browser showed a backend connectivity message, not a database error.

### Current acceptance classification

| Item | Result | Evidence / remaining condition |
| --- | --- | --- |
| Event request URL, method, prefix, Vite routing | **PASS** | Browser GET path is correct; default proxy no longer targets the unrelated service. |
| Sử Việt router registration and Event OpenAPI contract | **PASS** | Live OpenAPI exposed list/detail routes, query parameters, and typed detail schema. |
| PostgreSQL → API → browser with actual event rows | **BLOCKED** | API reached the `.env` database but SQL failed on the missing migration-005 archive column. No live `200` event-list response. |
| Empty-list response and frontend empty state | **PASS (unit only)** | Mocked repository tests verify `200` page shape and React empty state; not live-tested against current DB. |
| Database schema migration | **BLOCKED / NOT RUN** | Canonical target and a verified restore plan remain unconfirmed. |
| Canonical database / project Docker volume | **BLOCKED** | `.env` target remains `su_viet` on Superset PostgreSQL; `su-viet-etl_pgdata` was not inspected or mounted. |
| Publication selection and stale-version exclusion | **PARTIAL** | Source and unit assertions use latest published, verified, conflict-free version; PostgreSQL integration is skipped. Existing read-only inventory has 0 publishable versions. |
| Admin login, CRUD, verification, publication, audit log | **NOT TESTED / BLOCKED** | No `WEB_TEST_DB_URL`; no Admin account created and no write request sent. |
| Responsive event error/empty states | **PASS (smoke)** | Browser widths 320, 375, 768, 1280 px showed no horizontal overflow; schema/backend failures rendered distinctly. |
| Data safety | **PASS for this work** | No DB writes, migration, ETL, dbt build, Compose startup, volume access, commit, or push. |

### Latest validation and remaining work

- Backend: **19 passed, 5 skipped**; skips require unset `WEB_TEST_DB_URL`.
- Frontend: **7 passed**; TypeScript check and Vite production build passed.
- Read-only live API/browser: routed to correct backend; confirmed schema 503 and later backend-unavailable 503.
- Current configured database and canonical status: see [CANONICAL_DATABASE_ASSESSMENT.md](CANONICAL_DATABASE_ASSESSMENT.md). The temporary API process was stopped after testing.
- Admin bootstrap request was not executed. The database target is not confirmed canonical, no isolated test database exists, and README/Git must not contain a password. Bootstrap only on an approved isolated/production target under an authorized process; store credentials in a secret manager.
- Do not apply migration 005 until the owner confirms the canonical DB and approves a tested backup/restore and rollback plan. Do not run Admin integration, ETL, or dbt publication tests against production.

Detailed request/response and code references are in [EVENT_API_404_ROOT_CAUSE.md](EVENT_API_404_ROOT_CAUSE.md). The earlier SPA HTML/proxy incident remains documented separately in [EVENT_LIST_API_ROOT_CAUSE.md](EVENT_LIST_API_ROOT_CAUSE.md).

