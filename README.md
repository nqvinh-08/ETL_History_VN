# Sử Việt ETL — kiến trúc, dữ liệu và hướng phát triển

> **Phạm vi README:** phản ánh source hiện có tại thời điểm audit **2026-12-28**. Repository hiện triển khai ETL PDF, PostgreSQL và dbt; **chưa có backend API, frontend website, ORM models hay hệ thống search/RAG**. Các bảng thiết kế trong `CSDL.md` không mặc nhiên đã được tạo trong database.

## 1. Giới thiệu và phạm vi

Dự án đọc sách lịch sử Việt Nam dạng PDF, giữ văn bản theo trang và nguồn, trích xuất sự kiện/nhân vật/triều đại/địa danh bằng Python, kiểm tra dữ liệu, rồi nạp vào PostgreSQL. dbt cung cấp đối sánh tham khảo, hàng chờ đối chiếu, báo cáo độ phủ và các mart chỉ lấy một số bản ghi đã được xác minh.

Mục tiêu được hỗ trợ hiện tại:

- Đọc nhiều PDF, nhận diện checksum để bỏ qua file không đổi và nạp lại file thay đổi.
- Giữ `file_page`, `printed_page`, `source_id`, body/chú thích/bảng và đoạn bằng chứng theo trang.
- Trích xuất thông tin có cấu trúc theo luật; lưu mặc định ở trạng thái cần duyệt.
- Tạo bản nháp LLM theo bằng chứng được chọn, cache response và giữ citation theo offset.
- Có seed danh mục và các model dbt để đối sánh/coverage.

**Không thuộc sản phẩm hiện có:** website/API để người dùng cuối tra cứu; tài khoản, bài học, quiz, bản đồ; full-text search; embeddings/vector database; retrieval/RAG. `CSDL.md` mô tả nhiều bảng dự kiến cho website/học tập, nhưng phần lớn chưa có trong SQL chạy được.

## 2. Công nghệ

| Thành phần | Công nghệ được xác nhận từ repository |
| --- | --- |
| Ngôn ngữ ETL | Python 3.10+ theo README lịch sử; CI hiện chạy Python 3.12 |
| Database | PostgreSQL 16; `psycopg` |
| Đọc PDF | Poppler (`pdfinfo`, `pdftotext`, `pdftoppm`); OCR tùy chọn bằng Tesseract `vie+eng` |
| Phân tích dữ liệu | Regex/heuristics Python, dataclasses, PyYAML |
| Biến đổi SQL | dbt Core `<1.12`, dbt-postgres |
| LLM | Gemini REST API tùy chọn; không gọi mạng trong ETL thường |
| Kiểm thử | `unittest`; PostgreSQL test DB trong CI |
| Triển khai | Docker Compose chỉ khai báo PostgreSQL, không có image/app service |

Không tìm thấy dependency hoặc source cho FastAPI/Flask/Django, JavaScript frontend, ORM (SQLAlchemy/Django ORM), vector store hay thư viện embedding trong các file nguồn/manifests được kiểm tra.

## 3. Kiến trúc tổng thể

```mermaid
flowchart LR
    PDF["PDF lịch sử<br/>data/pdf/*.pdf"] --> DISC["Discover + SHA-256"]
    DISC --> EX["Extract<br/>Poppler / OCR / adapters / tables"]
    EX --> CH["Chunking<br/>heading + page spans"]
    CH --> TR["Transform<br/>events / figures / places / dynasties"]
    TR --> VA["Validate<br/>date / citation / duplicate warnings"]
    VA --> LO["Python loader<br/>transaction per PDF"]
    LO --> RAW[("PostgreSQL raw<br/>pages / logs / source_passages")]
    LO --> APP[("PostgreSQL app<br/>entities / versions / citations")]
    SEED["dbt seeds"] --> DBT["dbt staging + intermediate<br/>candidate matching"]
    RAW --> DBT
    APP --> DBT
    DBT --> MART["dbt marts<br/>review / coverage / verified publish"]
    RAW --> AI["Optional Gemini draft<br/>explicit CLI + selected passages"]
    AI --> DRAFT[("app.content_drafts<br/>needs_review")]
    APP -. "Chưa có API kết nối" .-> API["Backend API<br/>MISSING"]
    MART -. "Chưa có API/consumer website" .-> API
    API -. "Chưa triển khai" .-> WEB["Frontend website<br/>MISSING"]
    WEB -. "Chưa có sản phẩm để truy cập" .-> USER["End user"]
```

**Luồng giao tiếp thực tế:** Python pipeline ghi trực tiếp PostgreSQL qua `DatabaseClient`; dbt đọc các bảng nguồn `raw`/`app` và CSV seeds; LLM chỉ được gọi qua lệnh riêng khi bật `--allow-network`. Không có API contract hay giao tiếp giữa database và frontend trong repository. dbt mart là quan hệ dữ liệu, không phải API/web page.

### Cấu trúc repository

| Đường dẫn | Vai trò thực tế |
| --- | --- |
| `etl/` | CLI, cấu hình, điều phối, đọc/trích xuất, transform, validation, loader, evidence, Gemini draft, review |
| `etl/extract/` | PDF reader, adapters, cấu trúc trang/bảng, chunking và page spans |
| `etl/transform/` | Chuẩn hóa ngày/câu; regex trích xuất sự kiện, nhân vật, triều đại, địa danh |
| `etl/load/` | Upsert source/entities/events, citations, cleanup reload |
| `etl/validate/` | Kiểm tra cơ bản cho bundle trước khi load |
| `etl/cli.py`, `etl/pipeline.py`, `etl/config.py`, `etl/db.py` | CLI, orchestration per PDF, env/config resolution và PostgreSQL/migration runner |
| `etl/evidence.py`, `etl/content.py`, `etl/generate_content.py`, `etl/review.py` | Passage retrieval, Gemini draft/cache, chapter CLI và thao tác duyệt |
| `sql/init.sql`, `sql/migrations/` | Bootstrap và mở rộng schema PostgreSQL ETL |
| `dbt/models/` | staging/intermediate/marts; source và test metadata |
| `dbt/seeds/` | chapters, event_catalog, figures, places, periods |
| `dbt/tests/` | Test SQL cho mart có nguồn |
| `eval/` | Script đo precision/recall/F1, ground truth và các report đã lưu |
| `tests/` | Unit và integration tests Python |
| `ingestion/` | Wrapper cũ cho extract; `publish.py` chủ động tắt việc ghi mart vào `app` |
| `data/pdf/` | Sáu PDF local, bị `.gitignore` loại khỏi Git |
| `output/`, `logs/` | CSV/log sinh cục bộ; bị ignore và có thể đã cũ |
| `docs/ETL_WORKFLOW.md`, `CSDL.md` | Quy trình ETL và mô hình dữ liệu sản phẩm dự kiến; cần đọc cùng README này để phân biệt thiết kế với schema thực thi |
| `requirements.txt`, `run_pipeline.sh`, `docker-compose.yml` | Python dependencies, runner hỗ trợ tùy chọn `--with-dbt`, PostgreSQL local (không có app service) |
| `.github/workflows/ci.yml`, `.gitignore`, `.env` (local) | CI PostgreSQL/test/dbt parse; ignore rules; secrets/config local không commit |

