from datetime import timedelta
from django.contrib.auth import get_user_model
from rest_framework import serializers
import re

from .models import Account, Budget, Category, Goal, GoalContribution, RecurringTransaction, Transaction
from .services import account_balance_minor

User = get_user_model()
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _normalize_currency(value):
    # Normalize before validating so equivalent inputs are stored consistently.
    value = value.strip().upper()
    if not _CURRENCY_RE.fullmatch(value):
        raise serializers.ValidationError("Currency must be a three-letter ISO code, such as USD.")
    return value


def _request_user(serializer):
    request = serializer.context.get("request")
    return getattr(request, "user", None)


def _validate_owned(value, user, field_name):
    # Related-object IDs are user input, so ownership must be checked explicitly.
    if value is not None and value.owner_id != getattr(user, "id", None):
        raise serializers.ValidationError({field_name: "You can only use records that you own."})


class AccountSerializer(serializers.ModelSerializer):
    """Validate account input and expose its calculated current balance."""
    balance_minor = serializers.SerializerMethodField()

    class Meta:
        model = Account
        fields = ["id", "name", "account_type", "currency", "opening_balance_minor", "balance_minor", "is_archived", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_balance_minor(self, account):
        return account_balance_minor(account)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Account name cannot be empty.")
        return value

    def validate_currency(self, value):
        return _normalize_currency(value)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "category_type", "is_archived", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Category name cannot be empty.")
        return value


class TransactionSerializer(serializers.ModelSerializer):
    """Validate relationships and rules for each ledger transaction type."""
    class Meta:
        model = Transaction
        fields = ["id", "account", "category", "transaction_type", "adjustment_direction", "amount_minor", "currency", "occurred_on", "merchant", "note", "transfer_account", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        user = _request_user(self)
        account = attrs.get("account", getattr(self.instance, "account", None))
        transaction_type = attrs.get("transaction_type", getattr(self.instance, "transaction_type", None))
        category = attrs.get("category", getattr(self.instance, "category", None))
        transfer_account = attrs.get("transfer_account", getattr(self.instance, "transfer_account", None))
        adjustment_direction = attrs.get("adjustment_direction", getattr(self.instance, "adjustment_direction", None))

        # Check all related records before applying transaction-specific rules.
        _validate_owned(account, user, "account")
        _validate_owned(category, user, "category")
        _validate_owned(transfer_account, user, "transfer_account")

        # Transfers need a distinct destination; adjustments use a direction
        # and cannot also carry category or transfer metadata.
        if transaction_type == Transaction.TransactionType.TRANSFER and not transfer_account:
            raise serializers.ValidationError({"transfer_account": "Transfers require a destination account."})
        if transaction_type != Transaction.TransactionType.TRANSFER and transfer_account:
            raise serializers.ValidationError({"transfer_account": "Only transfers can specify a destination account."})
        if transaction_type == Transaction.TransactionType.TRANSFER and account and account == transfer_account:
            raise serializers.ValidationError({"transfer_account": "A transfer must use a different destination account."})
        if transaction_type == Transaction.TransactionType.ADJUSTMENT and not adjustment_direction:
            raise serializers.ValidationError({"adjustment_direction": "Balance adjustments require an increase or decrease direction."})
        if transaction_type != Transaction.TransactionType.ADJUSTMENT and adjustment_direction:
            raise serializers.ValidationError({"adjustment_direction": "Only balance adjustments can specify a direction."})
        if transaction_type == Transaction.TransactionType.ADJUSTMENT and (category or transfer_account):
            raise serializers.ValidationError({"transaction_type": "Balance adjustments cannot have a category or destination account."})
        if transaction_type == Transaction.TransactionType.INCOME and category and category.category_type != Category.CategoryType.INCOME:
            raise serializers.ValidationError({"category": "Income transactions require an income category."})
        if transaction_type == Transaction.TransactionType.EXPENSE and category and category.category_type != Category.CategoryType.EXPENSE:
            raise serializers.ValidationError({"category": "Expense transactions require an expense category."})
        return attrs

    def validate_currency(self, value):
        return _normalize_currency(value)


class BalanceAdjustmentSerializer(serializers.Serializer):
    amount_minor = serializers.IntegerField(min_value=1)
    adjustment_direction = serializers.ChoiceField(choices=Transaction.AdjustmentDirection.choices)
    occurred_on = serializers.DateField()

    def validate(self, attrs):
        account = self.context["account"]
        user = _request_user(self)
        if account.owner_id != getattr(user, "id", None):
            raise serializers.ValidationError("You can only adjust an account that you own.")
        return attrs


class SetBalanceSerializer(serializers.Serializer):
    target_balance_minor = serializers.IntegerField()
    occurred_on = serializers.DateField()

    def validate(self, attrs):
        account = self.context["account"]
        user = _request_user(self)
        if account.owner_id != getattr(user, "id", None):
            raise serializers.ValidationError("You can only set the balance of an account that you own.")
        return attrs


class BudgetSerializer(serializers.ModelSerializer):
    """Validate expense budgets and expose whether they continue next month."""
    is_continuing = serializers.SerializerMethodField()
    class Meta:
        model = Budget
        fields = ["id", "category", "name", "amount_minor", "period_start", "period_end", "currency", "is_continuing", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        user = _request_user(self)
        if attrs.get("period_end", getattr(self.instance, "period_end", None)) < attrs.get("period_start", getattr(self.instance, "period_start", None)):
            raise serializers.ValidationError({"period_end": "The budget period must end on or after it starts."})
        category = attrs.get("category", getattr(self.instance, "category", None))
        _validate_owned(category, user, "category")
        if category and category.category_type != Category.CategoryType.EXPENSE:
            raise serializers.ValidationError({"category": "Budgets require an expense category."})
        return attrs

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Budget name cannot be empty.")
        return value

    def validate_currency(self, value):
        return _normalize_currency(value)

    def get_is_continuing(self, budget):
        # Moving through day 28 guarantees that adding four days crosses into
        # the next month for every valid calendar month.
        next_month = (budget.period_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        return budget.period_end >= next_month


class GoalContributionSerializer(serializers.ModelSerializer):
    class Meta:
        model = GoalContribution
        fields = ["id", "goal", "amount_minor", "contributed_on", "created_at", "updated_at"]
        read_only_fields = ["id", "goal", "created_at", "updated_at"]


class GoalSerializer(serializers.ModelSerializer):
    current_amount_minor = serializers.IntegerField(read_only=True)
    remaining_amount_minor = serializers.IntegerField(read_only=True)
    progress_percent = serializers.DecimalField(max_digits=7, decimal_places=2, read_only=True)

    class Meta:
        model = Goal
        fields = [
            "id", "name", "target_amount_minor", "current_amount_minor",
            "remaining_amount_minor", "progress_percent", "target_date",
            "currency", "is_completed", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "current_amount_minor", "remaining_amount_minor", "progress_percent", "created_at", "updated_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Goal name cannot be empty.")
        return value

    def validate_currency(self, value):
        return _normalize_currency(value)

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email"]
        read_only_fields = fields


class RecurringTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RecurringTransaction
        fields = ["id", "name", "amount_minor", "transaction_type", "frequency", "next_occurrence", "is_active", "currency", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name cannot be empty.")
        return value

    def validate_currency(self, value):
        return _normalize_currency(value)

