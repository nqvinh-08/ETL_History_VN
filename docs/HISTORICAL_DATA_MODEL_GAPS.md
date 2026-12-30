# Historical data model gaps

## High

- No canonical confidence/review/evidence model across entities.
- 005 archive/override/admin schema absent.
- Public API cannot be live-audited for archived/draft visibility on current target.
- No direct Figure↔Place or complete Figure↔Figure relation contract.

## Medium

- Event relation table lacks confidence/review status.
- Source provenance rights/public passage policy incomplete.
- Bibliographic metadata incomplete.
- Geographic coordinates/region/geometry incomplete.

## Low

- Duplicate candidates require human review, not automatic merge.
- Public/printed/file page mapping should be tested on mixed PDFs.

## Migration proposals

Any canonical review/evidence/confidence or direct relation change needs an approved forward migration, compatibility mapping and isolated backtest. No migration was executed or proposed as an active SQL file in this phase.