Không có thư mục `frontend/`, `backend/`, `api/` hoặc dự án ORM trong file nguồn được kiểm kê.

## 4. Luồng xử lý ETL

| Bước | Mã và input/output | Cách làm | Giới hạn đã quan sát |
| --- | --- | --- | --- |
| Discover | `etl/pipeline.py`; thư mục/file PDF → danh sách file | Quét đệ quy, SHA-256; bỏ qua checksum đã hoàn tất trừ `--force`/`--retry-failed` | Không có ingestion queue/service độc lập |
| Read PDF | `etl/extract/pdf_reader.py`; PDF → metadata + raw page strings | `pdfinfo`, `pdftotext -layout`; NFC; PDF lỗi/0 byte báo lỗi | OCR chỉ fallback cho trang rỗng hoặc phát hiện ký tự lỗi; 200 dpi, Tesseract `vie+eng`; OCR không được benchmark trong report |
| Table extraction | `pdf_reader.py`, `adapters.py`; text/bbox → `ExtractedTable` | Heuristic theo căn cột/khoảng cách; bbox tables thay danh sách table từ text khi có | Không phải parser bảng tổng quát; layout phức tạp có thể split/join sai |
| Adapter/page parsing | `etl/extract/adapters.py`; raw pages → `ExtractedPage` | Chọn tabular hoặc generic; lấy số trang in; phát hiện header lặp; tách footnotes và giữ dropped log | Footnote/running-header detection dựa heuristic; một dòng nội dung lặp ở đầu/cuối có thể bị loại |
| Chunking | `etl/extract/chunker.py`; pages → `ExtractedChunk` | Heading chương/đời vua; mục tiêu khoảng 1.500–2.500 từ, overlap đến khoảng 200 từ; `ChunkPageSpan` ánh xạ offset về trang | Nhận dạng heading bằng pattern; chunk cuối có thể ngắn; OCR/text segmentation ảnh hưởng mapping |
| Transform/entities | `etl/transform/normalizer.py`, `ie_extractor.py`; câu/chunk/table → bundle | Chuẩn Unicode; date parsing; regex trích nhân vật, triều đại, địa danh; populate biography snippets, timeline và event deep fields | Regex/danh sách động từ và cách ghi lịch sử có coverage hữu hạn; không phải NER/model ngôn ngữ |
| Event extraction | `etl/transform/classifier.py`; câu có năm + event hint hoặc table row có năm → `TransformedEvent` | Lấy câu hiện tại và câu kế tiếp trong cùng chunk cho tới mốc năm kế; event title từ clause đầu; cùng năm so title/type/place/figure | Câu không có năm không tự thành event trong pipeline luật; ngữ cảnh câu kế tiếp có thể lẫn nội dung không liên quan; không chứng minh ý nghĩa nhân quả |
| Validation | `etl/validate/validator.py`; bundle → `ValidationReport` | Bỏ lifespan đảo; bỏ event thiếu title/citation; sửa end year đảo; cảnh báo grounding yếu; chuẩn hóa timeline sequence | Grounding hiện dùng substring mẫu tiêu đề/tóm tắt, không so sánh đầy đủ quote; không kiểm tra mọi năm với period catalog; warning không chặn load |
| Load/audit | `etl/load/loader.py`, `etl/pipeline.py`; bundle/report → raw/app + ETL logs | Transaction mỗi PDF; upsert source theo hash/path; giữ source riêng dù title trùng; pages, passages, entities, versions, citations, timelines | Event version đầu luôn `version_no=1`; event relation table chưa được loader dùng; dropped item chỉ được đếm/log chứ không lưu thành bảng chi tiết |
| LLM draft | `etl/evidence.py`, `etl/content.py`, `etl/generate_content.py`; evidence IDs → draft/claims | Prompt chỉ dùng passages truyền vào; cache theo provider/model/prompt/input; kiểm quote nguyên văn và năm; status mặc định `needs_review` | Gemini live pilot trước đây trả HTTP 503, chưa có kết quả chất lượng; chapter filter theo tên heading có thể khớp cùng tên ở nhiều PDF; không phải RAG/vector retrieval |
| Review | `etl/review.py`; ID bản ghi → verified/published hoặc lỗi kiểm tra | CLI kiểm trang/source, conflict, years/periods, lifespan, offsets; đánh dấu verified | Chưa có UI, reviewer identity, audit log hay thao tác giải quyết conflict; kiểm tra trang không đồng nghĩa kiểm tra quote lịch sử |

### Chất lượng và provenance

- **Sự kiện:** schema hỗ trợ năm bắt đầu/kết thúc, tháng/ngày, loại, location, summary/content và các trường context/cause/result/significance. Các trường tùy chọn có thể NULL; regex không bảo đảm đủ mọi trường.
- **Nhân vật:** có birth/death year, quê, tên húy/hiệu, chức vụ, biography và alias. Loader nối nhân vật với event qua `event_version_figures`; việc gán vai trò cụ thể còn hạn chế.
- **Địa danh:** có `source_name`, `place_names` và tọa độ; regex trích tên, nhưng chưa có chuẩn địa danh/địa giới hoàn chỉnh hay geocoding.
- **N–N:** event version có thể nối nhiều nhân vật, địa danh và triều đại; các bảng nối hiện có khóa ghép.
- **Khoảng thời gian:** event versions/timeline có `start_year`, `end_year`; event extractor chính hiện yêu cầu một date match để tạo event, dù schema và LLM draft cho phép năm NULL.
- **Nguồn:** PDF hash, source, file page và printed page lưu ở nhiều bảng. `raw.source_passages` giữ body chia đoạn, không gồm footnotes; `content_draft_claim_sources` giữ offset quote.
- **AI vs. dữ kiện:** LLM claim nằm trong `content_drafts` riêng, không được ETL đưa vào `event_versions`; `publish_content_claims` yêu cầu draft verified cùng target verified. Chưa có UI/API consumer và chưa đo pilot thành công.
- **Nhiều PDF trùng tiêu đề:** source/document phân biệt theo hash/file, không chỉ title. Passage gắn document ID và file hash.

### Dữ liệu local được quan sát, không phải số liệu live database

Thư mục local có **6 PDF, tổng 1.372 trang**: Tập 1 673 trang; Tập 2-1 191; 2-2 164; 2-3 147; 2-4 117; 2-5 80. Các PDF không nằm trong Git.

Log local `logs/etl_20261228_082156.log` ghi run #9 lúc 08:21 ngày 2026-12-28: sáu file processed, 0 lỗi, 794 event records extracted, 782 loaded, 1.698 skipped; có cảnh báo grounding ở một số event. Đây là **log lần chạy trước**, không chứng minh database hiện vẫn có cùng dữ liệu.

