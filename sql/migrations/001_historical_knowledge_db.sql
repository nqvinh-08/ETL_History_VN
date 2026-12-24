-- Migration 001: Mở rộng Historical Knowledge Database (an toàn, không xóa dữ liệu hiện có)
-- Chạy được nhiều lần (idempotent).

create schema if not exists raw;
create schema if not exists app;

-- 1. Mở rộng app.sources
alter table app.sources add column if not exists source_type varchar(40) default 'book';
alter table app.sources add column if not exists reliability_tier varchar(30) default 'unverified';
alter table app.sources add column if not exists file_hash varchar(64);
alter table app.sources add column if not exists ingested_at timestamptz default now();
alter table app.sources add column if not exists processing_status varchar(24) default 'completed';

-- 2. Mở rộng app.places và bổ sung sequence cho id khi thêm động không qua CSV
create sequence if not exists app.places_id_seq;
alter table app.places alter column id set default nextval('app.places_id_seq');
select setval('app.places_id_seq', coalesce((select max(id) from app.places), 0) + 1, false);

alter table app.places add column if not exists region varchar(100);
alter table app.places add column if not exists historical_description text;
alter table app.places add column if not exists verification_status varchar(24) default 'needs_review';
alter table app.place_names add column if not exists period_note text;

create table if not exists app.place_sources (
  place_id int not null references app.places(id) on delete cascade,
  source_id bigint not null references app.sources(id) on delete cascade,
  printed_page int,
  file_page int,
  quote_text text,
  verification_status varchar(24) not null default 'needs_review',
  primary key (place_id, source_id, file_page)
);

-- 3. Mở rộng app.figures (hồ sơ nhân vật lịch sử đầy đủ) + sequence
create sequence if not exists app.figures_id_seq;
alter table app.figures alter column id set default nextval('app.figures_id_seq');
select setval('app.figures_id_seq', coalesce((select max(id) from app.figures), 0) + 1, false);

alter table app.figures add column if not exists birth_name varchar(150);
alter table app.figures add column if not exists courtesy_name varchar(150);
alter table app.figures add column if not exists aliases text;
alter table app.figures add column if not exists birth_year int;
alter table app.figures add column if not exists death_year int;
alter table app.figures add column if not exists hometown varchar(200);
alter table app.figures add column if not exists origin text;
alter table app.figures add column if not exists family_background text;
alter table app.figures add column if not exists biography text;
alter table app.figures add column if not exists titles_positions text;
alter table app.figures add column if not exists dynasty_or_period varchar(200);
alter table app.figures add column if not exists historical_role text;
alter table app.figures add column if not exists contributions text;
alter table app.figures add column if not exists verification_status varchar(24) default 'needs_review';

create table if not exists app.figure_sources (
  figure_id int not null references app.figures(id) on delete cascade,
  source_id bigint not null references app.sources(id) on delete cascade,
  printed_page int,
  file_page int not null default 1,
  quote_text text,
  verification_status varchar(24) not null default 'needs_review',
  primary key (figure_id, source_id, file_page)
);

-- 4. Triều đại lịch sử (app.dynasties) & liên kết
create table if not exists app.dynasties (
  id bigserial primary key,
  name varchar(150) not null unique,
  start_year int,
  end_year int,
  founder varchar(150),
  rulers text,
  capital varchar(150),
  founding_context text,
  ending_context text,
  verification_status varchar(24) not null default 'needs_review',
  created_at timestamptz not null default now()
);

create table if not exists app.dynasty_sources (
  dynasty_id bigint not null references app.dynasties(id) on delete cascade,
  source_id bigint not null references app.sources(id) on delete cascade,
  printed_page int,
  file_page int not null default 1,
  quote_text text,
  verification_status varchar(24) not null default 'needs_review',
  primary key (dynasty_id, source_id, file_page)
);

