# Pay Attention project status

**Audit date:** 2026-12-07

## Overall assessment

Pay Attention is a functioning full-stack class-project prototype with a Django REST API, Django migrations, an Expo/React Native client, QA documentation, and a Docker deployment baseline. The backend is the strongest and most complete part of the repository. The project is suitable for a local or classroom demonstration, but it is not ready to be described as a production release or as fully validated on Android, iOS, and web.

## Evidence from this audit

| Area | Current result |
|---|---|
| Backend system checks | Passed with `PAYATTENTION_TESTING=1` and an ephemeral audit key |
| Backend automated tests | Passed: 43 tests, 0 failures, using the isolated test database |
| Backend migrations | Loaded successfully while creating/using the Django test database |
| Mobile lint | Not clean: 1 error and 11 warnings; the error is a React purity violation caused by `Date.now()` in the budget screen |
| Mobile TypeScript | Blocked by missing `@playwright/test` types and one existing `app-tabs.web.tsx` ref typing error |
| Mobile unit tests | Test files exist, but no JavaScript test runner is configured |
| Web end-to-end tests | Test file exists, but Playwright is not installed/configured as a project dependency |
| Android/iOS validation | Not executed in this workspace; no representative device/simulator was available |
| PostgreSQL CI validation | Workflow is present, but was not triggered during this audit |
| Deployment | Docker/Gunicorn configuration exists; no staging or production deployment was performed |

## Implemented scope

- Token-authenticated API with canonical `/api/v1/` routes and compatibility `/api/` routes.
- Owner-scoped accounts, categories, transactions, budgets, recurring transactions, savings goals, contributions, summaries, reports, and CSV transaction endpoints.
- Integer minor-unit money representation, server-side validation, balance and reporting services, ownership checks, migrations, health/readiness checks, pagination, throttling, correlation IDs, and test-data seeding.
- Expo client routes for login, dashboard, accounts, transactions, budgets, goals, and settings, with API services, token persistence, validation helpers, and local testing-bypass support.
- Docker/Gunicorn deployment baseline and PostgreSQL CI workflow.

## Release blockers and next steps

1. Fix the mobile lint error and warnings that affect release quality.
2. Add `@playwright/test` and configure/run the web integration suite, or document a deliberate alternative test runner.
3. Resolve the mobile TypeScript errors.
4. Run manual acceptance testing on representative Android, iOS, and web environments.
5. Add explicit backend tests for successful/failed token authentication and CSV content/import round-trip tests.
6. Trigger the PostgreSQL CI workflow and retain its evidence.
7. Before any real deployment, define secret management, backups, rollback, TLS termination, and monitoring procedures.

See [`qa-testing/qa information/FINAL_QA_REPORT.md`](qa-testing/qa%20information/FINAL_QA_REPORT.md) for the detailed release matrix and [`README.md`](README.md) for setup instructions.
