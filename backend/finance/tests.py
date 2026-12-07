from datetime import date

from django.contrib.auth import get_user_model
from django.conf import settings
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Account, Budget, Category, Goal, GoalContribution, RecurringTransaction, Transaction
from .services import account_balance_minor, advance_recurring_transaction, cash_flow_report, category_report, expenses_minor, financial_summary, income_minor, monthly_expenses_minor, monthly_income_minor, monthly_net_cash_flow_minor, monthly_report, next_recurring_date, user_total_assets_minor, user_total_balance_minor


class FinanceApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="test-user", password="safe-password")
        self.other_user = get_user_model().objects.create_user(username="other-user", password="safe-password")
        self.client.force_authenticate(self.user)
        self.account = Account.objects.create(owner=self.user, name="Checking", opening_balance_minor=10000)
        self.other_account = Account.objects.create(owner=self.other_user, name="Other Checking")
        self.expense_category = Category.objects.create(owner=self.user, name="Food", category_type=Category.CategoryType.EXPENSE)
        self.income_category = Category.objects.create(owner=self.user, name="Paycheck", category_type=Category.CategoryType.INCOME)

    def test_account_balance_uses_integer_minor_units(self):
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=1250, occurred_on=date(2026, 1, 1))
        self.assertEqual(account_balance_minor(self.account), 8750)

    def test_balance_adjustment_changes_account_balance_without_affecting_income_or_expenses(self):
        increase = self.client.post(reverse("account-adjust-balance", args=[self.account.id]), {
            "amount_minor": 2500,
            "adjustment_direction": "increase",
            "occurred_on": "2026-01-15",
        }, format="json")
        self.assertEqual(increase.status_code, 200)
        self.assertEqual(increase.data["balance_minor"], 12500)

        decrease = self.client.post(reverse("account-adjust-balance", args=[self.account.id]), {
            "amount_minor": 500,
            "adjustment_direction": "decrease",
            "occurred_on": "2026-01-16",
        }, format="json")
        self.assertEqual(decrease.status_code, 200)
        self.assertEqual(decrease.data["balance_minor"], 12000)
        self.assertEqual(Transaction.objects.filter(account=self.account, transaction_type="adjustment").count(), 2)

        summary = self.client.get(reverse("current-month-summary"))
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data["total_income_minor"], 0)
        self.assertEqual(summary.data["total_expenses_minor"], 0)

    def test_persisted_transaction_and_target_balance_remain_authoritative(self):
        response = self.client.post(reverse("transaction-list"), {
            "account": self.account.id,
            "category": self.income_category.id,
            "transaction_type": "income",
            "amount_minor": 56700,
            "currency": "USD",
            "occurred_on": "2026-01-15",
            "merchant": "Deposit",
            "note": "Persisted transaction",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(account_balance_minor(self.account), 66700)

        saved = self.client.post(reverse("account-set-balance", args=[self.account.id]), {
            "target_balance_minor": 150000,
            "occurred_on": "2026-01-16",
        }, format="json")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.data["balance_minor"], 150000)
        self.assertEqual(account_balance_minor(self.account), 150000)

    def test_balance_adjustment_is_owner_scoped_and_requires_direction(self):
        foreign = Account.objects.create(owner=self.other_user, name="Other", opening_balance_minor=0)
        response = self.client.post(reverse("account-adjust-balance", args=[foreign.id]), {
            "amount_minor": 100,
            "adjustment_direction": "increase",
            "occurred_on": "2026-01-15",
        }, format="json")
        self.assertEqual(response.status_code, 404)

        invalid = self.client.post(reverse("account-adjust-balance", args=[self.account.id]), {
            "amount_minor": 100,
            "occurred_on": "2026-01-15",
        }, format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("adjustment_direction", invalid.data)

    def test_sprint_one_income_expenses_and_total_balance(self):
        Transaction.objects.create(owner=self.user, account=self.account, category=self.income_category, transaction_type="income", amount_minor=200000, occurred_on=date(2026, 1, 1))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=32700, occurred_on=date(2026, 1, 10))
        self.assertEqual(income_minor(self.user), 200000)
        self.assertEqual(expenses_minor(self.user), 32700)
        self.assertEqual(account_balance_minor(self.account), 177300)
        self.assertEqual(user_total_balance_minor(self.user), 177300)

    def test_sprint_one_monthly_cash_flow_uses_inclusive_calendar_month(self):
        Transaction.objects.create(owner=self.user, account=self.account, category=self.income_category, transaction_type="income", amount_minor=200000, occurred_on=date(2026, 1, 1))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=32700, occurred_on=date(2026, 1, 31))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.income_category, transaction_type="income", amount_minor=50000, occurred_on=date(2026, 2, 1))
        self.assertEqual(monthly_income_minor(self.user, 2026, 1), 200000)
        self.assertEqual(monthly_expenses_minor(self.user, 2026, 1), 32700)
        self.assertEqual(monthly_net_cash_flow_minor(self.user, 2026, 1), 167300)

    def test_known_ten_transaction_scenario_matches_manual_totals_across_reports(self):
        """Keep the finance calculations tied to a hand-calculated scenario.

        The amounts intentionally use integer minor units so the expected
        values are independently verifiable: 10 transactions, $827.43 in
        expenses, and $2,000.00 in income.
        """
        expense_amounts = [12500, 9999, 8750, 4200, 3000, 12000, 32294]
        income_amounts = [100000, 50000, 50000]
        for index, amount in enumerate(expense_amounts):
            Transaction.objects.create(
                owner=self.user,
                account=self.account,
                category=self.expense_category,
                transaction_type=Transaction.TransactionType.EXPENSE,
                amount_minor=amount,
                occurred_on=date(2026, 9, 1 + index),
            )
        for index, amount in enumerate(income_amounts):
            Transaction.objects.create(
                owner=self.user,
                account=self.account,
                category=self.income_category,
                transaction_type=Transaction.TransactionType.INCOME,
                amount_minor=amount,
                occurred_on=date(2026, 9, 20 + index),
            )

        expected_expenses = 82743
        expected_income = 200000
        expected_net = expected_income - expected_expenses
        period_start, period_end = date(2026, 9, 1), date(2026, 9, 30)

        self.assertEqual(Transaction.objects.filter(owner=self.user).count(), 10)
        self.assertEqual(expenses_minor(self.user, period_start, period_end), expected_expenses)
        self.assertEqual(income_minor(self.user, period_start, period_end), expected_income)
        self.assertEqual(monthly_expenses_minor(self.user, 2026, 9), expected_expenses)
        self.assertEqual(monthly_income_minor(self.user, 2026, 9), expected_income)
        self.assertEqual(monthly_net_cash_flow_minor(self.user, 2026, 9), expected_net)
        self.assertEqual(account_balance_minor(self.account), self.account.opening_balance_minor + expected_net)

        summary = financial_summary(self.user, period_start, period_end)
        self.assertEqual(summary["total_expenses_minor"], expected_expenses)
        self.assertEqual(summary["total_income_minor"], expected_income)
        self.assertEqual(summary["monthly_cash_flow_minor"], expected_net)
        self.assertEqual(monthly_report(self.user, period_start, period_end)["months"], [{
            "month": "2026-09",
            "income_minor": expected_income,
            "expenses_minor": expected_expenses,
            "net_cash_flow_minor": expected_net,
        }])
        self.assertEqual(category_report(self.user, period_start, period_end)["total_expenses_minor"], expected_expenses)
        self.assertEqual(cash_flow_report(self.user, period_start, period_end)["net_cash_flow_minor"], expected_net)

    def test_sprint_two_financial_summary_returns_database_metrics(self):
        credit = Account.objects.create(owner=self.user, name="Credit Card", account_type=Account.AccountType.CREDIT)
        Transaction.objects.create(owner=self.user, account=self.account, category=self.income_category, transaction_type="income", amount_minor=200000, occurred_on=date(2026, 1, 1))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=32700, occurred_on=date(2026, 1, 31))
        Transaction.objects.create(owner=self.user, account=credit, category=self.expense_category, transaction_type="expense", amount_minor=10000, occurred_on=date(2026, 1, 31))
        summary = financial_summary(self.user, date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(summary["total_income_minor"], 200000)
        self.assertEqual(summary["total_expenses_minor"], 42700)
        self.assertEqual(summary["monthly_cash_flow_minor"], 157300)
        self.assertEqual(summary["total_assets_minor"], 177300)
        self.assertEqual({row["account_name"] for row in summary["account_balances"]}, {"Checking", "Credit Card"})

    def test_summary_endpoint_returns_sprint_two_metrics(self):
        response = self.client.get(reverse("summary"), {"start": "2026-01-01", "end": "2026-01-31"})
        self.assertEqual(response.status_code, 200)
        for field in ("account_balances", "total_assets_minor", "total_expenses_minor", "total_income_minor", "monthly_cash_flow_minor"):
            self.assertIn(field, response.data)

    def test_accounts_are_scoped_to_authenticated_owner(self):
        Account.objects.create(owner=self.other_user, name="Private")
        response = self.client.get(reverse("account-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Checking")

    def test_summary_requires_valid_date_range(self):
        response = self.client.get(reverse("summary"), {"start": "2026-02-01", "end": "2026-01-01"})
        self.assertEqual(response.status_code, 400)

    def test_unauthenticated_account_requests_are_rejected(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(reverse("account-list"))
        self.assertEqual(response.status_code, 401)

    def test_account_crud_assigns_and_preserves_owner(self):
        response = self.client.post(reverse("account-list"), {
            "name": "Savings",
            "account_type": "savings",
            "currency": "usd",
            "opening_balance_minor": 2500,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        created = Account.objects.get(name="Savings")
        self.assertEqual(created.owner, self.user)
        self.assertEqual(response.data["currency"], "USD")

        response = self.client.put(reverse("account-detail", args=[created.id]), {
            "name": "Emergency Savings",
            "account_type": "savings",
            "currency": "USD",
            "opening_balance_minor": 3000,
            "is_archived": False,
        }, format="json")
        self.assertEqual(response.status_code, 200)
        created.refresh_from_db()
        self.assertEqual(created.owner, self.user)
        self.assertEqual(created.name, "Emergency Savings")

        response = self.client.delete(reverse("account-detail", args=[created.id]))
        self.assertEqual(response.status_code, 204)

    def test_account_detail_and_delete_are_owner_scoped(self):
        response = self.client.get(reverse("account-detail", args=[self.other_account.id]))
        self.assertEqual(response.status_code, 404)
        response = self.client.delete(reverse("account-detail", args=[self.other_account.id]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Account.objects.filter(pk=self.other_account.id).exists())

    def test_account_delete_preserves_transaction_account_names(self):
        destination = Account.objects.create(owner=self.user, name="Savings")
        Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=500,
            occurred_on=date(2026, 1, 1),
            merchant="Coffee",
        )
        transfer = Transaction.objects.create(
            owner=self.user,
            account=destination,
            transfer_account=self.account,
            transaction_type="transfer",
            amount_minor=1000,
            occurred_on=date(2026, 1, 2),
            merchant="Move money",
        )

        response = self.client.delete(reverse("account-detail", args=[self.account.id]))

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Account.objects.filter(pk=self.account.id).exists())
        self.assertEqual(Transaction.objects.get(merchant="Coffee").account, None)
        transfer.refresh_from_db()
        self.assertIsNone(transfer.transfer_account)
        self.assertEqual(transfer.transfer_account_name, "Checking")
        transaction_response = self.client.get(reverse("transaction-list"))
        self.assertEqual(transaction_response.status_code, 200)
        deleted_transaction = next(row for row in transaction_response.data if row["merchant"] == "Coffee")
        self.assertIsNone(deleted_transaction["account"])
        self.assertEqual(deleted_transaction["account_name"], "Checking")

    def test_transaction_create_rejects_foreign_related_records(self):
        response = self.client.post(reverse("transaction-list"), {
            "account": self.other_account.id,
            "transaction_type": "expense",
            "amount_minor": 100,
            "currency": "USD",
            "occurred_on": "2026-01-01",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("account", response.data)

    def test_transaction_filters_search_and_combined_fields(self):
        savings_account = Account.objects.create(owner=self.user, name="Filter Savings", opening_balance_minor=0)
        matching = Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=2500,
            occurred_on=date(2026, 9, 1),
            merchant="Walmart",
            note="September groceries",
        )
        Transaction.objects.create(
            owner=self.user,
            account=savings_account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=5000,
            occurred_on=date(2026, 9, 15),
            merchant="Market",
            note="walmart gift card",
        )
        Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.income_category,
            transaction_type="income",
            amount_minor=10000,
            occurred_on=date(2026, 9, 10),
            merchant="Walmart payroll",
        )
        Transaction.objects.create(
            owner=self.other_user,
            account=self.other_account,
            transaction_type="expense",
            amount_minor=2500,
            occurred_on=date(2026, 9, 1),
            merchant="Walmart",
        )

        response = self.client.get(reverse("transaction-list"), {
            "search": "walmart",
            "account": self.account.id,
            "category": self.expense_category.id,
            "transaction_type": "expense",
            "start_date": "2026-09-01",
            "end_date": "2026-09-30",
            "min_amount_minor": "2500",
            "max_amount_minor": "10000",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data], [matching.id])

        note_response = self.client.get(reverse("transaction-list"), {"search": "gift card"})
        self.assertEqual(note_response.status_code, 200)
        self.assertEqual(len(note_response.data), 1)
        self.assertEqual(note_response.data[0]["account"], savings_account.id)

    def test_transaction_filters_include_boundaries_and_can_return_empty(self):
        lower = Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=2500,
            occurred_on=date(2026, 9, 1),
        )
        upper = Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=10000,
            occurred_on=date(2026, 9, 30),
        )
        response = self.client.get(reverse("transaction-list"), {
            "start_date": "2026-09-01",
            "end_date": "2026-09-30",
            "min_amount_minor": "2500",
            "max_amount_minor": "10000",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.data}, {lower.id, upper.id})

        empty_response = self.client.get(reverse("transaction-list"), {"search": "does-not-exist"})
        self.assertEqual(empty_response.status_code, 200)
        self.assertEqual(empty_response.data, [])

    def test_transaction_filters_reject_invalid_values_and_require_authentication(self):
        invalid_queries = [
            {"start_date": "09/01/2026"},
            {"end_date": "2026-02-30"},
            {"min_amount_minor": "-1"},
            {"max_amount_minor": "1.5"},
            {"min_amount_minor": "100", "max_amount_minor": "10"},
            {"transaction_type": "unknown"},
            {"account": "not-an-id"},
        ]
        for query in invalid_queries:
            response = self.client.get(reverse("transaction-list"), query)
            self.assertEqual(response.status_code, 400, query)

        self.client.force_authenticate(user=None)
        response = self.client.get(reverse("transaction-list"))
        self.assertEqual(response.status_code, 401)

    def test_transaction_update_cannot_change_to_foreign_account(self):
        transaction = Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=100,
            occurred_on=date(2026, 1, 1),
        )
        response = self.client.put(reverse("transaction-detail", args=[transaction.id]), {
            "account": self.other_account.id,
            "category": self.expense_category.id,
            "transaction_type": "expense",
            "amount_minor": 200,
            "currency": "USD",
            "occurred_on": "2026-01-02",
            "merchant": "Test merchant",
            "note": "Updated",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        transaction.refresh_from_db()
        self.assertEqual(transaction.account_id, self.account.id)

    def test_transaction_crud_and_cross_user_detail_isolation(self):
        response = self.client.post(reverse("transaction-list"), {
            "account": self.account.id,
            "category": self.expense_category.id,
            "transaction_type": "expense",
            "amount_minor": 1250,
            "currency": "USD",
            "occurred_on": "2026-01-01",
            "merchant": "Groceries",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        transaction_id = response.data["id"]

        response = self.client.get(reverse("transaction-detail", args=[transaction_id]))
        self.assertEqual(response.status_code, 200)
        response = self.client.put(reverse("transaction-detail", args=[transaction_id]), {
            "account": self.account.id,
            "category": self.expense_category.id,
            "transaction_type": "expense",
            "amount_minor": 1500,
            "currency": "USD",
            "occurred_on": "2026-01-01",
            "merchant": "Groceries",
            "note": "Updated",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        response = self.client.delete(reverse("transaction-detail", args=[transaction_id]))
        self.assertEqual(response.status_code, 204)

        other_transaction = Transaction.objects.create(
            owner=self.other_user,
            account=self.other_account,
            transaction_type="expense",
            amount_minor=100,
            occurred_on=date(2026, 1, 1),
        )
        response = self.client.get(reverse("transaction-detail", args=[other_transaction.id]))
        self.assertEqual(response.status_code, 404)

    def test_category_crud_and_owner_isolation(self):
        response = self.client.post(reverse("category-list"), {
            "name": "  Transport  ",
            "category_type": "expense",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["name"], "Transport")

        Category.objects.create(owner=self.other_user, name="Private", category_type="expense")
        response = self.client.get(reverse("category-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["name"] for row in response.data}, {"Food", "Paycheck", "Transport"})

    def test_budget_crud_and_current_month_report(self):
        budget = Budget.objects.create(
            owner=self.user,
            category=self.expense_category,
            name="January Food",
            amount_minor=5000,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
        )
        Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=1250,
            occurred_on=date(2026, 1, 15),
        )
        response = self.client.get(reverse("budget-detail", args=[budget.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["spent_minor"], 1250)
        self.assertEqual(response.data["remaining_minor"], 3750)

        response = self.client.get(reverse("budgets-for-month", args=["2026-01"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["period_start"], date(2026, 1, 1))
        self.assertEqual(response.data["budgets"][0]["spent_minor"], 1250)

    def test_budget_rejects_foreign_or_income_category(self):
        foreign_category = Category.objects.create(owner=self.other_user, name="Other Food", category_type="expense")
        response = self.client.post(reverse("budget-list"), {
            "category": foreign_category.id,
            "name": "Foreign Budget",
            "amount_minor": 1000,
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "currency": "USD",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.data)

        income_category = Category.objects.create(owner=self.user, name="Salary", category_type="income")
        response = self.client.post(reverse("budget-list"), {
            "category": income_category.id,
            "name": "Income Budget",
            "amount_minor": 1000,
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "currency": "USD",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.data)

    def test_current_month_summary_and_invalid_budget_month(self):
        response = self.client.get(reverse("current-month-summary"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("period_start", response.data)
        self.assertIn("period_end", response.data)

        response = self.client.get(reverse("budgets-for-month", args=["not-a-month"]))
        self.assertEqual(response.status_code, 400)

    def test_recurring_transactions_are_scoped_and_ordered(self):
        later = RecurringTransaction.objects.create(owner=self.user, name="Later", amount_minor=2000, transaction_type="expense", frequency="monthly", next_occurrence=date(2026, 10, 14))
        first = RecurringTransaction.objects.create(owner=self.user, name="First", amount_minor=1000, transaction_type="income", frequency="biweekly", next_occurrence=date(2026, 10, 2))
        foreign = RecurringTransaction.objects.create(owner=self.other_user, name="Private", amount_minor=500, transaction_type="expense", frequency="weekly", next_occurrence=date(2026, 10, 1))
        response = self.client.get(reverse("recurring-transaction-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data], [first.id, later.id])
        self.assertEqual(self.client.get(reverse("recurring-transaction-detail", args=[foreign.id])).status_code, 404)

    def test_recurring_list_defaults_to_active_and_supports_explicit_status_filters(self):
        active = RecurringTransaction.objects.create(owner=self.user, name="Active", amount_minor=100, transaction_type="expense", frequency="weekly", next_occurrence=date(2026, 10, 1))
        inactive = RecurringTransaction.objects.create(owner=self.user, name="Inactive", amount_minor=200, transaction_type="expense", frequency="weekly", next_occurrence=date(2026, 10, 2), is_active=False)
        self.assertEqual([row["id"] for row in self.client.get(reverse("recurring-transaction-list")).data], [active.id])
        self.assertEqual([row["id"] for row in self.client.get(reverse("recurring-transaction-list"), {"active": "false"}).data], [inactive.id])
        self.assertEqual({row["id"] for row in self.client.get(reverse("recurring-transaction-list"), {"active": "all"}).data}, {active.id, inactive.id})
        self.assertEqual(self.client.get(reverse("recurring-transaction-list"), {"active": "invalid"}).status_code, 400)
        response = self.client.patch(reverse("recurring-transaction-detail", args=[inactive.id]), {"is_active": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_active"])

    def test_recurring_transaction_crud_and_validation(self):
        response = self.client.post(reverse("recurring-transaction-list"), {
            "name": " Rent ", "amount_minor": 95000, "transaction_type": "expense",
            "frequency": "monthly", "next_occurrence": "2026-10-01", "currency": "usd",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        recurring_id = response.data["id"]
        self.assertEqual(response.data["name"], "Rent")
        self.assertEqual(response.data["currency"], "USD")
        response = self.client.patch(reverse("recurring-transaction-detail", args=[recurring_id]), {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_active"])
        self.assertEqual(self.client.delete(reverse("recurring-transaction-detail", args=[recurring_id])).status_code, 204)
        invalid = self.client.post(reverse("recurring-transaction-list"), {
            "name": "", "amount_minor": 0, "transaction_type": "expense",
            "frequency": "daily", "next_occurrence": "2026-02-30",
        }, format="json")
        self.assertEqual(invalid.status_code, 400)
        invalid_currency = self.client.post(reverse("recurring-transaction-list"), {
            "name": "Rent", "amount_minor": 95000, "transaction_type": "expense",
            "frequency": "monthly", "next_occurrence": "2026-10-01", "currency": "ÜSD",
        }, format="json")
        self.assertEqual(invalid_currency.status_code, 400)
        self.assertIn("currency", invalid_currency.data)

    def test_recurring_date_advancement_handles_calendar_edges(self):
        self.assertEqual(next_recurring_date(date(2026, 1, 31), "monthly"), date(2026, 2, 28))
        self.assertEqual(next_recurring_date(date(2028, 1, 31), "monthly"), date(2028, 2, 29))
        self.assertEqual(next_recurring_date(date(2026, 10, 1), "weekly"), date(2026, 10, 8))
        self.assertEqual(next_recurring_date(date(2026, 10, 2), "biweekly"), date(2026, 10, 16))

    def test_recurring_advance_endpoint_persists_schedule_without_creating_transaction(self):
        recurring = RecurringTransaction.objects.create(owner=self.user, name="Rent", amount_minor=95000, transaction_type="expense", frequency="monthly", next_occurrence=date(2028, 1, 31))
        response = self.client.post(reverse("recurring-transaction-advance", args=[recurring.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["next_occurrence"], "2028-02-29")
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertEqual(self.client.post(reverse("recurring-transaction-advance", args=[recurring.id])).status_code, 200)
        recurring.refresh_from_db()
        self.assertEqual(recurring.next_occurrence, date(2028, 3, 29))

    def test_recurring_advance_rejects_inactive_and_hides_foreign_records(self):
        inactive = RecurringTransaction.objects.create(owner=self.user, name="Paused", amount_minor=100, transaction_type="expense", frequency="weekly", next_occurrence=date(2026, 10, 1), is_active=False)
        foreign = RecurringTransaction.objects.create(owner=self.other_user, name="Private", amount_minor=100, transaction_type="expense", frequency="weekly", next_occurrence=date(2026, 10, 1))
        self.assertEqual(self.client.post(reverse("recurring-transaction-advance", args=[inactive.id])).status_code, 400)
        self.assertEqual(self.client.post(reverse("recurring-transaction-advance", args=[foreign.id])).status_code, 404)
    def test_monthly_report_is_inclusive_and_excludes_transfers(self):
        Transaction.objects.create(owner=self.user, account=self.account, category=self.income_category, transaction_type="income", amount_minor=10000, occurred_on=date(2026, 1, 1))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=2500, occurred_on=date(2026, 1, 31))
        Transaction.objects.create(owner=self.user, account=self.account, transfer_account=self.other_account, transaction_type="transfer", amount_minor=9000, occurred_on=date(2026, 1, 15))
        response = self.client.get(reverse("monthly-report"), {"start": "2026-01-01", "end": "2026-01-31"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["months"], [{"month": "2026-01", "income_minor": 10000, "expenses_minor": 2500, "net_cash_flow_minor": 7500}])

    def test_category_report_includes_uncategorized_and_owner_isolation(self):
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=3000, occurred_on=date(2026, 2, 1))
        Transaction.objects.create(owner=self.user, account=self.account, transaction_type="expense", amount_minor=1000, occurred_on=date(2026, 2, 2))
        Transaction.objects.create(owner=self.other_user, account=self.other_account, transaction_type="expense", amount_minor=9999, occurred_on=date(2026, 2, 2))
        response = self.client.get(reverse("category-report"), {"start": "2026-02-01", "end": "2026-02-28"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_expenses_minor"], 4000)
        self.assertEqual({row["category_name"] for row in response.data["categories"]}, {"Food", "Uncategorized"})

    def test_cash_flow_report_validates_dates_and_returns_empty_period(self):
        response = self.client.get(reverse("cash-flow-report"), {"start": "2026-03-01", "end": "2026-03-31"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["net_cash_flow_minor"], 0)
        response = self.client.get(reverse("cash-flow-report"), {"start": "2026-03-02", "end": "2026-03-01"})
        self.assertEqual(response.status_code, 400)
        response = self.client.get(reverse("cash-flow-report"), {"start": "03/01/2026", "end": "2026-03-31"})
        self.assertEqual(response.status_code, 400)

    def test_budget_performance_uses_date_overlap(self):
        budget = Budget.objects.create(owner=self.user, category=self.expense_category, name="Food", amount_minor=5000, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=1500, occurred_on=date(2026, 1, 15))
        Transaction.objects.create(owner=self.user, account=self.account, category=self.expense_category, transaction_type="expense", amount_minor=3000, occurred_on=date(2026, 2, 1))
        response = self.client.get(reverse("budget-performance-report"), {"start": "2026-01-15", "end": "2026-01-31"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["budgets"][0]["budget_id"], budget.id)
        self.assertEqual(response.data["budgets"][0]["spent_minor"], 1500)

    def test_budget_performance_report_returns_dashboard_totals_and_over_budget_categories(self):
        budget = Budget.objects.create(
            owner=self.user,
            category=self.expense_category,
            name="Food",
            amount_minor=5000,
            period_start=date(2026, 2, 1),
            period_end=date(2026, 2, 28),
        )
        Transaction.objects.create(
            owner=self.user,
            account=self.account,
            category=self.expense_category,
            transaction_type="expense",
            amount_minor=6000,
            occurred_on=date(2026, 2, 15),
        )

        response = self.client.get(reverse("budget-performance-report"), {"start": "2026-02-01", "end": "2026-02-28"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_budget_minor"], 5000)
        self.assertEqual(response.data["total_spent_minor"], 6000)
        self.assertEqual(response.data["total_remaining_minor"], -1000)
        self.assertEqual(response.data["budgets"][0]["category_name"], "Food")
        self.assertEqual(response.data["budgets"][0]["percentage_used"], 120.0)
        self.assertTrue(response.data["budgets"][0]["over_budget"])
        self.assertEqual(response.data["over_budget_categories"][0]["budget_id"], budget.id)
        self.assertEqual(response.data["over_budget_categories"][0]["over_by_minor"], 1000)
        self.assertEqual(response.data["spending_by_category"][0]["category_name"], "Food")
        self.assertEqual(response.data["spending_by_category"][0]["total_minor"], 6000)

    def test_goals_are_owner_scoped_and_progress_is_aggregated(self):
        goal = Goal.objects.create(owner=self.user, name="Emergency fund", target_amount_minor=10000, target_date=date(2027, 6, 1))
        GoalContribution.objects.create(goal=goal, amount_minor=3500, contributed_on=date(2026, 1, 1))
        other_goal = Goal.objects.create(owner=self.other_user, name="Private", target_amount_minor=5000, target_date=date(2027, 6, 1))
        response = self.client.get(reverse("goal-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["current_amount_minor"], 3500)
        self.assertEqual(response.data[0]["remaining_amount_minor"], 6500)
        self.assertEqual(response.data[0]["progress_percent"], 35.0)
        self.assertEqual(self.client.get(reverse("goal-detail", args=[other_goal.id])).status_code, 404)

    def test_goal_contributions_can_be_created_and_deleted_for_owned_goal(self):
        goal = Goal.objects.create(owner=self.user, name="Emergency fund", target_amount_minor=10000)
        response = self.client.post(reverse("goal-contributions", args=[goal.id]), {
            "amount_minor": 3500,
            "contributed_on": "2026-01-01",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        contribution_id = response.data["contribution"]["id"]
        self.assertEqual(response.data["goal"]["current_amount_minor"], 3500)
        delete_response = self.client.delete(reverse("goal-delete-contribution", args=[goal.id, contribution_id]))
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(GoalContribution.objects.filter(pk=contribution_id).exists())

    def test_protected_reporting_and_export_endpoints_require_authentication(self):
        self.client.force_authenticate(user=None)
        for url in (
            reverse("me"),
            reverse("summary"),
            reverse("current-month-summary"),
            reverse("monthly-report"),
            reverse("transaction-export"),
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 401, url)

    def test_health_endpoint_is_public_and_does_not_expose_configuration(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_readiness_reports_database_status_and_correlation_id(self):
        response = self.client.get(reverse("readiness"), HTTP_X_REQUEST_ID="qa-run-123")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ready", "database": "ok"})
        self.assertEqual(response["X-Request-ID"], "qa-run-123")

    def test_invalid_correlation_id_is_replaced(self):
        response = self.client.get(reverse("health"), HTTP_X_REQUEST_ID="bad value\r\n")
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response["X-Request-ID"], "bad value\r\n")
        self.assertLessEqual(len(response["X-Request-ID"]), 64)

    def test_pagination_is_available_on_demand_without_changing_legacy_lists(self):
        Account.objects.create(owner=self.user, name="Savings")
        legacy_response = self.client.get(reverse("account-list"))
        self.assertIsInstance(legacy_response.data, list)
        paged_response = self.client.get(reverse("account-list"), {"limit": 1})
        self.assertEqual(paged_response.status_code, 200)
        self.assertEqual(paged_response.data["count"], 2)
        self.assertEqual(len(paged_response.data["results"]), 1)

    def test_api_throttling_is_configured_for_anonymous_and_authenticated_clients(self):
        throttle_classes = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
        self.assertIn("rest_framework.throttling.AnonRateThrottle", throttle_classes)
        self.assertIn("rest_framework.throttling.UserRateThrottle", throttle_classes)
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["anon"], "60/min")
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["user"], "600/min")

    def test_validation_rejects_non_ascii_currency_and_negative_amounts(self):
        response = self.client.post(reverse("account-list"), {
            "name": "Bad Currency", "account_type": "checking",
            "currency": "ＵＳＤ", "opening_balance_minor": 0,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("currency", response.data)

        response = self.client.post(reverse("transaction-list"), {
            "account": self.account.id, "transaction_type": "expense",
            "amount_minor": -1, "currency": "USD", "occurred_on": "2026-01-01",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("amount_minor", response.data)

    def test_cross_user_budget_update_and_delete_are_hidden(self):
        foreign_budget = Budget.objects.create(
            owner=self.other_user,
            category=Category.objects.create(owner=self.other_user, name="Private", category_type="expense"),
            name="Private budget", amount_minor=1000,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
        )
        self.assertEqual(self.client.patch(reverse("budget-detail", args=[foreign_budget.id]), {"name": "Changed"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(reverse("budget-detail", args=[foreign_budget.id])).status_code, 404)

