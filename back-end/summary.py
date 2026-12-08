'''Budget summaries for one user, plus the transaction list the chat assistant reads'''

from datetime import date
from decimal import Decimal

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from models import BudgetAllocation, Category, Transaction, UserBudget

ZERO = Decimal("0.00")


def month_range(month: str) -> tuple[date, date]:
    """ "2026-11" -> (Nov 1, Dec 1): the first day of the month and of the next one."""
    start = date.fromisoformat(f"{month}-01")
    if start.month == 12:
        return start, date(start.year + 1, 1, 1)
    return start, date(start.year, start.month + 1, 1)


def build_month_summary(db: Session, user_id: int, month: str) -> dict:
    """Load one user's budget and transactions for a month, then summarize them."""
    start, end = month_range(month)

    budget = db.scalar(
        select(UserBudget).where(
            UserBudget.user_id == user_id,
            UserBudget.budget_month == start,
        )
    )
    transactions = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start,
            Transaction.transaction_date < end,
        )
    ).all()
    categories = db.scalars(
        select(Category).where(Category.kind.in_(["need", "want"])).order_by(Category.id)
    ).all()

    return calculate_summary(month, budget, categories, transactions)


def calculate_summary(month: str, budget, categories, transactions) -> dict:
    income_received = sum(
        (t.amount for t in transactions if t.transaction_type == "income"), ZERO
    )

    # Expenses per category id (None = a category that no longer exists)
    spent_by_category: dict[int | None, Decimal] = {}
    for t in transactions:
        if t.transaction_type == "expense":
            spent_by_category[t.category_id] = spent_by_category.get(t.category_id, ZERO) + t.amount
    spent = sum(spent_by_category.values(), ZERO)

    summary = {
        "month": month,
        "has_budget": budget is not None,
        "income_received": income_received,
        "spent": spent,
        "saved_so_far": income_received - spent,
    }
    if budget is None:
        return summary  # plan fields stay null in the response

    planned_by_category = {a.category_id: a.amount for a in budget.allocations}
    rows = []
    for category in categories:
        planned = planned_by_category.get(category.id, ZERO)
        category_spent = spent_by_category.get(category.id, ZERO)
        rows.append({
            "id": category.id,
            "name": category.name,
            "kind": category.kind,
            "planned": planned,
            "spent": category_spent,
            "remaining": planned - category_spent,
        })

    expected_income = budget.expected_amount
    planned_spending = sum((row["planned"] for row in rows), ZERO)

    # By month's end each category costs its plan, or more if it's already over.
    # Spending in a deleted category has no plan, so it counts as spent.
    projected_spending = (
        sum((max(row["planned"], row["spent"]) for row in rows), ZERO)
        + spent_by_category.get(None, ZERO)
    )

    summary.update({
        "needs_pct": budget.needs_pct,
        "wants_pct": budget.wants_pct,
        "savings_pct": budget.savings_pct,
        "expected_income": expected_income,
        "planned_spending": planned_spending,
        "planned_savings": expected_income - planned_spending,
        "budget_left": planned_spending - spent,
        # Assumes any income still missing arrives (same as the budget page)
        "projected_savings": max(income_received, expected_income) - projected_spending,
        "needs": group_totals(rows, "need"),
        "wants": group_totals(rows, "want"),
    })
    return summary


def group_totals(rows: list[dict], kind: str) -> dict:
    """Needs or wants: each category plus the group's totals."""
    group = [row for row in rows if row["kind"] == kind]
    planned = sum((row["planned"] for row in group), ZERO)
    spent = sum((row["spent"] for row in group), ZERO)
    return {
        "planned": planned,
        "spent": spent,
        "remaining": planned - spent,
        "categories": [
            {key: row[key] for key in ("id", "name", "planned", "spent", "remaining")}
            for row in group
        ],
    }


#SUMMARY for 6-month trends insight


TREND_MONTHS = 6  


def shift_month(month: str, offset: int) -> str:
    """ shift_months to desired date, works across years """
    year, mon = (int(part) for part in month.split("-"))
    total = year * 12 + (mon - 1) + offset
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def build_trend(db: Session, user_id: int, month: str, months: int = TREND_MONTHS) -> list[dict]:
    """
    Income, spending, plan and savings for each of the last `months` months,
    ending with `month`, oldest first. Months with no data come back as zeros
    so the chart always shows every month in order.

    Two queries total, however many months are requested.
    """
    first_month = shift_month(month, -(months - 1))
    start, _ = month_range(first_month)
    _, end = month_range(month)

    # Query 1: income and expense totals per month (this user only)
    year_col = extract("year", Transaction.transaction_date)
    month_col = extract("month", Transaction.transaction_date)
    totals = db.execute(
        select(year_col, month_col, Transaction.transaction_type, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start,
            Transaction.transaction_date < end,
        )
        .group_by(year_col, month_col, Transaction.transaction_type)
    ).all()

    # Query 2: planned spending for each budget in the range (sum of its allocations)
    planned_rows = db.execute(
        select(UserBudget.budget_month, func.coalesce(func.sum(BudgetAllocation.amount), 0))
        .outerjoin(BudgetAllocation, BudgetAllocation.budget_id == UserBudget.id)
        .where(
            UserBudget.user_id == user_id,
            UserBudget.budget_month >= start,
            UserBudget.budget_month < end,
        )
        .group_by(UserBudget.id, UserBudget.budget_month)
    ).all()

    # Look-up tables keyed by "YYYY-MM"
    income: dict[str, Decimal] = {}
    spent: dict[str, Decimal] = {}
    for year, mon, transaction_type, amount in totals:
        key = f"{int(year):04d}-{int(mon):02d}"
        target = income if transaction_type == "income" else spent
        target[key] = target.get(key, ZERO) + Decimal(amount)
    planned = {budget_month.strftime("%Y-%m"): Decimal(amount) for budget_month, amount in planned_rows}

    trend = []
    for offset in range(months):
        key = shift_month(first_month, offset)
        month_income = income.get(key, ZERO)
        month_spent = spent.get(key, ZERO)
        trend.append({
            "month": key,
            "income": month_income,
            "spent": month_spent,
            "planned": planned.get(key),  # None when the month has no budget
            "saved": month_income - month_spent,
        })
    return trend


# Transaction list for the chat assistant

CHAT_TRANSACTION_LIMIT = 200  # keeps the prompt small even for a very busy month


def list_month_transactions(
    db: Session, user_id: int, month: str, limit: int = CHAT_TRANSACTION_LIMIT
) -> tuple[list[dict], bool]:
    """
    One user's transactions for a month, newest first (same order as GET /api/transactions).
    Only date, type, amount and category name: notes are left out on purpose, so text
    the user typed never reaches the prompt. Returns (up to `limit` rows, True if there were more).
    """
    start, end = month_range(month)
    rows = db.execute(
        select(
            Transaction.transaction_date,
            Transaction.transaction_type,
            Transaction.amount,
            Category.name,
        )
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start,
            Transaction.transaction_date < end,
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(limit + 1)  # one extra row tells us whether the list was cut off
    ).all()

    transactions = [
        {"date": day, "type": kind, "amount": amount, "category": name or "Uncategorized"}
        for day, kind, amount, name in rows[:limit]
    ]
    return transactions, len(rows) > limit
