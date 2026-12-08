"""Small helpers and the shared test data used by the test files (all data is made up)."""

PASSWORD = "TestPass123"

# test_alice's December 2026 budget (same numbers as the Test Specification)
ALICE_ALLOCATIONS = {
    "Groceries": 400, "Bills": 100, "Rent": 1500, "Utilities": 200, "Transportation": 150, "Healthcare": 50,
    "Dining Out": 300, "Entertainment": 200, "Shopping": 250,
}

# test_alice's transactions, in the order they are entered: (date, type, category, amount, notes)
ALICE_TRANSACTIONS = [
    ("2026-12-02", "expense", "Groceries", "120.00", "Weekly groceries"),
    ("2026-12-01", "income", "Salary", "2500.00", "December paycheck"),
    ("2026-12-01", "expense", "Rent", "1500.00", None),
    ("2026-11-01", "income", "Salary", "2500.00", "November paycheck"),
    ("2026-11-01", "expense", "Rent", "1500.00", None),
    ("2026-12-03", "expense", "Dining Out", "45.00", None),
    ("2026-12-04", "expense", "Entertainment", "60.00", None),
    ("2026-12-05", "income", "Freelance", "500.00", "Logo design"),
    ("2026-12-06", "expense", "Groceries", "80.00", None),
    ("2026-12-06", "expense", "Shopping", "300.00", "Winter jacket"),
]


def user_payload(username: str, password: str = PASSWORD) -> dict:
    return {
        "username": username,
        "name": f"{username.title()} Tester",
        "email": f"{username}@example.com",
        "password": password,
    }


def create_budget(client, cat: dict, month: str, expected: int, plan: str, amounts: dict) -> dict:
    """POST a budget; amounts are by category name, e.g. {"Rent": 1500}."""
    response = client.post("/api/budgets", json={
        "month": month,
        "expected_amount": expected,
        "plan": plan,
        "allocations": [{"category_id": cat[name], "amount": amount} for name, amount in amounts.items()],
    })
    assert response.status_code == 201, response.text
    return response.json()


def add_transaction(client, cat: dict, day: str, kind: str, category: str, amount: str, note: str | None = None) -> dict:
    response = client.post("/api/transactions", json={
        "transaction_type": kind,
        "amount": amount,
        "category_id": cat[category],
        "description": note,
        "transaction_date": day,
    })
    assert response.status_code == 201, response.text
    return response.json()


def user_id(client) -> int:
    return client.get("/api/me").json()["id"]
