# QA Release Checklist

Complete this checklist for a release candidate or milestone demo. Link evidence beside each item when possible.

## Build and environment

- [ ] The documented setup works from a clean checkout. **Open:** mobile E2E dependency/setup is incomplete.
- [x] Dependencies install from the committed requirements files. Backend environment is installed and usable; mobile dependency tree is present.
- [x] CI runs database migrations and the backend test suite. Evidence: `.github/workflows/backend-postgres.yml`.
- [x] Test data is synthetic and environment credentials are isolated.

## Backend and API

- [x] Health smoke test passes. **Open:** explicit successful/failed token-exchange smoke test.
- [x] Protected endpoints reject unauthenticated requests.
- [x] Cross-user read, update, and delete attempts are denied in covered resources.
- [x] Request validation and error shapes are covered for tested resources.
- [ ] OpenAPI documentation matches implemented routes and fields.
- [ ] Pagination, filtering, sorting, and retry behavior are tested where implemented.

## Financial correctness

- [x] Integer minor-unit behavior is verified for representative amounts and validation boundaries.
- [ ] Income, expenses, transfers, refunds, and duplicates have approved expected outcomes. **Open:** refunds/duplicate policy is not fully covered.
- [x] Balance, budget, and summary date boundaries are covered for implemented rules.
- [ ] Currency, timezone, and month-boundary rules are documented and tested.
- [ ] Concurrent update behavior is understood or explicitly deferred.

## Database

- [x] Migrations apply successfully to the isolated test database. **Open:** retain evidence from the GitHub PostgreSQL service run.
- [ ] Constraints prevent invalid or orphaned financial records.
- [ ] Existing representative data survives the migration path.
- [ ] Backup, restore, rollback, and retention concerns have an owner.

## Mobile and usability

- [ ] Sign-in, account, transaction, budget, and summary critical paths pass on Android and iOS. **Blocked:** no device/simulator was available.
- [ ] Loading, empty, validation-error, server-error, retry, and expired-session states work.
- [ ] Accessibility labels and keyboard/input behavior are checked.
- [ ] Small and large supported device sizes are checked.
- [ ] The client displays server values without floating-point recalculation.

## Defects and sign-off

- [ ] No unresolved P0/P1 defects remain, or an owner has accepted each risk. **Open:** mobile TypeScript and E2E setup issues remain.
- [x] Regression results and exploratory notes are attached in [`FINAL_QA_REPORT.md`](FINAL_QA_REPORT.md).
- [ ] Rollback or recovery steps are documented.
- [ ] QA owner: Team assignment required
- [ ] Backend owner: Team assignment required
- [ ] Mobile owner: Team assignment required
- [ ] Database/finance review: Team assignment required
- [x] Date and release identifier: 2026-11-30 milestone/demo QA run