Docker Compose đang báo container PostgreSQL **Exited**; không có `psql` và không có TEST_DB_URL được cấu hình trong shell. Vì vậy audit này **không truy vấn database** và không thể báo số dòng hiện tại, số NULL, trùng lặp, FK orphan, bảng rỗng hoặc bảng thực sự materialized. Các con số đó được đánh dấu **UNVERIFIED**, không suy ra từ DDL/CSV/log.

Các report eval lưu sẵn không tạo được so sánh hiện trạng công bằng: `report_main.json` đánh giá 3/20 trang, `report_branch_pg.json` 11/12 trang; các tập đáp án khác nhau. Không dùng các điểm đó làm baseline trước/sau. Evaluator có thể chạy ETL `--force` và ghi database; chỉ dùng database test được chỉ định rõ.

## 5. PostgreSQL: schema thực thi và toàn bộ bảng khai báo

### 5.1. Nguồn schema và trạng thái xác minh

- `sql/init.sql` tạo lõi `raw`/`app`; migrations 001–004 mở rộng.
- `etl/db.py` hiện tạo thêm `raw.schema_migrations` lúc chạy, lưu checksum script bootstrap/migrations. Bảng ledger này chưa được khai báo trong SQL migration riêng.
- Không có ORM models; Python loader viết SQL trực tiếp.
- DDL mô tả **31 bảng trong `raw`/`app`** (23 `app`, 8 `raw`, tính bảng runtime ledger). Chưa xác minh được những bảng nào đang tồn tại trong database local.
- dbt định nghĩa **12 model + 5 seeds**. Khi dbt build, chúng dự kiến tạo views/tables trong các schema `dbt_staging`, `dbt_intermediate`, `dbt_marts`, `dbt_seeds` theo `dbt/dbt_project.yml` và profile schema `dbt`. Do PostgreSQL đang dừng, các relation này không được xác nhận là đang tồn tại.
- Các bảng 37 bảng mô tả trong phần product schema của `CSDL.md` gồm cả user/lesson/quiz; đa số **không có DDL trong `sql/`**. Xem phân biệt ở mục 5.4.

**Quy ước:** `PK` khóa chính; `FK` khóa ngoại; `bigserial` là ID số lớn tự cấp; `int`, `text`, `varchar`, `bool`, `timestamptz`, `numeric` là kiểu PostgreSQL. Các cột `created_at`/`loaded_at`/`ingested_at` là thời điểm; các cột có hậu tố `_status` là trạng thái xử lý/duyệt, không tự chứng minh nội dung đã đúng.

### 5.2. `app` — dữ liệu tri thức, nguồn và duyệt

| Bảng | Cột, kiểu và ý nghĩa | Khóa/quan hệ; writer và consumer |
| --- | --- | --- |
| `app.sources` | `id bigserial`; `title varchar`; `authors/publisher varchar`; `edition varchar`; `published_year int`; `url text`; `file_hash varchar`; `usage_scope varchar`; migration thêm `source_type varchar`, `reliability_tier varchar`, `ingested_at timestamptz`, `processing_status varchar` | PK `id`, unique hash; loader upsert theo hash/file; FK từ raw docs, entity sources, event citations/conflicts. `reliability_tier` mặc định `unverified`; loader không xếp hạng tự động |
| `app.periods` | `id int`, `name varchar`, `start_year/end_year int`, `sort_order int` | PK `id`, unique `name`; `DatabaseLoader.seed_periods()` đọc `dbt/seeds/periods.csv` hoặc fallback 12 kỳ; review kiểm năm; dbt coverage đối chiếu |
| `app.places` | `id int`, `source_name varchar`, `latitude/longitude numeric`, `location_note text`; migration thêm `region varchar`, `historical_description text`, `verification_status varchar` | PK `id`, unique `source_name`; sequence tạo ID; loader upsert; liên kết place names/sources và event versions |
| `app.place_names` | `id bigserial`, `place_id int`, `name varchar`, `name_type varchar`, `period_note text` | PK `id`; FK `place_id → places`; unique `(place_id,name,name_type)`; loader ghi tên cũ/mới/alias; không có trạng thái xác minh riêng |
| `app.figures` | `id int`, `name varchar`, `description text`; migration: `birth_name/courtesy_name/aliases varchar/text`, `birth_year/death_year int`, `hometown varchar`, `origin/family_background/biography text`, `titles_positions text`, `dynasty_or_period varchar`, `historical_role/contributions text`, `verification_status varchar` | PK `id`, unique `name`; sequence tạo ID; loader upsert regex facts/biography; nối event qua `event_version_figures`, provenance qua `figure_sources` |
| `app.dynasties` | `id bigserial`, `name varchar`, `start_year/end_year int`, `founder/capital varchar`, `rulers/founding_context/ending_context text`, `verification_status varchar`, `created_at timestamptz` | PK `id`, unique `name`; loader; nguồn qua `dynasty_sources`, event qua `event_version_dynasties` |
| `app.events` | `id bigserial`, `code varchar`, `is_featured bool`, `created_at timestamptz` | PK `id`, unique `code`; loader tạo mã deterministically từ năm/title; cha của `event_versions` |
| `app.event_versions` | `id bigserial`, `event_id bigint`, `version_no int`, `status varchar`, `title varchar`, `summary/content text`, `start_year/start_month/start_day int`, `end_year/end_month/end_day int`, `date_text varchar`, `date_certainty varchar`, `created_at/published_at timestamptz`; migration: `other_names text`, `event_type varchar`, `location_text/context/root_cause/direct_cause/objectives/forces/direct_result/long_term_impact/historical_significance/historical_lessons text`, `parent_event_id bigint`, `verification_status varchar`, `has_conflict bool`, `conflict_note text`; migration 004: `period_text text` | PK `id`, FK `event_id → events`, unique `(event_id,version_no)`; loader ghi draft/version 1; citations/timelines/figures/places/dynasties trỏ vào đây; dbt publish chỉ chọn published+verified+no-conflict |
| `app.event_version_sources` | `event_version_id bigint`, `source_id bigint`, `printed_page int`, `file_page int`, `verified bool` | PK `(event_version_id,source_id,file_page)` sau migration 002; FK event version/source; loader ghi citations false; review marks verified; evaluator/query dbt đọc |
| `app.event_version_figures` | `event_version_id bigint`, `figure_id int`, `role_note varchar` | PK `(event_version_id,figure_id)`; FK event version/figure; loader nối tên nhân vật của event |
| `app.event_version_places` | `event_version_id bigint`, `place_id int`, `name_in_source varchar` | PK `(event_version_id,place_id)`; FK event version/place; loader nối địa danh |
| `app.event_version_dynasties` | `event_version_id bigint`, `dynasty_id bigint` | PK cặp; FK event version/dynasty; loader nối triều đại |
| `app.event_timelines` | `id bigserial`, `event_version_id bigint`, `sequence_no int`, `time_text varchar`, `start_year/month/day int`, `end_year int`, `location varchar`, `details/raw_excerpt/normalized_summary text`, `participants/participant_roles/key_actions/forces/stage_result text`, `source_id bigint`, `printed_page/file_page int`, `verification_status varchar` | PK `id`; FK event version/source; unique gồm version/sequence/source/page; loader ghi các giai đoạn; review marks verified |
| `app.event_relations` | `id bigserial`, `source_event_id/target_event_id bigint`, `relation_type varchar`, `evidence_text text`, `source_id bigint`, `printed_page/file_page int` | PK `id`; FK hai event/source; relation type check + unique source/target/type; **loader chưa ghi**, không có API consumer |
| `app.figure_sources` | `figure_id int`, `source_id bigint`, `printed_page int`, `file_page int`, `quote_text text`, `verification_status varchar` | PK figure/source/page; FK figure/source; loader ghi snippet/citation; reviewer có thể mark verified |
| `app.dynasty_sources` | `dynasty_id bigint`, `source_id bigint`, `printed_page int`, `file_page int`, `quote_text text`, `verification_status varchar` | PK dynasty/source/page; FK dynasty/source; loader ghi; chưa có workflow review cụ thể |
| `app.place_sources` | `place_id int`, `source_id bigint`, `printed_page int`, `file_page int`, `quote_text text`, `verification_status varchar` | PK place/source/page; FK place/source; loader ghi; chưa có workflow review cụ thể |
| `app.extraction_conflicts` | `id bigserial`, `entity_type/entity_key/field_name varchar`, `existing_value/incoming_value text`, `existing_source_id/incoming_source_id bigint`, `printed_page/file_page int`, `status varchar`, `note text`, `created_at timestamptz` | PK `id`; source FKs nullable; loader ghi khác biệt năm hoặc possible duplicate; review CLI hiện chỉ chặn conflict, chưa giải quyết conflict |
| `app.content_drafts` | `id bigserial`, `target_type/target_key/source_chapter/provider/model/prompt_version varchar/text`, `input_hash varchar`, `content_json jsonb`, `status varchar`, `created_at timestamptz` | PK `id`; unique target/type/chapter/input hash; draft status `needs_review`; `ContentDraftService` ghi; dbt publish draft đã verified |
| `app.content_draft_claims` | `id bigserial`, `draft_id bigint`, `section varchar`, `sequence_no int`, `claim_text text` | PK `id`; FK draft cascade; unique draft/section/sequence; LLM service ghi từng ý |
| `app.content_draft_claim_sources` | `claim_id bigint`, `evidence_id bigint`, `start_char/end_char int` | PK claim/evidence/offset; FK claim cascade, evidence restrict; lưu vị trí quote trong source passage; review/dedicated mart dùng |
| `app.figure_aliases` | `id bigserial`, `figure_id bigint`, `alias_name/normalized_name text`, `source_id bigint`, `verification_status varchar`, `created_at timestamptz` | PK `id`; FK figure/source (source delete set null); unique figure/normalized/source; loader ghi regex aliases; indexed normalized name |
| `app.event_aliases` | `id bigserial`, `event_id bigint`, `alias_name/normalized_name text`, `source_id bigint`, `verification_status varchar`, `created_at timestamptz` | PK `id`; FK event/source; unique event/normalized/source; loader ghi tên khác khi merge title; **không dùng alias để tìm/merge tự động** |

