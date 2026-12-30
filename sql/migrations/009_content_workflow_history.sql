alter table app.content_drafts
    add column if not exists submitted_by bigint references app.admin_users(id) on delete set null;

create table if not exists app.content_draft_workflow_history (
    id bigserial primary key,
    draft_id bigint not null references app.content_drafts(id) on delete cascade,
    actor_id bigint references app.admin_users(id) on delete set null,
    from_state varchar(20),
    to_state varchar(20) not null
        check (to_state in ('Draft','Submitted','In review','Approved','Rejected','Published','Archived')),
    note text,
    created_at timestamptz not null default now()
);

create index if not exists idx_content_draft_workflow_history_draft
    on app.content_draft_workflow_history(draft_id, created_at, id);
