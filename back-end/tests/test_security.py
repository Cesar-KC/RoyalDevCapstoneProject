"""Security configuration: TC-6.1 to TC-6.4 (TC-6.3's dev-mode cookie flags are in test_auth.py)."""

import os
import subprocess
import sys
from pathlib import Path

import bcrypt
from sqlalchemy import select

from helpers import PASSWORD
from models import User, UserSession
from security import hash_token, new_session_token

BACKEND_DIR = Path(__file__).resolve().parents[1]


# TC-6.1
def test_password_is_stored_as_bcrypt_hash(new_user, db):
    new_user("alice")

    stored = db.scalar(select(User).where(User.username == "alice")).password_hash

    assert stored.startswith("$2b$") and len(stored) == 60
    assert PASSWORD not in stored
    assert bcrypt.checkpw(PASSWORD.encode(), stored.encode())


# TC-6.2
def test_only_the_session_token_hash_is_stored(new_user, db):
    alice = new_user("alice")
    token = alice.cookies.get("session_token")

    stored = db.scalars(select(UserSession.token_hash)).all()

    assert stored == [hash_token(token)]
    assert token not in stored
    assert len(stored[0]) == 64 and all(c in "0123456789abcdef" for c in stored[0])


def test_session_tokens_are_random_and_hash_is_stable():
    first, second = new_session_token(), new_session_token()

    assert first != second and len(first) >= 43  # 32 random bytes, URL-safe base64
    assert hash_token(first) == hash_token(first) != hash_token(second)


# TC-6.3 and TC-6.4: production mode is read when the app starts, so check it in a fresh Python process
def test_production_mode_hides_docs_and_secures_cookie():
    code = "import main, security; print(main.app.docs_url, main.app.redoc_url, main.app.openapi_url, security.COOKIE_SECURE)"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR, env={**os.environ, "APP_ENV": "production"},
        capture_output=True, text=True, check=True,
    )

    assert result.stdout.split() == ["None", "None", "None", "True"]


def test_development_mode_serves_docs(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
