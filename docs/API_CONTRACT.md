# API contract

## Prefix and envelopes

- API prefix `/api/v1`.
- FastAPI HTTP errors are normalized to `{error: {code,status,message}}` or validation `{error:{...details}}`.
- Public paged endpoints use `{items,total,page,page_size}`.
- Admin and public code paths should not require frontend-specific response variants.

## Events

- List: `page,page_size,q,year_from,year_to,place_id,figure_id,event_type,status,sort`.
- Public status is fixed to `published`; draft/hidden/archived records are excluded.
- Detail uses event code.
- Detail/summary response has typed public event models.

## Figures/places/sources

These endpoints use dict/SQL row responses and page envelope for most lists. Response-model consistency should be completed when SQL contracts stabilize.

## Admin

- Protected routes use Bearer auth/RBAC.
- 401 unauthorized, 403 forbidden, 422 request validation, 404 missing, 409 conflict.
- Error bodies must remain generic and not expose SQL/secrets.

## Internal exposure

No password hash or refresh digest should appear in response schemas. Audit redaction exists but live audit contracts require integration.

## Not implemented

- Quiz list/detail/submit/scoring executable; contract-only 501 routes exist.
- Event↔Event read contract exists over `app.event_relations`.
- Direct Figure↔Place API/relation contract.
- Complete public source-passage rights/provenance contract.
