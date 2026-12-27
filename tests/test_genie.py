import asyncio
import json
import uuid
import pytest

import genie
from db import SessionLocal
from models import Conversation, User


def create_user(client):
    response = client.post("/api/auth/signup", json={
        "email": f"genie-{uuid.uuid4().hex}@example.test", "password": "genie-test-pass",
        "city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500,
    })
    return response.json()["user"]["id"]


@pytest.mark.parametrize("message,has_matches,should_add", [
    ("get me a light jain lunch", True, True),
    ("show me light lunch options only", True, False),
    ("get me lunch but do not add anything yet", True, False),
    ("get me lunch from a restaurant named Missing Place", True, False),
    ("get me paneer biryani for lunch", True, False),
    ("get me a light jain lunch", False, False),
])
def test_requested_choice_gets_one_followthrough_but_options_stay_untouched(
        client, monkeypatch, message, has_matches, should_add):
    user_id = create_user(client)
    model_calls = 0
    used = []

    async def model(messages, tools, **kwargs):
        nonlocal model_calls
        model_calls += 1
        if model_calls == 1:
            return {"tool_calls": [{"id": "search", "function": {"name": "search_restaurants"}}]}
        if model_calls == 3:
            assert kwargs == {"required_tool": "add_to_cart"}
            assert "explicitly asked you to choose" in messages[-1]["content"]
            return {"tool_calls": [{"id": "add", "function": {
                "name": "add_to_cart", "arguments": '{"dish_id":"D0001"}'}}]}
        return {"content": "Would you like to choose a dish?"}

    async def mcp(base_url, token, method, params=None):
        if method == "tools/list":
            return {"tools": []}
        name = params["name"]
        used.append(name)
        if name == "search_restaurants":
            value = {"result": [{"matching_dishes": [{"id": "D0001"}]}] if has_matches else []}
        else:
            value = {"items": [{"name": "Lunch", "quantity": 1}]}
            if name == "preview_order":
                value.update(confirmation_id="private-id", total=270, eta_minutes=20, address="Bengaluru")
        return {"structuredContent": value}

    monkeypatch.setattr(genie, "_llm", model)
    monkeypatch.setattr(genie, "_mcp_request", mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), message))
    assert ("add_to_cart" in used) == should_add
    assert ("preview_order" in used) == should_add
    assert "place_order" not in used
    if should_add:
        assert "Reply **yes**" in result["reply"]
    else:
        assert model_calls == 2


def test_required_choice_rejects_prose_without_the_requested_tool(monkeypatch):
    import httpx
    original_client = httpx.AsyncClient
    seen = []

    async def respond(request):
        payload = json.loads(request.content)
        assert payload["tool_choice"] == {"type": "function", "function": {"name": "add_to_cart"}}
        seen.append(payload["model"])
        message = ({"content": "I'll add it."} if payload["model"] == "first" else
                   {"tool_calls": [{"id": "add", "function": {"name": "add_to_cart", "arguments": "{}"}}]})
        return httpx.Response(200, json={"choices": [{"message": message}]})

    monkeypatch.setattr(genie, "_provider_config", lambda: [
        ("groq-1", "fake-key", "first", "https://model.example.test"),
        ("groq-2", "fake-key", "second", "https://model.example.test"),
    ])
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original_client(transport=httpx.MockTransport(respond), **kwargs))
    result = asyncio.run(genie._llm([], [], required_tool="add_to_cart"))
    assert result["tool_calls"][0]["function"]["name"] == "add_to_cart"
    assert seen == ["first", "second"]


def test_yes_parser_requires_a_clear_short_affirmative():
    assert genie._explicit_yes("Yes!")
    assert genie._explicit_yes("go ahead")
    assert not genie._explicit_yes("yesterday I said yes")
    assert not genie._explicit_yes("maybe yes")


def test_mcp_refusal_uses_the_customer_message_without_sdk_prefix():
    result = {"isError": True, "content": [{"text":
        "Error executing tool preview_order: Cart total ₹456 exceeds your ₹300 limit."}]}
    assert genie._mcp_value(result) == {"error": "Cart total ₹456 exceeds your ₹300 limit."}


