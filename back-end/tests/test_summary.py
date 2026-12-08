"""Plan vs. actual and the chart data: TC-4.1 to TC-4.3 and TC-8.3, plus unit tests of the math in summary.py."""

from decimal import Decimal
from types import SimpleNamespace as Row

import pytest

from helpers import add_transaction
from summary import calculate_summary, month_range, shift_month

D = Decimal


def summary_for(client, month: str) -> dict:
    response = client.get("/api/summary", params={"month": month})
    assert response.status_code == 200
    return response.json()


def category(summary: dict, group: str, name: str) -> dict:
    return next(c for c in summary[group]["categories"] if c["name"] == name)


# TC-4.1
def test_spending_per_category(alice):
    summary = summary_for(alice, "2026-12")

    groceries = category(summary, "needs", "Groceries")
    assert (groceries["planned"], groceries["spent"], groceries["remaining"]) == (400, 200, 200)
    assert category(summary, "needs", "Rent")["remaining"] == 0
    assert category(summary, "wants", "Dining Out")["remaining"] == 255
    assert category(summary, "wants", "Entertainment")["remaining"] == 140
    assert category(summary, "wants", "Shopping")["remaining"] == -50  # over plan
    assert category(summary, "needs", "Utilities")["spent"] == 0
    assert (summary["needs"]["planned"], summary["needs"]["spent"], summary["needs"]["remaining"]) == (2400, 1700, 700)
    assert (summary["wants"]["planned"], summary["wants"]["spent"], summary["wants"]["remaining"]) == (750, 405, 345)


# TC-4.2 and TC-4.3
def test_income_budget_used_and_projected_savings(alice):
    summary = summary_for(alice, "2026-12")

    assert summary["has_budget"] is True
    assert summary["income_received"] == 3000
    assert summary["expected_income"] == 5000
    assert summary["spent"] == 2105
    assert summary["planned_spending"] == 3150
    assert summary["budget_left"] == 1045
    assert summary["planned_savings"] == 1850
    assert summary["projected_savings"] == 1800  # 5000 - (2400 needs + 800 wants, Shopping counted at 300)
    assert summary["saved_so_far"] == 895


def test_month_without_budget_has_no_plan_figures(alice):
    summary = summary_for(alice, "2026-11")

    assert summary["has_budget"] is False
    assert (summary["income_received"], summary["spent"], summary["saved_so_far"]) == (2500, 1500, 1000)
    assert summary["projected_savings"] is None and summary["needs"] is None


# TC-8.3
def test_trend_returns_six_months_oldest_first(alice):
    response = alice.get("/api/summary/trend", params={"month": "2026-12"})

    assert response.status_code == 200
    trend = response.json()
    assert [point["month"] for point in trend] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert trend[0] == {"month": "2026-07", "income": 0, "spent": 0, "planned": None, "saved": 0}
    assert trend[4] == {"month": "2026-11", "income": 2500, "spent": 1500, "planned": None, "saved": 1000}
    assert trend[5] == {"month": "2026-12", "income": 3000, "spent": 2105, "planned": 3150, "saved": 895}


def test_trend_crosses_into_a_new_year(new_user, cat):
    alice = new_user("alice")
    add_transaction(alice, cat, "2026-12-15", "income", "Salary", "1000.00")
    add_transaction(alice, cat, "2027-01-10", "expense", "Rent", "400.00")

    trend = alice.get("/api/summary/trend", params={"month": "2027-02"}).json()

    assert [point["month"] for point in trend] == ["2026-09", "2026-10", "2026-11", "2026-12", "2027-01", "2027-02"]
    assert trend[3]["income"] == 1000 and trend[4]["spent"] == 400


@pytest.mark.parametrize("path", ["/api/summary", "/api/summary/trend"])
def test_summary_malformed_month_returns_422(new_user, path):
    alice = new_user("alice")

    assert alice.get(path, params={"month": "2026-13"}).status_code == 422


# ---------- Unit tests of calculate_summary (no database needed) ----------

CATEGORIES = [Row(id=1, name="Groceries", kind="need"), Row(id=7, name="Dining Out", kind="want"), Row(id=9, name="Shopping", kind="want")]
BUDGET = Row(
    expected_amount=D("1000"), needs_pct=50, wants_pct=30, savings_pct=20,
    allocations=[Row(category_id=1, amount=D("200")), Row(category_id=7, amount=D("100")), Row(category_id=9, amount=D("0"))],
)


def tx(kind: str, amount: str, category_id: int | None) -> Row:
    return Row(transaction_type=kind, amount=D(amount), category_id=category_id)


def projected(transactions: list) -> Decimal:
    return calculate_summary("2026-12", BUDGET, CATEGORIES, transactions)["projected_savings"]


def test_projected_savings_with_no_spending_is_planned_savings():
    assert projected([]) == D("700")  # 1000 expected - 300 planned


def test_spending_within_plan_does_not_change_projected_savings():
    assert projected([tx("expense", "150", 1)]) == D("700")


def test_overspending_lowers_projected_savings():
    assert projected([tx("expense", "250", 1)]) == D("650")  # Groceries counts at 250, not 200


def test_spending_in_unplanned_category_lowers_projected_savings():
    assert projected([tx("expense", "40", 9)]) == D("660")  # Shopping had $0 planned


def test_income_above_expected_raises_projected_savings():
    assert projected([tx("income", "1200", None)]) == D("900")


def test_spending_in_deleted_category_counts_as_spent():
    summary = calculate_summary("2026-12", BUDGET, CATEGORIES, [tx("expense", "30", None)])

    assert summary["spent"] == D("30")
    assert summary["projected_savings"] == D("670")


def test_summary_without_budget_has_only_actual_figures():
    summary = calculate_summary("2026-12", None, CATEGORIES, [tx("income", "500", None), tx("expense", "120", 1)])

    assert summary == {"month": "2026-12", "has_budget": False, "income_received": D("500"), "spent": D("120"), "saved_so_far": D("380")}


@pytest.mark.parametrize("month, offset, expected", [
    ("2026-12", 1, "2027-01"),
    ("2026-01", -1, "2025-12"),
    ("2026-12", -5, "2026-07"),
    ("2026-06", 0, "2026-06"),
])
def test_shift_month(month, offset, expected):
    assert shift_month(month, offset) == expected


def test_month_range_handles_december():
    start, end = month_range("2026-12")

    assert (start.isoformat(), end.isoformat()) == ("2026-12-01", "2027-01-01")
