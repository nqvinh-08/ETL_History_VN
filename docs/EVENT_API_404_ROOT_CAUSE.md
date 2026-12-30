# Event API 404 — root cause and verification

**Observed:** 2026-12-28  
**Current status:** the 404 routing fault is fixed in the Vite development configuration. The Public API now reaches the Sử Việt backend, where the request is blocked by the already-known missing migration 005. No production database changes were made.

## Root cause

The browser's failing request was:

```text
GET http://127.0.0.1:5173/api/v1/events?page=1&page_size=4&sort=newest
HTTP 404
{"detail":"Not Found"}
```

The frontend generated the correct same-origin `/api/v1/events` URL. `frontend/src/api.ts` adds `/api/v1` once, and `frontend/vite.config.ts` proxies `/api` without rewriting the path. The request therefore did not contain a duplicated `/api/api/`, a missing prefix, or a trailing slash.

At the time of the failure, `VITE_API_PROXY_TARGET` was unset and the Vite proxy's default was `http://127.0.0.1:8000`. The application listening on port 8000 identified itself in `/openapi.json` as **Stock Web App** and did not expose `/api/v1/events`; a GET to that upstream returned the same 404 body. The Sử Việt FastAPI backend was not the service answering the request. It received no event request, and PostgreSQL was not queried for this 404.

In the Sử Việt source, `backend/app/main.py` registers the public router under `/api/v1`. `backend/app/api/public.py` declares `GET /events` and `GET /events/{code}`. The list accepts `page`, `page_size`, `q`, `year_from`, `year_to`, `place_id`, `figure_id`, and `sort`; the detail path uses the event's stable `code`. Search results also return the event code as the event `id`, so the event result link targets the same detail contract.

**Distinction:** the 404 was a wrong-upstream/route failure, not a database error, absent event, failed join, or publication filter. The frontend previously displayed the upstream's raw `Not Found`, which did not identify that distinction.

## Request chain

```mermaid
sequenceDiagram
    participant R as React Events page
    participant C as frontend/src/api.ts
    participant V as Vite :5173
    participant W as Unrelated app :8000
    participant F as Sử Việt FastAPI
    participant D as PostgreSQL
    R->>C: GET /events?page=1&page_size=4&sort=newest
    C->>V: GET /api/v1/events?page=1&page_size=4&sort=newest
    V->>W: proxy /api unchanged to :8000
    W-->>V: 404 {"detail":"Not Found"}
    V-->>R: 404, displayed as "Not Found"
    Note over F,D: Not reached for the 404 request
```

## Fix and API contract

- Vite now defaults to the loopback Sử Việt development API at `http://127.0.0.1:8011`. `VITE_API_PROXY_TARGET` remains configurable for another backend host/port; the proxy preserves `/api/v1`.
- If the configured upstream cannot be reached, Vite returns JSON `503` with code `backend_unavailable`, rather than an ambiguous HTML proxy error.
- The frontend maps a generic `404 {"detail":"Not Found"}` or `endpoint_not_found` code to an explicit endpoint-routing message. A resource-specific 404 keeps its event-not-found message. Neither is classified as a database failure.
- Backend errors use stable codes: `endpoint_not_found`, `resource_not_found`, `database_schema_mismatch`, `database_unavailable`, `database_query_failed`, `unauthorized`, and `invalid_request`.
- `GET /api/v1/events` has a paginated `PageResult[PublicEventSummary]` response. `GET /api/v1/events/{code}` now declares `PublicEventDetail`. Search, filters, sorting and pagination are query parameters on the list endpoint; no separate legacy event-list URL is used.
- Public SQL selects one current eligible version per event: published, verified, conflict-free, latest eligible version, with archived events excluded. Count and item queries share the same filter builder. Detail uses the same eligible-version CTE. The list's entity summaries use correlated subqueries rather than row-multiplying joins.

The normal response contract is:

| Condition | HTTP response |
| --- | --- |
| Database available and eligible public events exist | `200` with paginated items |
| Database available but no eligible event or no search matches | `200` with `items: []`, `total: 0`, `page`, `page_size` |
| Migration/schema missing | `503`, code `database_schema_mismatch` |
| Database connection unavailable | `503`, code `database_unavailable` |
| API backend not reachable through the Vite proxy | `503`, code `backend_unavailable` |
| Event code has no eligible public version | `404`, code `resource_not_found` |
| API route does not exist | `404`, code `endpoint_not_found` |
| Unexpected PostgreSQL query failure | `500`, code `database_query_failed` |

## End-to-end evidence after the fix

The Sử Việt API was started temporarily on loopback port 8011 with `PGOPTIONS=-c default_transaction_read_only=on`; requests were GET-only. The captured OpenAPI document identified `Sử Việt API`, listed both event routes, listed all eight event-list query parameters, and referenced `PublicEventDetail` for the detail response.

