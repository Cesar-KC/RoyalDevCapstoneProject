"""Monthly budget: TC-2.1 to TC-2.8 (TC-2.4's warning is a UI check, tested manually)."""

import pytest

from helpers import ALICE_ALLOCATIONS, create_budget


def test_categories_are_seeded(new_user):
    alice = new_user("alice")

    categories = alice.get("/api/categories").json()

    kinds = [category["kind"] for category in categories]
    assert len(categories) == 14
    assert kinds.count("need") == 6 and kinds.count("want") == 3 and kinds.count("income") == 5


# TC-2.1
def test_create_balanced_budget(new_user, cat):
    alice = new_user("alice")

    created = create_budget(alice, cat, "2026-12", 5000, "balanced", ALICE_ALLOCATIONS)
    fetched = alice.get("/api/budgets", params={"month": "2026-12"})

    assert fetched.status_code == 200
    assert fetched.json() == created
    assert created["month"] == "2026-12"
    assert created["expected_amount"] == 5000
    assert (created["needs_pct"], created["wants_pct"], created["savings_pct"]) == (50, 30, 20)
    saved = {allocation["category_id"]: allocation["amount"] for allocation in created["allocations"]}
    assert saved == {cat[name]: amount for name, amount in ALICE_ALLOCATIONS.items()}


# TC-2.1 to TC-2.3: the server sets the percentages from the plan name
@pytest.mark.parametrize("plan, split", [
    ("balanced", (50, 30, 20)),
    ("save_more", (40, 20, 40)),
    ("essentials", (60, 20, 20)),
])
def test_plan_sets_percentages(new_user, cat, plan, split):
    alice = new_user("alice")

    budget = create_budget(alice, cat, "2027-01", 4000, plan, {"Rent": 1500})

    assert (budget["needs_pct"], budget["wants_pct"], budget["savings_pct"]) == split


def test_unknown_plan_returns_422(new_user):
    alice = new_user("alice")

    response = alice.post("/api/budgets", json={"month": "2026-12", "expected_amount": 5000, "plan": "yolo", "allocations": []})

    assert response.status_code == 422


# TC-2.4 (server side): allocations over a target still save
def test_allocations_over_target_still_save(new_user, cat):
    carol = new_user("carol")

    budget = create_budget(carol, cat, "2026-12", 5000, "balanced", {"Rent": 2000, "Groceries": 600})

    assert sum(allocation["amount"] for allocation in budget["allocations"]) == 2600  # needs target is 2500


# TC-2.5
def test_second_budget_for_same_month_returns_409(new_user, cat):
    alice = new_user("alice")
    create_budget(alice, cat, "2026-12", 5000, "balanced", ALICE_ALLOCATIONS)

    response = alice.post("/api/budgets", json={"month": "2026-12", "expected_amount": 3000, "plan": "essentials", "allocations": []})

    assert response.status_code == 409
    assert response.json()["detail"] == "A budget already exists for this month"
    unchanged = alice.get("/api/budgets", params={"month": "2026-12"}).json()
    assert unchanged["expected_amount"] == 5000 and unchanged["needs_pct"] == 50


# TC-2.6
def test_month_without_budget_returns_404(new_user):
    dave = new_user("dave")

    response = dave.get("/api/budgets", params={"month": "2026-12"})

    assert response.status_code == 404
    assert response.json()["detail"] == "No budget for this month"


# TC-2.7
@pytest.mark.parametrize("month", ["2026-13", "12-2026", "2026-1", "abc", "2026-00"])
def test_malformed_month_returns_422(new_user, month):
    alice = new_user("alice")

    assert alice.get("/api/budgets", params={"month": month}).status_code == 422


def test_malformed_month_in_new_budget_returns_422(new_user):
    alice = new_user("alice")

    response = alice.post("/api/budgets", json={"month": "2026/12", "expected_amount": 5000, "plan": "balanced", "allocations": []})

    assert response.status_code == 422


@pytest.mark.parametrize("expected_amount", [0, -100, 1_000_000_001])
def test_expected_amount_out_of_range_returns_422(new_user, expected_amount):
    alice = new_user("alice")

    response = alice.post("/api/budgets", json={"month": "2026-12", "expected_amount": expected_amount, "plan": "balanced", "allocations": []})

    assert response.status_code == 422


# TC-2.8
def test_every_need_and_want_category_gets_an_allocation_row(new_user, cat):
    carol = new_user("carol")

    budget = create_budget(carol, cat, "2027-03", 3000, "balanced", {"Groceries": 300})

    rows = {allocation["category_id"]: allocation["amount"] for allocation in budget["allocations"]}
    need_and_want_ids = {cat[name] for name in ALICE_ALLOCATIONS}  # the 9 need and want categories
    assert set(rows) == need_and_want_ids
    assert rows[cat["Groceries"]] == 300
    assert all(amount == 0 for category_id, amount in rows.items() if category_id != cat["Groceries"])


def test_income_category_cannot_be_allocated(new_user, cat):
    carol = new_user("carol")

    response = carol.post("/api/budgets", json={
        "month": "2027-04", "expected_amount": 3000, "plan": "balanced",
        "allocations": [{"category_id": cat["Salary"], "amount": 300}],
    })

    assert response.status_code == 422
    assert response.json()["detail"] == f"Category {cat['Salary']} can't be allocated"


def test_duplicate_category_allocation_returns_422(new_user, cat):
    carol = new_user("carol")

    response = carol.post("/api/budgets", json={
        "month": "2027-05", "expected_amount": 3000, "plan": "balanced",
        "allocations": [{"category_id": cat["Groceries"], "amount": 100}, {"category_id": cat["Groceries"], "amount": 200}],
    })

    assert response.status_code == 422
    assert response.json()["detail"] == f"Category {cat['Groceries']} appears more than once"


def test_negative_allocation_returns_422(new_user, cat):
    carol = new_user("carol")

    response = carol.post("/api/budgets", json={
        "month": "2027-06", "expected_amount": 3000, "plan": "balanced",
        "allocations": [{"category_id": cat["Groceries"], "amount": -1}],
    })

    assert response.status_code == 422
