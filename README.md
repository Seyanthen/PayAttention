# Pay Attention

Pay Attention is a financial tracking and budgeting prototype for college students. It combines an Expo/React Native client with a Django REST API and PostgreSQL data model.

For the current completion assessment, verification evidence, and release blockers, see [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## Team

Joshua Adams, Luce Dewitt, Jack Edwards, Thu Dong, Lincoln Hanks

## Architecture

- **Client:** `mobile-ui/TeamApp`, built with TypeScript, React Native, and Expo Router for Android, iOS, and web.
- **Backend/API:** `backend`, built with Django and Django REST Framework.
- **Data layer:** PostgreSQL through Django models and migrations.
- **API contract:** `backend/openapi.yaml`, with canonical `/api/v1/` routes and compatible `/api/` routes.

The API uses token authentication, owner-scoped records, server-side validation, integer minor-unit money values, `YYYY-MM-DD` dates, and UTC timestamps. Implemented resources include accounts, categories, transactions, budgets, recurring transactions, savings goals, contributions, summaries, reports, and CSV transaction endpoints.

## Repository layout

- [`backend/`](backend/) — Django project, REST API, models, migrations, services, and tests.
- [`mobile-ui/TeamApp/`](mobile-ui/TeamApp/) — Expo/React Native client.
- [`database/`](database/) — schema and data-model documentation.
- [`finance-basics-lead/`](finance-basics-lead/) — finance rules and terminology.
- [`qa-testing/`](qa-testing/) — QA strategy, traceability, test templates, and release evidence.
- [`deployment/`](deployment/) — Docker/Gunicorn baseline.

## Setup and verification

Backend setup and environment variables are documented in [`backend/backend information/README.md`](backend/backend%20information/README.md). The main verification commands are:

```powershell
cd backend
python manage.py check
python manage.py test
```

For isolated local testing when PostgreSQL is unavailable, use the repository's documented testing settings with `PAYATTENTION_TESTING=1` and an ephemeral `DJANGO_SECRET_KEY`. Do not use that mode as a substitute for PostgreSQL verification.

For the client:

```powershell
cd mobile-ui/TeamApp
npm install
npm run start
npm run lint
npx.cmd tsc --noEmit
```

Set `EXPO_PUBLIC_API_BASE_URL` as described in [`mobile-ui/TeamApp/NETWORKING.md`](mobile-ui/TeamApp/NETWORKING.md). Use synthetic data only. Current mobile lint/typecheck limitations are recorded in [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## Current release position

The backend passes the current isolated automated suite. The mobile implementation is present but still needs lint/typecheck cleanup and device/simulator validation. This repository should currently be presented as a demonstration-ready prototype, not a production release.

## Team responsibility

| Responsibility | Team member(s) |
|---|---|
| Conducting meetings | Jack Edwards |
| Maintaining team assignment list | Jack Edwards |
| Ensuring GitHub is working | Joshua Adams |
| Maintaining documentation | Thu Dong |
| Creating and displaying presentations | Luce DeWitt |
| Submitting team assignments | Luce Dewitt, Lincoln Hanks |
