import { readPersistedJson, writePersistedJson } from '@/services/persistent-storage';

export type BudgetCategory = {
  id: string;
  name: string;
  spent: number;
  limit: number;
  color: string;
  recurring: boolean;
  lastActivityAt?: number;
};

export type BudgetMap = Record<string, BudgetCategory[]>;

const STORAGE_KEY = 'pay-attention.budgets';
const monthLabelFormatter = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' });
const currentMonth = getCurrentBudgetMonth();
const initialBudgets: BudgetMap = { [currentMonth]: [] };
let budgets = initialBudgets;
let activeBudgetMonth = currentMonth;
const listeners = new Set<() => void>();

export function getCurrentBudgetMonth(date = new Date()): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

export function getBudgetMonthWindow(date = new Date()): string[] {
  return Array.from({ length: 25 }, (_, index) => {
    const month = new Date(date.getFullYear(), date.getMonth() - 12 + index, 1);
    return getCurrentBudgetMonth(month);
  });
}

export function formatBudgetMonth(month: string): string {
  const [year, monthNumber] = month.split('-').map(Number);
  return Number.isFinite(year) && Number.isFinite(monthNumber) ? monthLabelFormatter.format(new Date(year, monthNumber - 1, 1)) : month;
}

function previousMonth(month: string): string {
  const [year, monthNumber] = month.split('-').map(Number);
  return getCurrentBudgetMonth(new Date(year, monthNumber - 2, 1));
}

function nextMonth(month: string): string {
  const [year, monthNumber] = month.split('-').map(Number);
  return getCurrentBudgetMonth(new Date(year, monthNumber, 1));
}

function publish(nextBudgets: BudgetMap) {
  budgets = nextBudgets;
  void writePersistedJson(STORAGE_KEY, budgets);
  listeners.forEach((listener) => listener());
}

function ensureMonth(month: string, source = budgets): BudgetMap {
  if (source[month]) return source;
  const priorBudgets = source[previousMonth(month)] ?? [];
  return {
    ...source,
    [month]: priorBudgets.filter((budget) => budget.recurring).map((budget) => ({ ...budget, id: `${budget.id}-${month}`, spent: 0, lastActivityAt: undefined })),
  };
}

export function getBudgets(): BudgetMap { return budgets; }
export function subscribeToBudgets(listener: () => void): () => void { listeners.add(listener); return () => listeners.delete(listener); }
export async function loadBudgets(): Promise<void> {
  const stored = await readPersistedJson<BudgetMap>(STORAGE_KEY);
  if (stored) {
    const migrated = Object.fromEntries(Object.entries(stored).map(([month, monthBudgets]) => [
      /^\d{4}-\d{2}$/.test(month) ? month : currentMonth,
      monthBudgets,
    ]));
    budgets = migrated;
    listeners.forEach((listener) => listener());
  }
}

export function getActiveBudgetMonth(): string { return activeBudgetMonth; }
export function setActiveBudgetMonth(month: string) { activeBudgetMonth = month; }

export function addBudget(month: string, budget: BudgetCategory) {
  let next = ensureMonth(month);
  if (budget.recurring) {
    const allMonths = [...new Set([...Object.keys(next), ...getBudgetMonthWindow()])];
    next = Object.fromEntries(allMonths.map((monthName) => {
      const monthBudgets = next[monthName] ?? [];
      return [monthName, monthBudgets.some((item) => item.name.toLowerCase() === budget.name.toLowerCase())
        ? monthBudgets
        : [...monthBudgets, { ...budget, id: `${budget.id}-${monthName}`, spent: 0, lastActivityAt: undefined }]];
    }));
  } else {
    next = { ...next, [month]: [...next[month], budget] };
  }
  publish(next);
}

export function updateBudget(month: string, id: string, changes: Partial<BudgetCategory>) {
  const existing = (budgets[month] ?? []).find((budget) => budget.id === id);
  if (!existing) return;
  const updated = { ...existing, ...changes };
  let next = { ...budgets, [month]: budgets[month].map((budget) => budget.id === id ? updated : budget) };
  if (changes.recurring === true && !existing.recurring) {
    const allMonths = [...new Set([...Object.keys(next), ...getBudgetMonthWindow()])];
    next = Object.fromEntries(allMonths.map((monthName) => {
      const monthBudgets = next[monthName] ?? [];
      return [monthName, monthName === month || monthBudgets.some((budget) => budget.name.toLowerCase() === updated.name.toLowerCase())
        ? monthBudgets
        : [...monthBudgets, { ...updated, id: `${updated.id}-${monthName}`, spent: 0, lastActivityAt: undefined }]];
    }));
  } else if (changes.recurring === false && existing.recurring) {
    next = Object.fromEntries(Object.entries(next).map(([monthName, monthBudgets]) => [monthName, monthName === month ? monthBudgets : monthBudgets.filter((budget) => budget.name.toLowerCase() !== existing.name.toLowerCase())]));
  }
  publish(next);
}

export function deleteBudget(month: string, id: string) {
  publish({ ...budgets, [month]: (budgets[month] ?? []).filter((budget) => budget.id !== id) });
}

export function addBudgetSpent(month: string, categoryName: string, amount: number) {
  const normalizedName = categoryName.trim().toLowerCase();
  let next = ensureMonth(month);
  const monthBudgets = next[month] ?? [];
  const target = monthBudgets.find((budget) => budget.name.trim().toLowerCase() === normalizedName);
  if (!target) return;

  const nextSpent = target.spent + amount;
  next = { ...next, [month]: monthBudgets.map((budget) => budget.id === target.id ? { ...budget, spent: nextSpent, lastActivityAt: Date.now() } : budget) };

  if (amount > 0 && target.recurring && nextSpent > target.limit) {
    const overflow = Math.max(nextSpent - target.limit, 0) - Math.max(target.spent - target.limit, 0);
    const followingMonth = nextMonth(month);
    next = ensureMonth(followingMonth, next);
    next[followingMonth] = (next[followingMonth] ?? []).map((budget) => budget.name.trim().toLowerCase() === normalizedName ? { ...budget, spent: budget.spent + overflow, lastActivityAt: Date.now() } : budget);
  }
  publish(next);
}
