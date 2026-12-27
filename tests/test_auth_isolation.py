"""Automated tests for Module 0: Authentication, Sessions, Reset & Strict Multi-User Isolation."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP_DIR = Path(tempfile.mkdtemp(prefix="slaa_auth_test_"))
os.environ["SLAA_DATA_DIR"] = str(TMP_DIR)
os.environ["SLAA_DB_PATH"] = str(TMP_DIR / "auth_test.db")

from fastapi.testclient import TestClient  # noqa: E402
from backend.main import create_app  # noqa: E402


def run_auth_tests() -> None:
    app = create_app()
    client_a = TestClient(app)
    client_b = TestClient(app)
    anon = TestClient(app)

    print("[1/7] Checking protected routes reject unauthenticated access (401)...")
    for path in ("/api/auth/me", "/api/dashboard", "/api/subjects", "/api/materials", "/api/chat/conversations", "/api/settings"):
        r = anon.get(path)
        assert r.status_code == 401, f"Expected 401 for {path}, got {r.status_code}"

    print("[2/7] Checking registration validation & duplicate email prevention...")
    # Bad email
    assert anon.post("/api/auth/register", json={
        "name": "Alice", "email": "not-an-email", "password": "Password1", "confirm_password": "Password1"
    }).status_code == 400
    # Mismatched password
    assert anon.post("/api/auth/register", json={
        "name": "Alice", "email": "alice@uni.edu", "password": "Password1", "confirm_password": "Password2"
    }).status_code == 400
    # Weak password (no digit)
    assert anon.post("/api/auth/register", json={
        "name": "Alice", "email": "alice@uni.edu", "password": "OnlyLetters", "confirm_password": "OnlyLetters"
    }).status_code == 400

    # Valid registration for Student A
    ra = client_a.post("/api/auth/register", json={
        "name": "Alice Student", "email": "alice@uni.edu", "password": "Password1", "confirm_password": "Password1"
    })
    assert ra.status_code == 200, ra.text
    token_a = ra.json()["token"]
    assert client_a.get("/api/auth/me").json()["user"]["email"] == "alice@uni.edu"

    # Duplicate email prevented (409)
    dup = anon.post("/api/auth/register", json={
        "name": "Alice Clone", "email": "ALICE@uni.edu", "password": "Password1", "confirm_password": "Password1"
    })
    assert dup.status_code == 409, f"Expected 409 duplicate email, got {dup.status_code}"

    print("[3/7] Checking login validation (wrong vs right password)...")
    bad_login = anon.post("/api/auth/login", json={"email": "alice@uni.edu", "password": "WrongPassword1"})
    assert bad_login.status_code == 401
    good_login = anon.post("/api/auth/login", json={"email": "alice@uni.edu", "password": "Password1"})
    assert good_login.status_code == 200

    print("[4/7] Checking forgot password & reset password flow...")
    fp = anon.post("/api/auth/forgot-password", json={"email": "alice@uni.edu"})
    assert fp.status_code == 200
    reset_token = fp.json()["reset_token"]
    assert reset_token, "Expected reset token for existing user"

    rp = anon.post("/api/auth/reset-password", json={
        "token": reset_token, "new_password": "NewPassword9", "confirm_password": "NewPassword9"
    })
    assert rp.status_code == 200, rp.text

    # Reusing used token must fail
    rp_again = anon.post("/api/auth/reset-password", json={
        "token": reset_token, "new_password": "NewPassword9", "confirm_password": "NewPassword9"
    })
    assert rp_again.status_code == 400

    # Old session must be invalidated after password reset
    assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {token_a}"}).status_code == 401

    # Login with new password succeeds
    login_new = client_a.post("/api/auth/login", json={"email": "alice@uni.edu", "password": "NewPassword9"})
    assert login_new.status_code == 200

    print("[5/7] Creating Student A private data & registering Student B...")
    subj_a = client_a.post("/api/subjects", json={"name": "Alice Secret Subject", "module_name": "Unit 1"}).json()
    conv_a = client_a.post("/api/chat/conversations", json={"subject_id": subj_a["id"], "title": "Alice Private Chat"}).json()

    rb = client_b.post("/api/auth/register", json={
        "name": "Bob Student", "email": "bob@uni.edu", "password": "BobPassword1", "confirm_password": "BobPassword1"
    })
    assert rb.status_code == 200

    print("[6/7] Verifying strict multi-user data isolation...")
    assert client_b.get("/api/subjects").json() == [], "Bob must NOT see Alice's subjects"
    assert client_b.get("/api/chat/conversations").json() == [], "Bob must NOT see Alice's chats"
    assert client_b.get("/api/dashboard").json()["totals"]["subjects"] == 0

    # Direct ID access across users must return 404
    assert client_b.delete(f"/api/subjects/{subj_a['id']}").status_code == 404
    assert client_b.put(f"/api/subjects/{subj_a['id']}", json={"name": "Hacked"}).status_code == 404
    assert client_b.get(f"/api/chat/conversations/{conv_a['id']}/messages").status_code == 404
    assert client_b.delete(f"/api/chat/conversations/{conv_a['id']}").status_code == 404

    # Alice still owns her subject intact
    alice_subjs = client_a.get("/api/subjects").json()
    assert len(alice_subjs) == 1 and alice_subjs[0]["name"] == "Alice Secret Subject"

    print("[7/7] Verifying logout invalidates session...")
    out = client_b.post("/api/auth/logout")
    assert out.status_code == 200
    assert client_b.get("/api/auth/me").status_code == 401

    print("\nALL 7 AUTH & MULTI-USER ISOLATION TESTS PASSED!")


if __name__ == "__main__":
    run_auth_tests()
