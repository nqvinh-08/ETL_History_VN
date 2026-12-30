# Quiz scoring design

- Single choice: selected set equals correct set.
- Multiple choice: exact-set policy unless a separate approved partial-credit policy exists.
- Missing answer: 0 for that question.
- Valid_count excludes invalid/removed questions according to policy.
- Attempt stores quiz and question versions.
- Question/admin edits create versions and do not retroactively change submitted attempts.
- One submitted attempt cannot submit again.
- Deadline and status enforced server-side.
