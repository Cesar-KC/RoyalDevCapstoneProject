"""Accounts and sessions: TC-1.1 to TC-1.8."""

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from database import SessionLocal
from helpers import PASSWORD, user_payload
from models import User, UserSession
from security import hash_token, utc_now


def stored_session(token: str) -> UserSession:
    with SessionLocal() as session:
        return session.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))


# TC-1.1
def test_register_creates_user_without_returning_password(client):
    response = client.post("/api/register", json=user_payload("alice"))

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "alice"
    assert body["name"] == "Alice Tester"
    assert body["email"] == "alice@example.com"
    assert {"id", "created_at"} <= body.keys()
    assert "password" not in body and "password_hash" not in body

    login = client.post("/api/login", json={"username": "alice", "password": PASSWORD})
    assert login.status_code == 200


# TC-1.2
def test_register_duplicate_username_or_email_returns_409(client, db):
    client.post("/api/register", json=user_payload("alice"))

    same_username = {**user_payload("alice"), "email": "new@example.com"}
    same_email = {**user_payload("alice2"), "email": "alice@example.com"}

    first = client.post("/api/register", json=same_username)
    second = client.post("/api/register", json=same_email)

    assert first.status_code == 409 and first.json()["detail"] == "Username already taken"
    assert second.status_code == 409 and second.json()["detail"] == "Email already registered"
    assert len(db.scalars(select(User)).all()) == 1


# TC-1.3
@pytest.mark.parametrize("change", [
    {"username": "ab"},                 # too short
    {"username": "bad name!"},          # invalid characters
    {"username": "a" * 51},             # too long
    {"name": ""},                       # empty name
    {"email": "alice@"},                # malformed email
    {"password": "short1"},             # under 8 characters
    {"password": "a" * 73},             # over 72 characters (bcrypt limit)
], ids=["short-username", "bad-characters", "long-username", "empty-name", "bad-email", "short-password", "long-password"])
def test_register_invalid_input_returns_422(client, db, change):
    response = client.post("/api/register", json={**user_payload("alice"), **change})

    assert response.status_code == 422
    assert db.scalars(select(User)).all() == []


def test_register_missing_field_returns_422(client):
    payload = user_payload("alice")
    del payload["email"]

    assert client.post("/api/register", json=payload).status_code == 422


# TC-1.4 (cookie flags also cover TC-6.3 in development mode)
def test_login_sets_httponly_session_cookie(client):
    client.post("/api/register", json=user_payload("alice"))

    response = client.post("/api/login", json={"username": "alice", "password": PASSWORD})

    assert response.status_code == 200
    assert response.json()["username"] == "alice"
    assert "password_hash" not in response.json()
    assert response.cookies.get("session_token")
    flags = [part.strip().lower() for part in response.headers["set-cookie"].split(";")[1:]]
    assert "httponly" in flags
    assert "samesite=lax" in flags
    assert "secure" not in flags  # Secure is only added in production (see test_security.py)


# TC-1.5
@pytest.mark.parametrize("username, password", [("alice", "WrongPass1"), ("nobody_here", PASSWORD)],
                         ids=["wrong-password", "unknown-user"])
def test_login_with_bad_credentials_returns_same_401(client, username, password):
    client.post("/api/register", json=user_payload("alice"))

    response = client.post("/api/login", json={"username": username, "password": password})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password"
    assert "session_token" not in response.cookies


# TC-1.6
def test_logout_revokes_session_and_clears_cookie(new_user, make_client):
    alice = new_user("alice")
    token = alice.cookies.get("session_token")

    response = alice.post("/api/logout")

    assert response.status_code == 204
    assert "session_token" not in alice.cookies
    assert alice.get("/api/me").status_code == 401
    # The old token no longer works, even if someone kept a copy of it
    assert make_client(cookies={"session_token": token}).get("/api/me").status_code == 401
    assert stored_session(token).is_revoked


# TC-1.7
def test_session_older_than_12_hours_is_rejected(new_user, db):
    alice = new_user("alice")
    assert alice.get("/api/me").status_code == 200

    token_hash = hash_token(alice.cookies.get("session_token"))
    db.execute(
        update(UserSession)
        .where(UserSession.token_hash == token_hash)
        .values(expires_at=utc_now() - timedelta(minutes=1))
    )
    db.commit()

    response = alice.get("/api/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


# TC-1.8
PROTECTED = [
    ("get", "/api/me", None),
    ("post", "/api/me/password", {"current_password": PASSWORD, "new_password": "NewPass1234"}),
    ("get", "/api/categories", None),
    ("get", "/api/budgets?month=2026-12", None),
    ("post", "/api/budgets", {"month": "2026-12", "expected_amount": 5000, "plan": "balanced", "allocations": []}),
    ("get", "/api/transactions?month=2026-12", None),
    ("post", "/api/transactions", {"transaction_type": "expense", "amount": "5.00", "category_id": 1, "transaction_date": "2026-12-01"}),
    ("get", "/api/summary?month=2026-12", None),
    ("get", "/api/summary/trend?month=2026-12", None),
    ("post", "/api/chatbot", {"message": "How am I doing?", "month": "2026-12"}),
]


@pytest.mark.parametrize("method, path, body", PROTECTED, ids=[f"{m.upper()} {p.split('?')[0]}" for m, p, _ in PROTECTED])
def test_protected_endpoints_require_a_session(client, method, path, body):
    response = client.request(method, path, json=body)

    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


def test_made_up_session_cookie_is_rejected(make_client):
    stranger = make_client(cookies={"session_token": "not-a-real-token"})

    assert stranger.get("/api/me").status_code == 401
