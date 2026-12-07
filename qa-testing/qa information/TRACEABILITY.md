# QA Traceability Matrix

Update this matrix when a user story, finance rule, API endpoint, or data contract changes. IDs are stable labels for test cases and defects.

| Requirement / contract | Current source of truth | Acceptance coverage | Automation status |
|---|---|---|---|
| Health endpoint is public and returns healthy status | `backend/finance/views.py`, `backend/openapi.yaml` | `API-001` | Covered by `test_health_endpoint_is_public_and_does_not_expose_configuration` |
| Authentication returns a token for valid credentials and rejects invalid credentials | `backend/config/urls.py`, `backend/openapi.yaml` | `AUTH-001`, `AUTH-002` | Partial: endpoint configured; successful/failed token exchange test remains open |
| Protected endpoints require authentication | `backend/finance/views.py` | `AUTH-003` | Covered by protected-resource and reporting/export tests |
| Users can access only their own records | `backend/finance/permissions.py`, viewsets | `SEC-001` | Covered across accounts, transactions, budgets, goals, and recurring records |
| Money uses integer minor units | `backend/openapi.yaml`, `backend/finance/models.py`, `backend/finance/serializers.py` | `FIN-001`, `FIN-002` | Covered for balance, validation, and representative CRUD paths |
| Balance includes opening balance, income, expenses, and transfers | `backend/finance/services.py` | `FIN-003` | Covered by balance and cash-flow tests |
| Transaction category matches transaction type | `backend/finance/serializers.py` | `VAL-001` | Covered by transaction validation tests |
| Transfers require a destination account and only transfers may specify one | `backend/finance/serializers.py` | `FIN-004`, `VAL-002` | Covered by transaction validation tests |
| Budgets require expense categories and valid inclusive periods | `backend/finance/serializers.py`, model constraint | `BUD-001`, `BUD-002` | Covered by budget CRUD, validation, and performance tests |
| Summary requires ISO dates and end >= start | `backend/finance/views.py` | `SUM-001`, `SUM-002` | Covered by summary and report date-validation tests |
| Summary totals expense transactions by category for the requested range | `backend/finance/services.py` | `SUM-003` | Covered by summary and category-report tests |
| UI displays server-calculated values without floating-point recalculation | `mobile-ui/mobile-ui.md`, API contract | `UI-001` | Partial: implementation reviewed; device execution pending |
| Critical path supports sign-in, account, transaction, balance, budget, and API recovery | `qa-testing/qa-testing.md` | `E2E-001` through `E2E-006` | Blocked: Playwright dependency and device/simulator execution pending |
| CSV export/import is authenticated and preserves transaction data | `backend/finance/views.py`, `backend/finance/services.py` | `CSV-001`, `CSV-002` | Partial: protected export access covered; content and round-trip tests pending |

## Status meanings

- `Covered`: repeatable test exists and is passing in the current baseline.
- `Partial`: some behavior is covered, but important variants or layers remain.
- `Planned`: case is defined but not yet implemented or executed.

Do not mark a row covered solely because the implementation looks correct; link the test and its latest evidence.

See [`FINAL_QA_REPORT.md`](FINAL_QA_REPORT.md) for the 2026-11-30 execution record and the Android/iOS/Backend feature matrix.
