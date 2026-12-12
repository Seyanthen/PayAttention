from calendar import monthrange
from datetime import date, timedelta
import re
import csv
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404

from django.http import JsonResponse
from django.utils import timezone
from django.db import connection, transaction as db_transaction
from django.db.models import Q, IntegerField, Sum, Value
from django.db.models.functions import Coalesce
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, parser_classes
from rest_framework.response import Response
from rest_framework.parsers import FormParser, MultiPartParser

from .models import Account, Budget, Category, Goal, GoalContribution, RecurringTransaction, Transaction
from .permissions import IsOwner
from .serializers import AccountSerializer, BalanceAdjustmentSerializer, BudgetSerializer, CategorySerializer, GoalContributionSerializer, GoalSerializer, RecurringTransactionSerializer, SetBalanceSerializer, TransactionSerializer, UserSerializer
from .services import account_balance_minor, advance_recurring_transaction, budget_performance_report, budget_spent_minor, budget_spent_minor_for_period, category_report, \
        cash_flow_report, financial_summary, goal_progress, monthly_report, import_transactions as import_transactions_service


class OwnedModelViewSet(viewsets.ModelViewSet):
    """Shared owner scoping for CRUD endpoints backed by user-owned models."""
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def perform_create(self, serializer):
        # The owner comes from authentication, never from request payload data.
        serializer.save(owner=self.request.user)

    def get_queryset(self):
        # Filtering before object lookup also prevents detail routes from
        # revealing whether another user's record exists.
        return self.queryset.filter(owner=self.request.user)

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class AccountViewSet(OwnedModelViewSet):
    queryset = Account.objects.all()
    serializer_class = AccountSerializer

    def retrieve(self, request, *args, **kwargs):
        # Balance is derived from ledger entries, so the response reflects the
        # same authoritative calculation used by reports.
        response = super().retrieve(request, *args, **kwargs)
        response.data["balance_minor"] = account_balance_minor(self.get_object())
        return response

    @action(detail=True, methods=["post"], url_path="adjust-balance")
    def adjust_balance(self, request, *args, **kwargs):
        account = self.get_object()
        adjustment = BalanceAdjustmentSerializer(data=request.data, context={"request": request, "account": account})
        adjustment.is_valid(raise_exception=True)
        # Keep corrections in the ledger so every balance change is auditable.
        Transaction.objects.create(
            owner=request.user,
            account=account,
            transaction_type=Transaction.TransactionType.ADJUSTMENT,
            adjustment_direction=adjustment.validated_data["adjustment_direction"],
            amount_minor=adjustment.validated_data["amount_minor"],
            currency=account.currency,
            occurred_on=adjustment.validated_data["occurred_on"],
            merchant="Balance adjustment",
        )
        return Response(AccountSerializer(account, context={"request": request}).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="set-balance")
    def set_balance(self, request, *args, **kwargs):
        # Lock the row while calculating and recording the delta to avoid
        # competing balance corrections overwriting one another.
        with db_transaction.atomic():
            account = get_object_or_404(
                Account.objects.select_for_update(),
                id=self.kwargs["pk"],
                owner=request.user,
            )
            target = SetBalanceSerializer(
                data=request.data,
                context={"request": request, "account": account},
            )
            target.is_valid(raise_exception=True)
            current = account_balance_minor(account)
            difference = target.validated_data["target_balance_minor"] - current
            if difference:
                Transaction.objects.create(
                    owner=request.user,
                    account=account,
                    transaction_type=Transaction.TransactionType.ADJUSTMENT,
                    adjustment_direction=(
                        Transaction.AdjustmentDirection.INCREASE
                        if difference > 0
                        else Transaction.AdjustmentDirection.DECREASE
                    ),
                    amount_minor=abs(difference),
                    currency=account.currency,
                    occurred_on=target.validated_data["occurred_on"],
                    merchant="Balance adjustment",
                )
        return Response(AccountSerializer(account, context={"request": request}).data, status=status.HTTP_200_OK)