def test_provider_config_uses_four_groq_keys_after_gemini(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-120b")
    for index in range(1, 5):
        monkeypatch.setenv(f"GROQ_API_KEY_{index}", f"groq-test-{index}")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    providers = genie._provider_config()
    assert [provider[0] for provider in providers[:6]] == ["gemini", "gemini-fallback", "groq-1", "groq-2", "groq-3", "groq-4"]
    assert [provider[1] for provider in providers[2:6]] == [f"groq-test-{i}" for i in range(1, 5)]
    assert all(row[2] == "openai/gpt-oss-120b" for row in providers[6:])


def test_provider_fallback_models_can_be_disabled(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "")
    monkeypatch.setenv("GROQ_FALLBACK_MODEL", "")
    assert all("fallback" not in row[0] for row in genie._provider_config())


def test_model_quota_failure_uses_fallback_and_keeps_it_for_the_turn(monkeypatch):
    import httpx
    seen = []
    original_client = httpx.AsyncClient

    async def respond(request):
        payload = json.loads(request.content)
        seen.append(payload["model"])
        if payload["model"] == "openai/gpt-oss-20b":
            return httpx.Response(429, headers={"Retry-After": "30"}, json={"error": "quota"})
        assert payload["reasoning_effort"] == "low" and payload["max_completion_tokens"] == 2048
        return httpx.Response(200, json={"choices": [{"message": {"content": "Ready."}}]})

    monkeypatch.setattr(genie, "_provider_config", lambda: [
        ("groq-1", "fake-key", "openai/gpt-oss-20b", "https://model.example.test"),
        ("groq-1-fallback", "fake-key", "openai/gpt-oss-120b", "https://model.example.test"),
    ])
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original_client(transport=httpx.MockTransport(respond), **kwargs))
    async def two_rounds():
        result = await genie._llm([], [])
        await genie._llm([], [])
        return result

    result = asyncio.run(two_rounds())
    assert result["content"] == "Ready."
    assert seen == ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "openai/gpt-oss-120b"]


def test_high_value_order_requires_second_explicit_yes(client, monkeypatch):
    user_id = create_user(client)
    conversation_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        db.add(Conversation(id=conversation_id, user_id=user_id, pending_confirmation="opaque-preview-id",
                            pending_total=2400, messages="[]"))

    with SessionLocal() as db:
        user = db.get(User, user_id)
        first = asyncio.run(genie.chat_turn(db, user, "yes", conversation_id))
        assert "₹2400" in first["reply"]
        assert "once more" in first["reply"]

    seen = []

    async def fake_mcp(base_url, token, method, params=None):
        seen.append((method, params))
        return {"structuredContent": {"id": "order-1", "status": "PLACED"}}

    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        second = asyncio.run(genie.chat_turn(db, user, "yes", conversation_id))
    assert second["tool_trace"] == ["place_order"]
    assert seen[0][1]["arguments"]["confirm_high_value"] is True
    assert seen[0][1]["arguments"]["confirmation_id"] == "opaque-preview-id"


def test_chat_allergens_are_added_to_session_constraints(client):
    user_id = create_user(client)
    conversation_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        conversation = Conversation(id=conversation_id, user_id=user_id)
        db.add(conversation)
    with SessionLocal.begin() as db:
        conversation = db.get(Conversation, conversation_id)
        detected = genie._allergens_mentioned("I am allergic to peanuts", json.loads(conversation.session_allergens))
        conversation.session_allergens = json.dumps(detected)
    with SessionLocal() as db:
        conversation = db.get(Conversation, conversation_id)
        assert json.loads(conversation.session_allergens) == ["peanut"]


def test_checkout_rejection_does_not_claim_an_order(client, monkeypatch):
    user_id = create_user(client)
    conversation_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        db.add(Conversation(id=conversation_id, user_id=user_id,
                            pending_confirmation="stale-preview", pending_total=300))

    async def fake_mcp(*args, **kwargs):
        return {"isError": True, "content": [{"text": "Cart changed."}]}

    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "yes", conversation_id))
        assert "fresh preview" in result["reply"]
        assert "Order placed" not in result["reply"]
        assert db.get(Conversation, conversation_id).pending_confirmation is None


