alter table app.admin_users
    add column if not exists email varchar(254);

create unique index if not exists idx_admin_users_email_lower
    on app.admin_users(lower(email))
    where email is not null;
