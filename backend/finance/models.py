from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    # Shared audit fields keep creation and last-update times consistent across
    # all finance records without repeating the field definitions.
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Account(TimeStampedModel):
    class AccountType(models.TextChoices):
        CASH = "cash", "Cash"
        CHECKING = "checking", "Checking"
        SAVINGS = "savings", "Savings"
        CREDIT = "credit", "Credit"
        OTHER = "other", "Other"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="accounts")
    name = models.CharField(max_length=100)
    account_type = models.CharField(max_length=20, choices=AccountType.choices, default=AccountType.CHECKING)
    currency = models.CharField(max_length=3, default="USD")
    # Monetary values are stored as integer minor units (for example, cents)
    # to avoid floating-point rounding errors.
    opening_balance_minor = models.BigIntegerField(default=0)
    is_archived = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "name"], name="unique_account_name_per_owner")]
        ordering = ["name"]


class Category(TimeStampedModel):
    class CategoryType(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=80)
    category_type = models.CharField(max_length=10, choices=CategoryType.choices)
    is_archived = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "name", "category_type"], name="unique_category_per_owner")]
        ordering = ["category_type", "name"]


class Transaction(TimeStampedModel):
    class TransactionType(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"
        TRANSFER = "transfer", "Transfer"
        ADJUSTMENT = "adjustment", "Balance adjustment"

    class AdjustmentDirection(models.TextChoices):
        INCREASE = "increase", "Increase"
        DECREASE = "decrease", "Decrease"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="transactions")
    account = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions")
    account_name = models.CharField(max_length=100, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, null=True, blank=True, related_name="transactions")
    transaction_type = models.CharField(max_length=10, choices=TransactionType.choices)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    adjustment_direction = models.CharField(max_length=8, choices=AdjustmentDirection.choices, null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    occurred_on = models.DateField()
    merchant = models.CharField(max_length=160, blank=True)
    note = models.TextField(blank=True)
    # For transfers, ``account`` is the source and this field is the destination.
    # SET_NULL preserves the transaction when an account is deleted, while the
    # name fields retain the historical account labels for reporting.
    transfer_account = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name="incoming_transfers")
    transfer_account_name = models.CharField(max_length=100, blank=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "occurred_on"]), models.Index(fields=["account", "occurred_on"])]
        ordering = ["-occurred_on", "-created_at"]


class Budget(TimeStampedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="budgets")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="budgets")
    name = models.CharField(max_length=120)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    period_start = models.DateField()
    period_end = models.DateField()
    currency = models.CharField(max_length=3, default="USD")

    class Meta:
        # A budget must describe a valid inclusive date range.
        constraints = [models.CheckConstraint(condition=models.Q(period_end__gte=models.F("period_start")), name="budget_end_on_or_after_start")]
        indexes = [models.Index(fields=["owner", "period_start", "period_end"])]
        ordering = ["-period_start", "name"]

class Goal(TimeStampedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="goals")
    name = models.CharField(max_length=120)
    target_amount_minor = models.BigIntegerField(db_column="target_amount", validators=[MinValueValidator(1)])
    # Kept for compatibility with the original database schema; progress is
    # calculated from GoalContribution records by the service layer.
    legacy_current_amount = models.BigIntegerField(db_column="current_amount", default=0, editable=False)
    target_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    is_completed = models.BooleanField(default=False)

    class Meta:
        db_table = "finance_savingsgoal"


class GoalContribution(TimeStampedModel):
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="contributions")
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    contributed_on = models.DateField(db_column="contribution_date")

    class Meta:
        db_table = "finance_goalcontribution"


class RecurringTransaction(TimeStampedModel):
    class TransactionType(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    class Frequency(models.TextChoices):
        WEEKLY = "weekly", "Weekly"
        BIWEEKLY = "biweekly", "Every 2 weeks"
        MONTHLY = "monthly", "Monthly"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recurring_transactions")
    name = models.CharField(max_length=160)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    transaction_type = models.CharField(max_length=10, choices=TransactionType.choices)
    frequency = models.CharField(max_length=10, choices=Frequency.choices)
    next_occurrence = models.DateField()
    is_active = models.BooleanField(default=True)
    currency = models.CharField(max_length=3, default="USD")

    class Meta:
        indexes = [models.Index(fields=["owner", "is_active", "next_occurrence"], name="finance_rec_owner_i_8fb2d8_idx")]
        ordering = ["next_occurrence", "name", "id"]

