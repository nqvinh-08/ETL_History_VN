# Quiz schema gaps

Executable schema: no quiz tables.

CSDL design suggests:

- quizzes, quiz_versions, quiz_version_questions;
- questions, question_versions, options;
- sources/citations/media;
- quiz_attempts, attempt_answers, selected_options;
- users/sessions dependencies.

Migration proposal must define:

- PK/FK/unique/checks/indexes;
- immutable quiz/question versions;
- correct option constraints;
- attempt status/deadline/submission uniqueness;
- selected-option FK to attempt/question;
- citations/source/page/passage;
- archive/review statuses;
- user/session ownership and result authorization.

No migration or seed was executed.
