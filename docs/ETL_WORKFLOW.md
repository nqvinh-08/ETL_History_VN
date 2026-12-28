# Tài liệu Kiến trúc & Quy trình ETL Tri thức Lịch sử Việt Nam

Tài liệu này mô tả chi tiết luồng hoạt động (workflow), logic xử lý dữ liệu ở từng giai đoạn (**Discover → Extract → Transform & IE → Validate → Load → Audit**), các sơ đồ trực quan và cách truy vấn dữ liệu sau khi nạp vào CSDL.

---

## 1. Sơ đồ Workflow tổng thể

```mermaid
flowchart TD
    Start(["Bắt đầu: run_pipeline.sh / etl.cli"]) --> Discover["1. Discover<br/>Quét data/pdf/**/*.pdf<br/>hoặc danh sách --retry-failed"]
    Discover --> CheckHash{"2. Kiểm tra SHA-256<br/>trong raw.pdf_documents"}
    CheckHash -->|"Không đổi & không --force"| Skip["Bỏ qua (skipped_unchanged)"]
    CheckHash -->|"File mới / đổi / --force"| Extract["3. Extract (Đọc & Bóc tách)<br/>Poppler/OCR → Adapter → Chunking"]
    Extract -->|"Lỗi đọc PDF"| Fail["Ghi nhận failed &<br/>tăng retry_count"]
    Extract --> Transform["4. Transform & IE<br/>Trích xuất Nhân vật, Triều đại,<br/>Địa danh, Sự kiện & Timelines"]
    Transform --> Validate["5. Validate & Grounding<br/>Kiểm tra năm, mã sự kiện,<br/>đối chiếu nguyên văn trang nguồn"]
    Validate --> Load["6. Load (1 Transaction / PDF)<br/>UPSERT vào raw.* và app.*<br/>Kiểm tra mâu thuẫn đa tài liệu"]
    Load --> Audit["7. Audit Log<br/>Ghi raw.etl_file_logs &<br/>cập nhật raw.etl_runs"]
    Skip --> Audit
    Fail --> Audit
```

---

## 2. Chi tiết từng giai đoạn xử lý

### 2.1. Discover & Kiểm soát Idempotency (`etl/pipeline.py`, `etl/cli.py`)
- **Đầu vào**: Quét đệ quy toàn bộ file `*.pdf` trong `data/pdf/` (hoặc 1 file qua `--file`), không phụ thuộc file CSV hay dbt seeds.
- **Chống chạy lại dư thừa**: Tính mã băm `SHA-256` theo từng block `64KB` (`compute_sha256`). Nếu `file_hash` đã tồn tại trong `raw.pdf_documents` với `status = 'completed'` và không truyền `--force`, pipeline đánh dấu `skipped_unchanged` và bỏ qua.
- **Cô lập lỗi & Retry**: Mỗi file chạy trong một khối `try ... except ... finally` độc lập. Nếu 1 file lỗi (ví dụ file 0 bytes hoặc PDF scan không có text/OCR), lỗi được ghi vào `raw.pdf_documents` (`status = 'failed'`, tăng `retry_count`) và các file khác vẫn tiếp tục chạy. Lần sau có thể chạy `python3 -m etl.cli --retry-failed` để xử lý lại riêng các file lỗi.

---

### 2.2. Extract — Đọc & Bóc tách theo Chunk (`etl/extract/`)

