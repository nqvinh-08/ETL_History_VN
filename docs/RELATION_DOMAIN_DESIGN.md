# Relation domain design

## Executable existing relations

- Event↔Figure: `app.event_version_figures`.
- Event↔Place: `app.event_version_places`.
- Event↔Dynasty: `app.event_version_dynasties`.
- Event↔Event: `app.event_relations`.
- Figure/Place citations and source/page junctions.

The public Event↔Event contract now exposes `GET /api/v1/relations/events/{code}` using existing `app.event_relations` and event/source joins.

## Existing event relation limitations

`app.event_relations` has relation type, evidence, source/page but no confidence or review status in the identified source. Public exposure must therefore remain constrained to published/verified/conflict-free endpoints and cannot claim full review semantics.

## Proposed unified contract

- Source entity and target entity.
- Relation type enum per entity pair.
- Direction/symmetric policy.
- Evidence text.
- Source/page citation.
- Confidence.
- Review status.
- Archived/deleted handling.

## Directionality

- Event↔Event types in source are directed: `parent_of`, `precedes`, `causes`, `related_to`.
- Symmetric types can normalize pair order.
- Figure↔Figure/Event↔Place/Place↔Figure must declare whether directed or symmetric; no direct implementation should be inferred.

## Rules

- Reject self-reference unless explicitly allowed and meaningful.
- Reject duplicate normalized relation.
- Reject missing entities and invalid pair/type.
- Require citation/evidence according to policy.
- Do not expose archived entities.

## Proposed migration needs

Direct Figure↔Place and additional review metadata/confidence/status may require approved tables/columns. No DB change is proposed as an active migration in this phase.
