alter table app.event_version_sources
    add column if not exists passage_id bigint references raw.source_passages(id) on delete set null,
    add column if not exists source_quote text;

alter table app.figure_sources
    add column if not exists passage_id bigint references raw.source_passages(id) on delete set null,
    add column if not exists source_quote text;

alter table app.place_sources
    add column if not exists passage_id bigint references raw.source_passages(id) on delete set null,
    add column if not exists source_quote text;

create index if not exists idx_event_version_sources_passage
    on app.event_version_sources(passage_id);
create index if not exists idx_figure_sources_passage
    on app.figure_sources(passage_id);
create index if not exists idx_place_sources_passage
    on app.place_sources(passage_id);