Giai đoạn Extract thực hiện qua 3 bước liên tiếp trong `extract_pdf_document()` ([etl/extract/__init__.py](file:///home/vinh/Downloads/su-viet-etl/etl/extract/__init__.py)):

```mermaid
flowchart TD
    PDF["File PDF đầu vào"] --> Meta["pdfinfo: đọc metadata<br/>(Pages, Title, Author, Producer, Year)"]
    PDF --> Text["pdftotext -layout -enc UTF-8<br/>(Chuẩn hóa Unicode NFC, tách theo \\f)"]
    Text -->|"Rỗng / file scan"| OCR["Fallback OCR:<br/>pdftoppm -png + tesseract vie+eng"]
    Text --> SelectAdapter["AdapterRegistry.select_adapter()"]
    OCR --> SelectAdapter
    SelectAdapter -->|"Tỉ lệ dòng >= 2 cột >= 45%"| Tabular["TabularTimelineAdapter<br/>(Niên biểu / Bảng cột)"]
    SelectAdapter -->|"Mặc định văn xuôi"| Generic["GenericHistoryBookAdapter<br/>(Sách lịch sử + bảng biểu)"]
    Tabular --> Pages["List[ExtractedPage]<br/>(body, footnotes, tables, printed_page)"]
    Generic --> Pages
    Pages --> Chunker["build_document_chunks()<br/>(etl/extract/chunker.py)"]
    Chunker --> Chunks["List[ExtractedChunk]<br/>Theo Chương / Đời vua<br/>1.500–2.500 từ + 200 từ overlap<br/>+ ChunkPageSpan ánh xạ trang"]
```

#### Logic bóc tách trang (`etl/extract/adapters.py`)
1. **Loại bỏ tiêu đề/chân trang lặp** (`_detect_running_headers`): Tự động phát hiện các dòng đầu/cuối lặp lại trên $\ge 30\%$ số trang (tối thiểu 3 trang) để loại bỏ nhiễu.
2. **Tách số trang in** (`_extract_printed_page`): Tách số trang ở đầu/cuối trang làm `printed_page` (giữ `file_page` là chỉ số trang vật lý trong PDF).
3. **Tách chú thích cuối trang** (`_split_footnotes`): Tách phần footnote (`[1]`, `1. Sđd...`, đường kẻ `-----`) khỏi `body`.
4. **Phát hiện bảng biểu** (`detect_tables_in_lines`): Nhận diện các khối nhiều dòng có từ 2 cột trở lên (ngăn cách bởi $\ge 2$ khoảng trắng, tab hoặc `|`) thành `ExtractedTable`.

#### Logic chia Chunk ngữ nghĩa (`etl/extract/chunker.py`)
1. **Phân đoạn theo Chương / Đời vua**:
   - Quét từng dòng gốc trong `page.raw_text` để nhận diện tiêu đề Chương/Phần/Mục (`CHAPTER_HEADING_RE`: `CHƯƠNG I...`, `PHẦN II...`, `I. ...`, `1. ...`) và tiêu đề Đời vua/Triều đại (`REIGN_HEADING_RE`: `Đời vua ...`, `Triều vua ...`, `Vua ...`, `Nhà Lý...`).
   - Nếu một trang có nhiều tiêu đề (ví dụ nhiều đời vua trên cùng 1 trang), `_split_page_by_headings()` tách `page.body` đúng tại vị trí từng tiêu đề để không làm trộn ngữ cảnh.
2. **Giới hạn kích thước `1.500–2.500` từ + Overlap `200` từ**:
   - Cấu hình mặc định trong `ETLConfig` ([etl/config.py](file:///home/vinh/Downloads/su-viet-etl/etl/config.py)): `chunk_min_words=1500`, `chunk_max_words=2500`, `chunk_overlap_words=200`.
   - Trong mỗi section (chương/đời vua), văn bản được tách theo ranh giới câu (`SENTENCE_SPLIT_RE`) và gom vào chunk hiện tại cho tới ngưỡng mục tiêu (~2.000 từ) và không vượt quá `2.500` từ (trừ trường hợp câu đơn lẻ dài bất thường).
   - Khi cắt sang chunk tiếp theo trong cùng section, các câu cuối của chunk trước (tổng độ dài xấp xỉ `200` từ) được giữ lại làm phần đầu (overlap) cho chunk sau để bảo toàn ngữ cảnh sự kiện ở vùng ranh giới.
3. **Ánh xạ vị trí về trang PDF gốc (`ChunkPageSpan`)**:
   - Mỗi câu trong `chunk.text` được lưu khoảng `[start_char, end_char)` gắn với `(file_page, printed_page)`. Nhờ vậy, bước Transform luôn truy ngược chính xác trang nguồn qua `chunk.locate_page(char_offset)` dù chunk trải dài qua nhiều trang.

---

### 2.3. Transform & Information Extraction (`etl/transform/`)

Hàm `transform_document(doc)` ([etl/transform/classifier.py](file:///home/vinh/Downloads/su-viet-etl/etl/transform/classifier.py)) xử lý dữ liệu từ hai nguồn:
1. **Từ bảng biểu (`page.tables`)**: Mỗi dòng bảng có mốc thời gian hợp lệ được chuyển thành `TransformedEvent` kèm `ExtractedTimelineStage` đầu tiên.
2. **Từ văn bản xuôi theo từng `ExtractedChunk`** (fallback về `doc.pages` nếu `doc.chunks` rỗng):
   - Tách câu (`split_sentences`) và xác định `(file_page, printed_page)` qua `chunk.locate_page()`.
   - **Trích xuất thực thể mọi câu** (kể cả câu không có năm để làm giàu tiểu sử):
     - **Nhân vật (`ExtractedFigure`)**: Chức danh + tên riêng (`FIGURE_TITLE_RE`), hành động lịch sử (`FIGURE_ACTION_RE`), tên húy, tên hiệu, bí danh, năm sinh–năm mất, quê quán, triều đại.
     - **Triều đại (`ExtractedDynasty`)**: Tên nhà/triều đại (`DYNASTY_RE`), niên đại, kinh đô (`CAPITAL_RE`), người sáng lập, bối cảnh thành lập/sụp đổ.
     - **Địa danh (`ExtractedPlace`)**: Địa danh (`PLACE_LOC_RE`) và quan hệ đổi tên cũ/mới (`PLACE_RENAME_RE`: `đổi tên thành`, `trước gọi là`, `nay là`).
   - **Trích xuất Sự kiện (`TransformedEvent`)**:
     - Câu có mốc thời gian (`parse_historical_dates`) và từ khóa sự kiện (`EVENT_HINT_RE`) được gom với các câu diễn biến liền kề cho tới mốc năm mới hoặc ranh giới chunk; không còn giới hạn cố định 4 câu/2.000 ký tự. Những câu không có năm vẫn có thể được đưa vào bản nháp LLM nếu được chọn làm bằng chứng.
     - Phân loại 14 loại sự kiện (`classify_event_type`), trích xuất 9 trường phân tích sâu (`context`, `root_cause`, `direct_cause`, `objectives`, `forces`, `direct_result`, `long_term_impact`, `historical_significance`, `historical_lessons`) và tạo danh sách diễn biến theo thứ tự (`build_timeline_stages`).
   - **Khử trùng & Gộp (`_merge_event`)**:
     - Sinh mã ổn định `event_code = EV_<BC|AD><year>_<SHA1_8>` từ `(start_year, normalized_title)`.
     - Nếu cùng `event_code` xuất hiện lại (do vùng overlap giữa các chunk hoặc nhắc lại ở nhiều trang/bảng), `_merge_event` gộp tập nhân vật/địa danh/triều đại, bổ sung trích dẫn nguồn mới, giữ phần nội dung đầy đủ hơn và khử trùng `timelines` theo `(raw_excerpt, file_page)`.

---

### 2.4. Validate & Grounding (`etl/validate/validator.py`)

`validate_bundle(bundle)` kiểm tra trước khi nạp vào CSDL:
- **Tính hợp lệ niên đại**:
  - Nhân vật có `birth_year > death_year` → ghi warning và xóa cặp năm không hợp lệ.
  - Sự kiện có `start_year > end_year` → ghi warning và xóa `end_year`.
- **Tính đầy đủ & không trùng mã**: Bỏ qua sự kiện thiếu `title` hoặc thiếu `citations`, hoặc trùng `event_code` trong cùng bundle.
- **Đối chiếu căn cứ nguồn (Grounding check)**: Đối chiếu đoạn trích `summary` / `title` của sự kiện với nội dung gốc của `file_page` tương ứng trong `bundle.document.pages`; nếu không khớp sẽ phát cảnh báo `needs_review`.
- **Chuẩn hóa `sequence_no`**: Đánh lại số thứ tự `1..N` liên tục cho `event_timelines`.

---

### 2.5. Load & Phát hiện mâu thuẫn (`etl/load/loader.py`)

```mermaid
flowchart TD
    Bundle["TransformedBundle + ValidationReport"] --> Tx["Bắt đầu 1 Transaction cho cả PDF"]
    Tx --> Src["UPSERT app.sources & raw.pdf_documents"]
    Src --> RawPages["DELETE + INSERT raw.document_pages"]
    RawPages --> Entities["UPSERT app.figures, app.dynasties, app.places<br/>(+ kiểm tra mâu thuẫn năm sinh/mất, niên đại triều đại)"]
    Entities --> Events["Với từng valid_event"]
    Events --> EvConflict{"Cùng title nhưng<br/>khác start_year?"}
    EvConflict -->|"Có"| RecConflict["Ghi app.extraction_conflicts<br/>(status = 'needs_review')"]
    EvConflict -->|"Không"| VerCheck{"Đã có event_version<br/>được verify hoặc != draft?"}
    RecConflict --> VerCheck
    VerCheck -->|"Đã verified / published"| Preserve["Giữ nguyên nội dung đã duyệt<br/>Chỉ bổ sung citations & timelines nếu thiếu"]
    VerCheck -->|"Chưa có hoặc đang draft"| UpsertVer["INSERT / UPDATE app.event_versions<br/>+ event_timelines + bảng quan hệ N-N"]
    Preserve --> Commit["Commit Transaction"]
    UpsertVer --> Commit
```

- **Cơ sở dữ liệu PostgreSQL** (`etl/db.py`): Schema ETL được khởi tạo và nâng cấp qua `sql/init.sql` cùng các file `sql/migrations/`; test tích hợp cũng dùng PostgreSQL test riêng.
- **Bảo vệ dữ liệu đã duyệt**: Bản ghi ở trạng thái khác `draft` hoặc có `verification_status = 'verified'` không bị ETL ghi đè nội dung chính.
- **Ghi nhận mâu thuẫn đa tài liệu**: Mâu thuẫn về năm sinh/năm mất nhân vật, niên đại triều đại, hoặc `start_year` của sự kiện giữa các PDF được lưu vào `app.extraction_conflicts` với `status = 'needs_review'` kèm trích dẫn nguồn cũ và nguồn mới.

---

## 4–7. Bằng chứng, hợp nhất, duyệt và vận hành

- **Nội dung có bằng chứng**: `raw.source_passages` lưu văn bản nguyên gốc theo nguồn, chương/mục và trang. `python3 -m etl.generate_content` chỉ gửi evidence thuộc một chương được chỉ định; không bật mạng nếu thiếu `--allow-network`. Cache response theo model/prompt/input; draft và claim giữ `needs_review` cho tới khi người duyệt xác minh.
- **Tên khác và khử trùng**: `app.figure_aliases`/`app.event_aliases` lưu alias có nguồn. Cùng năm cộng độ giống tên không tự động đủ điều kiện gộp; địa điểm/nhân vật là tín hiệu bổ sung, ca không rõ ghi conflict để duyệt.
- **Duyệt và publish**: `python3 -m etl.review ... list-events` / `list-figures` / `list-drafts` xem hàng chờ; `verify-event` / `verify-figure` / `verify-draft` kiểm tra nội dung, năm/thời kỳ, citations và offset. dbt `publish_*` lọc dữ liệu đã xác minh; `publish_content_claims` chỉ đưa claim có citation của target đã xác minh và rút gọn quote hiển thị; `coverage_report` dùng `event_catalog`, còn `verified_content_quality` kiểm kê trường trống và số nguồn.
- **Python và dbt**: Python thực hiện PDF/OCR/loader; dbt tạo đối sánh, review/coverage và mart. Đây là phạm vi triển khai hiện tại, chưa phải lựa chọn pipeline chuẩn.
- **Schema và sao lưu**: `sql/init.sql` + migrations là schema ETL thực thi; checksum script đã áp dụng được lưu ở `raw.schema_migrations`; `CSDL.md` là mô hình sản phẩm/web và chưa đồng nhất hoàn toàn. Thay đổi schema mới phải dùng migration mới. Xem README mục “Python và dbt” và “Sao lưu và nạp lại” trước khi chọn hướng hợp nhất hoặc khôi phục.

---

## 3. Cách lấy và truy vấn dữ liệu sau ETL

### 3.1. Chạy pipeline lấy dữ liệu từ PDF
```bash
# Chạy toàn bộ PDF trong data/pdf/
./run_pipeline.sh

# Ép chạy lại toàn bộ (bỏ qua kiểm tra checksum SHA-256)
./run_pipeline.sh --force

# Chỉ chạy lại các file bị lỗi ở lần trước
python3 -m etl.cli --retry-failed

# Chạy 1 file cụ thể và build luôn dbt + publish
./run_pipeline.sh data/pdf/Lich-su-Viet-Nam-tap-1.pdf --with-dbt
```

### 3.2. Truy vấn dữ liệu từ các bảng chính
- **Theo dõi lịch sử chạy ETL (`raw`)**:
  ```sql
  select id, started_at, finished_at, status, total_files, processed_files, skipped_files, failed_files
  from raw.etl_runs
  order by id desc;

  select file_name, status, pages_extracted, tables_extracted, records_extracted, records_loaded, error_stage, error_message
  from raw.etl_file_logs
  order by id desc;
  ```
- **Lấy sự kiện kèm nguồn trích dẫn & diễn biến (`app`)**:
  ```sql
  select e.code, v.title, v.event_type, v.start_year, v.end_year, s.title as source_title, evs.printed_page
  from app.events e
  join app.event_versions v on v.event_id = e.id
  left join app.event_version_sources evs on evs.event_version_id = v.id
  left join app.sources s on s.id = evs.source_id
  order by v.start_year;
  ```
- **Lấy nhân vật, triều đại, địa danh & các mâu thuẫn cần duyệt**:
  ```sql
  select name, birth_year, death_year, hometown, titles_positions from app.figures;
  select name, start_year, end_year, capital, founder from app.dynasties;
  select p.source_name, pn.name as alias_name, pn.name_type
  from app.places p left join app.place_names pn on pn.place_id = p.id;

  select entity_type, entity_key, field_name, existing_value, incoming_value, note
  from app.extraction_conflicts
  where status = 'needs_review';
  ```
