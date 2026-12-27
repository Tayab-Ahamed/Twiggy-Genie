import json
import uuid
from datetime import timedelta

from auth import hash_token, utcnow
from db import SessionLocal
from models import Confirmation, Conversation


def signup(client):
    return client.post("/api/auth/signup", json={"email": f"history-{uuid.uuid4().hex}@example.test",
                       "password": "history-test-pass", "city": "Bengaluru"}).json()["user"]["id"]


def prepare_preview(client, *, quantity=1):
    user_id = signup(client)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": quantity}).raise_for_status()
    preview = client.post("/api/orders/preview", json={}).json()
    conversation_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        db.add(Conversation(id=conversation_id, user_id=user_id, pending_confirmation=preview["confirmation_id"],
                            pending_total=preview["total"], messages=json.dumps([
                                {"role": "user", "content": "One dosa please"},
                                {"role": "assistant", "content": "Your order preview"}])))
    return conversation_id, preview


def test_conversation_restore_is_private_and_never_exposes_confirmation_token(client):
    conversation_id, preview = prepare_preview(client)
    response = client.get("/api/chat/latest")
    data = response.json()
    assert data["conversation_id"] == conversation_id and len(data["messages"]) == 2
    assert data["approval"]["total"] == 343 and data["approval"]["stage"] == "review"
    assert preview["confirmation_id"] not in response.text
    assert hash_token(preview["confirmation_id"]) not in response.text
    signup(client)
    assert client.get("/api/chat/latest").json() == {"conversation_id": None, "messages": [], "approval": None}


def test_edited_or_expired_preview_is_not_offered_as_ready_to_confirm(client):
    _, preview = prepare_preview(client)
    with SessionLocal.begin() as db:
        db.get(Confirmation, hash_token(preview["confirmation_id"])).expires_at = utcnow() - timedelta(seconds=1)
    assert client.get("/api/chat/latest").json()["approval"] is None
    _, _ = prepare_preview(client)
    client.patch("/api/cart/items/D0001", json={"quantity": 2}).raise_for_status()
    assert client.get("/api/chat/latest").json()["approval"] is None


def test_restore_keeps_second_confirmation_stage_and_new_chat_keeps_cart(client):
    conversation_id, _ = prepare_preview(client, quantity=7)
    with SessionLocal.begin() as db:
        db.get(Conversation, conversation_id).high_value_stage = True
    assert client.get("/api/chat/latest").json()["approval"]["stage"] == "high_value"
    new = client.post("/api/chat/new").json()
    assert new["conversation_id"] != conversation_id and new["messages"] == [] and new["approval"] is None
    assert client.get("/api/chat/latest").json()["conversation_id"] == new["conversation_id"]
    assert client.get("/api/cart").json()["total"] == 2401


def test_preference_change_requires_a_new_review(client):
    _, preview = prepare_preview(client)
    client.patch("/api/auth/profile", json={"allergens": ["dairy"]}).raise_for_status()
    assert client.get("/api/chat/latest").json()["approval"] is None
    assert client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}).status_code == 400


def test_restored_receipts_only_include_orders_owned_by_the_user(client):
    conversation_id, preview = prepare_preview(client)
    order = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}).json()
    text = f"Order placed. Status: PLACED. Order id: {order['id']}."
    with SessionLocal.begin() as db:
        db.get(Conversation, conversation_id).messages = json.dumps([{"role": "assistant", "content": text}])
    assert client.get("/api/chat/latest").json()["messages"][0]["order"]["id"] == order["id"]
    other_user = signup(client)
    with SessionLocal.begin() as db:
        db.add(Conversation(id=str(uuid.uuid4()), user_id=other_user,
                            messages=json.dumps([{"role": "assistant", "content": text}])))
    assert "order" not in client.get("/api/chat/latest").json()["messages"][0]


def test_stream_menu_choices_are_explicitly_whitelisted():
    from api import tool_event_view

    update = {"tool": "search_restaurants", "state": "completed", "result": {"result": [{
        "id": "R001", "name": "A kitchen", "description": "untrusted", "matching_dishes": [{
            "id": "D0001", "name": "Dosa", "price": 343, "eta_minutes": 36, "spice_level": 2,
            "description": "untrusted"}]}]}}
    event = tool_event_view(update)
    assert len(event["choices"]) == 1 and event["choices"][0]["dish_id"] == "D0001"
    assert "description" not in json.dumps(event) and "result" not in event
    assert tool_event_view({"tool": "preview_order", "state": "completed", "result": {"confirmation_id": "private"}}) == {
        "tool": "preview_order", "state": "completed"}
