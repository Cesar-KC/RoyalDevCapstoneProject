"""Transactions: TC-3.1 to TC-3.5 (TC-3.6 and TC-3.7 are UI checks, tested manually)."""

import pytest

from helpers import add_transaction


def month_list(client, month: str) -> list[dict]:
    response = client.get("/api/transactions", params={"month": month})
    assert response.status_code == 200
    return response.json()


# TC-3.1
def test_record_expense_with_note(new_user, cat):
    alice = new_user("alice")

    created = add_transaction(alice, cat, "2026-12-02", "expense", "Groceries", "120.00", "Weekly groceries")

    assert created["transaction_type"] == "expense"
    assert created["amount"] == 120.0
    assert created["category_id"] == cat["Groceries"]
    assert created["description"] == "Weekly groceries"
    assert created["transaction_date"] == "2026-12-02"
    assert month_list(alice, "2026-12") == [created]


# TC-3.2
def test_record_income_counts_toward_income_received(new_user, cat):
    alice = new_user("alice")

    add_transaction(alice, cat, "2026-12-01", "income", "Salary", "2500.00", "December paycheck")

    summary = alice.get("/api/summary", params={"month": "2026-12"}).json()
    assert summary["income_received"] == 2500.0
    assert summary["spent"] == 0.0


# TC-3.3
@pytest.mark.parametrize("note", [None, "", "   "], ids=["missing", "empty", "spaces"])
def test_notes_are_optional(new_user, cat, note):
    alice = new_user("alice")

    created = add_transaction(alice, cat, "2026-12-01", "expense", "Rent", "1500.00", note)

    assert created["description"] is None


# TC-3.4
@pytest.mark.parametrize("change", [
    {"amount": "0"},
    {"amount": "-5"},
    {"amount": "12.345"},                       # more than 2 decimals
    {"amount": "1000000000.01"},                # over the $1,000,000,000 limit
    {"transaction_date": "2026-02-30"},         # not a real date
    {"transaction_type": "transfer"},           # only income or expense
    {"description": "x" * 256},                 # notes over 255 characters
], ids=["zero", "negative", "three-decimals", "too-large", "bad-date", "bad-type", "long-notes"])
def test_invalid_transaction_returns_422(new_user, cat, change):
    alice = new_user("alice")
    valid = {"transaction_type": "expense", "amount": "25.00", "category_id": cat["Groceries"], "transaction_date": "2026-12-01"}

    response = alice.post("/api/transactions", json={**valid, **change})

    assert response.status_code == 422
    assert month_list(alice, "2026-12") == []


@pytest.mark.parametrize("kind, category", [("income", "Groceries"), ("expense", "Salary")])
def test_category_must_match_transaction_type(new_user, cat, kind, category):
    alice = new_user("alice")

    response = alice.post("/api/transactions", json={
        "transaction_type": kind, "amount": "25.00", "category_id": cat[category], "transaction_date": "2026-12-01",
    })

    assert response.status_code == 422
    assert response.json()["detail"] == "Category doesn't match the transaction type"


def test_unknown_category_returns_422(new_user):
    alice = new_user("alice")

    response = alice.post("/api/transactions", json={
        "transaction_type": "expense", "amount": "25.00", "category_id": 99999, "transaction_date": "2026-12-01",
    })

    assert response.status_code == 422


def test_amount_is_stored_exactly(new_user, cat):
    alice = new_user("alice")

    add_transaction(alice, cat, "2026-12-01", "expense", "Groceries", "0.10")
    add_transaction(alice, cat, "2026-12-01", "expense", "Groceries", "0.20")

    # Decimal math on the server: 0.10 + 0.20 is exactly 0.30, not 0.30000000000000004
    assert alice.get("/api/summary", params={"month": "2026-12"}).json()["spent"] == 0.3


# TC-3.5
def test_browse_by_month_lists_only_that_month_newest_first(alice):
    december = month_list(alice, "2026-12")
    november = month_list(alice, "2026-11")

    assert len(december) == 8 and len(november) == 2
    assert all(t["transaction_date"].startswith("2026-12") for t in december)
    assert all(t["transaction_date"].startswith("2026-11") for t in november)
    # Newest date first; on the same date, the most recently added first
    order = [(t["transaction_date"], t["id"]) for t in december]
    assert order == sorted(order, reverse=True)
    assert december[0]["amount"] == 300.0  # Shopping, Dec 6, entered last


def test_empty_month_returns_empty_list(alice):
    assert month_list(alice, "2027-01") == []


@pytest.mark.parametrize("month", ["2026-13", "abc"])
def test_transactions_malformed_month_returns_422(new_user, month):
    alice = new_user("alice")

    assert alice.get("/api/transactions", params={"month": month}).status_code == 422
