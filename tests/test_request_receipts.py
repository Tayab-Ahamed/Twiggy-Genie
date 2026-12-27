import asyncio
import json
import uuid

from db import SessionLocal
from models import RequestReceipt


def signup(client):
    return client.post("/api/auth/signup", json={
        "email": f"receipt-{uuid.uuid4().hex}@example.test", "password": "receipt-test-pass",
    }).json()["user"]["id"]


def test_retry_cart_add_returns_original_result_without_incrementing(client):
    signup(client)
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    body = {"dish_id": "D0001", "quantity": 1}
    first = client.post("/api/cart/items", json=body, headers=headers)
    second = client.post("/api/cart/items", json=body, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert second.headers["x-request-state"] == "replayed"
    assert client.get("/api/cart").json()["items"][0]["quantity"] == 1
    assert client.post("/api/cart/items", json={**body, "quantity": 2}, headers=headers).status_code == 409


def test_receipts_are_scoped_to_the_authenticated_user(client):
    signup(client)
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    assert client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=headers).status_code == 200
    signup(client)
    response = client.post("/api/cart/items", json={"dish_id": "D0005"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["items"][0]["dish_id"] == "D0005"


def test_lost_order_response_can_be_retrieved_without_another_order(client):
    signup(client)
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    preview = client.post("/api/orders/preview", json={}).json()
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    first = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}, headers=headers)
    second = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert len(client.get("/api/orders").json()["orders"]) == 1
    assert client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}).status_code == 400


def test_completed_chat_is_replayed_without_calling_genie_again(client, monkeypatch):
    import genie
    from models import Conversation
    signup(client)
    calls = []

    async def fake_turn(db, user, message, conversation_id=None, on_event=None):
        calls.append(message)
        conversation = Conversation(id=str(uuid.uuid4()), user_id=user.id,
                                    messages=json.dumps([{"role": "assistant", "content": "Hello."}]))
        db.add(conversation)
        db.commit()
        return {"conversation_id": conversation.id, "reply": "Hello.", "tool_trace": []}

    monkeypatch.setattr(genie, "chat_turn", fake_turn)
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    first = client.post("/api/chat/stream", json={"message": "hello"}, headers=headers)
    second = client.post("/api/chat/stream", json={"message": "hello"}, headers=headers)
    assert "event: done" in first.text and "event: done" in second.text
    assert second.headers["x-request-state"] == "replayed"
    assert calls == ["hello"]


def test_disconnect_does_not_lose_the_receipt_or_repeat_the_operation(client):
    from auth import SESSION_COOKIE
    from request_receipts import RequestReceiptsMiddleware
    from starlette.responses import JSONResponse
    signup(client)
    calls = []

    async def operation(scope, receive, send):
        calls.append("mutated")
        await JSONResponse({"ok": True})(scope, receive, send)

    middleware = RequestReceiptsMiddleware(operation)
    scope = {"type": "http", "method": "POST", "path": "/api/probe", "headers": [
        (b"idempotency-key", uuid.uuid4().hex.encode()),
        (b"cookie", f"{SESSION_COOKIE}={client.cookies.get(SESSION_COOKIE)}".encode()),
    ]}

    async def inspect():
        async def receive():
            return {"type": "http.request", "body": b"{}", "more_body": False}

        async def dropped(message):
            raise OSError("reader disconnected")

        received = []

        async def recovered(message):
            received.append(message)

        await middleware(scope, receive, dropped)
        await middleware(scope, receive, recovered)
        assert calls == ["mutated"]
        assert received[0]["status"] == 200
        assert json.loads(received[1]["body"]) == {"ok": True}

    asyncio.run(inspect())


def test_authentication_responses_and_tokens_are_never_cached(client):
    user_id = signup(client)
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    client.post("/api/auth/logout", headers=headers)
    with SessionLocal() as db:
        assert db.get(RequestReceipt, (user_id, headers["Idempotency-Key"])) is None


def test_mcp_cart_retry_runs_the_tool_once(client):
    token = client.post("/api/eval/token", json={"city": "Bengaluru"}).json()["token"]
    headers = {"Idempotency-Key": uuid.uuid4().hex, "Authorization": f"Bearer {token}",
               "Accept": "application/json, text/event-stream"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0001"}}}
    first = client.post("/mcp", json=body, headers=headers)
    second = client.post("/mcp", json=body, headers=headers)
    assert first.status_code == second.status_code == 200
    assert second.headers["x-request-state"] == "replayed"
    assert second.json()["result"]["structuredContent"]["items"][0]["quantity"] == 1


def test_expired_request_key_never_executes_the_mutation_again(client):
    from datetime import timedelta
    from auth import utcnow
    user_id = signup(client)
    key = uuid.uuid4().hex
    client.post("/api/cart/items", json={"dish_id": "D0001"}, headers={"Idempotency-Key": key})
    with SessionLocal.begin() as db:
        db.get(RequestReceipt, (user_id, key)).expires_at = utcnow() - timedelta(seconds=1)
    assert client.post("/api/cart/items", json={"dish_id": "D0001"}, headers={"Idempotency-Key": key}).status_code == 409
    assert client.get("/api/cart").json()["items"][0]["quantity"] == 1


def test_pending_request_is_observed_without_executing_again(client):
    import hashlib
    from datetime import timedelta
    from auth import utcnow
    user_id = signup(client)
    key = uuid.uuid4().hex
    body = b'{"dish_id":"D0001"}'
    with SessionLocal.begin() as db:
        db.add(RequestReceipt(user_id=user_id, request_key=key,
            fingerprint=hashlib.sha256(b"POST/api/cart/items\0" + body).hexdigest(),
            expires_at=utcnow() + timedelta(minutes=10)))
    response = client.post("/api/cart/items", content=body,
                           headers={"Idempotency-Key": key, "Content-Type": "application/json"})
    assert response.status_code == 202 and response.headers["x-request-state"] == "pending"
    assert not client.get("/api/cart").json()["items"]
