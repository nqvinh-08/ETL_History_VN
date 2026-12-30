# Admin account implementation and safe rollout plan

**Observed:** 2026-12-28  
**Current outcome:** implementation prepared and unit-tested; **no migration or seed has been run and no Admin account has been created**.

## Findings and status

| Area | Status | Evidence / remaining condition |
| --- | --- | --- |
| Authentication schema | **PASS in source / BLOCKED in database** | Login, current-user lookup, user management, refresh tokens and audit use `app.admin_users`, `app.admin_refresh_tokens`, and `app.admin_audit_logs`. The `.env` database has none of these tables. `app.users` also does not exist and will not be added. |
| Migration | **BLOCKED** | `005_web_admin_security.sql` exists but is not in the database migration ledger. It creates admin users/tokens/audit tables and adds event archive and figure/place override columns queried by backend endpoints. It was not edited or run. |
| Migration dependency | **PASS in source / BLOCKED for rollout** | Migration 005 alters `app.events`, `app.figures`, and `app.places`, which are created by the existing base/001–004 migrations. Its refresh-token and audit tables reference `app.admin_users` created earlier in the same migration. The existing migration runner applies pending files in sorted order. There is no separate Authentication migration; no new migration is needed for the development seed. Do not seed before migration 005. |
| Development seed implementation | **PASS in source / BLOCKED for execution** | `app.cli seed-admin` reads `ADMIN_PASSWORD` from the process environment, requires an explicit database-name confirmation, checks for `app.admin_users`, hashes via the existing Argon2id hasher, inserts username `admin`, display name `Sử Việt Administrator`, role `admin`, active `true`, and does not change an existing matching account/password. No database was seeded. |
| Password rotation | **PASS in source / BLOCKED for execution** | `app.cli set-admin-password` prompts twice, hashes the new password, confirms the database name, and updates only the selected account. It was not run. |
| JWT | **BLOCKED** | The current `.env` JWT signing key is shorter than the backend minimum of 32 bytes. Login cannot issue a token until an adequately sized secret is provisioned outside Git/README and the backend process is restarted with it. Secret value is intentionally not recorded. |
| Login API | **PASS in source / BLOCKED for live login** | `POST /api/v1/admin/auth/login` authenticates by username only. Email login is not implemented. Live authentication cannot be tested without migration, a seeded account, a writable approved database and a valid JWT key. |
| `/auth/me` | **PASS in source / BLOCKED for live validation** | `GET /api/v1/admin/auth/me` validates the bearer JWT and reloads an active `app.admin_users` row. No real token/account exists to test. |
| RBAC | **PASS in source / BLOCKED for live validation** | All protected admin routes use role dependencies: all roles can read, `editor`/`admin`/`super_admin` can perform general writes, review/publish and audit-log access are restricted to `admin`/`super_admin`, and user management is restricted to `super_admin`. Unit checks cover super-admin-only authorization, live-role lookup, last-super-admin protection, session revocation and audit behavior; full API authorization still needs integration tests on an isolated migrated database. |
| README | **PASS** | The Authentication/Admin section documents schema, JWT setup, routes, role capabilities, guarded migration order, environment-only seed password, idempotency, password rotation, and the fact that no demo account is currently confirmed created. No password is stored in the repository. |
| Canonical database and write safety | **BLOCKED** | `.env` selects `su_viet`, but it is not confirmed as the project's canonical system of record. Read-only inspection reports `transaction_read_only=on`, migration 005 absent, and role `superset` has superuser privileges. `WEB_TEST_DB_URL`/`TEST_DB_URL` are not configured. |

## Current database evidence

Read-only connection to the `.env` target on 2026-12-28 confirmed:

- Database `su_viet`, role `superset`.
- Transaction read-only setting: `on`.
- Role has PostgreSQL superuser privileges; no write attempt was made.
- `app.admin_users`, `app.admin_refresh_tokens`, `app.admin_audit_logs`, and `app.users` are absent.
- Migration ledger includes `init.sql`, migrations 001–004; migration 005 is absent.
- Since `app.admin_users` is absent, whether username `admin` already exists cannot be queried. No account ID exists to report.

The configured database remains **not confirmed canonical**. The project Compose volume was not inspected, mounted, started, or changed.

## Prepared seed and password-change commands

Run only after the owner has confirmed the canonical database, approved a tested backup/restore plan and migration, provisioned a valid JWT key, and enabled writes through the approved operational procedure:

```bash
read -rsp "Development admin password: " ADMIN_PASSWORD
printf '\n'
export ADMIN_PASSWORD
PYTHONPATH=backend python3 -m app.cli seed-admin --confirm-database CANONICAL_DATABASE_NAME
unset ADMIN_PASSWORD
```

The seed command does not apply schema changes. It exits without creating the account if migration 005 is missing. Re-running it for an existing case-insensitive `admin` username leaves the stored password and account fields unchanged.

Change a password only via the explicit interactive command on the approved writable target:

```bash
PYTHONPATH=backend python3 -m app.cli set-admin-password \
  --username admin --confirm-database CANONICAL_DATABASE_NAME
```

The supplied development password is deliberately not copied into README, source, reports, shell commands, or logs. It was not set as `ADMIN_PASSWORD` or used by the seed.

## Validation performed

- Unit tests use a mocked connection only; they prove the seed requires `ADMIN_PASSWORD`, requires the confirmed database, rejects absent migration tables, hashes rather than inserts plaintext, writes the requested role/display name/active flag, and leaves an existing account/password unchanged.
- Security unit tests verify Argon2id output, password verification, and JWT signing/decoding with an isolated in-memory test key.
- CLI `--help` was checked; no seed, migration, database write, volume operation, or account login was attempted.
- Latest safe unit test command: `PYTHONPATH=backend .venv312/bin/python -m pytest -q backend/tests/test_admin_account_safety.py backend/tests/test_auth_schemas_config.py backend/tests/test_admin_seed_cli.py backend/tests/test_security.py backend/tests/test_api_contract.py backend/tests/test_config.py backend/tests/test_public_events_unit.py` — **47 passed**. No integration tests, migration, seed, or database writes were run.

## Owner approvals required before deployment

1. Identify and confirm the canonical PostgreSQL database; explicitly distinguish it from the `.env` target and the project Compose volume.
2. Approve an operational backup and demonstrate a restore to an isolated clone before migration.
3. Review migration 005's DDL/dependencies and approve applying it to the canonical target in a maintenance window. It changes app schema beyond account tables; do not run the general migration/ETL path without understanding all pending migrations.
4. Provision a new `JWT_SECRET_KEY` of at least 32 bytes in the secret manager/environment. Do not reuse the short current value or commit the replacement.
5. Grant write access only through the approved database/service procedure; do not bypass read-only mode ad hoc.
6. Supply `ADMIN_PASSWORD` securely to the seed process. After success, record the returned account ID in the deployment record, not the password in Git.
7. Test username login with the environment password, JWT validation at `/api/v1/admin/auth/me`, Admin Dashboard access, and viewer/editor/admin RBAC in a migrated isolated database first.
8. Rotate the development password before production, remove/unset `ADMIN_PASSWORD`, and use named individual accounts rather than shared demo credentials.