class CategoryViewSet(OwnedModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer


class TransactionViewSet(OwnedModelViewSet):
    queryset = Transaction.objects.select_related("account", "category", "transfer_account")
    serializer_class = TransactionSerializer

    @staticmethod
    def _parse_id(value, field_name):
        if not re.fullmatch(r"[1-9]\d*", value or ""):
            raise serializers.ValidationError({field_name: "Must be a positive integer ID."})
        return int(value)

    @staticmethod
    def _parse_date(value, field_name):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
            raise serializers.ValidationError({field_name: "Must use YYYY-MM-DD format."})
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise serializers.ValidationError({field_name: "Must be a valid calendar date."}) from exc

    @staticmethod
    def _parse_minor_units(value, field_name):
        if not re.fullmatch(r"\d+", value or ""):
            raise serializers.ValidationError({field_name: "Must be a non-negative integer number of minor units."})
        return int(value)

    def get_queryset(self):
        # Begin with owner-scoped records, then apply validated query filters.
        queryset = super().get_queryset()
        params = self.request.query_params

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(merchant__icontains=search) | Q(note__icontains=search))

        if params.get("account"):
            queryset = queryset.filter(account_id=self._parse_id(params.get("account"), "account"))
        if params.get("category"):
            queryset = queryset.filter(category_id=self._parse_id(params.get("category"), "category"))
        if params.get("transaction_type"):
            transaction_type = params.get("transaction_type")
            valid_types = {choice for choice, _ in Transaction.TransactionType.choices}
            if transaction_type not in valid_types:
                raise serializers.ValidationError({"transaction_type": "Unsupported transaction type."})
            queryset = queryset.filter(transaction_type=transaction_type)

        start_date = self._parse_date(params.get("start_date"), "start_date") if params.get("start_date") else None
        end_date = self._parse_date(params.get("end_date"), "end_date") if params.get("end_date") else None
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({"end_date": "Must be on or after start_date."})
        if start_date:
            queryset = queryset.filter(occurred_on__gte=start_date)
        if end_date:
            queryset = queryset.filter(occurred_on__lte=end_date)

        min_amount = self._parse_minor_units(params.get("min_amount_minor"), "min_amount_minor") if params.get("min_amount_minor") else None
        max_amount = self._parse_minor_units(params.get("max_amount_minor"), "max_amount_minor") if params.get("max_amount_minor") else None
        if min_amount is not None and max_amount is not None and min_amount > max_amount:
            raise serializers.ValidationError({"max_amount_minor": "Must be greater than or equal to min_amount_minor."})
        if min_amount is not None:
            queryset = queryset.filter(amount_minor__gte=min_amount)
        if max_amount is not None:
            queryset = queryset.filter(amount_minor__lte=max_amount)

        return queryset

    def perform_create(self, serializer):
        data = serializer.validated_data
        account = data["account"]
        if account.owner_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You cannot use an account you do not own.")
        category = data.get("category")
        transfer_account = data.get("transfer_account")
        if category and category.owner_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You cannot use a category you do not own.")
        if transfer_account and transfer_account.owner_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You cannot transfer to an account you do not own.")
        serializer.save(owner=self.request.user)