### 5.3. `raw` — tài liệu nguồn, trang, log và LLM evidence/cache

| Bảng | Cột, kiểu và ý nghĩa | Khóa/quan hệ; writer và consumer |
| --- | --- | --- |
| `raw.pdf_pages` | `printed_page int`, `body text`, `footnotes text`, `loaded_at timestamptz` | PK printed page; legacy compatibility table; loader hiện tại **không ghi** |
| `raw.pdf_documents` | `id bigserial`, `file_name/file_path text`, `file_hash varchar`, `file_size bigint`, `source_id bigint`, `title/authors/publisher text`, `published_year/page_count int`, `adapter_name/status varchar`, `last_processed_at/created_at timestamptz`; migration thêm `retry_count int`, `last_error text` | PK `id`, unique hash, FK source; loader/pipeline quản lý từng file; `document_pages`, passages, dbt staging đọc |
| `raw.document_pages` | `id bigserial`, `document_id bigint`, `file_page/printed_page int`, `printed_page_label varchar`, `body/footnotes text`, `tables_json text`, `loaded_at timestamptz` | PK `id`, FK document cascade, unique document/file page; loader xóa/nạp lại pages khi xử lý file |
| `raw.etl_runs` | `id bigserial`, `started_at/finished_at timestamptz`, `status varchar`, các counter `total_files/processed_files/skipped_files/failed_files/records_extracted/records_loaded/records_skipped int`, `error_summary text` | PK `id`; pipeline ghi aggregate run |
| `raw.etl_file_logs` | `id bigserial`, `run_id bigint`, `file_name/file_path text`, `file_hash varchar`, `file_size bigint`, `adapter_name/status/error_stage varchar`, `started_at/finished_at timestamptz`, page/record counters `int`, `error_message text` | PK `id`, FK `run_id → etl_runs` cascade; pipeline ghi mỗi file |
| `raw.source_passages` | `id bigserial`, `document_id bigint`, `source_file_hash varchar`, `file_page int`, `printed_page int`, `chapter_heading/section_heading text`, `passage_no int`, `text text`, `text_hash varchar`, `created_at timestamptz` | PK `id`, FK document cascade; unique document/hash/page/passage/text hash; loader tạo passages body (không footnotes), LLM/review/dbt đọc |
| `raw.llm_generation_cache` | `cache_key varchar`, `provider/model/prompt_version varchar`, `input_hash varchar`, `response_json jsonb`, `created_at timestamptz` | PK cache key; không FK; `ContentDraftService` ghi response sau khi validation thành công; không cache lỗi HTTP |
| `raw.schema_migrations` | `migration_name text`, `checksum varchar`, `applied_at timestamptz` | PK migration name; được tạo bởi `DatabaseClient.ensure_schema()`; checksum mismatch chặn sửa script đã chạy; chưa có trong file SQL riêng |

**Quan hệ cốt lõi:** một source có nhiều PDF/page citations; một PDF có nhiều pages/passages; event có nhiều versions; mỗi version nối nhiều figures/places/dynasties/sources/timeline rows; figure/place/dynasty có nhiều source citations; draft gồm nhiều claims, mỗi claim trỏ về một hay nhiều passage offsets.

### 5.4. dbt seeds và relations dự kiến

