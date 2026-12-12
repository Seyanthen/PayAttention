# Pay Attention

Pay Attention is a financial tracking and budgeting prototype for college students. It combines an Expo/React Native client with a Django REST API and PostgreSQL data model.

For the current completion assessment, verification evidence, and release blockers, see [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## Software Features

* [x] User authentication and secure access
* [x] Financial dashboard
* [x] Account management
* [x] Income and expense tracking
* [x] Transaction categorization
* [x] Transfer tracking between accounts
* [x] Recurring transactions
* [x] Transaction import and CSV export
* [x] Budget tracking
* [x] Budget analysis and performance reports
* [x] Spending and cash-flow reports
* [x] Savings goals and contributions
* [x] Account balance adjustments
* [x] Data validation and error handling
* [x] User-specific data privacy and ownership
* [x] Settings and account management

## Team

Joshua Adams, Luce Dewitt, Jack Edwards, Thu Dong, Lincoln Hanks

### Team Communication
Microsoft Teams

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

The backend passes the current isolated automated suite. The mobile implementation is present but still needs lint/typecheck cleanup and device/simulator validation. This repository is a demonstration-ready prototype, not a production release.

## Team responsibility

| Responsibility | Team member(s) |
|---|---|
| Conducting meetings | Jack Edwards |
| Maintaining team assignment list | Jack Edwards |
| Ensuring GitHub is working | Joshua Adams |
| Maintaining documentation | Thu Dong |
| Creating and displaying presentations | Luce DeWitt |
| Submitting team assignments | Luce Dewitt|

## Reflections
	
Spend at least 20 minutes as a team for a retrospection meeting (also called a lessons-learned meeting).  Identify at least 4 things for each of these questions:
What the team Learned?

- GitHub workflow: branching, opening and reviewing PRs, and merging code safely. 
- Working with AI: engineering effective prompts, debugging code, QA testing, and creating context files (AGENTS.md, skills.md) to guide AI tools.
- Full-stack architecture: how the frontend, backend, and database communicate in a real-world application
- Environment Configuration: how to use unfamiliar project architecture and languages

What can be Improved?

- Using AI context files consistently: keeping context files and project docs up to date and use them consistently.
- Update AI AGENTS.md: Agents were created at the beginning of the project and unmodified since then (created redundant prompts to AI)
- Deleting: only removes, doesn't undo fully (ex. removing a transaction doesn't get the money back)
- Loading: pages load slowly, especially when adding data.

Future Plans for this Project?

- Light/Dark Theme
- User authentication: user signup
- Plaid integration: bank account sync
- Goals: remove when completed, add a celebration
- Cleaner graphs and visualizations of data