import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { router, useFocusEffect } from "expo-router";
import {
    ActivityIndicator,
    Pressable,
    ScrollView,
    StyleSheet,
    Text,
    View,
} from "react-native";

import { logout } from "@/services/auth";
import { getApiErrorMessage, getFinanceAnalytics, getRecurringTransactions, type FinanceAnalytics, type RecurringTransaction } from "@/services/api";
import RecurringTransactionsModal from "@/components/RecurringTransactionsModal";
import { AndroidScreenSafeArea } from '@/components/android-screen-safe-area';
import { BrandColors } from '@/constants/theme';

const chartColors = ["#2563eb", "#14b8a6", "#f59e0b", "#8b5cf6", "#ec4899", "#94a3b8"];
const formatCurrency = (minor: number) => `${minor < 0 ? "-" : ""}$${Math.abs(minor / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export default function DashboardScreen() {
    const isMounted = useRef(true);
    const [isLoggingOut, setIsLoggingOut] = useState(false);
    const [message, setMessage] = useState("");
    const [recurring, setRecurring] = useState<RecurringTransaction[]>([]);
    const [analytics, setAnalytics] = useState<FinanceAnalytics | null>(null);
    const [analyticsLoading, setAnalyticsLoading] = useState(true);
    const [analyticsError, setAnalyticsError] = useState("");
    const [recurringLoading, setRecurringLoading] = useState(true);
    const [recurringError, setRecurringError] = useState("");
    const [recurringModalVisible, setRecurringModalVisible] = useState(false);
    const [recurringModalMode, setRecurringModalMode] = useState<"list" | "create">("list");
    const [summary, setSummary] = useState<FinancialSummary | null>(null);
    const [monthlySpendingData, setMonthlySpendingData] = useState(monthlySpending);
    const [spendingCategoriesData, setSpendingCategoriesData] = useState(spendingCategories);
    const [summaryLoading, setSummaryLoading] = useState(true);
    const [summaryError, setSummaryError] = useState("");

    const loadSummary = useCallback(async () => {
        if (isMockAuthenticated()) {
            setSummaryLoading(false);
            return;
        }

        setSummaryLoading(true); setSummaryError("");
        try {
            const current = await getCurrentMonthSummary();
            if (!isMounted.current) return;
            setSummary(current);
            setSpendingCategoriesData(toCategoryData(current));
            try {
                const end = new Date();
                const start = new Date(end.getFullYear(), end.getMonth() - 5, 1);
                const monthly = await getMonthlyReport(formatDate(start), formatDate(end));
                if (isMounted.current) setMonthlySpendingData(monthly.months.map((month) => ({ month: formatMonth(month.month), amount: month.expenses_minor })));
            } catch {
                // The primary balance and current-month metrics remain usable if the trend report is unavailable.
            }
        } catch (error) {
            if (isMounted.current) setSummaryError(getApiErrorMessage(error, "Unable to load dashboard data."));
        } finally {
            if (isMounted.current) setSummaryLoading(false);
        }
    }, []);

    async function loadRecurring() {
        setRecurringLoading(true); setRecurringError("");
        try { setRecurring((await getRecurringTransactions()).slice(0, 4)); }
        catch (error) { setRecurringError(getApiErrorMessage(error, "Unable to load recurring transactions.")); }
        finally { setRecurringLoading(false); }
    }

    useEffect(() => () => {
        isMounted.current = false;
    }, []);

    useEffect(() => {
        const timer = setTimeout(() => { void loadRecurring(); }, 0);
        return () => clearTimeout(timer);
    }, []);

    async function loadAnalytics() {
        setAnalyticsLoading(true); setAnalyticsError("");
        try { setAnalytics(await getFinanceAnalytics()); }
        catch (error) { setAnalyticsError(getApiErrorMessage(error, "Unable to load analytics.")); }
        finally { setAnalyticsLoading(false); }
    }

    useEffect(() => {
        const timer = setTimeout(() => { void loadAnalytics(); }, 0);
        return () => clearTimeout(timer);
    }, []);

    async function handleLogout() {
        if (isLoggingOut) return;

        setIsLoggingOut(true);
        setMessage("");
        try {
            await logout();
            if (isMounted.current) router.replace("/login");
        } catch {
            if (isMounted.current) setMessage("We couldn't complete logout. Please try again.");
        } finally {
            if (isMounted.current) setIsLoggingOut(false);
        }
    }

    function openRecurringModal(mode: "list" | "create") {
        setRecurringModalMode(mode);
        setRecurringModalVisible(true);
    }

    return (
        <AndroidScreenSafeArea style={styles.safeArea}>
            <ScrollView contentContainerStyle={styles.container}>
                <View style={styles.header}>
                    <Text style={styles.title}>Dashboard</Text>
                    <Text style={styles.subtitle}>A clear view of your money</Text>
                </View>

                <View style={styles.balanceCard}>
                    <Text style={styles.cardLabel}>Total Balance</Text>
                    {analyticsLoading ? <ActivityIndicator color="#dbeafe" /> : <Text style={styles.balance}>{formatCurrency(analytics?.total_balance_minor ?? 0)}</Text>}
                </View>

                <View style={styles.monthlyCard}>
                    <View style={styles.monthHeader}>
                        <Text style={styles.monthTitle}>This month</Text>
                        <Text style={styles.monthCaption}>Monthly overview</Text>
                    </View>
                    <SummaryRow label="Income" amount={formatCurrency(analytics?.total_income_minor ?? 0)} amountStyle={styles.incomeText} />
                    <SummaryRow label="Expenses" amount={formatCurrency(analytics?.total_expenses_minor ?? 0)} amountStyle={styles.expenseText} />
                    <View style={styles.divider} />
                    <SummaryRow label="Net" amount={formatCurrency(analytics?.monthly_cash_flow_minor ?? 0)} amountStyle={styles.netText} />
                </View>

                {summaryError ? <Text style={styles.message}>{summaryError}</Text> : null}

                <View style={styles.chartCard} accessibilityLabel="Spending by category chart">
                    <View style={styles.chartHeader}>
                        <Text style={styles.chartTitle}>Spending by category</Text>
                        <Text style={styles.chartCaption}>Current month · {formatCurrency(analytics?.total_expenses_minor ?? 0)}</Text>
                    </View>
                    {analyticsError ? <View><Text style={styles.message}>{analyticsError}</Text><Pressable onPress={() => void loadAnalytics()}><Text style={styles.linkText}>Retry</Text></Pressable></View> : null}
                    {!analyticsLoading && !analyticsError && (analytics?.categories.length ?? 0) === 0 ? <Text style={styles.emptyText}>No expenses in this period yet.</Text> : null}
                    {(analytics?.categories ?? []).map((category, index) => (
                        <View key={category.name} style={styles.categoryRow}>
                            <View style={styles.categoryLabelRow}>
                                <View style={[styles.categoryDot, { backgroundColor: chartColors[index % chartColors.length] }]} />
                                <Text style={styles.categoryName}>{category.name}</Text>
                                <Text style={styles.categoryAmount}>{formatCurrency(category.total_minor)}</Text>
                                <Text style={styles.categoryPercentage}>{category.percentage.toFixed(1)}%</Text>
                            </View>
                            <View style={styles.categoryTrack}>
                                <View style={[styles.categoryBar, { backgroundColor: chartColors[index % chartColors.length], width: `${category.percentage}%` }]} />
                            </View>
                        </View>
                    ))}
                </View>

                <View style={styles.chartCard} accessibilityLabel="Monthly spending trends chart">
                    <View style={styles.chartHeader}>
                        <Text style={styles.chartTitle}>Monthly spending trends</Text>
                        <Text style={styles.chartCaption}>Last 6 months · expenses vs. income</Text>
                    </View>
                    <View style={styles.trendChart}>
                        {(analytics?.months ?? []).map((entry) => {
                            const maxAmount = Math.max(...(analytics?.months ?? []).map((item) => Math.max(item.income_minor, item.expenses_minor)), 1);
                            return (
                            <View key={entry.month} style={styles.trendColumn}>
                                <Text style={styles.trendAmount}>{formatCurrency(entry.expenses_minor)}</Text>
                                <View style={styles.trendBarTrack}>
                                    <View style={[styles.trendBar, { height: `${(entry.expenses_minor / maxAmount) * 100}%` }]} />
                                </View>
                                <Text style={styles.trendMonth}>{entry.month.slice(5)}</Text>
                            </View>
                            );
                        })}
                    </View>
                    <Text style={styles.chartLegend}>Bars show expenses. Labels show the monthly expense total.</Text>
                </View>

                <View style={styles.recurringCard} accessibilityLabel="Recurring Transactions">
                    <View style={styles.chartHeader}><Text style={styles.chartTitle}>Recurring Transactions</Text><Text style={styles.chartCaption}>Upcoming scheduled activity</Text></View>
                    {recurringLoading ? <ActivityIndicator accessibilityLabel="Loading recurring transactions" /> : null}
                    {recurringError ? <View><Text style={styles.message}>{recurringError}</Text><Pressable onPress={() => void loadRecurring()}><Text style={styles.linkText}>Retry</Text></Pressable></View> : null}
                    {!recurringLoading && !recurringError && recurring.length === 0 ? <Text style={styles.emptyText}>No recurring transactions yet.</Text> : null}
                    {!recurringLoading && !recurringError && recurring.map((row) => <View key={row.id} style={styles.recurringRow}><View style={styles.recurringInfo}><Text style={styles.recurringName}>{row.name}</Text><Text style={styles.recurringMeta}>{row.frequency} · Next: {row.next_occurrence}</Text></View><Text style={[styles.recurringAmount, row.transaction_type === "income" ? styles.incomeText : styles.expenseText]}>{row.transaction_type === "income" ? "+" : "-"}${(row.amount_minor / 100).toFixed(2)}</Text></View>)}
                    <View style={styles.recurringActions}><Pressable style={styles.secondaryButton} onPress={() => openRecurringModal("list")}><Text style={styles.secondaryButtonText}>show more</Text></Pressable><Pressable style={styles.primarySmallButton} onPress={() => openRecurringModal("create")}><Text style={styles.primarySmallButtonText}>add recurring transaction</Text></Pressable></View>
                </View>

                {message ? <Text style={styles.message}>{message}</Text> : null}

                <Pressable
                    style={[styles.logoutButton, isLoggingOut && styles.buttonDisabled]}
                    onPress={handleLogout}
                    disabled={isLoggingOut}
                    accessibilityRole="button"
                    accessibilityState={{ disabled: isLoggingOut, busy: isLoggingOut }}
                >
                    {isLoggingOut ? <ActivityIndicator color="#b91c1c" /> : <Text style={styles.logoutButtonText}>Log out</Text>}
                </Pressable>
            </ScrollView>
            <RecurringTransactionsModal
                visible={recurringModalVisible}
                initialMode={recurringModalMode}
                onClose={() => setRecurringModalVisible(false)}
                onChanged={() => void loadRecurring()}
            />
        </AndroidScreenSafeArea>
    );
}

function SummaryRow({ label, amount, amountStyle }: { label: string; amount: string; amountStyle: object }) {
    return (
        <View style={styles.summaryRow}>
            <Text style={styles.summaryLabel}>{label}</Text>
            <Text style={[styles.summaryAmount, amountStyle]}>{amount}</Text>
        </View>
    );
}

function formatCurrency(minor: number, includePlus = false) {
    const dollars = Math.abs(minor / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
    return `${minor < 0 ? "-" : includePlus && minor > 0 ? "+" : ""}${dollars}`;
}

function formatCompactCurrency(minor: number) {
    return `$${(minor / 100000).toFixed(1)}k`;
}

function formatDate(value: Date) {
    return value.toISOString().slice(0, 10);
}

function formatMonth(value: string) {
    const [year, month] = value.split("-").map(Number);
    return new Date(year, month - 1, 1).toLocaleString("en-US", { month: "short" });
}

function formatMonthTitle(value: string) {
    const [year, month] = value.split("-").map(Number);
    return new Date(year, month - 1, 1).toLocaleString("en-US", { month: "long" });
}

function toCategoryData(value: FinancialSummary) {
    const colors = [BrandColors.primary, "#14b8a6", BrandColors.accent, "#8b5cf6", "#94a3b8"];
    const totals = new Map<string, number>();
    value.by_category.forEach((category) => {
        const name = category.category_name || "Uncategorized";
        totals.set(name, (totals.get(name) ?? 0) + (category.total_minor ?? category.total_expenses_minor ?? 0));
    });
    const total = [...totals.values()].reduce((sum, amount) => sum + amount, 0) || value.total_expenses_minor || 1;
    return [...totals.entries()].map(([name, amount], index) => ({ name, percentage: Math.round((amount / total) * 100), color: colors[index % colors.length] }));
}

const styles = StyleSheet.create({
    safeArea: { flex: 1, backgroundColor: "#f8fafc" },
    container: { padding: 24, paddingBottom: 48 },
    header: { marginBottom: 24 },
    title: { color: "#0f172a", fontSize: 32, fontWeight: "bold" },
    subtitle: { color: "#64748b", marginTop: 4 },
    balanceCard: {
        backgroundColor: BrandColors.primary,
        borderRadius: 16,
        padding: 24,
        marginBottom: 20,
        shadowColor: "#00479f",
        shadowOffset: { width: 0, height: 6 },
        shadowOpacity: 0.18,
        shadowRadius: 12,
        elevation: 4,
    },
    cardLabel: { color: "#dbeafe", fontSize: 14, fontWeight: "600", marginBottom: 8 },
    balance: { color: "#ffffff", fontSize: 36, fontWeight: "bold", letterSpacing: 0.3 },
    monthlyCard: { backgroundColor: "#ffffff", borderColor: "#e2e8f0", borderRadius: 16, borderWidth: 1, padding: 20 },
    monthHeader: { marginBottom: 16 },
    monthTitle: { color: "#0f172a", fontSize: 21, fontWeight: "bold" },
    monthCaption: { color: "#64748b", fontSize: 13, marginTop: 3 },
    summaryRow: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", paddingVertical: 12 },
    summaryLabel: { color: "#475569", fontSize: 16 },
    summaryAmount: { fontSize: 16, fontWeight: "700" },
    incomeText: { color: "#15803d" },
    expenseText: { color: "#dc2626" },
    netText: { color: BrandColors.primary, fontSize: 18 },
    divider: { backgroundColor: "#e2e8f0", height: 1, marginVertical: 2 },
    chartCard: { backgroundColor: "#ffffff", borderColor: "#e2e8f0", borderRadius: 16, borderWidth: 1, marginTop: 20, padding: 20 },
    chartHeader: { marginBottom: 18 },
    chartTitle: { color: "#0f172a", fontSize: 18, fontWeight: "bold" },
    chartCaption: { color: "#64748b", fontSize: 13, marginTop: 4 },
    categoryRow: { marginBottom: 14 },
    categoryLabelRow: { alignItems: "center", flexDirection: "row", marginBottom: 7 },
    categoryDot: { borderRadius: 5, height: 10, marginRight: 8, width: 10 },
    categoryName: { color: "#475569", flex: 1, fontSize: 14 },
    categoryAmount: { color: "#475569", fontSize: 12, marginRight: 8 },
    categoryPercentage: { color: "#0f172a", fontSize: 14, fontWeight: "700", minWidth: 42, textAlign: "right" },
    categoryTrack: { backgroundColor: "#e2e8f0", borderRadius: 4, height: 8, overflow: "hidden" },
    categoryBar: { borderRadius: 4, height: "100%" },
    trendChart: { alignItems: "flex-end", flexDirection: "row", height: 178, justifyContent: "space-between" },
    trendColumn: { alignItems: "center", flex: 1, height: "100%", justifyContent: "flex-end" },
    trendAmount: { color: "#64748b", fontSize: 11, marginBottom: 6 },
    trendBarTrack: { alignItems: "center", backgroundColor: "#eff6ff", borderRadius: 6, height: 112, justifyContent: "flex-end", overflow: "hidden", width: 24 },
    trendBar: { backgroundColor: BrandColors.accent, borderRadius: 6, minHeight: 8, width: "100%" },
    trendMonth: { color: "#64748b", fontSize: 12, marginTop: 8 },
    chartLegend: { color: "#94a3b8", fontSize: 12, marginTop: 14 },
    recurringCard: { backgroundColor: "#ffffff", borderColor: "#e2e8f0", borderRadius: 16, borderWidth: 1, marginTop: 20, padding: 20 },
    recurringRow: { alignItems: "center", borderBottomColor: "#f1f5f9", borderBottomWidth: 1, flexDirection: "row", paddingVertical: 12 },
    recurringInfo: { flex: 1 },
    recurringName: { color: "#0f172a", fontSize: 15, fontWeight: "700" },
    recurringMeta: { color: "#64748b", fontSize: 12, marginTop: 4 },
    recurringAmount: { fontSize: 15, fontWeight: "700" },
    emptyText: { color: "#64748b", paddingVertical: 12 },
    linkText: { color: BrandColors.accent, fontWeight: "700", marginTop: 8 },
    recurringActions: { flexDirection: "row", gap: 8, marginTop: 16 },
    secondaryButton: { alignItems: "center", borderColor: BrandColors.accent, borderRadius: 8, borderWidth: 1, flex: 1, padding: 10 },
    secondaryButtonText: { color: BrandColors.accent, fontWeight: "700" },
    primarySmallButton: { alignItems: "center", backgroundColor: BrandColors.primary, borderRadius: 8, flex: 1, padding: 10 },
    primarySmallButtonText: { color: "#fff", fontSize: 12, fontWeight: "700", textAlign: "center" },
    message: { color: "#b91c1c", marginTop: 16 },
    logoutButton: { alignItems: "center", borderColor: "#b91c1c", borderRadius: 8, borderWidth: 1, marginTop: 32, padding: 14 },
    logoutButtonText: { color: "#b91c1c", fontWeight: "bold" },
    buttonDisabled: { opacity: 0.7 },
});
