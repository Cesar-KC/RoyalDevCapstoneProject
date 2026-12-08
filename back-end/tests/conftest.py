"""
Shared test setup.

- Points the app at the MySQL test database (db_budget_app_test), never the real one.
- Empties the user data tables before each API test, so every test starts from the same state.
- Provides TestClients: one per user, each with its own session cookie.
"""

import os

import pytest

# Must run before the app is imported: database.py reads DB_NAME when it loads,
# and load_dotenv() never overrides a variable that is already set.
os.environ["DB_NAME"] = os.environ.get("TEST_DB_NAME", "db_budget_app_test")
os.environ["APP_ENV"] = "development"  # the test client uses plain HTTP, so the cookie can't be Secure

if not os.environ["DB_NAME"].endswith("_test"):
    raise RuntimeError("Refusing to run: tests only use a database whose name ends in _test")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from database import SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models import Category  # noqa: E402

from helpers import ALICE_ALLOCATIONS, ALICE_TRANSACTIONS, PASSWORD, add_transaction, create_budget, user_payload  # noqa: E402

assert engine.url.database.endswith("_test"), "The app is not connected to the test database"

# Child tables first (foreign keys). Categories are seed data and are kept.
USER_TABLES = ("sessions", "transactions", "budget_allocations", "budgets", "users")


@pytest.fixture
def clean_db():
    with engine.begin() as connection:
        for table in USER_TABLES:
            connection.execute(text(f"DELETE FROM {table}"))


@pytest.fixture
def db(clean_db):
    """A database session for checking stored rows directly."""
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture(scope="session")
def cat() -> dict:
    """Category ids by name, e.g. cat["Groceries"]."""
    with SessionLocal() as session:
        ids = {category.name: category.id for category in session.scalars(select(Category))}
    if len(ids) < 14:
        pytest.exit("The test database has no seed categories. Rebuild it from database/schema.sql.")
    return ids


@pytest.fixture
def make_client(clean_db):
    """Creates TestClients; each one keeps its own cookies (one per user)."""
    clients = []

    def _make(**kwargs) -> TestClient:
        client = TestClient(app, **kwargs)
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.close()


@pytest.fixture
def client(make_client) -> TestClient:
    """A client that is not logged in."""
    return make_client()


@pytest.fixture
def new_user(make_client):
    """Registers a user and returns a client logged in as them."""

    def _new(username: str, password: str = PASSWORD) -> TestClient:
        user_client = make_client()
        response = user_client.post("/api/register", json=user_payload(username, password))
        assert response.status_code == 201, response.text
        response = user_client.post("/api/login", json={"username": username, "password": password})
        assert response.status_code == 200, response.text
        return user_client

    return _new


@pytest.fixture
def alice(new_user, cat) -> TestClient:
    """test_alice with her December 2026 budget and 10 transactions (Nov and Dec)."""
    alice_client = new_user("alice")
    create_budget(alice_client, cat, "2026-12", 5000, "balanced", ALICE_ALLOCATIONS)
    for day, kind, category, amount, note in ALICE_TRANSACTIONS:
        add_transaction(alice_client, cat, day, kind, category, amount, note)
    return alice_client