The same list request through Vite then returned:

```http
HTTP/1.1 503 Service Unavailable
Content-Type: application/json
```

```json
{"error":{"code":"database_schema_mismatch","status":503,"message":"Cơ sở dữ liệu thiếu cột hoặc bảng cần thiết; hãy kiểm tra migration."}}
```

Backend log evidence:

```text
PostgreSQL schema mismatch (SQLSTATE=42703; column e.admin_archived_at does not exist).
GET /api/v1/events?page=1&page_size=4&sort=newest 503
```

The repository query builder's count query references `e.admin_archived_at`; the count is executed before the page query. PostgreSQL rejected that column before rows could be selected. This is a separate, downstream schema blocker; migration 005 remains unapplied. The full SQL text is not logged by the application, so the evidence is the query builder in `backend/app/api/public.py` plus the observed PostgreSQL SQLSTATE/diagnostic.

For the request without search/year/entity filters, the generated count query was:

```sql
with current_versions as (
    select distinct on (v.event_id) v.*
    from app.event_versions v
    where v.status = 'published'
      and v.verification_status = 'verified'
      and not v.has_conflict
    order by v.event_id, v.version_no desc, v.id desc
)
select count(*) as total
from app.events e
join current_versions v on v.event_id = e.id
where e.admin_archived_at is null
```

The browser at `/events` showed the schema-specific alert and retry control, not `Not Found`. At viewport widths 320, 375, 768, and 1280 CSS pixels, `scrollWidth` did not exceed `clientWidth`. After the temporary API process was stopped, Vite returned `503 backend_unavailable`; the page displayed “Không thể kết nối Backend” rather than a database error.

The backend process used for this probe was stopped after verification. No Compose service was started. The configured `su_viet` database remains unconfirmed as canonical, and the project volume `su-viet-etl_pgdata` was not accessed.

## Code and test evidence

| Trace point | Source |
| --- | --- |
| Frontend API base and single `/api/v1` prefix | [`frontend/src/api.ts`](../frontend/src/api.ts#L3) |
| Vite target and proxy failure response | [`frontend/vite.config.ts`](../frontend/vite.config.ts#L13) |
| Event list route configuration and request | [`frontend/src/public.tsx`](../frontend/src/public.tsx#L12), [`frontend/src/public.tsx`](../frontend/src/public.tsx#L81) |
| Router registration under `/api/v1` | [`backend/app/main.py`](../backend/app/main.py#L35) |
| Current-version selector, count query, list/detail routes | [`backend/app/api/public.py`](../backend/app/api/public.py#L13), [`backend/app/api/public.py`](../backend/app/api/public.py#L87), [`backend/app/api/public.py`](../backend/app/api/public.py#L157), [`backend/app/api/public.py`](../backend/app/api/public.py#L184) |
| Stable event-detail response schema | [`backend/app/schemas.py`](../backend/app/schemas.py#L84) |
| Stable HTTP and PostgreSQL error codes | [`backend/app/main.py`](../backend/app/main.py#L38), [`backend/app/db.py`](../backend/app/db.py#L15) |

- Backend tests: **19 passed, 5 skipped**. The skipped tests require `WEB_TEST_DB_URL`, which is unset. Unit coverage includes empty/populated event lists, filters and pagination, latest-public-version predicates, event detail response and not-found, unknown endpoint, missing table/column, database unavailable, and API contract/OpenAPI.
- Frontend tests: **7 passed**. Coverage includes empty state, retry, backend-unavailable, database/schema errors, generic endpoint 404, sort/filter parameters, and malformed responses.
- `npm --prefix frontend run build`: TypeScript check and Vite production build passed.
- Live GET through Vite confirmed the path reaches Sử Việt FastAPI and exposes the actual schema blocker. It did **not** prove a live `200` list response because the current schema is missing the required column.

## Remaining blockers

1. Canonical database is **BLOCKED**: `.env` points to `su_viet` on the Superset PostgreSQL service; the stopped project volume has not been safely compared.
2. Migration 005 remains **NOT RUN**. Do not apply it until the owner confirms the canonical target and an approved, tested backup/restore plan.
3. No `WEB_TEST_DB_URL` is configured. PostgreSQL integration and Admin mutation tests are **BLOCKED**.
4. No admin account was created. There is no approved isolated database for the write, and putting a password in README/Git would expose a credential. Use the documented bootstrap only on an approved database and store credentials in an authorized secret manager.
5. With the temporary API stopped, no backend is currently listening on 8011. Start the Sử Việt backend using the documented local command; if using a different port, set `VITE_API_PROXY_TARGET` accordingly.

