alter table app.content_drafts
    add column if not exists workflow_state varchar(20) not null default 'Draft',
    add column if not exists reviewer_id bigint references app.admin_users(id) on delete set null,
    add column if not exists submitted_at timestamptz,
    add column if not exists reviewed_at timestamptz,
    add column if not exists published_at timestamptz,
    add column if not exists revision_of bigint references app.content_drafts(id) on delete set null;

alter table app.content_drafts drop constraint if exists content_drafts_workflow_state_check;
alter table app.content_drafts add constraint content_drafts_workflow_state_check
    check (workflow_state in ('Draft','Submitted','In review','Approved','Rejected','Published','Archived'));
