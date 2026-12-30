# Security hardening plan

**Thời điểm:** 2026-12-28

Tài liệu này đánh giá các blocker security còn lại sau AUTH/RBAC source review. Không có migration, seed, DB write, Docker volume reset/change hoặc integration test ghi DB trong lượt này.

## Severity summary

| Mức | Vấn đề |
| --- | --- |
| **Critical** | Không có finding Critical đã xác nhận ở source. JWT secret không đạt yêu cầu là deployment blocker; app startup giờ fail-fast thay vì chỉ lỗi ở request. |
| **High** | Login brute-force/credential stuffing chưa có application/reverse-proxy rate limit. Token trong `localStorage` làm XSS trở thành account/session compromise. JWT secret chưa được provision bằng approved secret manager và cần start fail-fast. |
| **Medium** | Password policy còn độ dài đơn thuần; chưa có compromised-password check. CORS/security headers và centralized logging cần policy production. Refresh/logout/replay và cookie migration cần integration/security test. |
| **Low** | API docs chưa mô tả role; thêm security header/CSP policy cần cân nhắc với external map/font assets. |
| **Informational** | Audit redaction đã được củng cố; database error handling đang dùng generic messages. |

## 1. Login rate limiting and anti-brute-force

### Đánh giá

Không thấy application login throttle, account lockout hoặc reverse-proxy policy trong source. Đây là rủi ro **High** cho brute-force và credential stuffing.

### Khuyến nghị triển khai

- Ưu tiên distributed limiter ở reverse proxy/API gateway (IP/network và endpoint); thêm application fallback để không phụ thuộc một instance.
- Limit theo tổ hợp: IP/rate class và username normalized (không log username/password), với separate thresholds cho burst và window dài.
- Credential stuffing cần false-positive trade-off: không tiết lộ username tồn tại, không lockout chỉ theo username/IP một cách quá cứng.
- Progressive backoff/captcha only after thresholds, generic login error, audit/rate-limit metrics; alert on spikes/distributed patterns.
- Không dùng in-memory-only limiter cho multi-replica production.
- Login success should reset/decay relevant counters; rate limiter must not be bypassed by path/header variants.

### Điều kiện phê duyệt

Chốt proxy, shared store (Redis hoặc equivalent), thresholds, identifier privacy, retention, alert owner và bypass policy. Không mặc định lock account forever.

## 2. Token storage, XSS, CSP and cookie migration

### Đánh giá

Access/refresh token trong `localStorage` là **High**: successful XSS can read both. Refresh in memory/localStorage and FE 401 retry is convenient but increases theft impact.

### Khuyến nghị

- Short-term: strict CSP, dependency/XSS review, output encoding, token cleanup, short access lifetime. CSP should be deployment-tested with Leaflet/OpenStreetMap, fonts/icons and proxy assets.
- Preferred: backend sets refresh/access in HttpOnly, Secure, SameSite cookies if architecture permits; access in memory and refresh cookie HttpOnly. If refresh cookie is used, require CSRF protection (origin/referer checks and/or double-submit or framework CSRF token), `__Host-` cookie names, HTTPS and exact cookie Path.
- SameSite=Lax may fit same-origin Nginx proxy; cross-origin API/FE requires explicit CORS+CSRF/security review and normally SameSite=None; Secure.
- Cookie migration requires coordinated FE/API/logout/refresh changes and tests; it must not be partially deployed.

No source switch to cookies was made because it changes authentication contract and needs CSRF/security/proxy approval.

## 3. JWT secret provisioning and startup

### Đánh giá

Prior audit observed insufficient configured JWT secret. Runtime currently fails only in signing/verification request path. Source đã thêm startup fail-fast: process cannot start if `JWT_SECRET_KEY` <32 bytes.

### Provisioning

- Generate a random secret with approved secret manager/cryptographic generator; entropy, not just a 32-character slogan.
- Inject via environment/secret mount; never `.env` committed, frontend build, logs or docs. Existing `.env` không được sửa trong lượt này.
- Rotate on compromise and according to policy; define overlapping-key/versioning if session invalidation impact must be controlled.
- Startup check should also reject whitespace-only and too-short values. It is not a substitute for entropy/secret-quality review.
- Add liveness/readiness distinction: live process health, ready should include configuration/schema/dependency checks without exposing secrets.

## 4. Password policy and compromised-password checks

### Đánh giá

Backend password policy chỉ độ dài 12–1024; không có breached-password or composition policy. Đây là **Medium**. Argon2id is appropriate.

### Khuyến nghị

