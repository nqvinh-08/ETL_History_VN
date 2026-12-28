-- Mục đích các bảng được tạo:
--   1. app.figure_aliases: Tên gọi khác của nhân vật, kèm nguồn và trạng thái duyệt.
--   2. app.event_aliases: Tên gọi khác của sự kiện đã được liên kết hoặc đang chờ duyệt.
--   3. app.event_versions.period_text: Lưu thời kỳ của sự kiện chưa có năm cụ thể để duyệt.

alter table app.event_versions add column if not exists period_text text;

create table if not exists app.figure_aliases (
    id bigserial primary key,
    figure_id bigint not null references app.figures(id) on delete cascade,
    alias_name text not null,
    normalized_name text not null,
    source_id bigint references app.sources(id) on delete set null,
    verification_status varchar(24) not null default 'needs_review'
        check (verification_status in ('needs_review', 'verified', 'rejected')),
    created_at timestamptz not null default now(),
    unique (figure_id, normalized_name, source_id)
);

create index if not exists idx_figure_aliases_normalized
    on app.figure_aliases(normalized_name);

create table if not exists app.event_aliases (
    id bigserial primary key,
    event_id bigint not null references app.events(id) on delete cascade,
    alias_name text not null,
    normalized_name text not null,
    source_id bigint references app.sources(id) on delete set null,
    verification_status varchar(24) not null default 'needs_review'
        check (verification_status in ('needs_review', 'verified', 'rejected')),
    created_at timestamptz not null default now(),
    unique (event_id, normalized_name, source_id)
);

create index if not exists idx_event_aliases_normalized
    on app.event_aliases(normalized_name);
