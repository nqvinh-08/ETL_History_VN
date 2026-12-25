-- Migration 002: Sửa ràng buộc bảng nguồn tài liệu & bảng trích dẫn sự kiện
-- Mục đích các bảng được sửa:
--   1. app.sources: Lưu thông tin từng tài liệu PDF nguồn; tách nguồn theo file_hash (không gộp khi 2 PDF trùng tiêu đề).
--   2. app.event_version_sources: Lưu trích dẫn trang nguồn cho từng phiên bản sự kiện; cho phép printed_page NULL khi trang không đánh số in.

alter table app.sources drop constraint if exists sources_title_key;
alter table app.sources add column if not exists file_hash varchar(64);
create unique index if not exists idx_app_sources_file_hash on app.sources(file_hash) where file_hash is not null;

-- Bổ sung file_page
alter table app.event_version_sources
add column if not exists file_page int;

-- Backfill dữ liệu
update app.event_version_sources
set file_page = coalesce(file_page, printed_page, 1)
where file_page is null;

-- Bắt buộc file_page có dữ liệu
alter table app.event_version_sources
alter column file_page set default 1;

alter table app.event_version_sources
alter column file_page set not null;

-- Xóa tất cả PRIMARY KEY hiện tại
do $$
declare
    pk_name text;
begin
    select conname
    into pk_name
    from pg_constraint
    where conrelid = 'app.event_version_sources'::regclass
      and contype = 'p';

    if pk_name is not null then
        execute format(
            'ALTER TABLE app.event_version_sources DROP CONSTRAINT %I',
            pk_name
        );
    end if;
end $$;

-- Tạo PRIMARY KEY mới
alter table app.event_version_sources
add primary key (event_version_id, source_id, file_page);

-- printed_page được phép NULL
alter table app.event_version_sources
alter column printed_page drop not null;