class BudgetViewSet(OwnedModelViewSet):
    queryset = Budget.objects.select_related("category")
    serializer_class = BudgetSerializer

    def perform_create(self, serializer):
        category = serializer.validated_data["category"]
        if category.owner_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You cannot budget against a category you do not own.")
        serializer.save(owner=self.request.user)

    def retrieve(self, request, *args, **kwargs):
        budget = self.get_object()
        data = self.get_serializer(budget).data
        data["spent_minor"] = budget_spent_minor(budget)
        data["remaining_minor"] = budget.amount_minor - data["spent_minor"]
        return Response(data)

    @action(detail=True, methods=["post"], url_path="delete-future")
    def delete_future(self, request, pk=None):
        budget = self.get_object()
        try:
            from_date = date.fromisoformat(request.data["from_date"])
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "from_date must use YYYY-MM-DD format."}, status=status.HTTP_400_BAD_REQUEST)
        if from_date < budget.period_start:
            from_date = budget.period_start
        matches = Budget.objects.filter(
            owner=request.user,
            category=budget.category,
            name=budget.name,
        )
        for item in matches:
            if item.period_start >= from_date:
                item.delete()
            elif item.period_end >= from_date:
                item.period_end = from_date - timedelta(days=1)
                item.save(update_fields=["period_end", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecurringTransactionViewSet(OwnedModelViewSet):
    queryset = RecurringTransaction.objects.all()
    serializer_class = RecurringTransactionSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset.order_by("next_occurrence", "name", "id")
        active_filter = self.request.query_params.get("active", "true").lower()
        if active_filter == "true":
            queryset = queryset.filter(is_active=True)
        elif active_filter == "false":
            queryset = queryset.filter(is_active=False)
        elif active_filter != "all":
            raise serializers.ValidationError({"active": "Use true, false, or all."})
        return queryset.order_by("next_occurrence", "name", "id")

    @action(detail=True, methods=["post"])
    def advance(self, request, pk=None):
        recurring_transaction = self.get_object()
        if not recurring_transaction.is_active:
            return Response({"detail": "Inactive recurring transactions cannot be advanced."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            advance_recurring_transaction(recurring_transaction)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(recurring_transaction).data)
class GoalViewSet(OwnedModelViewSet):
    queryset = Goal.objects.all()
    serializer_class = GoalSerializer

    def get_queryset(self):
        return super().get_queryset().annotate(current_amount_minor=Coalesce(Sum("contributions__amount_minor"), Value(0), output_field=IntegerField()))

    def _response_data(self, goal):
        # Use the same derived progress fields for list, detail, and mutation
        # responses so clients do not see conflicting representations.
        data = self.get_serializer(goal).data
        data.update(goal_progress(goal))
        return data

    def list(self, request, *args, **kwargs):
        return Response([self._response_data(goal) for goal in self.filter_queryset(self.get_queryset())])

    def retrieve(self, request, *args, **kwargs):
        return Response(self._response_data(self.get_object()))

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(self._response_data(self.get_queryset().get(pk=serializer.instance.pk)), status=status.HTTP_201_CREATED, headers=self.get_success_headers(serializer.data))

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(self._response_data(self.get_queryset().get(pk=instance.pk)))

    @action(detail=True, methods=["get", "post"], url_path="contributions")
    def contributions(self, request, pk=None):
        goal = self.get_object()
        if request.method == "GET":
            rows = goal.contributions.order_by("-contributed_on", "-created_at")
            return Response(GoalContributionSerializer(rows, many=True).data)

        serializer = GoalContributionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contribution = serializer.save(goal=goal)
        return Response({
            "contribution": GoalContributionSerializer(contribution).data,
            "goal": self._response_data(self.get_queryset().get(pk=goal.pk)),
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"contributions/(?P<contribution_id>[^/.]+)")
    def delete_contribution(self, request, pk=None, contribution_id=None):
        goal = self.get_object()
        contribution = goal.contributions.filter(pk=contribution_id).first()
        if contribution is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        contribution.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _month_bounds(month: date) -> tuple[date, date]:
    """Return the first and last calendar day of a month."""
    return month.replace(day=1), month.replace(day=monthrange(month.year, month.month)[1])


def _budget_period_response(user, period_start: date, period_end: date) -> dict:
    # Reuse one response builder so current, window, and month-specific budget
    # endpoints keep identical overlap and total semantics.
    budgets = Budget.objects.filter(
        owner=user,
        period_start__lte=period_end,
        period_end__gte=period_start,
    ).select_related("category")
    serialized_budgets = []
    for budget in budgets:
        data = BudgetSerializer(budget).data
        data["spent_minor"] = budget_spent_minor_for_period(budget, period_start, period_end)
        data["remaining_minor"] = budget.amount_minor - data["spent_minor"]
        serialized_budgets.append(data)
    return {
        "period_start": period_start,
        "period_end": period_end,
        "budgets": serialized_budgets,
        "total_budget_minor": sum(budget["amount_minor"] for budget in serialized_budgets),
        "total_spent_minor": sum(budget["spent_minor"] for budget in serialized_budgets),
        "total_remaining_minor": sum(budget["remaining_minor"] for budget in serialized_budgets),
    }


@api_view(["GET"])
def current_budgets(request):
    period_start, period_end = _month_bounds(timezone.localdate())
    return Response(_budget_period_response(request.user, period_start, period_end))


@api_view(["GET"])
def budget_window(request):
    current = timezone.localdate().replace(day=1)
    first_month_index = current.month - 1 - 12
    first_month = date(current.year + first_month_index // 12, first_month_index % 12 + 1, 1)
    last_month_index = current.month - 1 + 12
    last_month = date(current.year + last_month_index // 12, last_month_index % 12 + 1, 1)
    _, window_end = _month_bounds(last_month)
    budgets = list(Budget.objects.filter(
        owner=request.user,
        period_start__lte=window_end,
        period_end__gte=first_month,
    ).select_related("category"))
    expenses = list(Transaction.objects.filter(
        owner=request.user,
        transaction_type=Transaction.TransactionType.EXPENSE,
        occurred_on__gte=first_month,
        occurred_on__lte=window_end,
    ).values("category_id", "occurred_on", "amount_minor"))
    months = []
    for offset in range(-12, 13):
        month_index = current.month - 1 + offset
        month = date(current.year + month_index // 12, month_index % 12 + 1, 1)
        period_start, period_end = _month_bounds(month)
        serialized = []
        for budget in budgets:
            if budget.period_start > period_end or budget.period_end < period_start:
                continue
            spent = sum(
                row["amount_minor"]
                for row in expenses
                if row["category_id"] == budget.category_id
                and max(budget.period_start, period_start) <= row["occurred_on"] <= min(budget.period_end, period_end)
            )
            data = BudgetSerializer(budget).data
            data["spent_minor"] = spent
            data["remaining_minor"] = budget.amount_minor - spent
            serialized.append(data)
        months.append({
            "period_start": period_start,
            "period_end": period_end,
            "budgets": serialized,
            "total_budget_minor": sum(item["amount_minor"] for item in serialized),
            "total_spent_minor": sum(item["spent_minor"] for item in serialized),
            "total_remaining_minor": sum(item["remaining_minor"] for item in serialized),
        })
    return Response({"months": months})


@api_view(["GET"])
def budgets_for_month(request, month):
    try:
        requested_month = date.fromisoformat(f"{month}-01")
        if len(month) != 7 or month[4] != "-":
            raise ValueError
    except (TypeError, ValueError):
        return Response({"detail": "month must use YYYY-MM format."}, status=status.HTTP_400_BAD_REQUEST)
    period_start, period_end = _month_bounds(requested_month)
    return Response(_budget_period_response(request.user, period_start, period_end))


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def health(request):
    return JsonResponse({"status": "ok"})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def readiness(request):
    """Report whether the application can reach its configured database."""
    try:
        connection.ensure_connection()
    except Exception:
        return Response({"status": "not_ready", "database": "unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"status": "ready", "database": "ok"})


@api_view(["GET"])
def me(request):
    return Response(UserSerializer(request.user).data)


@api_view(["GET"])
def summary(request):
    try:
        period_start = date.fromisoformat(request.query_params["start"])
        period_end = date.fromisoformat(request.query_params["end"])
    except (KeyError, ValueError):
        return Response({"detail": "start and end must be ISO-8601 dates (YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
    if period_end < period_start:
        return Response({"detail": "end must be on or after start."}, status=status.HTTP_400_BAD_REQUEST)
    return Response(financial_summary(request.user, period_start, period_end))


@api_view(["GET"])
def current_month_summary(request):
    period_start, period_end = _month_bounds(timezone.localdate())
    return Response(financial_summary(request.user, period_start, period_end))


@api_view(["GET"])
def export_transactions(request):
    start_value = request.query_params.get("start_date")
    end_value = request.query_params.get("end_date")

    if not start_value:
        return Response(
            {"detail": "start_date is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        period_start = date.fromisoformat(start_value)
        period_end = date.fromisoformat(
            end_value or timezone.localdate().isoformat()
        )
    except ValueError:
        return Response(
            {"detail": "Dates must use YYYY-MM-DD format."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if period_end < period_start:
        return Response(
            {"detail": "end_date must be on or after start_date."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    transactions = (
        Transaction.objects
        .filter(
            owner=request.user,
            occurred_on__gte=period_start,
            occurred_on__lte=period_end,
        )
        .select_related("category")
        .order_by("occurred_on", "id")
    )

    response = HttpResponse(
        content_type="text/csv; charset=utf-8"
    )
    response["Content-Disposition"] = (
        'attachment; filename="transactions.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(["Date", "Description", "Amount", "Category"])

    for transaction in transactions:
        amount = transaction.amount_minor / 100

        if transaction.transaction_type == "expense":
            amount *= -1

        writer.writerow([
            transaction.occurred_on.strftime("%m/%d/%y"),
            transaction.merchant or transaction.note,
            f"{amount:.2f}",
            transaction.category.name
            if transaction.category
            else "",
        ])

    return response

@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def import_transactions_view(request):
    uploaded_file = request.FILES.get("file")

    if uploaded_file is None:
        return Response(
            {"detail": "Upload a CSV file using the 'file' field."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = import_transactions_service(
            request.user,
            uploaded_file,
        )
    except UnicodeDecodeError:
        return Response(
            {"detail": "The CSV file must use UTF-8 encoding."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(result, status=status.HTTP_200_OK)

def _report_dates(request):
    # Reports share one strict parser so every endpoint uses the same date
    # format and inclusive range semantics.
    try:
        start_value = request.query_params["start"]
        end_value = request.query_params["end"]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start_value) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end_value):
            raise ValueError
        period_start = date.fromisoformat(start_value)
        period_end = date.fromisoformat(end_value)
    except (KeyError, TypeError, ValueError):
        return None, None, Response({"detail": "start and end must be ISO-8601 dates (YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
    if period_end < period_start:
        return None, None, Response({"detail": "end must be on or after start."}, status=status.HTTP_400_BAD_REQUEST)
    return period_start, period_end, None


@api_view(["GET"])
def monthly_report_view(request):
    start, end, error = _report_dates(request)
    return error or Response(monthly_report(request.user, start, end))


@api_view(["GET"])
def category_report_view(request):
    start, end, error = _report_dates(request)
    return error or Response(category_report(request.user, start, end))


@api_view(["GET"])
def cash_flow_report_view(request):
    start, end, error = _report_dates(request)
    return error or Response(cash_flow_report(request.user, start, end))


@api_view(["GET"])
def budget_performance_report_view(request):
    start, end, error = _report_dates(request)
    return error or Response(budget_performance_report(request.user, start, end))

