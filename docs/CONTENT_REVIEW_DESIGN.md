# Content review design

## Canonical states

EXTRACTED → NEEDS_REVIEW → IN_REVIEW → NEEDS_CORRECTION → IN_REVIEW → APPROVED → PUBLISHED; rejection and archive terminal branches.

APPROVED must not imply PUBLISHED: publish is a separate authorized decision.

## Transition rules

- Editor/admin/super_admin may extract-to-review and move review work according to policy.
- Admin/super_admin approve/reject/publish/archive.
- Reviewer should not be creator for review/approval/publish.
- Published edit should create a revision; prior published record/history remains.
- Unpublish/archive should not delete history.

## Evidence

Approve/publish requires valid source/document/page/passage lineage and no unresolved conflicts. Citation removal in revision must be blocked or explicitly audited.

## Migration proposal

Add canonical review states, reviewer/created/transition timestamps, revision identity/parent, and conflict/rejection reasons. Keep backward-compatible mapping for existing needs_review/verified/rejected/status fields. No migration was executed.
