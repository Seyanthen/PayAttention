import {
  clearAuthToken,
  clearPersistedAuthToken,
  getAuthToken,
  isMockAuthenticated,
  persistAuthToken,
  setAuthToken,
} from '@/services/auth';

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000/api/v1';
const DEFAULT_REQUEST_TIMEOUT_MS = 10_000;

function configuredTimeoutMs(): number {
  const value = Number(process.env.EXPO_PUBLIC_API_TIMEOUT_MS);
  return Number.isFinite(value) && value > 0 ? value : DEFAULT_REQUEST_TIMEOUT_MS;
}

export const API_BASE_URL = (process.env.EXPO_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL).replace(/\/+$/, '');
export const REQUEST_TIMEOUT_MS = configuredTimeoutMs();

export type ApiErrorKind = 'network' | 'timeout' | 'aborted' | 'http' | 'mock' | 'invalid_response';

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status?: number;
  readonly retryable: boolean;
  readonly fieldErrors: Record<string, string>;

  constructor(
    message: string,
    kind: ApiErrorKind,
    options: { status?: number; retryable?: boolean; fieldErrors?: Record<string, string> } = {},
  ) {
    super(message);
    this.name = 'ApiError';
    this.kind = kind;
    this.status = options.status;
    this.retryable = options.retryable ?? kind !== 'http';
    this.fieldErrors = options.fieldErrors ?? {};
  }
}

export type LoginResponse = {
  token: string;
};

export function canRetryRequest(options: RequestInit = {}): boolean {
  return (options.method ?? 'GET').toUpperCase() === 'GET';
}

function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === 'AbortError';
}

function getHttpErrorMessage(status: number, fallback: string): string {
  if (status === 400) {
    return fallback || 'Please check the form and try again.';
  }
  if (status === 401) {
    return 'Your session has expired. Please log in again.';
  }
  if (status === 403) {
    return 'You do not have permission to perform that action.';
  }
  if (status === 404) {
    return 'The requested record could not be found.';
  }
  if (status === 429) {
    return 'Too many requests. Please wait a moment and try again.';
  }
  if (status >= 500) {
    return 'The service is temporarily unavailable. Please try again.';
  }
  return fallback || 'The request could not be completed. Please try again.';
}

type ErrorBody = { detail?: string; fieldErrors: Record<string, string> };

function safeString(value: unknown): string | undefined {
  if (typeof value === 'string' && value.trim()) return value.trim();
  if (Array.isArray(value)) return safeString(value[0]);
  return undefined;
}

async function readErrorBody(response: Response): Promise<ErrorBody> {
  const result: ErrorBody = { fieldErrors: {} };
  try {
    const body: unknown = await response.clone().json();
    if (typeof body === 'object' && body !== null && 'detail' in body) {
      result.detail = safeString(body.detail);
    }
    if (typeof body === 'object' && body !== null) {
      for (const [field, value] of Object.entries(body)) {
        if (field === 'detail') continue;
        const message = safeString(value);
        if (message) result.fieldErrors[field] = message;
      }
    }
  } catch {
    // Some server/proxy failures return HTML or an empty body.
  }
  return result;
}

async function request(path: string, options: RequestInit = {}): Promise<Response> {
  const controller = new AbortController();
  let timedOut = false;
  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, REQUEST_TIMEOUT_MS);

  const callerSignal = options.signal;
  const abortFromCaller = () => controller.abort();
  callerSignal?.addEventListener('abort', abortFromCaller, { once: true });

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      signal: controller.signal,
    });

    if (!response.ok) {
      const errorBody = await readErrorBody(response);
      throw new ApiError(
        getHttpErrorMessage(response.status, errorBody.detail ?? ''),
        'http',
        {
          status: response.status,
          fieldErrors: errorBody.fieldErrors,
          retryable: response.status >= 500 || response.status === 429,
        },
      );
    }

    return response;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (timedOut) {
      throw new ApiError('The request timed out. Please try again.', 'timeout');
    }
    if (callerSignal?.aborted || isAbortError(error)) {
      throw new ApiError('The request was canceled.', 'aborted', { retryable: false });
    }
    throw new ApiError('Unable to connect to the service. Check your connection and try again.', 'network');
  } finally {
    clearTimeout(timeout);
    callerSignal?.removeEventListener('abort', abortFromCaller);
  }
}

export function getApiErrorMessage(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (error instanceof ApiError) {
    if (error.kind === 'network') return 'Network unavailable. Check your connection and try again.';
    if (error.kind === 'timeout') return 'The request timed out. Please try again.';
    if (error.kind === 'aborted') return 'The request was canceled.';
    if (error.kind === 'mock') return 'API-backed features require real authentication. Disable Testing Bypass and log in.';
    if (error.kind === 'invalid_response') return 'The service returned an invalid response. Please try again.';
    return error.message || fallback;
  }
  return fallback;
}

