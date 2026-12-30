# Publishing security audit

## Backend

Admin publish route requires admin/super_admin. Public events require published+verified+conflict-free and archive filter. Figures/places public require verified/non-archived in source.

## Safeguards

- Public draft/rejected/archive must not be returned.
- Approved-not-published must remain non-public.
- Unpublish/archive should preserve history.
- Published revisions should not silently mutate provenance.
- Backend RBAC is authoritative; frontend is UX only.

## Gaps

- Live 005/archive/admin tables absent in known target.
- Unified review identity/history/revision not implemented.
- CLI verify/publish behavior needs separation and audit.
- Public live visibility not integration-tested.
