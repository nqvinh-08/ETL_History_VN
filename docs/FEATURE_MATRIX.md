# Feature matrix

| Area | Function | Backend | Frontend | Tables/files | Tests | State | Missing |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Public | Dashboard stats | `/api/v1/dashboard/stats` | Home | app marts/relations | public unit/API | PARTIAL | live schema/data |
| Public | Event list/detail/search/filter | public events routes | events pages/search | app.events, versions, relations | unit/API | PARTIAL/BLOCKED live | 005/live data |
| Public | Figure list/detail | public figures routes | figure pages | app.figures/sources | unit/API | PARTIAL/BLOCKED live | live verified data |
| Public | Place list/detail/map | public places/map routes | place/map pages | app.places/relations | unit/API | PARTIAL/BLOCKED live | coordinates/geometry |
| Public | Period/timeline/dynasty/source | public routes | public pages | app/raw | unit/API | PARTIAL | live verification |
| Admin | Login/refresh/logout/me | admin auth routes | auth provider/login/protected route | admin_users/tokens | unit | PARTIAL | live/isolated integration |
| Admin | RBAC/user/audit | admin dependencies/routes | role-aware menu/pages | admin tables/audit | unit | SOURCE PARTIAL | live integration |
| Admin | Dashboard/data quality | admin routes | dashboard/pages | app/raw | unit/API | PARTIAL | live auth/schema |
| Admin | Event/figure/place CRUD/archive/publish | admin routes | records pages | app tables | unit/partial | PARTIAL | live integration |
| Admin | Sources/page/ETL | admin routes | sources/ETL pages | app.sources/raw | unit/partial | PARTIAL | live auth/schema |
| Relations | Event/figure/place/junctions | relation endpoints | limited admin editing | app relation tables | partial | PARTIAL | full API/UI/contract |
| Quiz | Quiz/question/progress | NOT FOUND in source inventory | NOT FOUND | CSDL only/design | none | MISSING | implementation |
| ETL | PDF discovery/extraction/load/review | CLI/modules | none | raw/app | partial | PARTIAL | cairo/env/backtest |
| dbt | staging/intermediate/marts/seeds/tests | dbt | no direct | dbt models/seeds | parse only | PARTIAL | build/test/live |
| Deployment | Docker Compose/build/runtime | Dockerfile/Compose | Dockerfile/Nginx | environment | partial | BLOCKED | staging/secret/TLS |
