# Frontend-backend dependencies

| Feature | Backend dependency | Frontend state | Status |
| --- | --- | --- | --- |
| Public event/figure/place/source/map/search | 005/live schema and verified data | API-backed pages | BLOCKED live |
| Admin auth/dashboard/RBAC | migration 005/admin tables/JWT | implemented source; localStorage | BLOCKED live |
| Admin records | write endpoints/RBAC | implemented source | BLOCKED live |
| Sources/citations | source/page/provenance API/rights | partial | BLOCKED |
| Quiz | executable quiz schema/routes/scoring | no integration | unavailable 501 |
| Direct relations | approved direct relation schema/API | no integration | unavailable/blocked |
| Event↔Event relation | existing app.event_relations/public contract | no dedicated FE page | contract only |

No frontend mock substitutes these missing capabilities.
