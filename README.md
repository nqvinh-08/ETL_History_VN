# Hệ thống ETL Tri thức Lịch sử Việt Nam (Historical Knowledge Database)

Hệ thống tự động tiếp nhận nhiều tài liệu PDF từ `data/pdf/`, trích xuất văn bản và bảng biểu, phân tích thực thể lịch sử tiếng Việt (**Nhân vật, Sự kiện, Diễn biến theo mốc, Triều đại, Địa danh**), kiểm tra chất lượng & phát hiện mâu thuẫn giữa các tài liệu, và nạp vào PostgreSQL theo cấu trúc [CSDL.md](CSDL.md).

**Không phụ thuộc CSV hay dbt Seeds:** Khi thêm PDF mới, chỉ cần chép vào `data/pdf/` và chạy lại ETL.

---

## 1. Cài đặt môi trường & Dependencies

- **Yêu cầu hệ thống:** Python 3.10+, Poppler (`pdftotext`, `pdfinfo`), PostgreSQL 16 (hoặc Docker Compose).
- **Cài đặt thư viện Python:**
  ```bash
  pip install -r requirements.txt
  ```
- **Cấu hình PostgreSQL trong `.env`:**
  ```env
  PGHOST=localhost
  PGPORT=5432
  PGDATABASE=su_viet
  PGUSER=superset
  PGPASSWORD=superset
  DB_URL="host=localhost port=5432 user=superset password=superset dbname=su_viet"
  ```

---

## 2. Cách thêm PDF mới và chạy ETL

1. Chép các file `.pdf` vào thư mục `data/pdf/`:
   ```bash
   mkdir -p data/pdf
   cp /duong/dan/*.pdf data/pdf/
   ```
2. Chạy ETL:
   ```bash
   ./run_pipeline.sh
   ```
   Hoặc chạy trực tiếp bằng Python CLI:
   ```bash
   python3 -m etl.cli --pdf-dir data/pdf
   ```
   - Các file có SHA-256 checksum không đổi sẽ tự động được bỏ qua (`skipped_unchanged`).
   - File mới hoặc file cập nhật sẽ được tự động trích xuất, kiểm tra chất lượng và nạp idempotent (không tạo trùng).

### Chạy lại tài liệu thất bại hoặc ép chạy lại
- Chạy lại riêng các file bị lỗi ở lần trước:
  ```bash
  python3 -m etl.cli --retry-failed
  ```
- Ép xử lý lại toàn bộ file (kể cả file không đổi checksum):
  ```bash
  python3 -m etl.cli --pdf-dir data/pdf --force
  ```

---

## 3. Kiểm tra trạng thái pipeline & dữ liệu trong PostgreSQL

- **Xem log file:** kiểm tra thư mục `logs/etl_*.log`.
- **Kiểm tra trạng thái từng lần chạy & từng file PDF:**
  ```sql
  select id, started_at, status, total_files, processed_files, skipped_files, failed_files
  from raw.etl_runs order by id desc;

  select file_name, status, pages_extracted, error_stage, error_message
  from raw.etl_file_logs order by id desc;
  ```
- **Kiểm tra dữ liệu tri thức đã trích xuất trong `app`:**
  - `app.figures` & `app.figure_sources`: Hồ sơ nhân vật + nguồn trích dẫn.
  - `app.dynasties` & `app.dynasty_sources`: Triều đại + nguồn.
  - `app.places`, `app.place_names`, `app.place_sources`: Địa danh & tên cũ/mới.
  - `app.events`, `app.event_versions`, `app.event_timelines`: Sự kiện, trường phân tích sâu và diễn biến theo mốc.
- **Kiểm tra & xử lý dữ liệu mâu thuẫn / cần xác minh:**
  ```sql
  select entity_type, entity_key, field_name, existing_value, incoming_value, note, status
  from app.extraction_conflicts
  where status = 'needs_review';
  ```
  Các bản ghi có `verification_status = 'verified'` hoặc `status != 'draft'` sẽ không bị ETL ghi đè khi chạy lại.
