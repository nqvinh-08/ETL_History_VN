# API integration matrix

| Area | Implementation | Contract | Missing | Frontend | Test |
| --- | --- | --- | --- | --- | --- |
| Public events/figures/places/sources | source | yes | live/migration | yes | unit |
| Admin auth/RBAC | source | yes | live 005/DB | yes | unit |
| Event admin CRUD/publish | source | partial | live DB | partial | unit/mocked |
| Relations Event↔Event | source read | yes | review/confidence | no dedicated | unit |
| Direct Figure↔Place/others | no | design | schema/API | no | none |
| Quiz | 501 contract only | Pydantic/source | schema/service/live | no | pure unit |
| Content review | partial CLI/API | design | unified schema/reviewer/UI | no | pure unit |
| PDF export-only | source | JSON | real PDF ground truth | no | unit/real structural |

No live integration is represented as PASS.