export function getApiErrorFieldErrors(error: unknown): Record<string, string> {
  return error instanceof ApiError ? error.fieldErrors : {};
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  try {
    const response = await request('/auth/token/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        username,
        password,
      }),
    });

    const result: unknown = await response.json();
    if (typeof result !== 'object' || result === null || !('token' in result) || typeof result.token !== 'string' || !result.token) {
      throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
    }
    const loginResult = result as LoginResponse;
    setAuthToken(loginResult.token);
    try {
      await persistAuthToken(loginResult.token);
    } catch {
      clearAuthToken();
      throw new Error('Unable to save your login securely. Please try again.');
    }
    return loginResult;
  } catch (error) {
    if (error instanceof ApiError && error.status === 400) {
      throw new ApiError('Invalid username or password.', 'http', { status: 400, retryable: false });
    }
    throw error;
  }
}

export async function authenticatedFetch(
  path: string,
  options: RequestInit = {},
): Promise<Response> {
  if (isMockAuthenticated()) {
    throw new ApiError('API-backed features require real authentication.', 'mock', { retryable: false });
  }

  const token = getAuthToken();

  if (!token) {
    throw new ApiError('Your session has expired. Please log in again.', 'http', { status: 401, retryable: false });
  }

  const headers = new Headers(options.headers);
  headers.set('Authorization', `Token ${token}`);

  try {
    return await request(path, {
      ...options,
      headers,
    });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      clearAuthToken();
      await clearPersistedAuthToken();
    }
    throw error;
  }
}

/**
 * Performs one safe GET request. A screen-level Retry action should call this
 * again after the user presses Retry; mutations must not be retried.
 */
export function authenticatedGet(path: string, options: Omit<RequestInit, 'method' | 'body'> = {}) {
  return authenticatedFetch(path, { ...options, method: 'GET' });
}

export type ApiAccount = {
  id: number;
  name: string;
  account_type: 'cash' | 'checking' | 'savings' | 'credit' | 'other';
  currency: string;
  opening_balance_minor: number;
  balance_minor?: number;
  is_archived: boolean;
  created_at?: string;
  updated_at?: string;
};

export async function getAccounts(): Promise<ApiAccount[]> {
  const response = await authenticatedGet('/accounts/');
  const rows: unknown = await response.json();
  if (!Array.isArray(rows)) {
    throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  }
  return rows as ApiAccount[];
}

export async function createAccount(payload: Pick<ApiAccount, 'name' | 'account_type' | 'opening_balance_minor'>): Promise<ApiAccount> {
  const response = await authenticatedFetch('/accounts/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, currency: 'USD' }),
  });
  return response.json() as Promise<ApiAccount>;
}

