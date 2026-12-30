# Quiz domain design

## Current executable state

No quiz tables/routes exist in `sql/` or backend executable source. CSDL.md describes a broader quiz model but is product design, not implemented schema.

Backend now exposes contract-only `GET /quizzes`, `GET /quizzes/{id}` and `POST /quizzes/{id}/submit`, returning 501 and not mocked data/scoring.

## Proposed domain

- Quiz: stable identity, title/topic/difficulty/status/owner/version.
- Quiz version: immutable published/archived snapshot.
- Question: stable identity/status/topic/difficulty; versioned prompt/explanation/citations.
- Option: versioned text/status/correctness, with exactly one/multiple-correct policy declared.
- Quiz-attempt: quiz version/session/user if accounts exist/result/status.
- Attempt answer: selected options and server scoring snapshot.
- Citation: source/document/page/passage provenance.

## Answer visibility

Public quiz detail must not include correct option or server scoring metadata. Submit is server-side; submitted answers/options are validated against the exact quiz version.

## Scoring

- Score only options belonging to the submitted question/version.
- Reject unknown/duplicate questions/options.
- Define partial credit policy before implementation.
- Store score and per-answer scoring snapshot without trusting frontend score.
- Archive/revision must not silently change an existing attempt's quiz version.

## Proposed migration dependencies

1. Confirm whether design uses CSDL quiz tables or a smaller app schema.
2. Approve identities/status/revision/citation policy.
3. Create forward-only migration proposal and rollback plan.
4. Isolated migration/integration test.

No migration SQL was created or applied.
