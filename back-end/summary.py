'''Monthly budget summary'''

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Category, Transaction, UserBudget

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