export async function updateAccount(id: number, payload: Pick<ApiAccount, 'name' | 'account_type'>): Promise<ApiAccount> {
  const response = await authenticatedFetch(`/accounts/${id}/`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return response.json() as Promise<ApiAccount>;
}

export async function adjustAccountBalance(
  id: number,
  payload: { amount_minor: number; adjustment_direction: 'increase' | 'decrease'; occurred_on: string },
): Promise<ApiAccount> {
  const response = await authenticatedFetch(`/accounts/${id}/adjust-balance/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return response.json() as Promise<ApiAccount>;
}

export async function setAccountBalance(
  id: number,
  payload: { target_balance_minor: number; occurred_on: string },
): Promise<ApiAccount> {
  const response = await authenticatedFetch(`/accounts/${id}/set-balance/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return response.json() as Promise<ApiAccount>;
}

export async function deleteAccount(id: number): Promise<void> {
  await authenticatedFetch(`/accounts/${id}/`, { method: 'DELETE' });
}

export type ApiTransaction = {
  id: number;
  account: number | null;
  account_name?: string;
  category: number | null;
  transaction_type: 'income' | 'expense' | 'transfer' | 'adjustment';
  adjustment_direction?: 'increase' | 'decrease' | null;
  amount_minor: number;
  currency?: string;
  occurred_on: string;
  merchant: string;
  note: string;
  transfer_account?: number | null;
  transfer_account_name?: string;
  created_at?: string;
  updated_at?: string;
};

export type CreateTransactionPayload = {
  account: number;
  category?: number | null;
  transaction_type: 'income' | 'expense' | 'transfer';
  amount_minor: number;
  currency?: string;
  occurred_on: string;
  merchant?: string;
  note?: string;
  transfer_account?: number | null;
};

export async function createTransaction(payload: CreateTransactionPayload): Promise<ApiTransaction> {
  const response = await authenticatedFetch('/transactions/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, currency: payload.currency ?? 'USD' }),
  });
  return response.json() as Promise<ApiTransaction>;
}

export async function deleteTransaction(id: number): Promise<void> {
  await authenticatedFetch(`/transactions/${id}/`, { method: 'DELETE' });
}

export type ApiCategory = {
  id: number;
  name: string;
  category_type: 'income' | 'expense';
  is_archived: boolean;
};

export async function getCategories(): Promise<ApiCategory[]> {
  const response = await authenticatedGet('/categories/');
  const rows: unknown = await response.json();
  if (!Array.isArray(rows)) throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  return rows as ApiCategory[];
}

export async function createCategory(payload: Pick<ApiCategory, 'name' | 'category_type'>): Promise<ApiCategory> {
  const response = await authenticatedFetch('/categories/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return response.json() as Promise<ApiCategory>;
}

export type ApiBudget = {
  id: number;
  category: number;
  name: string;
  amount_minor: number;
  period_start: string;
  period_end: string;
  currency: string;
  is_continuing: boolean;
  spent_minor?: number;
  remaining_minor?: number;
};

export async function getBudgetWindow(): Promise<{ month: string; budgets: ApiBudget[] }[]> {
  const response = await authenticatedGet('/budgets/window/');
  const result: unknown = await response.json();
  if (typeof result !== 'object' || result === null || !Array.isArray((result as { months?: unknown }).months)) {
    throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  }
  return (result as { months: { period_start: string; budgets: ApiBudget[] }[] }).months.map((item) => ({
    month: item.period_start.slice(0, 7),
    budgets: item.budgets,
  }));
}

export async function createBudget(payload: Pick<ApiBudget, 'category' | 'name' | 'amount_minor' | 'period_start' | 'period_end'>): Promise<ApiBudget> {
  const response = await authenticatedFetch('/budgets/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, currency: 'USD' }),
  });
  return response.json() as Promise<ApiBudget>;
}

export async function updateBudgetRequest(id: number, payload: Partial<Pick<ApiBudget, 'category' | 'name' | 'amount_minor' | 'period_start' | 'period_end'>>): Promise<ApiBudget> {
  const response = await authenticatedFetch(`/budgets/${id}/`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return response.json() as Promise<ApiBudget>;
}

export async function deleteBudgetFromDate(id: number, fromDate: string): Promise<void> {
  await authenticatedFetch(`/budgets/${id}/delete-future/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ from_date: fromDate }),
  });
}

export type FinancialSummary = {
  period_start: string;
  period_end: string;
  by_category: { category_id: number | null; category_name: string | null; total_expenses_minor?: number; total_minor?: number }[];
  total_balance_minor: number;
  total_assets_minor: number;
  total_income_minor: number;
  total_expenses_minor: number;
  monthly_cash_flow_minor: number;
};

export type MonthlyReport = {
  period_start: string;
  period_end: string;
  months: { month: string; income_minor: number; expenses_minor: number; net_cash_flow_minor: number }[];
};

export async function getCurrentMonthSummary(): Promise<FinancialSummary> {
  const response = await authenticatedGet('/summary/current-month/');
  return response.json() as Promise<FinancialSummary>;
}

export async function getMonthlyReport(start: string, end: string): Promise<MonthlyReport> {
  const response = await authenticatedGet(`/reports/monthly/?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`);
  return response.json() as Promise<MonthlyReport>;
}

export type ApiGoal = {
  id: number;
  name: string;
  target_amount_minor: number;
  current_amount_minor: number;
  remaining_amount_minor: number;
  progress_percent: number;
  target_date: string | null;
  currency: string;
  is_completed: boolean;
};

export type ApiGoalContribution = {
  id: number;
  goal: number;
  amount_minor: number;
  contributed_on: string;
};

export async function getGoals(): Promise<ApiGoal[]> {
  const response = await authenticatedGet('/goals/');
  const rows: unknown = await response.json();
  if (!Array.isArray(rows)) throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  return rows as ApiGoal[];
}

export async function createGoal(payload: { name: string; target_amount_minor: number; target_date?: string | null }): Promise<ApiGoal> {
  const response = await authenticatedFetch('/goals/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, currency: 'USD' }),
  });
  return response.json() as Promise<ApiGoal>;
}

export async function deleteGoal(id: number): Promise<void> {
  await authenticatedFetch(`/goals/${id}/`, { method: 'DELETE' });
}

export async function createGoalContribution(goalId: number, amountMinor: number, contributedOn: string): Promise<{ contribution: ApiGoalContribution; goal: ApiGoal }> {
  const response = await authenticatedFetch(`/goals/${goalId}/contributions/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ amount_minor: amountMinor, contributed_on: contributedOn }),
  });
  return response.json() as Promise<{ contribution: ApiGoalContribution; goal: ApiGoal }>;
}

