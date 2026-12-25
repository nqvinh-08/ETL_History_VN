-- Migration 002: Sửa ràng buộc bảng nguồn tài liệu & bảng trích dẫn sự kiện (idempotent, chỉ đổi PK khi cần)
-- Mục đích các bảng được sửa:
--   1. app.sources: Lưu thông tin từng tài liệu PDF nguồn; tách nguồn theo file_hash (không gộp khi 2 PDF trùng tiêu đề).
--   2. app.event_version_sources: Lưu trích dẫn trang nguồn cho từng phiên bản sự kiện; cho phép printed_page NULL khi trang không đánh số in.

alter table app.sources drop constraint if exists sources_title_key;
alter table app.sources add column if not exists file_hash varchar(64);
create unique index if not exists idx_app_sources_file_hash on app.sources(file_hash) where file_hash is not null;

alter table app.event_version_sources add column if not exists file_page int;
update app.event_version_sources set file_page = coalesce(file_page, printed_page, 1) where file_page is null;
alter table app.event_version_sources alter column file_page set default 1;
alter table app.event_version_sources alter column file_page set not null;
alter table app.event_version_sources alter column printed_page drop not null;

do $$
declare
  pk_name text;
  pk_cols text;
begin
  select c.conname,
         string_agg(a.attname, ',' order by u.ord)
    into pk_name, pk_cols
    from pg_constraint c
    join pg_class t on t.oid = c.conrelid
    join pg_namespace n on n.oid = t.relnamespace
    join unnest(c.conkey) with ordinality as u(attnum, ord) on true
    join pg_attribute a on a.attrelid = t.oid and a.attnum = u.attnum
   where n.nspname = 'app'
     and t.relname = 'event_version_sources'
     and c.contype = 'p'
   group by c.conname;

  if pk_cols is distinct from 'event_version_id,source_id,file_page' then
    if pk_name is not null then
      execute format('alter table app.event_version_sources drop constraint %I', pk_name);
    end if;
    alter table app.event_version_sources add primary key (event_version_id, source_id, file_page);
  end if;
end $$;