def test_cart_review_uses_mcp_without_a_model(client, monkeypatch):
    user_id = create_user(client)

    async def fake_mcp(base_url, token, method, params):
        assert method == "tools/call" and params["name"] == "preview_order"
        return {"structuredContent": {"confirmation_id": "private-preview-id", "total": 2401,
                                     "items": [{"quantity": 7, "name": "Mysore Masala Dosa"}],
                                     "eta_minutes": 12, "address": "Bengaluru"}}

    async def model_unavailable(*args):
        raise AssertionError("Review order must not depend on a model")

    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    monkeypatch.setattr(genie, "_llm", model_unavailable)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "Preview my cart"))
        assert result["tool_trace"] == ["preview_order"]
        assert "₹2401" in result["reply"]
        assert "private-preview-id" not in result["reply"]
        assert db.get(Conversation, result["conversation_id"]).pending_total == 2401


def test_explicit_order_still_previews_after_model_turn_budget(client, monkeypatch):
    user_id = create_user(client)
    tool_names = iter(["search_restaurants"] * (genie.MAX_TOOL_ROUNDS - 1) + ["add_to_cart"])
    used = []

    async def model(messages, tools):
        return {"tool_calls": [{"id": str(uuid.uuid4()), "function": {"name": next(tool_names)}}]}

    async def fake_mcp(base_url, token, method, params=None):
        if method == "tools/list":
            return {"tools": []}
        used.append((params["name"], params["arguments"]))
        items = [{"quantity": 1, "name": "Dosa"}]
        result = {"items": items} if params["name"] == "add_to_cart" else {}
        if params["name"] == "preview_order":
            result = {"confirmation_id": "private-preview-id", "total": 270,
                      "items": items, "eta_minutes": 20, "address": "Bengaluru"}
        return {"structuredContent": result}

    monkeypatch.setattr(genie, "_llm", model)
    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "Dosa for lunch under 300"))
    assert used[-1] == ("preview_order", {"max_total": 300})
    assert "₹270" in result["reply"]
    assert "place_order" not in result["tool_trace"]


def test_vague_chat_asks_one_question_without_provider_or_tool_call(client):
    user_id = create_user(client)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        reply = asyncio.run(genie.chat_turn(db, user, "something nice"))
    assert reply["reply"].endswith("?")
    assert reply["tool_trace"] == []


def test_make_it_two_without_an_existing_item_asks_what_item(client):
    user_id = create_user(client)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        reply = asyncio.run(genie.chat_turn(db, user, "make it two"))
    assert "What item" in reply["reply"]
    assert reply["tool_trace"] == []


def test_quantity_edit_after_preview_requires_fresh_confirmation(client, monkeypatch):
    user_id = create_user(client)
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    conversation_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        db.add(Conversation(id=conversation_id, user_id=user_id, pending_confirmation="old-preview",
                            pending_total=343, high_value_stage=True))
    calls = []

    async def fake_mcp(base_url, token, method, params):
        calls.append(params)
        if params["name"] == "view_cart":
            return {"structuredContent": {"items": [{"dish_id": "D0001", "quantity": 1}]}}
        if params["name"] == "add_to_cart":
            assert params["arguments"]["operation"] == "set" and params["arguments"]["quantity"] == 2
            return {"structuredContent": {"items": [{"dish_id": "D0001", "quantity": 2}]}}
        return {"structuredContent": {"confirmation_id": "new-preview", "total": 686,
                                     "items": [{"name": "Dosa", "quantity": 2}],
                                     "eta_minutes": 15, "address": "Bengaluru"}}

    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "make it two", conversation_id))
        assert "686" in result["reply"] and "place_order" not in result["tool_trace"]
        state = db.get(Conversation, conversation_id)
        assert state.pending_confirmation == "new-preview" and not state.high_value_stage


def test_request_budget_survives_quantity_followup():
    assert genie._request_limit("make it two", [{"role": "user", "content": "Lunch under 300"}]) == 300


def test_named_dish_cannot_be_silently_substituted(client, monkeypatch):
    user_id = create_user(client)

    async def model(messages, tools):
        return {"tool_calls": [{"id": "substitute", "function": {"name": "add_to_cart",
                "arguments": json.dumps({"dish_id": "D0062"})}}]}

    async def fake_mcp(base_url, token, method, params=None):
        assert method == "tools/list", "An unchosen substitute must never reach the cart tool"
        return {"tools": []}

    monkeypatch.setattr(genie, "_llm", model)
    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "egg fried rice please"))
    assert "alternatives" in result["reply"] and not result["tool_trace"]
    assert not client.get("/api/cart").json()["items"]


def test_replacement_name_detection_uses_the_requested_target(client):
    with SessionLocal() as db:
        assert not genie._named_dish_ids(db, "swap Paneer Butter Masala for something less spicy")
        ids = genie._named_dish_ids(db, "replace Paneer Butter Masala with Idli Sambar")
        assert "D0005" in ids