| Relation/schema dự kiến | Toàn bộ cột đầu ra (ý nghĩa) | Nguồn/role và trạng thái |
| --- | --- | --- |
| `dbt_seeds.chapters` | `chapter_no` (số chương), `chapter_name`, `first_page`, `last_page`, `file_name_pattern` | CSV 9 rows; loader Python dùng filename + trang để map chapter; dbt staging cũng dùng |
| `dbt_seeds.event_catalog` | `event_code`, `title`, `start_year`, `keywords` | CSV 24 rows; catalog đầu vào matching/coverage |
| `dbt_seeds.figures` | `id`, `name`, `keywords` | CSV 18 rows; candidate matching |
| `dbt_seeds.places` | `id`, `name` | CSV 24 rows; candidate matching |
| `dbt_seeds.periods` | `id`, `name`, `start_year`, `end_year`, `sort_order` | CSV 12 rows; Python cũng dùng để populate `app.periods` |
| `dbt_staging.stg_pdf__pages` | `document_id`, `source_id`, `file_name`, `file_page`, `printed_page` (fallback về file page), `chapter_no`, `chapter_name`, `body`, `footnotes` | View từ raw pages/documents + chapters; chapter match giới hạn theo filename pattern khi có |
| `dbt_intermediate.int_sentences` | `document_id`, `source_id`, `file_name`, `file_page`, `printed_page`, `chapter_no`, `sentence_no`, `sentence` | View tách body thành câu; chỉ giữ câu 20–800 ký tự |
| `dbt_intermediate.int_year_mentions` | Toàn bộ cột `int_sentences` + `year` (số năm; TCN âm) | View regex lấy năm; lọc năm số không quá 3000 |
| `dbt_intermediate.int_events_matched` | `event_code`, `title`, `start_year`, `source_id`, `file_name`, `file_page`, `printed_page`, `chapter_no`, `sentence_no`, `sentence` | Join catalog theo năm chính xác + regex keyword; candidate, chưa phải event verified |
| `dbt_marts.publish_events` | `event_code`, `title`, `summary`, `content`, `event_type`, `start_year`, `end_year`, `date_text`, `date_certainty`, `location_text`, `context`, `root_cause`, `direct_cause`, `objectives`, `forces`, `direct_result`, `long_term_impact`, `historical_significance`, `historical_lessons` | Table; chỉ latest version có `status=published`, `verification_status=verified`, `has_conflict=false` |
| `dbt_marts.publish_event_sources` | `event_code`, `source_id`, `printed_page`, `file_page` | Table citations verified của latest published version |
| `dbt_marts.publish_event_figures` | `event_code`, `figure_id` | Table junction; chỉ figure verified và event published/verified |
| `dbt_marts.publish_event_places` | `event_code`, `place_id` | Table junction; chỉ place verified và event published/verified |
| `dbt_marts.review_queue` | `event_code`, `title`, `start_year`, `evidence_no`, `file_name`, `printed_page`, `file_page`, `sentence`, `review_status` | Table queue từ catalog/matches; tối đa ba câu cho mỗi event, không resolve conflict |
| `dbt_marts.coverage_report` | `event_code`, `title`, `start_year`, `period_name`, `evidence_count`, `source_count`, `best_reliability_tier`, `missing_evidence`, `single_source` | Table coverage catalog; match chưa nhất thiết verified |
| `dbt_marts.verified_content_quality` | `event_code`, `title`, `start_year`, `end_year`, `missing_start_year`, `missing_summary`, `missing_content`, `missing_location`, `source_count`, `single_source`, `best_reliability_tier_rank` | Table chất lượng chỉ các version verified/published |
| `dbt_marts.publish_content_claims` | `draft_id`, `target_type`, `target_key`, `source_chapter`, `section`, `sequence_no`, `claim_text`, `evidence_id`, `source_title`, `file_page`, `printed_page`, `start_char`, `end_char`, `source_quote` | Table claim đã duyệt + quote tối đa 240 ký tự; chỉ draft verified, target verified/published và claim có evidence |

dbt seeds lấy type theo cấu hình dbt/inference CSV; model columns kế thừa kiểu từ nguồn hoặc biểu thức PostgreSQL. Vì models chưa được build/đọc catalog live trong audit, kiểu vật lý và nullable của từng dbt output **chưa xác minh**. Định nghĩa và PK/FK của năm seed tables: chỉ các cột trên, không có PK/FK được khai báo rõ trong CSV/dbt. Models cũng không khai báo PK/FK database constraint.

**Tổng số relation dbt được định nghĩa là 17** (5 seeds + 12 models). Đây là số khai báo source code, **không phải số bảng xác nhận trong PostgreSQL hiện tại**.

### 5.5. ERD thực thi ETL (tóm lược)

```mermaid
erDiagram
    SOURCES ||--o{ PDF_DOCUMENTS : owns
    PDF_DOCUMENTS ||--o{ DOCUMENT_PAGES : contains
    PDF_DOCUMENTS ||--o{ SOURCE_PASSAGES : yields
    ETL_RUNS ||--o{ ETL_FILE_LOGS : records
    SOURCES ||--o{ FIGURE_SOURCES : cited_by
    SOURCES ||--o{ PLACE_SOURCES : cited_by
    SOURCES ||--o{ DYNASTY_SOURCES : cited_by
    SOURCES ||--o{ EVENT_VERSION_SOURCES : cited_by
    EVENTS ||--o{ EVENT_VERSIONS : versions
    EVENT_VERSIONS ||--o{ EVENT_VERSION_SOURCES : cites
    EVENT_VERSIONS ||--o{ EVENT_TIMELINES : unfolds_as
    EVENT_VERSIONS }o--o{ FIGURES : event_version_figures
    EVENT_VERSIONS }o--o{ PLACES : event_version_places
    EVENT_VERSIONS }o--o{ DYNASTIES : event_version_dynasties
    FIGURES ||--o{ FIGURE_SOURCES : supported_by
    PLACES ||--o{ PLACE_NAMES : named_as
    PLACES ||--o{ PLACE_SOURCES : supported_by
    DYNASTIES ||--o{ DYNASTY_SOURCES : supported_by
    EVENTS ||--o{ EVENT_RELATIONS : source_or_target
    SOURCES ||--o{ EXTRACTION_CONFLICTS : conflict_evidence
    EVENTS ||--o{ EVENT_ALIASES : has_alias
    FIGURES ||--o{ FIGURE_ALIASES : has_alias
    CONTENT_DRAFTS ||--o{ CONTENT_DRAFT_CLAIMS : contains
    CONTENT_DRAFT_CLAIMS ||--o{ CONTENT_DRAFT_CLAIM_SOURCES : cites
    SOURCE_PASSAGES ||--o{ CONTENT_DRAFT_CLAIM_SOURCES : quoted_by
```

`app.periods` là danh mục theo khoảng năm (không có FK từ event); `raw.llm_generation_cache` và `raw.schema_migrations` là metadata/cache không nối FK vào nghiệp vụ. dbt relations phụ thuộc raw/app/seeds nhưng không phải bảng nguồn.

## 6. Các vấn đề schema và dữ liệu

