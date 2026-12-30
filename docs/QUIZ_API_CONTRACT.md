# Quiz API contract

Current executable routes are contract-only 501:

- `GET /api/v1/quizzes`
- `GET /api/v1/quizzes/{id}`
- `POST /api/v1/quizzes/{id}/submit`

Required future contract:

- Public quiz detail must omit correct answer/explanation before submit.
- Submit from attempt context and exact quiz/question version.
- Server computes score; frontend score is never trusted.
- Result access must be owner/session authorized.
- Archived questions excluded.

No quiz API is claimed implemented.
