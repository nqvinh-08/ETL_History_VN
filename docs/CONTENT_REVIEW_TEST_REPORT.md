# Content review test report

## Executed

| Test | Result |
| --- | --- |
| Pure workflow state/public visibility | 11 passed |
| Draft/needs review/rejected/approved/archive visibility | covered |
| Citation/conflict publication checks | covered |
| Role transition/separation of duties | covered |
| Revision provenance preservation | covered |
| Live PostgreSQL workflow | BLOCKED |
| Frontend review UI | NOT IMPLEMENTED/BLOCKED |
| Migration | NOT RUN |

## Backtests not live

Published citation, unpublish/archive, conflict handling and RBAC need isolated DB/API integration.