- Keep 12-character minimum; assess passphrase-friendly 14+ recommended policy; avoid forced punctuation-only composition.
- Reject NUL/control characters and known breach candidates. Compromised-password check should use k-anonymity/API where allowed; don't send full password.
- Privacy/legal/provider approval, outage/fail-open policy and latency need review. Fail closed for known compromised high-risk? Choose explicitly.
- Apply on create/bootstrap/password rotation and communicate generic failure.
- Consider MFA for privileged super_admin/admin in production.

No breached-password provider call or policy was implemented.

## 5. CORS, security headers, logging and errors

### Đánh giá

CORS origins come from environment and credentials are disabled. Source default has not been proven production-safe. Generic DB errors avoid SQL/secret detail.

### Source fixes

- Backend now emits baseline `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, `Permissions-Policy`.
- JWT startup fail-fast added.

### Remaining

- CSP/HSTS/TLS belong in reverse proxy/TLS termination. CSP must be tested against Nginx/static assets and Leaflet/OpenStreetMap.
- CORS allowlist should be exact, scheme/host/port strict, no wildcard; document dev vs prod.
- Avoid logging Authorization, passwords, refresh tokens, DB URLs and secret values. Correlation ID/request metadata needs allow/deny list.
- Login audit/rate-limit events should not log password or raw username at unsafe verbosity; account identifier retention needs policy.
- 401/403/422/500 bodies should remain generic and consistent.

## 6. Migration 005 clone conditions

Only owner-approved database clone, not current target:

1. Confirm clone identity and that it is isolated/disposable and not `su_viet`, `suviet`, `postgres`, templates or project production volume.
2. Verify snapshot/backup/restore; demonstrate restore and rollback/forward process.
3. Confirm migrations 001–004 dependencies and migration ledger.
4. Review 005 DDL and checksum/forward-only policy; migration changes beyond auth tables.
5. Confirm clone writable and least-privilege migration role separate from runtime role.
6. Set test-only JWT secret outside Git, isolated env and test DB URL.
7. Capture before/after catalog, migration ledger and 005 object checks.
8. Owner approval; no production or `.env` target writes.

## 7. PostgreSQL integration plan

Suite should run only on explicitly configured disposable clone and fail closed if:

- `WEB_TEST_DB_URL`/confirm/disposable/write-approval values absent or mismatched.
- database name matches known shared/system databases.
- transaction read-only or insufficient CREATE/privileges.

### Authentication

- Login success/failure; inactive/missing user; malformed hash; Argon2.
- Access expiry/wrong signature/wrong type.
- `/auth/me` live DB role/is_active.
- Logout revoke.

### Refresh

- Rotation success, old token replay, concurrent replay, expiry/revocation, user inactive.
- Verify only one rotation succeeds and a used token cannot mint a second pair.

### RBAC

- Each role on read/write/admin/user/audit operations.
- Direct endpoint 403/401 bypass attempts.
- Role change reflected on next request.

### Account management

- Create/update/lock/unlock; self role/self deactivate; last super_admin; whitelist/extra fields; username/null/empty.

### Audit and transactions

- Business+audit same transaction, rollback on audit failure, login/logout metadata.
- Verify no password/token/digest in audit or responses.

### Concurrency

- Concurrent role/status changes; last-super-admin preservation; refresh replay; advisory lock behavior.
- Concurrent two account updates should not create invalid state.

## 8. Files changed

- [backend/app/security.py](/home/vinh/Downloads/su-viet-etl/backend/app/security.py)
- [backend/app/main.py](/home/vinh/Downloads/su-viet-etl/backend/app/main.py)
- [backend/tests/test_api_contract.py](/home/vinh/Downloads/su-viet-etl/backend/tests/test_api_contract.py)
- [backend/tests/test_auth_schemas_config.py](/home/vinh/Downloads/su-viet-etl/backend/tests/test_auth_schemas_config.py)
- [docs/SECURITY_HARDENING_PLAN.md](/home/vinh/Downloads/su-viet-etl/docs/SECURITY_HARDENING_PLAN.md)

## 9. Remaining and approval conditions

Not completed because they require infrastructure or deployment decisions:

- Login limiter/lockout distributed store and thresholds.
- Cookie-based token migration and CSRF.
- CSP/HSTS/TLS and exact CORS policy.
- Secret-manager provisioning/rotation and entropy review.
- Compromised-password provider/privacy policy.
- Migration 005 clone and integration environment.
- PostgreSQL integration execution.

No `.env` was read for secret values or modified. No DB operation was performed.
