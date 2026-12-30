# Final source review — AUTH/RBAC

**Thời điểm:** 2026-12-28

## Executive summary

Source review đã hoàn thành ở mức không chạm database. Không phát hiện bypass RBAC rõ ràng trong các protected admin route; authentication route công khai được giới hạn ở login/refresh/logout. Các điểm cần attention gồm thiếu login rate limiting, token lưu trong `localStorage`, JWT secret hiện tại không hợp lệ, và phần lớn xác minh runtime vẫn bị chặn do thiếu migration 005/isolated DB.

Không có migration, seed, hoặc lệnh ghi database nào được chạy.

## Severity classifications

### Critical

- Không có finding Critical có thể xác nhận ở source review.
- Runtime JWT cấu hình hiện tại dài 14 bytes và backend từ chối ký/giải mã token dưới 32 bytes. Đây là deployment blocker; không phải bypass auth và không được cố đổi secret trong repository.

### High

- **Không có login rate limiting/lockout trong source.** Login brute-force có thể bị thử liên tục. Cần reverse proxy/application rate limit và chính sách lockout có xác nhận; chưa cấu hình trong repository.
- **Access/refresh token lưu trong `localStorage`.** Nếu XSS xảy ra, kẻ tấn công có thể đọc token. Cần đánh giá CSP/XSS và cân nhắc cookie HttpOnly/SameSite.

### Medium

- **Password policy hiện chỉ enforce độ dài tối thiểu 12/tối đa 1024**, chưa có policy complexity/compromised-password check. Độ dài 12 là nền tốt nhưng production cần policy có phê duyệt.
- **Refresh replay và concurrent refresh chưa xác minh trên DB isolated.** Source dùng `with connection.transaction()` và lock refresh row; unit/integration chưa đủ để xác nhận race ở PostgreSQL.
- **Không có response-model declarations cho nhiều admin endpoint.** Contract chủ yếu phụ thuộc dict/SQL row, nên có nguy cơ drift; không phát hiện trả secret hiện tại.
- **Frontend lưu role/UI theo state sau `/auth/me`; đây là UX guard, backend vẫn là authority.** Role-based UI đã được bổ sung cho menu và CRUD, nhưng route/action UI cần kiểm thử FE đầy đủ.
- **CORS origins hiện lấy environment và middleware không cho credentials.** Không thấy origin `*` trong source mặc định, nhưng deployment override vẫn cần được duyệt.

### Low

- **Refresh/logout không có bearer auth dependency**: đây là possession-based flow; refresh/logout hợp lệ khi có refresh token. Cần anti-CSRF/replay policy phù hợp.
- **API docs không mô tả role trên từng operation**; security scheme xuất hiện nhưng không có mô tả role trên response contract.

### Informational

- Access token JWT role không được tin cậy cho authorization; `get_current_admin` reload role/is_active từ DB mỗi request.
- Logout revoke refresh token trong transaction và clears FE session.
- Error handling database dùng generic 500/503 messages; không thấy SQL/detail/secret leak trong handler.

## Endpoint and RBAC findings

Không phát hiện protected admin endpoint thiếu role dependency ở source audit. Authentication:

- `/auth/login`, `/auth/refresh`, `/auth/logout` là public theo thiết kế.
- `/auth/me` dùng `get_current_admin`.
- Dashboard/read/data-quality/ETL/source/page/map routes require read roles.
- General write routes require write roles.
- Verify/archive/publish/audit require admin roles.
- User create/list/update require super_admin.

Direct HTTP access không vượt RBAC khi dependency được FastAPI resolve. Backend remains authoritative; FE chỉ che UI.

## Authentication findings

- Access token type/signature/expiry được decode và require `sub`, `exp`, `iat`, `type`.
- Wrong signature/expiry/wrong type tests exist.
- `get_current_admin` reloads role and active state from DB, so role changes should affect the next protected request.
- Inactive/missing user returns 401.
- Refresh row is revoked and a new refresh/access pair is issued in an explicit transaction.
- Refresh replay/concurrent replay cannot be fully confirmed without isolated PostgreSQL integration.
- Login and audit/token writes are within the request connection transaction context; explicit business operations use `connection.transaction()`.

## Account-management findings

- Create/update payload uses Pydantic strict models and user-update whitelist; extra fields are forbidden.
- Username whitespace/null/empty and embedded spaces are rejected; display name trims and rejects blank.
- API create role is limited to `admin/editor/viewer`, cannot create `super_admin`.
- Update cannot change self role and cannot deactivate self.
- Last active super_admin cannot be deactivated/demoted.
- Super-admin management uses an advisory transaction lock and actor re-check.
- Concurrent role/status changes need isolated PostgreSQL integration to prove locking behavior under real MVCC.

## Transaction and audit findings

- User/account, event/figure/place, and review operations audited inside explicit `connection.transaction()`.
- Login and logout use request/explicit transaction scopes so audit/credential writes should roll back together when the connection context raises.
- Audit failure is not silently swallowed.
- Source cannot fully prove audit and business operation commit/rollback behavior without isolated integration.

## API-contract and secret exposure findings

