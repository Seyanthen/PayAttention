export type TransactionKind = 'expense' | 'income' | 'transfer' | 'adjustment' | 'goal';

export type Transaction = {
  id: number;
  merchant: string;
  amount: number;
  category: string;
  categoryId?: string;
  contributionId?: number;
  account: string;
  transferAccount?: string;
  date: string;
  timestamp?: string;
  notes: string;
  kind: TransactionKind;
  adjustmentDirection?: 'increase' | 'decrease';
};