1. **Live database chưa audit được:** service local dừng; không có row counts, null rates, uniqueness/FK integrity checks. Không được coi ETL logs/CSV như thay thế thống kê database.
2. **DDL bootstrap/migrations chồng lặp:** `init.sql` tạo phần lõi, migrations thêm cột/bảng; `CSDL.md` mô tả product schema lớn hơn. Type `id` trong `app.figures`/`app.places` là `int`, trong khi nhiều bảng định nghĩa product mô tả `bigint`; việc hợp nhất cần migration tương thích và kiểm tra dữ liệu thật.
3. **Source reliability chưa vận hành:** `reliability_tier` hiện text/default `unverified`; chưa có constraint/canonical catalog và ETL không gán tier.
4. **Entities không đồng đều:** aliases nhân vật/sự kiện có bảng riêng, nhưng alias địa danh ở `place_names`, alias nhân vật còn có text `figures.aliases`; gây hai biểu diễn song song.
5. **Review chưa thành workflow sản phẩm:** CLI là thao tác kỹ thuật, không lưu người duyệt/lý do/lịch sử; không có thao tác resolve `extraction_conflicts`; kiểm citation event chỉ xác nhận trang tồn tại chứ chưa đối chiếu excerpt với sự kiện.
6. **Extraction và matching mang tính heuristic:** narrow regex, event hint, title-derived code, year matching và keyword joins; sai/mất OCR có thể ảnh hưởng entity, date, event và page lineage. Event matching không dùng alias table làm khóa chuẩn.
7. **Bằng chứng:** passage lưu theo hash/version và trang, tốt cho lineage; chưa có retention/cleanup policy cho passage version cũ. Body/chú thích lưu riêng; citation claim có offset nhưng chỉ LLM draft mới có quote-level offset.
8. **Tìm kiếm/performance:** có một số B-tree indexes trên năm/status/name/page/heading; chưa thấy full-text index `tsvector`, trigram index hay query benchmark. Chưa có vector index.
9. **Publishing:** verified dbt marts có logic lọc status; chưa có API consumer, auth/authorization hoặc deploy. Coverage dựa candidate matching không nên diễn giải là nội dung đã được duyệt.
10. **Ops:** `.env`/PDF/output/log bị ignore khỏi Git; không có secret example/config manifest trong repo; dump/restore chưa tự động hóa hoặc kiểm thử khôi phục.
11. **Evaluation:** file report có dataset khác nhau và số trang đánh giá khác nhau; precision/recall/F1 không so sánh ngang được. Chưa có báo cáo chất lượng OCR riêng hoặc đánh giá trên toàn bộ 6 PDF.
12. **CLI help cũ:** `etl/cli.py` còn gợi ý `sqlite:///...`, trong khi `DatabaseClient` thực tế chỉ kết nối PostgreSQL bằng `psycopg`; không dùng gợi ý SQLite này.

### Phân biệt product schema trong `CSDL.md`

`CSDL.md` nêu 37 bảng dự kiến như `users`, `auth_tokens`, `favorites`, `lessons`, `lesson_versions`, `quizzes`, `quiz_versions`, `questions`, `question_versions`, `question_options`, `quiz_attempts`, `attempt_answers`, `error_reports`, `content_review_logs`, `visit_sessions`, `event_views`, `media_assets`, `boundary_layers`, `admin_units`, `place_admin_units` và các bảng nối. Chúng phục vụ website/học tập theo thiết kế, nhưng không được tạo bởi `sql/init.sql`/migrations hiện tại. Không xây API/UI trên giả định rằng các bảng đó đã tồn tại.

## 7. Hướng dẫn cấu hình và chạy an toàn

### 7.1. Môi trường

1. Cài Python 3.12, PostgreSQL 16, Poppler (`pdfinfo`, `pdftotext`); cài Tesseract + `vie`/`eng` nếu cần OCR scan.
2. Cài dependencies: `python3 -m pip install -r requirements.txt`.
3. Cấu hình `.env` hoặc environment variables. Các tên được code đọc gồm `DB_URL` **hoặc** `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`; Gemini dùng `GEMINI_API_KEY` (tên legacy `API_KEY_GEMINI`) và `GEMINI_MODEL`. Không commit `.env`.
4. `run_pipeline.sh` mặc định DB là database `suviet` ở localhost; Compose ánh xạ cổng host `5433` tới PostgreSQL `5432`. Luôn kiểm tra `current_database()`/port trước khi chạy.

```dotenv
# Ví dụ placeholder — thay bằng thông tin local, không commit file này.
DB_URL=postgresql://USER:PASSWORD@localhost:5433/suviet_test
```

Compose hiện chỉ tạo database `suviet`, không tạo `suviet_test`. Không chạy test trên database đó: test integration có helper drop/recreate schema `app`/`raw`. CI tạo riêng database `suviet_test`. Local cần provision test database tách biệt trước khi chạy test.

### 7.2. Chạy ETL (ghi database)

```bash
# Chỉ sau khi DB_URL đã trỏ tới database đích mong muốn:
python3 -m etl.cli --pdf-dir data/pdf

# Xử lý lại file thay đổi/đã có checksum:
python3 -m etl.cli --pdf-dir data/pdf --force

# Xử lý một file cụ thể:
python3 -m etl.cli --file data/pdf/Lich-su-Viet-Nam-tap-1.pdf

# Thử lại tài liệu lưu trạng thái failed:
python3 -m etl.cli --retry-failed
```

Lệnh ETL tự `ensure_schema()` và gọi migration trước khi nạp; chạy nó có thể thay đổi database. `--force` làm lại toàn bộ file. Chỉ chạy trên database đã xác nhận và có backup theo quy trình của chủ vận hành.

### 7.3. dbt

`dbt/profiles.yml` chọn database qua `PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE`, default `suviet`; schema profile mặc định `dbt`. `dbt build` có thể tạo/cập nhật seeds và marts, nên xác nhận database trước:

```bash
cd dbt
dbt parse --profiles-dir .
dbt compile --profiles-dir . --no-introspect
# Chỉ chạy build sau khi xác nhận profile trỏ tới DB phù hợp:
dbt build --profiles-dir .
```

`ingestion/publish.py` không còn ghi mart vào `app`; đường load chính là Python ETL, dbt phục vụ matching/review/coverage/publish models.

### 7.4. Tests và evaluation

```bash
TEST_DB_URL=postgresql://USER:PASSWORD@localhost:5433/suviet_test \
  python3 -m unittest discover -s tests -v
```

Test helper từ chối đúng database tên `suviet`, sau đó reset schema trong test database. Chỉ dùng DB test rỗng/tách biệt; tên DB khác `suviet` không tự đảm bảo an toàn.

`eval.evaluate_etl` nhận `TEST_DB_URL`/`--db-url`; chế độ mặc định chạy ETL `--force` trên file ground truth rồi đọc prediction. Có `--read-only-db` để chỉ đọc, nhưng evaluator không bảo vệ theo tên database ở mọi đường chạy. **Không chạy evaluator với DB production.** Các report cũ không cùng tập trang, hãy tạo baseline mới trên cùng test DB sạch và cùng ground truth đã được chủ dữ liệu duyệt trước khi so sánh.

### 7.5. Tạo draft LLM và duyệt

```bash
python3 -m etl.generate_content \
  --db-url "$REVIEW_DB_URL" \
  --target-type event \
  --target-key EV_CODE \
  --target-label "Tên sự kiện" \
  --chapter "Tên heading chương" \
  --allow-network

python3 -m etl.review --db-url "$REVIEW_DB_URL" list-events
python3 -m etl.review --db-url "$REVIEW_DB_URL" list-figures
python3 -m etl.review --db-url "$REVIEW_DB_URL" list-drafts
```