- No password hash or refresh token digest was found in account responses.
- Login returns public user fields plus access/refresh tokens.
- Audit redaction has been strengthened for `token_hash`, camelCase token fields, API-key variants and secrets.
- Database errors are normalized to generic messages.
- Request validation responses contain field names/messages, not SQL/secret values.

## Security configuration findings

- JWT `_require_signing_key` rejects secrets shorter than 32 bytes.
- The currently configured deployment secret observed in prior audit is not adequate.
- CORS uses configured origins and does not allow credentials.
- Access/refresh lifetimes are bounded by environment validation.
- No application login rate limiter was found.
- Password hash is Argon2id; refresh tokens are stored as SHA-256 digests.
- Audit logging exists, but centralized secret-safe log policy/rate-limit/lockout require deployment review.

## Frontend findings and source fixes

- Login, refresh, logout and `/auth/me` are called in [frontend/src/auth.tsx](/home/vinh/Downloads/su-viet-etl/frontend/src/auth.tsx) and [frontend/src/api.ts](/home/vinh/Downloads/su-viet-etl/frontend/src/api.ts).
- Tokens are stored in `localStorage`; 401 triggers refresh and session-expiry handling.
- 403 is rendered as forbidden rather than silently logging out.
- ProtectedRoute verifies `/auth/me` and role.
- Role-based navigation and CRUD mutation visibility were added; backend dependencies remain authoritative.
- Concurrent refresh calls are coalesced to avoid issuing multiple refresh rotations for one 401 batch.

## Source fixes made

- Expanded audit-data redaction for normalized sensitive keys including token hash/digest, access/refresh camelCase fields and API/secret variants.
- Added role state to FE auth context and `/auth/me` role propagation.
- Filtered users/audit navigation by role.
- Restricted add/edit/archive visibility in admin records UI by role.
- Deduplicated concurrent FE refresh requests.

## Test results

PHASE 2 source-level regression: 61 backend tests passed (including login limiter/config bounds, JWT claim and migration/Nginx static checks). Frontend 8 tests passed and production build passed.

Backend safe unit tests:

```text
47 passed
```

Frontend:

```text
8 tests passed
```

Frontend production build passed `tsc --noEmit && vite build`.

No integration tests, migration, seed, or database writes were run.

## Files changed

- [backend/app/api/admin.py](/home/vinh/Downloads/su-viet-etl/backend/app/api/admin.py)
- [backend/tests/test_admin_account_safety.py](/home/vinh/Downloads/su-viet-etl/backend/tests/test_admin_account_safety.py)
- [frontend/src/types.ts](/home/vinh/Downloads/su-viet-etl/frontend/src/types.ts)
- [frontend/src/auth.tsx](/home/vinh/Downloads/su-viet-etl/frontend/src/auth.tsx)
- [frontend/src/admin.tsx](/home/vinh/Downloads/su-viet-etl/frontend/src/admin.tsx)
- [frontend/src/api.ts](/home/vinh/Downloads/su-viet-etl/frontend/src/api.ts)
- [frontend/src/public.test.tsx](/home/vinh/Downloads/su-viet-etl/frontend/src/public.test.tsx)
- [docs/AUTH_RBAC_FINAL_REVIEW.md](/home/vinh/Downloads/su-viet-etl/docs/AUTH_RBAC_FINAL_REVIEW.md)

## Issues not verifiable without approved environment

- Live login, `/auth/me`, inactive user, refresh replay and role change propagation.
- PostgreSQL transaction/rollback and concurrent last-super-admin/account-update behavior.
- Isolated integration RBAC and audit.
- Actual JWT secret entropy and CORS deployment override.
- Login brute-force/rate limiting and lockout behavior.
- Browser XSS/CSP impact and HttpOnly/SameSite alternative.

## Preconditions for database deployment

1. Confirm canonical database and separate it from the `.env` Superset target/project Compose volume.
2. Approve backup/restore and rollback plan for migration 005.
3. Provision a new JWT secret of at least 32 bytes through secret management/environment.
4. Configure an isolated writable disposable test database for integration tests.
5. Apply 005 only in the approved target/maintenance process.
6. Seed/bootstrap an account only through approved operational procedure.
7. Verify login, refresh rotation/replay, logout, inactive user, role changes and RBAC in isolated integration.
8. Configure and test login rate limiting/lockout, CSP, CORS and token storage before production.

## PHASE 2 updates

- Authentication module in this repository is `backend/app/security.py` and `backend/app/api/admin.py`; no `backend/app/auth.py` exists.
- JWT access decoding now requires `role` and rejects unknown roles. Startup fail-fast for short JWT secrets remains.
- Login has an in-memory per-account/per-IP limiter. This is suitable for single-process/source tests, not distributed replica protection; production requires shared/distributed control at proxy/API gateway.
- Login failures use generic 401 to avoid account enumeration and emit sanitized operational logs; raw password/token values are not logged.
- Cookie/CSRF migration was not applied in-place; it requires coordinated backend/frontend/proxy and CSRF tests.
- Refresh replay/concurrency and live inactive-role behavior remain PostgreSQL integration BLOCKED.
