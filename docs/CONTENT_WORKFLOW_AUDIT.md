# Content workflow audit

## Executable source

- `app.event_versions`: draft/pending/published/hidden; verification status/conflict.
- `app.content_drafts`: needs_review/verified/rejected.
- Review CLI verifies events and drafts and publishes events in the same operation.
- Backend publish endpoint restricted to admin/super_admin and updates event version in one transaction with audit.
- Public SQL filters published+verified+conflict-free and archive where 005 exists.

## Gaps

- No unified EXTRACTED→...→ARCHIVED state machine.
- No IN_REVIEW/NEEDS_CORRECTION/APPROVED states in executable schema.
- No reviewer identity/review timestamps/revision history in identified draft tables.
- Verify CLI combines verification and publication for events.
- Admin frontend has no complete review queue/detail/citation diff/approve/reject UI.
- Migration 005/live archive columns absent in known target.

## Phase status

Source review: complete.

Live integration/migration: BLOCKED.
