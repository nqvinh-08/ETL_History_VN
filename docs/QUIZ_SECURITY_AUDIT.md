# Quiz security audit

Source pure module:

- removes correct answer, correct-option flags and pre-submit explanation;
- rejects cross-quiz answers, unknown/duplicate/invalid options;
- exact-set multiple-choice scoring;
- lifecycle replay/expiry checks;
- citation/status guards.

No database-backed implementation proves these controls. API routes remain 501.
