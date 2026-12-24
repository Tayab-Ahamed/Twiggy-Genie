import json
import uuid
from datetime import timedelta

from sqlalchemy import select

from auth import as_utc, hash_token, issue_short_lived_mcp_token, utcnow
from db import SessionLocal
from models import ApiToken, AuthSession, User


def signup(client, email=None, **overrides):
    payload = {
        "email": email or f"{uuid.uuid4().hex}@example.test",
        "password": "correct-horse-7",
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500,
    }
    payload.update(overrides)
    return client.post("/api/auth/signup", json=payload)


def test_signup_login_profile_and_logout(client):
    created = signup(client)
    assert created.status_code == 201
    assert created.json()["user"]["address"] == "Bengaluru city centre"
    cookie = client.cookies.get("twiggy_session")
    assert cookie
    set_cookie = created.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    with SessionLocal() as db:
        session_row = db.get(AuthSession, hash_token(cookie))
        user = db.get(User, session_row.user_id)
        assert session_row is not None
        assert cookie not in session_row.token_hash
        assert "correct-horse-7" not in user.password_hash
        assert user.password_hash.startswith("$argon2")

    profile = client.get("/api/auth/profile")
    assert profile.status_code == 200
    assert profile.json()["user"]["allergens"] == ["peanut"]

    update = client.patch("/api/auth/profile", json={"diet": "eggetarian", "budget": 900})
    assert update.status_code == 200
    assert update.json()["user"]["diet"] == "eggetarian"
    assert update.json()["user"]["budget"] == 900

    client.post("/api/auth/logout")
    assert client.get("/api/auth/profile").status_code == 401

    logged_in = client.post("/api/auth/login", json={"email": created.json()["user"]["email"], "password": "correct-horse-7"})
    assert logged_in.status_code == 200
    assert client.get("/api/auth/profile").status_code == 200


def test_signup_rejects_duplicate_and_bad_credentials(client):
    email = f"{uuid.uuid4().hex}@example.test"
    assert signup(client, email).status_code == 201
    assert signup(client, email.upper()).status_code == 409
    bad_login = client.post("/api/auth/login", json={"email": email, "password": "not-the-password"})
    assert bad_login.status_code == 401


def test_users_are_isolated_by_their_own_cookie(client):
    user_a = signup(client)
    cookie_a = client.cookies.get("twiggy_session")
    user_a_id = user_a.json()["user"]["id"]
    user_b = signup(client)
    user_b_id = user_b.json()["user"]["id"]

    assert user_a_id != user_b_id
    assert client.get("/api/auth/profile").json()["user"]["id"] == user_b_id
    client.cookies.clear()
    client.cookies.set("twiggy_session", cookie_a, domain="testserver.local", path="/")
    assert client.get("/api/auth/profile").json()["user"]["id"] == user_a_id


def test_eval_tokens_are_fresh_hashed_and_work_with_mcp(client):
    profile = {"diet": "jain", "allergens": ["gluten"], "city": "Pune", "budget": 600}
    token_a = client.post("/api/eval/token", json=profile).json()["token"]
    token_b = client.post("/api/eval/token", json=profile).json()["token"]
    assert token_a != token_b

    with SessionLocal() as db:
        row_a = db.get(ApiToken, hash_token(token_a))
        row_b = db.get(ApiToken, hash_token(token_b))
        assert row_a is not None and row_b is not None
        assert row_a.user_id != row_b.user_id
        assert row_a.purpose == "eval"
        assert as_utc(row_a.expires_at) > utcnow()

    headers = {
        "Authorization": f"Bearer {token_a}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    listed = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    called = client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "view_cart", "arguments": {}}},
    )
    denied = client.post(
        "/mcp",
        headers={**headers, "Authorization": "Bearer invalid"},
        json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
    )
    assert listed.status_code == 200
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert names == {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
                     "place_order", "track_order", "cancel_order"}
    assert called.json()["result"]["structuredContent"]["items"] == []
    assert denied.status_code == 401


def test_short_lived_mcp_token_is_server_side_and_expires_soon(client):
    created = signup(client)
    user_id = created.json()["user"]["id"]
    with SessionLocal.begin() as db:
        user = db.get(User, user_id)
        token = issue_short_lived_mcp_token(db, user)
        record = db.get(ApiToken, hash_token(token))
        assert record is not None
        assert record.purpose == "mcp"
        assert record.user_id == user_id
        assert timedelta(0) < as_utc(record.expires_at) - utcnow() <= timedelta(minutes=10)

    response = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "view_cart", "arguments": {}}},
    )
    assert response.status_code == 200
    assert response.json()["result"]["structuredContent"]["items"] == []


def test_eval_token_rejects_invalid_profile_and_expired_tokens(client):
    invalid = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Mysuru", "budget": 500},
    )
    assert invalid.status_code == 422

    token = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Delhi", "budget": 500},
    ).json()["token"]
    with SessionLocal.begin() as db:
        record = db.get(ApiToken, hash_token(token))
        record.expires_at = utcnow() - timedelta(seconds=1)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    denied = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {}})
    assert denied.status_code == 401