Draft generation mặc định không bật network trong client; CLI yêu cầu `--allow-network`. Review CLI cũng gọi `ensure_schema()`, nên có thể chạy migration. Không gọi Gemini trong môi trường chứa dữ liệu nhạy cảm nếu chưa đánh giá chính sách dữ liệu/provider và người có thẩm quyền chưa phê duyệt.

## 8. Mức độ hoàn thiện

| Thành phần | Trạng thái | Căn cứ/vấn đề | Ưu tiên | Hướng xử lý |
| --- | --- | --- | --- | --- |
| PDF ingest, checksum, logs | PARTIAL | Code và log local cho thấy 6 PDF đã chạy; logs có hàng nghìn dropped items, không có đánh giá OCR toàn trang | P0 | Đo recall/precision trên bộ trang đại diện; lưu lý do drop đủ để truy nguyên |
| Extract/chunk/page mapping | PARTIAL | Test bao phủ page spans, bảng, header/footnotes; heuristic OCR/heading chưa benchmark toàn tập | P0 | Golden tests trên PDF scan/layout thật, không nới luật theo holdout |
| Event/entity extraction | PARTIAL | Regex hoạt động và có dữ liệu log; event thường cần năm + hint, entity coverage không đủ chứng minh đầy đủ | P0 | Đo theo tập đáp án cố định, tách lỗi đọc/OCR, trích xuất và match |
| Validation/grounding | PARTIAL | Kiểm tra date cơ bản; grounding substring yếu, warning không chặn load | P0 | Kiểm quote/offset/page cho claims và rules/domain checks trước publish |
| PostgreSQL schema/migrations | PARTIAL | SQL + checksum ledger tồn tại, nhưng DB đang dừng; migration ledger chưa có DDL file riêng; CSDL.md khác schema ETL | P1 | Audit schema live trên DB test/backup; thống nhất versioned migrations và schema map |
| Idempotent load/verified preservation | PARTIAL | Test hồi quy tồn tại và run log nạp 782; cleanup/reload cần kiểm tra với dữ liệu live và mọi FK liên quan | P1 | Kiểm thử restore/reload trên DB clone, assertion verified rows không đổi |
| Alias/dedup | PARTIAL | Bảng alias và conservative classifier có; không có công cụ resolve/merge alias, false positive/negative chưa đo | P1 | Quy trình review/merge có provenance, test hai PDF cùng title/alias variants |
| LLM draft/cache/citations | PARTIAL / UNVERIFIED chất lượng | Code offline và validation có; pilot Gemini trước đó trả HTTP 503; chapter matching chưa chọn document cụ thể | P1 | Thử một chương sau khi availability/policy được duyệt; báo citation validity + human review |
| Human review/publish | PARTIAL | CLI + dbt verified filters; không có UI, actor/audit trail hoặc conflict resolution | P1 | Xây API/workflow review sau khi schema chuẩn được chốt |
| dbt matching/coverage | PARTIAL | 12 models, 5 seeds; matching keyword/year là candidate; actual DB materialization chưa kiểm tra | P1 | Kiểm compile/test trên test DB và phân biệt coverage candidate vs verified |
| Backend API | MISSING | Không có route/server/dependency | P1 | Chốt API contract/auth, chỉ đọc verified views/data |
| Frontend website | MISSING | Không có frontend framework/source | P1 | Xây UI sau khi API/schema chuẩn và review states rõ ràng |
| Full-text search | MISSING | Không có search API, `tsvector` hoặc index tương ứng | P2 | Thiết kế search trên verified content, đo query/UX trước |
| RAG/vector DB | MISSING | Không có embedding/vector store; Gemini prompt là generation từ passage được chỉ định, không phải retrieval system | P3 | Chỉ làm khi corpus, rights, provenance và retrieval evaluation được xác định |
| CI | PARTIAL | Workflow có Postgres service, pytest-free unittest và dbt parse; test run local gần nhất trước audit ghi 44 pass/0 fail/0 skip nhưng audit này không rerun vì service dừng | P1 | Giữ CI, thêm dbt tests chạy trên CI DB và pin/validate migration lifecycle |
| Backup/restore | PARTIAL | README có hướng dẫn cơ bản; không thấy automation hoặc restore test | P1 | Backup định kỳ, retention/ACL và diễn tập restore trên database riêng |
| Database row quality/integrity | UNVERIFIED | Không thể truy cập database local đang dừng | P0 | Thu thập read-only counts/null/duplicates/FK orphan sau khi có DB snapshot an toàn |

Không đánh dấu toàn dự án COMPLETED chỉ vì migrations, tests hoặc output file tồn tại. Lần chạy test 44/44 là kết quả đã ghi nhận ở lần làm việc trước; không phải kết quả chạy lại trong audit hiện tại.

## 9. Đánh giá thiết kế và đề xuất

- **Normalization:** events tách identity/version; source/page citations và N–N junctions là hướng tốt. Còn trùng biểu diễn aliases, figure biography text vs. draft claims, và schema ETL/product không cùng contract.
- **1–N/N–N:** event_versions, sources, figures, places, dynasties có nhiều liên kết phù hợp. `event_relations` được khai báo nhưng chưa có producer; cần thêm nghiệp vụ trước khi coi dùng được.
- **Mở rộng nhiều tài liệu:** file hash + document/source keys giữ phân biệt title trùng. Cần kiểm tra cập nhật file cùng path, retained passage versions và source lifecycle bằng integration/data audit.
- **Lineage:** mạnh ở file hash/document/page/citation; yếu ở mối quan hệ trực tiếp giữa event fields và exact quote; extraction conflict chưa có adjudication history.
- **Search/index:** B-tree cho một số trường; chưa có full text/trigram, chưa có query performance baseline. Đề xuất chỉ thêm search index sau khi xác định chỉ tìm dữ liệu verified và cách tokenize tiếng Việt.
- **AI/RAG:** giữ `content_drafts` cách ly khỏi event facts là đúng hướng. Chưa đủ căn cứ mở rộng LLM: chưa có response thành công từ pilot, chưa có đánh giá hallucination/citation quality. RAG không cần thiết trước khi evidence scope, rights và benchmark truy hồi rõ ràng.
- **Data serving:** dbt marts hiện là đầu ra dữ liệu, chưa có API. Trước khi làm frontend, cần chốt canonical schema, version/status semantics và API contract.
- **Migrations:** checksum ledger giúp phát hiện script đổi sau apply, nhưng bootstrap `init.sql` cũng được ghi ledger; DB cũ không có ledger sẽ chạy lại các script idempotent khi lần đầu migrate. Cần kiểm thử upgrade từ snapshot các schema cũ, rollback/forward policy và không sửa script đã được ledger áp dụng.

## 10. Roadmap theo mức ưu tiên

### P0 — xác minh chất lượng và an toàn dữ liệu

