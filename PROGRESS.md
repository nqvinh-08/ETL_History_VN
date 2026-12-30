# Tiến độ dự án

Cập nhật 2026-12-29. Chỉ ghi nhận kiểm tra có bằng chứng; test dùng dữ liệu fixture không được xem là xác nhận dữ liệu lịch sử.

## Đã xác minh

| Hạng mục | Kết quả |
|---|---|
| Backend unit, không gồm PostgreSQL integration/Quiz | PASS — 93 passed |
| Migration init + 001–010 | PASS trên PostgreSQL 17 cô lập; database `su_viet`, loopback port 55439, tmpfs; CLI replay giữ ledger 11 dòng |
| Schema catalog | PASS — 58 FK, 24 CHECK, 20 UNIQUE, 76 index trong `app` |
| PostgreSQL API/Auth/RBAC/workflow/ETL integration | PASS — 12 passed; 4 Quiz tests deselected |
| ETL PDF/provenance/idempotency | PASS — PDF trong repository được nạp vào test DB; lần chạy lại skip file không đổi; nội dung vẫn draft/needs_review |
| Frontend | PASS — 9 tests, ESLint, TypeScript/Vite Docker build |
| Backend/frontend Docker runtime | PARTIAL PASS — image build, readiness, frontend HTTP, API proxy hoạt động trên test network |
| Browser | PARTIAL PASS — homepage, admin login/dashboard/logout, map, year control và Timeline route |
| Pycairo | PASS — 1.29.2 / Cairo 1.18.4, PDFSurface tạo trong backend image |
| Database chính | NOT TOUCHED — không đọc `.env`, không kết nối/ghi `su_viet` trên cổng 5432 |

Integration test chạy với các biến xác nhận writable disposable DB, `DB_URL` và `WEB_TEST_DB_URL` cùng trỏ tới `127.0.0.1:55439`. Container test không mount Docker volume và đã được dọn. Migration 006 chạy trong chuỗi để kiểm tra migration, nhưng không chạy Quiz tests.

Trong browser, phát hiện/sửa hai lỗi runtime: CSP chặn Google Fonts đã khai báo trong `index.html`; `/api/v1/map/markers` không có year gây PostgreSQL SQLSTATE 42P18. Build/runtime và endpoint đã kiểm tra lại sau sửa.

## Thay đổi lần này

- `backend/app/api/admin.py`: lưu `source_quote` đã được validate khi cập nhật event-source relations.
- `backend/app/api/public.py`: cast tham số năm nullable trong map query để truy vấn không filter hoạt động.
- `backend/tests/test_postgres_integration.py`: bổ sung user lifecycle, password hash/reset/session revocation/audit, figure/place source/relations, draft privacy và map no-year integration.
- `frontend/nginx.conf`: CSP cho phép Google Fonts được frontend sử dụng.
- Cập nhật README và các báo cáo hoàn thành/blocker/database theo kết quả test mới.

## Còn chờ / chưa nghiệm thu

- Migration 005–010 trên database chính; yêu cầu DBA/owner xác nhận trạng thái, backup/restore có thể khôi phục, và phê duyệt vận hành.
- Dữ liệu lịch sử có nguồn và biên tập xác nhận; Hoàng Sa/Trường Sa chưa được chứng minh có tọa độ/trích dẫn đã xác minh. Hiện không có event published/verified.
- E2E toàn bộ CRUD/browser và map với dữ liệu địa lý có nguồn; hiện chỉ kiểm tra một phần UI/runtime và API integration.
- Compose deployment với cấu hình operator, restart/failover, TLS, monitoring, production secrets và backup restore.
- Cairo host binding; Docker runtime pass nhưng host Python 3.12 chưa được xác minh.
- Không nghiệm thu Quiz; giữ nguyên source/schema/dữ liệu.

Chi tiết: [docs/REMAINING_BLOCKERS.md](docs/REMAINING_BLOCKERS.md), [docs/PENDING_DB_CHANGES.md](docs/PENDING_DB_CHANGES.md), [docs/FINAL_PROJECT_COMPLETION_REPORT.md](docs/FINAL_PROJECT_COMPLETION_REPORT.md).
