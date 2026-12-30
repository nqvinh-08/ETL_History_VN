# Migration 005 review

## Objects

005 creates:

- `app.admin_users`
- `app.admin_refresh_tokens`
- `app.admin_audit_logs`

It adds:

- `app.events.admin_archived_at`
- `app.figures.admin_overrides`, `admin_archived_at`, `admin_override_status`
- `app.places.admin_overrides`, `admin_archived_at`, `admin_override_status`

## Backend/Auth/RBAC compatibility

Backend login/current-user/user-management/refresh/audit SQL references the three admin tables. General/public admin SQL references archive/override columns.

Source compatibility: **PASS**.

Live database compatibility: **NOT TESTED/BLOCKED** because 005 objects are absent and no approved clone exists.

## Constraints

- Admin role check includes super_admin/admin/editor/viewer.
- Username unique.
- Refresh token hash PK and user FK on delete cascade.
- Audit actor FK on delete set null.
- Override status check.
- Override JSON defaults and not-null.

## Idempotency

- Tables use `create table if not exists`.
- Columns use `add column if not exists`.
- Indexes use `create index if not exists`.

This is not proof of safe convergence for partially applied objects or altered legacy objects.

## Risks

- No down/rollback migration.
- Failure during later statements can leave partial application.
- 005 should not be executed until dependencies, backup/restore/forward rollback and target have owner approval.
- Applying 005 changes app serving schema beyond auth tables.

## Required isolated validation

- Fresh apply.
- Second apply.
- Snapshot/rollback/forward plan.
- Catalog diff.
- Backend readiness/login/RBAC tests.
- No live `su_viet` execution.
