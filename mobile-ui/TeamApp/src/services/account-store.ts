export type SharedAccount = {
  id: number;
  name: string;
  type: string;
  balance: number;
  last4: string;
  persisted: boolean;
};

const initialAccounts: SharedAccount[] = [];

let accounts = initialAccounts;
const listeners = new Set<() => void>();

function publish(nextAccounts: SharedAccount[]) {
  accounts = nextAccounts;
  listeners.forEach((listener) => listener());
}

export function getAccounts(): SharedAccount[] { return accounts; }
export function subscribeToAccounts(listener: () => void): () => void { listeners.add(listener); return () => listeners.delete(listener); }
export async function loadAccounts(): Promise<void> {
  // Accounts are loaded from the backend by the accounts screen.
}
export function hasPersistedAccounts(): boolean { return false; }
export function replaceAccounts(nextAccounts: SharedAccount[]) { publish(nextAccounts); }
export function addAccount(account: SharedAccount) { publish([...accounts, account]); }
export function replaceAccount(account: SharedAccount) { publish(accounts.map((item) => item.id === account.id ? account : item)); }
export function removeAccount(id: number) { publish(accounts.filter((account) => account.id !== id)); }

export function adjustAccountBalance(name: string, amount: number) {
  publish(accounts.map((account) => account.name === name ? { ...account, balance: account.balance + amount } : account));
}