export async function deleteGoalContribution(goalId: number, contributionId: number): Promise<void> {
  await authenticatedFetch(`/goals/${goalId}/contributions/${contributionId}/`, { method: 'DELETE' });
}

export type RecurringTransaction = {
  id: number;
  name: string;
  amount_minor: number;
  transaction_type: 'income' | 'expense';
  frequency: 'weekly' | 'biweekly' | 'monthly';
  next_occurrence: string;
  is_active: boolean;
  currency: string;
};

export type AccountBalance = {
  account_id: number;
  account_name: string;
  balance_minor: number;
};

export type CategoryReportRow = {
  category_id: number | null;
  category_name: string;
  total_minor: number;
  percentage: number;
};

export type MonthlyReportRow = {
  month: string;
  income_minor: number;
  expenses_minor: number;
  net_cash_flow_minor: number;
};

export type FinanceAnalytics = {
  total_balance_minor: number;
  total_income_minor: number;
  total_expenses_minor: number;
  monthly_cash_flow_minor: number;
  account_balances: AccountBalance[];
  categories: CategoryReportRow[];
  months: MonthlyReportRow[];
};

function assertObject(value: unknown): Record<string, unknown> {
  if (typeof value !== 'object' || value === null) {
    throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  }
  return value as Record<string, unknown>;
}

export async function getFinanceAnalytics(): Promise<FinanceAnalytics> {
  const now = new Date();
  const currentMonthStart = new Date(now.getFullYear(), now.getMonth(), 1);
  const rangeStart = new Date(now.getFullYear(), now.getMonth() - 5, 1);
  const iso = (value: Date) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
  const range = `start=${iso(rangeStart)}&end=${iso(new Date(now.getFullYear(), now.getMonth() + 1, 0))}`;
  const currentRange = `start=${iso(currentMonthStart)}&end=${iso(new Date(now.getFullYear(), now.getMonth() + 1, 0))}`;
  const [summaryResponse, categoryResponse, monthlyResponse] = await Promise.all([
    authenticatedGet('/summary/current-month/'),
    authenticatedGet(`/reports/categories/?${currentRange}`),
    authenticatedGet(`/reports/monthly/?${range}`),
  ]);
  const summary = assertObject(await summaryResponse.json());
  const categoryReport = assertObject(await categoryResponse.json());
  const monthlyReport = assertObject(await monthlyResponse.json());
  if (!Array.isArray(summary.account_balances) || !Array.isArray(categoryReport.categories) || !Array.isArray(monthlyReport.months)) {
    throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  }
  return {
    total_balance_minor: Number(summary.total_balance_minor) || 0,
    total_income_minor: Number(summary.total_income_minor) || 0,
    total_expenses_minor: Number(summary.total_expenses_minor) || 0,
    monthly_cash_flow_minor: Number(summary.monthly_cash_flow_minor) || 0,
    account_balances: summary.account_balances as AccountBalance[],
    categories: categoryReport.categories as CategoryReportRow[],
    months: monthlyReport.months as MonthlyReportRow[],
  };
}

export async function getRecurringTransactions(includeInactive = false): Promise<RecurringTransaction[]> {
  const response = await authenticatedGet(`/recurring-transactions/?active=${includeInactive ? 'all' : 'true'}`);
  const rows: unknown = await response.json();
  if (!Array.isArray(rows)) throw new ApiError('The service returned an invalid response. Please try again.', 'invalid_response', { retryable: false });
  return rows as RecurringTransaction[];
}

export async function createRecurringTransaction(payload: Omit<RecurringTransaction, 'id' | 'is_active' | 'currency'> & { currency?: string }): Promise<RecurringTransaction> {
  const response = await authenticatedFetch('/recurring-transactions/', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...payload, currency: payload.currency ?? 'USD' }) });
  return response.json() as Promise<RecurringTransaction>;
}

export async function updateRecurringTransaction(id: number, payload: Partial<Omit<RecurringTransaction, 'id'>>): Promise<RecurringTransaction> {
  const response = await authenticatedFetch(`/recurring-transactions/${id}/`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  return response.json() as Promise<RecurringTransaction>;
}

export async function advanceRecurringTransaction(id: number): Promise<RecurringTransaction> {
  const response = await authenticatedFetch(`/recurring-transactions/${id}/advance/`, { method: 'POST' });
  return response.json() as Promise<RecurringTransaction>;
}

export async function deleteRecurringTransaction(id: number): Promise<void> {
  await authenticatedFetch(`/recurring-transactions/${id}/`, { method: 'DELETE' });
}
