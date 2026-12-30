# Security regression report

## Source tests

JWT claim/signature/expiry and startup secret checks: source tests pass.

RBAC/live role unit checks: pass source.

Login limiter and JWT/Nginx static checks: pass.

Quiz answer sanitization/scoring: pass source.

## Severity

- **Critical:** live JWT provision/rotation and migration/auth live not verified. No source Critical bypass confirmed.
- **High:** distributed login protection absent; localStorage XSS exposure; cookie/CSRF migration unresolved.
- **Medium:** live refresh replay/concurrency, audit/transaction integration, CORS deployment and compromised-password policy.
- **Low:** API role docs and response-model consistency.

Live security E2E remains BLOCKED.
