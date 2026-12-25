-- FILE: init.sql
-- Mục đích: Khởi tạo schema raw (dữ liệu thô & nhật ký ETL) và schema app (theo CSDL.md).
-- An toàn khi chạy nhiều lần (IF NOT EXISTS / ADD COLUMN IF NOT EXISTS), không xóa dữ liệu hiện có.

create schema if not exists raw;
create schema if not exists app;

-- ============================================================================
-- 1. SCHEMA APP (Đối chiếu CSDL.md - giữ tương thích ngược với bảng hiện có)
-- ============================================================================

-- Bảng nguồn tài liệu PDF: mỗi file PDF (theo file_hash) là một nguồn riêng biệt, cho phép trùng title giữa các file khác nhau
create table if not exists app.sources (
  id bigserial primary key,
  title varchar(300) not null,
  authors varchar(300),
  publisher varchar(300),
  edition varchar(100),
  published_year int,
  url text,
  file_hash varchar(64) unique,
  usage_scope varchar(20) default 'citation_only'
);
alter table app.sources add column if not exists edition varchar(100);
alter table app.sources add column if not exists url text;

create table if not exists app.periods (
  id int primary key,
  name varchar(120) not null unique,
  start_year int not null,
  end_year int not null,
  sort_order int not null
);

create table if not exists app.places (
  id int primary key,
  source_name varchar(200) not null unique,
  latitude numeric(9,6),
  longitude numeric(9,6),
  location_note text
);
alter table app.places add column if not exists location_note text;

create table if not exists app.place_names (
  id bigserial primary key,
  place_id int not null references app.places on delete cascade,
  name varchar(200) not null,
  name_type varchar(10) not null check (name_type in ('old', 'current', 'alias')),
  unique (place_id, name, name_type)
);

create table if not exists app.figures (
  id int primary key,
  name varchar(150) not null unique,
  description text
);
alter table app.figures add column if not exists description text;

create table if not exists app.events (
  id bigserial primary key,
  code varchar(40) not null unique,
  is_featured boolean not null default false,
  created_at timestamptz not null default now()
);
alter table app.events add column if not exists is_featured boolean not null default false;

create table if not exists app.event_versions (
  id bigserial primary key,
  event_id bigint not null references app.events on delete cascade,
  version_no int not null,
  status varchar(10) not null check (status in ('draft','pending','published','hidden')),
  title varchar(255) not null,
  summary text,
  content text,
  start_year int,
  start_month int,
  start_day int,
  end_year int,
  end_month int,
  end_day int,
  date_text varchar(120),
  date_certainty varchar(12) check (date_certainty in ('exact','approximate','unknown')),
  created_at timestamptz not null default now(),
  published_at timestamptz,
  unique (event_id, version_no)
);
alter table app.event_versions add column if not exists content text;
alter table app.event_versions add column if not exists start_month int;
alter table app.event_versions add column if not exists start_day int;
alter table app.event_versions add column if not exists end_year int;
alter table app.event_versions add column if not exists end_month int;
alter table app.event_versions add column if not exists end_day int;
alter table app.event_versions add column if not exists created_at timestamptz not null default now();
alter table app.event_versions add column if not exists published_at timestamptz;

create table if not exists app.event_version_places (
  event_version_id bigint references app.event_versions on delete cascade,
  place_id int references app.places,
  name_in_source varchar(200),
  primary key (event_version_id, place_id)
);
alter table app.event_version_places add column if not exists name_in_source varchar(200);

create table if not exists app.event_version_figures (
  event_version_id bigint references app.event_versions on delete cascade,
  figure_id int references app.figures,
  role_note varchar(150),
  primary key (event_version_id, figure_id)
);
alter table app.event_version_figures add column if not exists role_note varchar(150);

-- Bảng nguồn trích dẫn cho từng phiên bản sự kiện (cho phép printed_page NULL khi trang không đánh số)
create table if not exists app.event_version_sources (
  event_version_id bigint references app.event_versions on delete cascade,
  source_id bigint references app.sources,
  printed_page int,
  file_page int not null default 1,
  verified boolean not null default false,
  primary key (event_version_id, source_id, file_page)
);
alter table app.event_version_sources add column if not exists file_page int;

-- ============================================================================
-- 2. SCHEMA RAW (Dữ liệu thô đa tài liệu & Logging/Audit ETL)
-- ============================================================================

-- Bảng cũ giữ nguyên để tương thích ngược với các truy vấn cũ (nếu có)
create table if not exists raw.pdf_pages (
  printed_page int primary key,
  body text not null,
  footnotes text,
  loaded_at timestamptz default now()
);

-- Quản lý tài liệu PDF nguồn (hỗ trợ nhiều file, phát hiện thay đổi qua SHA-256)
create table if not exists raw.pdf_documents (
  id bigserial primary key,
  file_name text not null,
  file_path text not null,
  file_hash varchar(64) not null unique,
  file_size bigint not null default 0,
  source_id bigint references app.sources(id),
  title text,
  authors text,
  publisher text,
  published_year int,
  page_count int not null default 0,
  adapter_name varchar(64) not null,
  status varchar(24) not null default 'processed',
  last_processed_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

-- Nội dung từng trang của từng tài liệu PDF
create table if not exists raw.document_pages (
  id bigserial primary key,
  document_id bigint not null references raw.pdf_documents(id) on delete cascade,
  file_page int not null,
  printed_page int,
  printed_page_label varchar(30),
  body text not null,
  footnotes text,
  tables_json text,
  loaded_at timestamptz not null default now(),
  unique (document_id, file_page)
);

-- Nhật ký từng lần chạy ETL
create table if not exists raw.etl_runs (
  id bigserial primary key,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status varchar(32) not null default 'running',
  total_files int not null default 0,
  processed_files int not null default 0,
  skipped_files int not null default 0,
  failed_files int not null default 0,
  records_extracted int not null default 0,
  records_loaded int not null default 0,
  records_skipped int not null default 0,
  error_summary text
);

-- Nhật ký chi tiết từng file PDF trong mỗi lần chạy ETL
create table if not exists raw.etl_file_logs (
  id bigserial primary key,
  run_id bigint not null references raw.etl_runs(id) on delete cascade,
  file_name text not null,
  file_path text not null,
  file_hash varchar(64),
  file_size bigint not null default 0,
  adapter_name varchar(64),
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status varchar(32) not null,
  pages_total int not null default 0,
  pages_extracted int not null default 0,
  tables_extracted int not null default 0,
  records_extracted int not null default 0,
  records_loaded int not null default 0,
  records_skipped int not null default 0,
  error_stage varchar(32),
  error_message text
);