create table if not exists app.event_version_dynasties (
  event_version_id bigint not null references app.event_versions(id) on delete cascade,
  dynasty_id bigint not null references app.dynasties(id) on delete cascade,
  primary key (event_version_id, dynasty_id)
);

-- 5. Mở rộng app.event_versions (thông tin tổng quan sâu & kiểm soát chất lượng)
alter table app.event_versions add column if not exists other_names text;
alter table app.event_versions add column if not exists event_type varchar(60);
alter table app.event_versions add column if not exists location_text text;
alter table app.event_versions add column if not exists context text;
alter table app.event_versions add column if not exists root_cause text;
alter table app.event_versions add column if not exists direct_cause text;
alter table app.event_versions add column if not exists objectives text;
alter table app.event_versions add column if not exists forces text;
alter table app.event_versions add column if not exists direct_result text;
alter table app.event_versions add column if not exists long_term_impact text;
alter table app.event_versions add column if not exists historical_significance text;
alter table app.event_versions add column if not exists historical_lessons text;
alter table app.event_versions add column if not exists parent_event_id bigint references app.events(id);
alter table app.event_versions add column if not exists verification_status varchar(24) default 'needs_review';
alter table app.event_versions add column if not exists has_conflict boolean not null default false;
alter table app.event_versions add column if not exists conflict_note text;

-- 6. Diễn biến sự kiện theo từng mốc / giai đoạn (app.event_timelines)
create table if not exists app.event_timelines (
  id bigserial primary key,
  event_version_id bigint not null references app.event_versions(id) on delete cascade,
  sequence_no int not null,
  time_text varchar(150),
  start_year int,
  start_month int,
  start_day int,
  end_year int,
  location varchar(255),
  details text not null,
  raw_excerpt text,
  normalized_summary text,
  participants text,
  participant_roles text,
  key_actions text,
  forces text,
  stage_result text,
  source_id bigint references app.sources(id),
  printed_page int,
  file_page int,
  verification_status varchar(24) not null default 'needs_review',
  unique (event_version_id, sequence_no, source_id, file_page)
);

-- 7. Quan hệ giữa các sự kiện (trước/sau, nguyên nhân-kết quả, sự kiện thành phần)
create table if not exists app.event_relations (
  id bigserial primary key,
  source_event_id bigint not null references app.events(id) on delete cascade,
  target_event_id bigint not null references app.events(id) on delete cascade,
  relation_type varchar(30) not null check (relation_type in ('parent_of', 'precedes', 'causes', 'related_to')),
  evidence_text text,
  source_id bigint references app.sources(id),
  printed_page int,
  file_page int,
  unique (source_event_id, target_event_id, relation_type)
);

-- 8. Theo dõi mâu thuẫn thông tin giữa các tài liệu
create table if not exists app.extraction_conflicts (
  id bigserial primary key,
  entity_type varchar(30) not null,
  entity_key varchar(120) not null,
  field_name varchar(60) not null,
  existing_value text,
  incoming_value text,
  existing_source_id bigint references app.sources(id),
  incoming_source_id bigint references app.sources(id),
  printed_page int,
  file_page int,
  status varchar(24) not null default 'needs_review',
  note text,
  created_at timestamptz not null default now()
);

-- 9. Bổ sung retry tracking vào raw.pdf_documents
alter table raw.pdf_documents add column if not exists retry_count int not null default 0;
alter table raw.pdf_documents add column if not exists last_error text;

-- 10. Indexes tối ưu tìm kiếm
create index if not exists idx_event_versions_year_type on app.event_versions(start_year, event_type);
create index if not exists idx_event_versions_status on app.event_versions(status, verification_status);
create index if not exists idx_event_timelines_ev on app.event_timelines(event_version_id, sequence_no);
create index if not exists idx_figures_name on app.figures(name);
create index if not exists idx_dynasties_name on app.dynasties(name);
create index if not exists idx_places_name on app.places(source_name);
create index if not exists idx_pdf_docs_status on raw.pdf_documents(status);
