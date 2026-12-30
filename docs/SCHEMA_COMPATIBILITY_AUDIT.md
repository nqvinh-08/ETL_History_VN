# Schema compatibility audit

| Domain | Existing schema | API contract | Gap | DB change required |
| --- | --- | --- | --- | --- |
| Events | app.events/event_versions/timelines/sources | public/admin event API | live 005 archive/status compatibility | 005 for archive columns |
| Figures | app.figures/sources/junction | public/admin | direct responses inconsistent | likely 005 override/archive |
| Places | app.places/names/sources/junction | public/admin/map | geometry/polygon missing | approved geographic schema |
| Sources | app.sources/raw.pdf_documents/pages/passages/citations | partial public/admin page | public passages rights/page contract | product/security approval |
| Citations | junction tables and source/page fields | partial | inconsistent verified semantics | policy/schema audit |
| Event↔Figure | event_version_figures | detail/admin relation | review/confidence indirect | evaluate |
| Event↔Place | event_version_places | detail/admin relation | review/confidence indirect | evaluate |
| Event↔Event | app.event_relations | public source read contract added | no confidence/review status, partial | proposal needed |
| Figure↔Place | indirect via events only | no direct contract | no direct relation table | proposal required |
| Figure↔Figure | no identified | no API | no identified schema | proposal required |
| Quiz | no executable schema | contract-only 501 | entire domain | migration proposal required |

No Python model should be assumed to equal a PostgreSQL table. Live PostgreSQL integration remains needed to prove compatibility.
