# Blockers còn lại

Cập nhật 2026-12-29. Phân biệt source, integration test, E2E và live deployment; không suy rộng từ một module sang nghiệm thu toàn hệ thống.

## Đã xác minh trong lần làm việc này

| Nhóm | Trạng thái | Bằng chứng |
|---|---|---|
| Backend unit | PASS | 93 passed; integration và Quiz suites không nằm trong lệnh |
| Migration 001–010 | PASS trên test DB | PostgreSQL 17 disposable, `su_viet`, loopback `55439`, `tmpfs`; migration từ DB rỗng và CLI replay; 11 ledger entries |
| Schema test | PASS | 58 FK, 24 CHECK, 20 UNIQUE, 76 index trong schema `app`; 12 periods |
| Backend/Auth/RBAC/workflow/API | PASS trong phạm vi integration | 12 passed; 4 Quiz tests deselected; user lifecycle/password hash/session revocation/audit, event publication/draft isolation, figure/place citations/relations |
| ETL | PASS smoke integration | PDF repository chạy qua ETL tới PostgreSQL test; lần thứ hai skip file không đổi; provenance/hash checks pass |
| Frontend | PASS source/build | 9 unit tests, TypeScript/Vite Docker build, ESLint |
| Docker runtime | PARTIAL PASS | Backend `/health/ready`, frontend HTTP 200 và API proxy pass trên test network; Compose chưa chạy |
| Browser | PARTIAL PASS | Homepage, login/admin dashboard/logout, map, year control và Timeline route; catalog hiện không có bản ghi lịch sử đã publish |
| Cairo | PASS smoke | Pycairo 1.29.2 / Cairo 1.18.4; PDFSurface tạo được trong backend image |
| Live database | NOT TOUCHED | Không đọc `.env`, không kết nối/ghi PostgreSQL chính cổng 5432, không migration/seed/ETL live |

## Blocked / chưa nghiệm thu

1. **Migration và schema live:** migration 001–010 đã được xác minh trên test container, không trên database chính. Trạng thái live gần nhất được ghi trước đó là init + 001–004 và readiness mismatch; chưa kiểm tra lại trong lần này. Cần DBA/owner xác nhận trạng thái hiện tại, backup/restore, thời gian bảo trì và phê duyệt. CLI áp dụng mọi migration còn thiếu, kể cả 006 Quiz; không hỗ trợ chọn migration.
2. **Dữ liệu lịch sử/GIS:** test DB có 12 periods; ETL tạo nội dung cần biên tập (`draft/needs_review`), không có event published/verified. Chưa có bằng chứng đủ nguồn/tọa độ cho Hoàng Sa, Trường Sa, ranh giới lịch sử hoặc đầy đủ dữ liệu theo từng giai đoạn. Không tự bịa dữ liệu.
3. **ETL chất lượng nội dung:** PDF→PostgreSQL, rerun skip và citation/hash checks đã pass trong test; chưa có xác nhận chuyên gia về độ chính xác/trích dẫn và chưa thể xuất bản dữ liệu từ lần test.
4. **Frontend/Map E2E:** đã sửa CSP chặn Google Fonts và API `/map/markers` không truyền năm (SQLSTATE 42P18); route, API, year control đã chạy. Chưa nghiệm thu quy trình toàn diện trên tập dữ liệu lịch sử có nguồn, và Map không có marker đã xác minh để kiểm tra tọa độ/thời kỳ.
5. **Quản lý tài khoản:** `seed-admin` tạo role `admin`, còn `/admin/users` chỉ cho `super_admin`. Với DB mới, phải tạo user đầu tiên bằng `create-admin` (được gán `super_admin`) trước khi seed `admin`; database đã có user nhưng thiếu super_admin cần quy trình owner/DBA được duyệt. README đã ghi rõ thứ tự; chưa kiểm tra user-management UI bằng browser.
6. **Docker/production:** images build và test runtime pass; chưa chạy Compose với cấu hình operator, restart/failover/backup restore, TLS/monitoring hoặc production secrets. Không đánh dấu production-ready.
7. **Host Cairo:** host Python 3.12 chưa được xác nhận có Pycairo; runtime Docker đã pass. ETL production không phụ thuộc Cairo; Cairo được dùng để tạo fixture PDF trong test.

## Ghi chú về hồ sơ cũ

Kết quả hiện tại được ghi rõ với target `127.0.0.1:55439` trong test container; không dùng số liệu cũ không nhất quán. Bốn test Quiz được deselect theo phạm vi yêu cầu; migration 006 vẫn được chạy khi kiểm tra toàn chuỗi migration. Không xóa schema/dữ liệu Quiz.

## Quyết định cần owner

1. Phê duyệt backup/restore test và kế hoạch áp dụng migration 005–010 cho database live.
2. Xác nhận PostgreSQL test cô lập được phép dùng cho integration và ETL load.
3. Cung cấp tập dữ liệu lịch sử/GIS có nguồn, quyền sử dụng và tọa độ đã xác minh cho giai đoạn/đảo còn thiếu.
4. Phê duyệt secret production, network/TLS và bootstrap account theo runbook.
