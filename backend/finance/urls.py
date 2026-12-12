from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from .views import (
    AccountViewSet,
    BudgetViewSet,
    CategoryViewSet,
    RecurringTransactionViewSet,
    TransactionViewSet,
    GoalViewSet,
    budget_performance_report_view,
    budgets_for_month,
    current_budgets,
    budget_window,
    current_month_summary,
    cash_flow_report_view,
    category_report_view,
    health,
    readiness,
    monthly_report_view,
    me,
    summary,
    export_transactions,
    import_transactions_view
)

# The router supplies standard list/detail CRUD routes for the model APIs.
# Hand-written routes below cover reports and operations that are not CRUD.
router = DefaultRouter()
router.register("accounts", AccountViewSet, basename="account")
router.register("categories", CategoryViewSet, basename="category")
router.register("transactions", TransactionViewSet, basename="transaction")
router.register("budgets", BudgetViewSet, basename="budget")
router.register("recurring-transactions", RecurringTransactionViewSet, basename="recurring-transaction")
router.register("goals", GoalViewSet, basename="goal")

urlpatterns = [
    # Health checks stay outside authentication so load balancers can probe
    # the service even when no user token is available.
    path("health/", health, name="health"),
    path("health/ready/", readiness, name="readiness"),
    path("me/", me, name="me"),
    path("summary/", summary, name="summary"),
    path("summary/current-month/", current_month_summary, name="current-month-summary"),
    path("reports/monthly/", monthly_report_view, name="monthly-report"),
    path("reports/categories/", category_report_view, name="category-report"),
    path("reports/cash-flow/", cash_flow_report_view, name="cash-flow-report"),
    path("reports/budget-performance/", budget_performance_report_view, name="budget-performance-report"),
    path("budgets/current/", current_budgets, name="current-budgets"),
    path("budgets/window/", budget_window, name="budget-window"),
    # Accept malformed named months so the view can return a useful 400,
    # while excluding numeric IDs used by the router's budget detail route.
    re_path(r"^budgets/(?P<month>\d{4}-\d{2}|[A-Za-z][A-Za-z0-9-]*)/$", budgets_for_month, name="budgets-for-month"),
    
    # CSV endpoints use dedicated views because they return/download files
    # rather than normal JSON model representations.
    path(
    "transactions/export/",
    export_transactions,
    name="transaction-export",
),
    
    path(
    "transactions/import/",
    import_transactions_view,
    name="transaction-import",
),
    path("", include(router.urls)),
]

