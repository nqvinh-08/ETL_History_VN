# Thay đổi database đang chờ phê duyệt

**Chưa thực thi trên database chính `su_viet`/5432.** Trong lần tiếp tục này, không đọc `.env` hoặc kết nối tới live. Migration 001–010 đã được chạy từ đầu và replay trên PostgreSQL 17 disposable (database tên `su_viet`, host loopback port `55439`, `tmpfs`, không có volume); chi tiết kiểm chứng bên dưới. Trạng thái chỉ-đọc live gần nhất được ghi trước đây: PostgreSQL 17.10, ledger init + 001–004, migration 005–010 chưa áp dụng và readiness `database_schema_mismatch`; phải precheck lại sau khi được duyệt vì trạng thái có thể đã đổi.

## Migration source đang chờ

| Thứ tự | File | Tác động chính |
|---|---|---|
| 005 | `sql/migrations/005_web_admin_security.sql` | Cột archive/override; bảng Admin, refresh token, audit |
| 006 | `sql/migrations/006_quiz_system.sql` | Schema Quiz đã tồn tại trong source; ngoài phạm vi nghiệm thu hiện tại |
| 007 | `sql/migrations/007_etl_citation_provenance.sql` | Provenance/trích dẫn ETL |
| 008 | `sql/migrations/008_content_workflow_states.sql` | Trạng thái và metadata workflow draft |
| 009 | `sql/migrations/009_content_workflow_history.sql` | Người submit và lịch sử transition |
| 010 | `sql/migrations/010_admin_user_email.sql` | Email tùy chọn và unique index không phân biệt hoa thường |

`python -m app.cli migrate` dùng `DatabaseClient.ensure_schema()`: áp dụng `init.sql` và toàn bộ migration chưa có trong ledger theo thứ tự tên, không hỗ trợ lựa chọn riêng. Migration 005–010 có thể chạy cùng lần; migration 006 Quiz sẽ được áp dụng nếu thiếu, nhưng không cần mở rộng chức năng Quiz. Các migration không được sửa sau khi đã ghi checksum; sửa schema tiếp theo bằng migration mới.

## Kiểm chứng trên PostgreSQL cô lập

| Kiểm tra | Kết quả |
|---|---|
| Khởi tạo `su_viet` trống rồi `app.cli migrate --confirm-database su_viet` | PASS; chạy init + 001–010 |
| Chạy lại CLI migration | PASS; ledger vẫn 11 dòng, không thêm bản ghi migration trùng |
| Catalog schema `app` | 58 FK, 24 CHECK, 20 UNIQUE, 76 index |
| Backend integration sau migrate | 12 passed; 4 Quiz tests deselected |
| Live DB / port 5432 | Không kết nối, không đọc hoặc ghi |
| Rollback/down migration | Không có script downgrade được xác nhận |

Container thử nghiệm dùng PostgreSQL 17, port host `127.0.0.1:55439`, storage `tmpfs`, không mount Docker volume; container được dừng/xóa sau kiểm tra. Migration 006 được áp dụng trong test chuỗi vì là phần migration 001–010; điều đó không phải nghiệm thu Quiz.

## Runbook duyệt live — chỉ tài liệu, chưa chạy

Chỉ DBA/operator được thực hiện sau khi xác nhận hostname, database, thời gian bảo trì, người chịu trách nhiệm restore và nguồn backup. Không lấy URL từ `.env` trong hướng dẫn này; cấu hình các biến dưới đây trong shell quản trị an toàn, không echo/ghi log:

- `LIVE_DATABASE_URL`
- `LIVE_DATABASE_NAME` (phải xác nhận chính xác là `su_viet`)
- `BACKUP_FILE` (đường dẫn tuyệt đối, filesystem bảo vệ, đủ dung lượng)
- `RECOVERY_TARGET_URL` (chỉ khi có recovery target được DBA phê duyệt)
- `JWT_SECRET_KEY`, `CORS_ORIGINS`, `ADMIN_BOOTSTRAP_PASSWORD` (chỉ cấu hình qua secret manager khi được duyệt; không ghi giá trị vào tài liệu)

### 1. Backup và kiểm chứng file

Xác nhận công cụ `pg_dump`/`pg_restore` thuộc PostgreSQL tương thích, backup filesystem có dung lượng và quyền truy cập hạn chế:

```bash
umask 077
pg_dump --format=custom --no-owner --no-acl \
  --dbname="$LIVE_DATABASE_URL" --file="$BACKUP_FILE"
test -s "$BACKUP_FILE"
pg_restore --list "$BACKUP_FILE" >/dev/null
sha256sum "$BACKUP_FILE"
```

