-- Mục đích:
--   1. app.admin_users: tài khoản và vai trò quản trị nền tảng web.
--   2. app.admin_refresh_tokens: hash refresh token dùng để thu hồi/đổi token.
--   3. app.admin_audit_logs: nhật ký thay đổi của người quản trị.
--   4. app.events.admin_archived_at: soft archive sự kiện mà không xóa dữ liệu ETL.
--   5. app.figures/app.places.admin_overrides: lưu bản sửa quản trị riêng, không ghi đè nội dung ETL.

alter table app.events
    add column if not exists admin_archived_at timestamptz;

alter table app.figures
    add column if not exists admin_overrides jsonb not null default '{}'::jsonb,
    add column if not exists admin_archived_at timestamptz,
    add column if not exists admin_override_status varchar(24) not null default 'needs_review'
        check (admin_override_status in ('needs_review', 'verified', 'rejected'));

alter table app.places
    add column if not exists admin_overrides jsonb not null default '{}'::jsonb,
    add column if not exists admin_archived_at timestamptz,
    add column if not exists admin_override_status varchar(24) not null default 'needs_review'
        check (admin_override_status in ('needs_review', 'verified', 'rejected'));

create table if not exists app.admin_users (
    id bigserial primary key,
    username varchar(254) not null unique,
    display_name varchar(120) not null,
    password_hash text not null,
    role varchar(20) not null
        check (role in ('super_admin', 'admin', 'editor', 'viewer')),
    is_active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    last_login_at timestamptz
);

create table if not exists app.admin_refresh_tokens (
    token_hash varchar(64) primary key,
    user_id bigint not null references app.admin_users(id) on delete cascade,
    expires_at timestamptz not null,
    created_at timestamptz not null default now(),
    revoked_at timestamptz
);
create index if not exists idx_admin_refresh_tokens_user
    on app.admin_refresh_tokens(user_id, expires_at);

create table if not exists app.admin_audit_logs (
    id bigserial primary key,
    actor_id bigint references app.admin_users(id) on delete set null,
    action varchar(80) not null,
    entity_type varchar(40) not null,
    entity_key varchar(200) not null,
    before_data jsonb,
    after_data jsonb,
    remote_addr inet,
    user_agent varchar(500),
    created_at timestamptz not null default now()
);
create index if not exists idx_admin_audit_logs_created
    on app.admin_audit_logs(created_at desc);
create index if not exists idx_admin_audit_logs_entity
    on app.admin_audit_logs(entity_type, entity_key, created_at desc);