| Vấn đề / lý do | File/bảng | Giải pháp | Tiêu chí hoàn thành |
| --- | --- | --- | --- |
| Chưa có live DB audit; không biết counts/null/FK | `raw.*`, `app.*`, migrations | Lấy snapshot/DB test an toàn; chạy read-only inventory và orphan/NULL/duplicate checks | Báo cáo counts theo bảng + exceptions, xác định rõ thời điểm snapshot; không ghi/xóa dữ liệu |
| Event/date/page quality còn heuristic; log ghi hàng nghìn dropped items | `pdf_reader.py`, `adapters.py`, `classifier.py`, `validator.py`, `eval/` | Chọn holdout/quy trình ground truth được duyệt, đo OCR riêng, phân lớp missing: OCR/extraction/match | Cùng PDF/ground truth/version, có precision/recall/F1 + page and body/footnote checks; không chỉnh trên holdout |
| Grounding validator yếu trước publish | `etl/validate/validator.py`, `event_version_sources`, `source_passages` | Yêu cầu citation/quote đối chiếu được, kiểm trang/hash/version và status | Invalid citation/year/conflict bị chặn khỏi verified/publish; tests tái hiện |

### P1 — nền dữ liệu, duyệt và nền tảng website

| Vấn đề / lý do | File/bảng | Giải pháp | Tiêu chí hoàn thành |
| --- | --- | --- | --- |
| Hai schema `CSDL.md` và `sql/` khác đáng kể; bảng app/web chưa có DDL | `CSDL.md`, `sql/init.sql`, `sql/migrations/` | Chốt canonical model cùng chủ dự án; lập migration forward-only, tương thích IDs và version semantics | Fresh install + upgrade snapshot qua migration; schema docs/generated catalog khớp DB |
| Không có reviewer UI/API và conflict resolution | `etl/review.py`, `extraction_conflicts`, event/entity tables | Thiết kế actor, audit log, status transition và công cụ resolve/merge; chưa hợp nhất record mơ hồ tự động | Reviewer có thể xem nguồn/trang, xác minh/từ chối/giải quyết conflict; có audit trail và authorization |
| Chưa có backend/frontend dù product schema mô tả có website | `CSDL.md`, các verified marts | Sau khi chốt schema, xây API read-only cho verified event/figure/place + frontend | End-to-end user flow từ API đến UI; draft/unverified không xuất hiện |
| Reload/migration chưa được thử bằng DB live/clone | `etl/db.py`, loader, migrations | Restore backup vào DB test; chạy upgrade, ETL reload và kiểm verified preservation | Repeated ETL idempotent; verified unchanged; nguồn trùng title giữ riêng; FK/integrity queries sạch |
| Dedup/alias chưa có review merge | `event_aliases`, `figure_aliases`, `extraction_conflicts` | Chuẩn hóa alias, candidate matching, quyết định merge/split có lineage; review uncertain | Bộ regression có precision/recall duplicate; không gộp mơ hồ hoặc verified sai |
| LLM pilot chưa chạy thành công | `content.py`, `generate_content.py`, `content_drafts` | Chọn đúng document/chapter, provider availability và privacy approval; chạy pilot nhỏ | Citation/offset hợp lệ đo được, human-reviewed quality report; cache/idempotency xác nhận |

### P2 — tra cứu và trải nghiệm

| Vấn đề / lý do | File/bảng | Giải pháp | Tiêu chí hoàn thành |
| --- | --- | --- | --- |
| Chưa có search | schema verified + API/UI tương lai | Thiết kế PostgreSQL full-text/trigram theo tiếng Việt; index chỉ trên nội dung được phép công bố | Search relevance test trên truy vấn thực; latency được đo; kết quả có source/page |
| Chưa có observability/backup automation | logs/raw run tables/ops docs | Metrics run failures, OCR errors, migration/backup alert; restore rehearsal | Có dashboard/alert và restore test ghi nhận rõ ràng |
| dbt matching là keyword-year candidate | seeds/int models | Chấm chất lượng candidate, giữ nguồn candidate tách khỏi verified | dbt tests + review acceptance trên sample; không đưa unmatched/matched thô lên web |

### P3 — khả năng nâng cao, chỉ sau khi P0/P1 ổn định

| Vấn đề / lý do | File/bảng | Giải pháp | Tiêu chí hoàn thành |
| --- | --- | --- | --- |
| Chưa có bản đồ/lịch sử không gian | `places`, `place_names`, product boundary tables chưa migrate | Sau khi có source provenance và verified place, chuẩn hóa tọa độ/lớp địa giới | Mọi điểm map có nguồn/căn cứ; verified-only |
| Chưa có RAG/vector hoặc cá nhân hóa | Không có code/bảng hiện thực | Chỉ triển khai khi search baseline, rights và retrieval test sẵn sàng | Retrieval precision/recall và citation coverage đo được; không thay thế quy trình fact verification |
| Chưa có lesson/quiz/account | Chỉ được thiết kế trong `CSDL.md` | Làm theo product requirements sau API/schema thống nhất | Content/version/review rules rõ; quiz chỉ dùng event verified/published |

## 11. Tiêu chí thay đổi trạng thái

- **COMPLETED:** chức năng được kiểm chứng bằng test hoặc dữ liệu/flow thực tế; có bằng chứng tái lập.
- **PARTIAL:** có implementation nhưng thiếu kiểm thử end-to-end, độ phủ, vận hành hoặc thành phần tích hợp.
- **MISSING:** không tìm thấy implementation trong source/config đang audit.
- **BROKEN:** có implementation nhưng quan sát được lỗi tái lập; không dùng chỉ vì tính năng chưa tồn tại.
- **UNVERIFIED:** cần database/service/credential/dữ liệu không thể truy cập an toàn trong lần audit.

Các trạng thái áp dụng theo thành phần, không suy ra rằng cả dự án hoàn thiện khi một test hoặc một PDF chạy thành công.

## 12. Phạm vi và giới hạn của audit này

- Đã đọc file tracked và các source/untracked hiện có liên quan tới `etl`, `sql`, `dbt`, tests, CI, config, scripts, seeds, docs; kiểm tra các PDF local bằng `pdfinfo`, log/export/report local ở mức thống kê; tìm kiếm các dấu hiệu API/frontend/ORM/search/vector.
- Không đọc/tiết lộ secret values từ `.env`; chỉ liệt kê tên biến cấu hình.
- Không kết nối/chạy migration trên database: Docker PostgreSQL service đang `Exited`; vì vậy mọi số liệu dòng, null, duplicate, orphan FK và trạng thái relation hiện tại là **chưa xác minh**.
- Không chạy ETL, dbt build, test suite hay evaluator trong audit để tránh ghi database; chỉ dùng kết quả test/log đã lưu từ lần làm việc trước, được đánh dấu lịch sử.
- Không sửa source, SQL, migration, database hay dữ liệu. Thay đổi của nhiệm vụ này chỉ giới hạn ở README.
- Worktree đã có các thay đổi chưa commit trước khi audit bắt đầu; chúng được giữ nguyên, không được gán là thay đổi của tài liệu này.