`pg_restore --list` xác nhận archive đọc được, không thay thế một lần restore diễn tập. Trước khi production thay đổi, owner phải duyệt cách diễn tập restore trên target phục hồi có sẵn; không tạo/xóa database tùy tiện. Nếu thiếu `pg_dump`/`pg_restore`, dừng và yêu cầu DBA cung cấp binary/backup service; không tự cài package hệ thống.

### 2. Precheck chỉ-đọc trên target

```bash
PGOPTIONS='-c default_transaction_read_only=on' \
  psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select current_database(), current_setting('transaction_read_only'), version();"

PGOPTIONS='-c default_transaction_read_only=on' \
  psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select migration_name, checksum, applied_at from raw.schema_migrations order by migration_name;"
```

Xác nhận database trả về đúng `$LIVE_DATABASE_NAME`, transaction là `on`, bản backup hoàn tất và checksums 001–004 phù hợp với source. Nếu ledger hoặc checksum khác, dừng; không ép áp dụng.

### 3. Apply và hậu kiểm

Chạy tại repository root, với đúng Python dependencies, `PYTHONPATH` và `LIVE_DATABASE_URL` được cấu hình vào `DB_URL` trong môi trường tiến trình. Lệnh không chạy trong tài liệu này:

```bash
PYTHONPATH=backend python3 -m app.cli migrate \
  --confirm-database "$LIVE_DATABASE_NAME"
```

CLI áp dụng init và toàn bộ migration chờ theo thứ tự 005, 006, 007, 008, 009, 010. Sau khi hoàn tất, kiểm tra ledger, cột, bảng, index/constraint và bảo toàn số dòng:

```bash
psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select migration_name, checksum, applied_at from raw.schema_migrations order by migration_name;"

psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select table_name from information_schema.tables where table_schema='app' and table_name in ('admin_users','admin_refresh_tokens','admin_audit_logs','content_drafts','content_draft_workflow_history') order by table_name;"

psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select table_name, column_name from information_schema.columns where table_schema='app' and ((table_name='admin_users' and column_name='email') or (table_name='content_drafts' and column_name in ('workflow_state','submitted_by'))) order by table_name,column_name;"

psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select schemaname, tablename, indexname from pg_indexes where schemaname='app' and indexname in ('idx_admin_users_email_lower','idx_content_draft_workflow_history_draft') order by indexname;"

psql -X -v ON_ERROR_STOP=1 "$LIVE_DATABASE_URL" -c \
  "select 'events' as table_name,count(*) from app.events union all select 'figures',count(*) from app.figures union all select 'places',count(*) from app.places union all select 'content_drafts',count(*) from app.content_drafts;"

curl --fail --silent --show-error http://127.0.0.1:8000/health/ready
```

So sánh counts với snapshot pre-migration đã ghi lại read-only. Kiểm tra constraint `content_drafts_workflow_state_check`, unique index email và FK trong `pg_constraint`; kiểm tra endpoint readiness chỉ sau khi API được cấu hình đúng schema. Bất kỳ count, checksum, constraint hoặc health mismatch nào đều phải dừng và điều tra.

### 4. Rollback/khôi phục nếu lỗi

Không có down migration đã được xác nhận. **Không chạy DROP, không sửa/xóa migration ledger, không chạy `pg_restore --clean` trên production.** Nếu migration lỗi:

1. Dừng rollout và mọi writer/ETL; không tiếp tục bootstrap Admin.
2. Giữ nguyên database để chẩn đoán; thu log, tên migration lỗi và checksum; đánh giá migration transaction đã commit hay chưa.
3. Nếu chưa commit, xác nhận trạng thái ledger/schema bằng truy vấn chỉ-đọc. Không sửa tay ledger.
4. Ưu tiên sửa tiến về phía trước bằng migration mới sau review.
5. Nếu DBA quyết định khôi phục, chỉ restore backup đã kiểm chứng theo quy trình point-in-time/maintenance đã duyệt; thử khôi phục trước trên `RECOVERY_TARGET_URL` được phép. Không ghi đè database live tự động vì có thể mất dữ liệu phát sinh sau thời điểm backup.

Nếu không có recovery target hoặc quy trình được duyệt, khôi phục là **BLOCKED**; giữ nguyên dữ liệu và chuyển DBA xử lý.

### 5. Sau migration và secrets

Chỉ sau hậu kiểm pass, operator mới phê duyệt riêng việc bootstrap. Cấu hình `JWT_SECRET_KEY`, `CORS_ORIGINS`, `ADMIN_BOOTSTRAP_PASSWORD` qua secret manager/triển khai an toàn; không ghi giá trị vào shell history, tài liệu, log hoặc Git. CLI `seed-admin` giữ nguyên password nếu tài khoản Admin đã tồn tại. Xoay khóa/token và kiểm tra account/RBAC là một bước vận hành riêng, không suy ra từ migration thành công.
