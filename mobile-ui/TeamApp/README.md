# Pay Attention mobile client

This is the Expo/React Native client for Pay Attention. It uses Expo Router and supports Android, iOS, and web targets through React Native Web.

## Get started

1. Install dependencies:

   ```bash
   npm install
   ```

2. Configure the API URL. See [`NETWORKING.md`](NETWORKING.md); use a synthetic local account and never commit `.env`.

3. Start the app:

   ```bash
   npx expo start
   ```

The app contains login, dashboard, accounts, transactions, budgets, goals, and settings routes. API and persistence code lives under `src/services`.

Routes live under `src/app`. The canonical API prefix is `/api/v1/`.

## Validation

```bash
npm run lint
npx tsc --noEmit
```

The current repository status is documented at [`../../PROJECT_STATUS.md`](../../PROJECT_STATUS.md). At the latest audit, lint has one blocking error and TypeScript is blocked by missing Playwright types plus an existing web ref typing error. No JavaScript test runner is currently configured for the service test files.

## Development notes

Use Expo's versioned documentation for the SDK declared in `package.json`. Native platform folders are generated; configure native behavior through `app.json` and Expo config plugins. See the [Expo documentation](https://docs.expo.dev/) for platform-specific development builds.
