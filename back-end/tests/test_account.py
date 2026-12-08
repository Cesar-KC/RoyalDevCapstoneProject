"""Account: TC-9.1 to TC-9.3 (the page layout itself is checked manually)."""

import pytest

from helpers import PASSWORD

NEW_PASSWORD = "TestPass789"


def login(client, password: str):
    return client.post("/api/login", json={"username": "alice", "password": password})


# TC-9.1
def test_me_returns_account_details(new_user):
    alice = new_user("alice")

    response = alice.get("/api/me")

    assert response.status_code == 200
    body = response.json()
    assert (body["username"], body["name"], body["email"]) == ("alice", "Alice Tester", "alice@example.com")
    assert body["created_at"]
    assert "password_hash" not in body


# TC-9.2
def test_change_password_logs_out_other_sessions(new_user, make_client):
    window_a = new_user("alice")
    window_b = make_client()
    assert login(window_b, PASSWORD).status_code == 200

    response = window_a.post("/api/me/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})

    assert response.status_code == 204
    assert window_a.get("/api/me").status_code == 200   # this browser stays logged in
    assert window_b.get("/api/me").status_code == 401   # the other device is logged out
    assert login(make_client(), PASSWORD).status_code == 401
    assert login(make_client(), NEW_PASSWORD).status_code == 200


# TC-9.3
@pytest.mark.parametrize("current, new, status, detail", [
    ("WrongPass1", "NewPass1234", 400, "Current password is incorrect"),
    (PASSWORD, PASSWORD, 400, "New password must be different from the current one"),
    (PASSWORD, "abc", 422, None),        # under 8 characters
    (PASSWORD, "a" * 73, 422, None),     # over 72 characters
], ids=["wrong-current", "same-as-current", "too-short", "too-long"])
def test_invalid_password_change_is_rejected(new_user, make_client, current, new, status, detail):
    alice = new_user("alice")

    response = alice.post("/api/me/password", json={"current_password": current, "new_password": new})

    assert response.status_code == status
    if detail:
        assert response.json()["detail"] == detail
    assert login(make_client(), PASSWORD).status_code == 200  # password unchanged