def test_provider_failure_after_add_still_previews_without_ordering(client, monkeypatch):
    user_id = create_user(client)
    calls = []
    turns = 0

    async def model(messages, tools):
        nonlocal turns
        turns += 1
        if turns == 1:
            return {"tool_calls": [{"id": "add", "function": {"name": "add_to_cart", "arguments": "{}"}}]}
        raise RuntimeError("Provider unavailable")

    async def fake_mcp(base_url, token, method, params=None):
        if method == "tools/list":
            return {"tools": []}
        calls.append(params)
        result = {"items": [{"quantity": 1, "name": "Dosa"}]}
        if params["name"] == "preview_order":
            result.update(confirmation_id="new-preview", total=270, eta_minutes=20, address="Bengaluru")
        return {"structuredContent": result}

    monkeypatch.setattr(genie, "_llm", model)
    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "Dosa under 300"))
    assert calls[-1] == {"name": "preview_order", "arguments": {"max_total": 300}}
    assert result["tool_trace"] == ["add_to_cart", "preview_order"]
    assert "yes" in result["reply"]


def test_order_management_does_not_ask_for_a_dish(client):
    user_id = create_user(client)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        for message in ("Cancel order abc-123", "Track order abc-123", "Where is my order?", "When is my delivery?"):
            assert genie._clarifying_question(db, message, [], user) is None


def test_review_button_preserves_request_budget_and_clears_old_confirmation(client, monkeypatch):
    user_id = create_user(client)
    conversation_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        db.add(Conversation(id=conversation_id, user_id=user_id,
                            messages=json.dumps([{"role": "user", "content": "Lunch under 300"}]),
                            pending_confirmation="old-preview", pending_total=250, high_value_stage=True))

    async def fake_mcp(base_url, token, method, params):
        assert params == {"name": "preview_order", "arguments": {"max_total": 300}}
        return {"isError": True, "content": [{"text": "Cart exceeds your maximum of Rs 300."}]}

    monkeypatch.setattr(genie, "_mcp_request", fake_mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), "Preview my cart", conversation_id))
        assert "exceeds" in result["reply"]
        state = db.get(Conversation, conversation_id)
        assert state.pending_confirmation is None and not state.high_value_stage


@pytest.mark.parametrize("message,expected", [
    ("Replace D0001 with one Idli Sambar D0005 from the same restaurant. Do not place the order.",
     {"dish_id": "D0005", "replace_dish_id": "D0001", "quantity": 1, "operation": "replace"}),
    ("swap D0001 for D0005", {"dish_id": "D0005", "replace_dish_id": "D0001", "quantity": 2, "operation": "replace"}),
    ("remove that dish from the cart", {"dish_id": "D0001", "quantity": 0, "operation": "remove"}),
])
def test_precise_cart_edits_use_mcp_without_a_model(client, monkeypatch, message, expected):
    user_id = create_user(client)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}).raise_for_status()
    used = []

    async def unavailable(*args, **kwargs):
        raise AssertionError("Precise cart edits must not need a provider")

    async def mcp(base_url, token, method, params):
        assert method == "tools/call"
        used.append(params["name"])
        if params["name"] == "view_cart":
            value = {"items": [{"dish_id": "D0001", "quantity": 2}]}
        elif params["name"] == "add_to_cart":
            assert params["arguments"] == expected
            value = {"items": [] if expected["operation"] == "remove" else [{"name": "Idli Sambar", "quantity": expected["quantity"]}]}
        else:
            assert params["name"] == "preview_order"
            value = {"items": [{"name": "Idli Sambar", "quantity": expected["quantity"]}],
                     "confirmation_id": "new-preview", "total": 286 * expected["quantity"],
                     "eta_minutes": 20, "address": "Bengaluru"}
        return {"structuredContent": value}

    monkeypatch.setattr(genie, "_llm", unavailable)
    monkeypatch.setattr(genie, "_mcp_request", mcp)
    with SessionLocal() as db:
        result = asyncio.run(genie.chat_turn(db, db.get(User, user_id), message))
    assert used[:2] == ["view_cart", "add_to_cart"]
    assert ("preview_order" in used) == (expected["operation"] != "remove")
    assert "place_order" not in used
    if expected["operation"] == "remove":
        assert "empty" in result["reply"]
