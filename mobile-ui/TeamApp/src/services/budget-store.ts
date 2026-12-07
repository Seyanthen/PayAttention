import { createBudget as createBudgetRequest, createCategory, deleteBudgetFromDate, getBudgetWindow, getCategories, updateBudgetRequest } from '@/services/api';
import { isMockAuthenticated } from '@/services/auth';

export type BudgetCategory = { id: string; name: string; spent: number; limit: number; color: string; recurring: boolean; periodStart?: string; periodEnd?: string; lastActivityAt?: number };
export type BudgetMap = Record<string, BudgetCategory[]>;
const monthLabelFormatter = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' });
const currentMonth = getCurrentBudgetMonth();
let budgets: BudgetMap = { [currentMonth]: [] };
let activeBudgetMonth = currentMonth;
const listeners = new Set<() => void>();
const colors = ['#4D9DE0', '#E07A5F', '#9B8AFB', '#55A878', '#D49A4A'];

export function getCurrentBudgetMonth(date = new Date()): string { return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`; }
export function getBudgetMonthWindow(date = new Date()): string[] { return Array.from({ length: 25 }, (_, i) => getCurrentBudgetMonth(new Date(date.getFullYear(), date.getMonth() - 12 + i, 1))); }
export function formatBudgetMonth(month: string): string { const [y, m] = month.split('-').map(Number); return Number.isFinite(y) && Number.isFinite(m) ? monthLabelFormatter.format(new Date(y, m - 1, 1)) : month; }
export function getBudgets(): BudgetMap { return budgets; }
export function subscribeToBudgets(listener: () => void): () => void { listeners.add(listener); return () => listeners.delete(listener); }
function publish(next: BudgetMap) { budgets = next; listeners.forEach((listener) => listener()); }
function monthDates(month: string) { const [year, monthNumber] = month.split('-').map(Number); const endDate = new Date(year, monthNumber, 0); return { start: `${year}-${String(monthNumber).padStart(2, '0')}-01`, end: `${year}-${String(monthNumber).padStart(2, '0')}-${String(endDate.getDate()).padStart(2, '0')}` }; }
function addMonths(month: string, amount: number): string { const [year, monthNumber] = month.split('-').map(Number); const value = new Date(year, monthNumber - 1 + amount, 1); return getCurrentBudgetMonth(value); }
function fromApi(row: { id: number; name: string; amount_minor: number; period_start: string; period_end: string; is_continuing: boolean; spent_minor?: number }, index: number): BudgetCategory { return { id: String(row.id), name: row.name, limit: row.amount_minor, spent: row.spent_minor ?? 0, color: colors[index % colors.length], recurring: row.is_continuing, periodStart: row.period_start, periodEnd: row.period_end, lastActivityAt: Date.now() }; }

export async function loadBudgets(): Promise<void> {
  if (isMockAuthenticated()) return;
  const rows = await getBudgetWindow();
  const next: BudgetMap = {};
  rows.forEach(({ month, budgets: monthBudgets }) => { next[month] = monthBudgets.map((row, index) => fromApi(row, index)); });
  publish(next);
}
export function getActiveBudgetMonth(): string { return activeBudgetMonth; }
export function setActiveBudgetMonth(month: string) { activeBudgetMonth = month; }
export async function addBudget(month: string, budget: BudgetCategory): Promise<void> {
  if (isMockAuthenticated()) return;
  const categories = await getCategories();
  let category = categories.find((item) => item.name.toLowerCase() === budget.name.toLowerCase() && item.category_type === 'expense');
  if (!category) category = await createCategory({ name: budget.name, category_type: 'expense' });
  const period = monthDates(month);
  const endPeriod = monthDates(budget.recurring ? addMonths(month, 24) : month);
  await createBudgetRequest({ category: category.id, name: budget.name, amount_minor: budget.limit, period_start: period.start, period_end: endPeriod.end });
  await loadBudgets();
}
export async function updateBudget(month: string, id: string, changes: Partial<BudgetCategory>): Promise<void> { if (!isMockAuthenticated()) { const dates = monthDates(month); await updateBudgetRequest(Number(id), { name: changes.name, amount_minor: changes.limit, period_end: changes.recurring ? monthDates(addMonths(month, 24)).end : dates.end }); await loadBudgets(); } }
export async function deleteBudget(month: string, id: string): Promise<void> { if (!isMockAuthenticated()) { await deleteBudgetFromDate(Number(id), monthDates(month).start); await loadBudgets(); } }
export function addBudgetSpent(_month: string, _categoryName: string, _amount: number) { /* Spending is calculated from backend transactions. */ }
