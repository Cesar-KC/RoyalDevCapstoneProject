"""Data ownership: TC-5.1 to TC-5.3. Each user only ever sees and changes their own data."""

from sqlalchemy import select

from helpers import ALICE_ALLOCATIONS, add_transaction, create_budget, user_id
from models import Transaction


# TC-5.1
def test_users_only_see_their_own_budgets(new_user, cat):
    alice = new_user("alice")
    bob = new_user("bob")
    create_budget(alice, cat, "2026-12", 5000, "balanced", ALICE_ALLOCATIONS)
    create_budget(bob, cat, "2026-12", 5000, "save_more", {"Rent": 1200, "Groceries": 400, "Dining Out": 200})
    create_budget(bob, cat, "2027-01", 4000, "essentials", {"Rent": 1500})

    assert alice.get("/api/budgets", params={"month": "2026-12"}).json()["needs_pct"] == 50
    assert bob.get("/api/budgets", params={"month": "2026-12"}).json()["needs_pct"] == 40
    assert alice.get("/api/budgets", params={"month": "2027-01"}).status_code == 404


# TC-5.2
def test_users_only_see_their_own_transactions(alice, new_user, cat):
    bob = new_user("bob")
    bobs = add_transaction(bob, cat, "2026-12-02", "income", "Salary", "1000.00")

    bob_list = bob.get("/api/transactions", params={"month": "2026-12"}).json()
    alice_list = alice.get("/api/transactions", params={"month": "2026-12"}).json()

    assert bob_list == [bobs]
    assert len(alice_list) == 8
    assert bobs["id"] not in {t["id"] for t in alice_list}


def test_summaries_only_include_the_users_own_data(alice, new_user, cat):
    bob = new_user("bob")
    add_transaction(bob, cat, "2026-12-02", "income", "Salary", "1000.00")

    bob_summary = bob.get("/api/summary", params={"month": "2026-12"}).json()
    bob_trend = bob.get("/api/summary/trend", params={"month": "2026-12"}).json()

    assert (bob_summary["income_received"], bob_summary["spent"], bob_summary["has_budget"]) == (1000, 0, False)
    assert bob_trend[4]["income"] == 0  # Alice's November salary is not in Bob's trend


# TC-5.3
def test_user_id_in_request_body_is_ignored(new_user, cat, db):
    bob = new_user("bob")
    carol = new_user("carol")
    bob_id, carol_id = user_id(bob), user_id(carol)

    response = carol.post("/api/transactions", json={
        "user_id": bob_id,  # an attempt to save under Bob's account
        "transaction_type": "expense", "amount": "5.00", "category_id": cat["Dining Out"],
        "description": "ownership test", "transaction_date": "2026-12-07",
    })

    assert response.status_code == 201
    stored = db.scalar(select(Transaction).where(Transaction.id == response.json()["id"]))
    assert stored.user_id == carol_id
    assert bob.get("/api/transactions", params={"month": "2026-12"}).json() == []
