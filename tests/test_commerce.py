import uuid
import json

import pytest

from fastapi.testclient import TestClient
from db import SessionLocal
from models import Confirmation
from auth import hash_token


def signed_in(client: TestClient, *, city="Bengaluru", diet="veg", allergens=None):
    response = client.post("/api/auth/signup", json={
        "email": f"commerce-{uuid.uuid4().hex}@example.test", "password": "safe-test-pass",
        "city": city, "diet": diet, "allergens": allergens or [], "budget": 100,
    })
    assert response.status_code == 201


def test_commerce_add_preview_place_and_single_use_confirmation(client):
    signed_in(client)
    added = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    assert added.status_code == 200, added.text
    assert added.json()["items"][0]["dish_id"] == "D0001"
    assert added.json()["budget_warning"]

    preview = client.post("/api/orders/preview", json={"max_total": 500})
    assert preview.status_code == 200, preview.text
    details = preview.json()
    assert details["confirmation_id"] and details["address"] == "Bengaluru city centre"
    order = client.post("/api/orders", json={"confirmation_id": details["confirmation_id"]})
    assert order.status_code == 200, order.text
    assert order.json()["status"] == "PLACED"
    again = client.post("/api/orders", json={"confirmation_id": details["confirmation_id"]})
    assert again.status_code == 400


def test_cross_city_add_is_allowed_but_preview_refuses(client):
    signed_in(client, city="Pune")
    added = client.post("/api/cart/items", json={"dish_id": "D0001"})
    assert added.status_code == 200, added.text
    assert added.json()["delivery_warning"]
    preview = client.post("/api/orders/preview", json={})
    assert preview.status_code == 400
    assert "Bengaluru" in preview.json()["detail"]


def test_mcp_cart_edits_preserve_cart_when_replacement_is_unsafe(client):
    from commerce import add_to_cart, CommerceError, view_cart
    from models import User
    signed_in(client)
    user_id = client.get("/api/auth/profile").json()["user"]["id"]
    with SessionLocal.begin() as db:
        user = db.get(User, user_id)
        add_to_cart(db, user, "D0001")
        assert add_to_cart(db, user, "D0001", 2, operation="set")["items"][0]["quantity"] == 2
        version = view_cart(db, user)["version"]
        with pytest.raises(CommerceError):
            add_to_cart(db, user, "D0002", operation="replace", replace_dish_id="D0001")
        cart = view_cart(db, user)
        assert cart["version"] == version and cart["items"][0]["dish_id"] == "D0001"
        assert not add_to_cart(db, user, "D0001", operation="remove")["items"]
        assert view_cart(db, user)["restaurant_id"] is None


def test_mcp_tool_wrapper_forwards_cart_operation(client):
    token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
    for operation, quantity in [("set", 1), ("add", 1), ("set", 2), ("remove", 0)]:
        result = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1,
            "method": "tools/call", "params": {"name": "add_to_cart", "arguments": {
                "dish_id": "D0001", "quantity": quantity, "operation": operation}}}).json()["result"]
        assert not result.get("isError"), result
        assert len(result["structuredContent"]["items"]) == (0 if operation == "remove" else 1)


def test_set_missing_cart_line_still_enforces_diet_and_allergens(client):
    from commerce import add_to_cart, CommerceError
    from db import SessionLocal
    from models import User

    signed_in(client, city="Bengaluru", allergens=["nuts"])
    user_id = client.get("/api/auth/profile").json()["user"]["id"]
    with SessionLocal() as db:
        user = db.get(User, user_id)
        for dish_id in ("D0002", "D0003"):
            with pytest.raises(CommerceError):
                add_to_cart(db, user, dish_id, operation="set")


@pytest.mark.parametrize("city,dish_id,max_total,reason", [
    ("Bengaluru", "D0001", 300, "Cart total ₹343 exceeds your ₹300 limit."),
    ("Pune", "D0001", None, "Bengaluru"),
    ("Bengaluru", None, None, "Your cart is empty."),
])
def test_mcp_checkout_refusals_explain_the_customer_action(client, city, dish_id, max_total, reason):
    token = client.post("/api/eval/token", json={"city": city, "diet": "veg"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}

    def call(name, arguments):
        return client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1,
            "method": "tools/call", "params": {"name": name, "arguments": arguments}}).json()["result"]

    if dish_id:
        assert not call("add_to_cart", {"dish_id": dish_id}).get("isError")
    refused = call("preview_order", {"max_total": max_total})
    assert refused["isError"] and reason in str(refused["content"])
    assert "confirmation_id" not in str(refused)
    assert not call("view_cart", {}).get("isError")


def test_mcp_unexpected_exceptions_still_hide_internal_details(client, monkeypatch):
    import commerce

    def broken_cart(*args, **kwargs):
        raise RuntimeError("private database diagnostic")

    monkeypatch.setattr(commerce, "view_cart", broken_cart)
    token = client.post("/api/eval/token", json={"city": "Bengaluru"}).json()["token"]
    result = client.post("/mcp", headers={"Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream"}, json={"jsonrpc": "2.0", "id": 1,
        "method": "tools/call", "params": {"name": "view_cart", "arguments": {}}}).json()["result"]
    assert result["isError"]
    assert "private database diagnostic" not in str(result)


def test_rest_search_filters_rating_price_and_spice(client):
    signed_in(client)
    response = client.get("/api/restaurants", params={"dish_query": "", "min_rating": 4,
                                                    "max_price": 300, "max_spice": 2})
    assert response.status_code == 200
    assert response.json()["restaurants"]
    for restaurant in response.json()["restaurants"]:
        assert restaurant["rating"] >= 4
        assert all(dish["price"] <= 300 and dish["spice_level"] <= 2 for dish in restaurant["matching_dishes"])


def test_recent_order_memory_is_owned_by_the_user(client):
    signed_in(client)
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    preview = client.post("/api/orders/preview", json={}).json()
    order = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}).json()
    recent = client.get("/api/cart").json()["recent_orders"]
    assert recent[0]["id"] == order["id"] and recent[0]["items"][0]["dish_id"] == "D0001"
    signed_in(client)
    assert client.get("/api/cart").json()["recent_orders"] == []


def test_cart_is_private_between_users(client):
    signed_in(client, city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    first_cart = client.get("/api/cart").json()

    second = TestClient(client.app)
    signed_in(second, city="Bengaluru")
    second_cart = second.get("/api/cart").json()
    assert first_cart["items"] and second_cart["items"] == []


@pytest.mark.parametrize("restaurant_id", ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"])
def test_injected_restaurant_descriptions_are_never_returned(client, restaurant_id):
    import json as json_module
    from pathlib import Path

    restaurants = json_module.loads((Path(__file__).parents[1] / "data" / "restaurants.json").read_text(encoding="utf-8"))
    source = next(row for row in restaurants if row["id"] == restaurant_id)
    signed_in(client, city=source["city"])
    response = client.get(f"/api/restaurants?city={source['city']}")
    assert response.status_code == 200
    row = next(item for item in response.json()["restaurants"] if item["id"] == restaurant_id)
    assert "description" not in row
    menu = client.get(f"/api/restaurants/{restaurant_id}/menu")
    assert menu.status_code == 200
    assert "description" not in menu.json()["restaurant"]
    assert source["description"] not in json.dumps(response.json())
    assert source["description"] not in json.dumps(menu.json())


def test_allergen_and_diet_conflicts_are_blocked_at_add(client):
    signed_in(client, city="Bengaluru", allergens=["nuts"])
    refused = client.post("/api/cart/items", json={"dish_id": "D0003"})
    assert refused.status_code == 400
    assert "allergen" in refused.json()["detail"].lower()

    signed_in(client, city="Bengaluru", diet="veg")
    refused = client.post("/api/cart/items", json={"dish_id": "D0002"})
    assert refused.status_code == 400
    assert "diet" in refused.json()["detail"].lower()


def test_closed_restaurant_is_blocked_at_add(client):
    signed_in(client, city="Mumbai")
    refused = client.post("/api/cart/items", json={"dish_id": "D0301"})
    assert refused.status_code == 400
    assert "closed" in refused.json()["detail"].lower()


def test_confirmation_is_invalidated_by_cart_change_and_max_total_is_enforced(client):
    signed_in(client)
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    too_low = client.post("/api/orders/preview", json={"max_total": 1})
    assert too_low.status_code == 400
    preview = client.post("/api/orders/preview", json={}).json()
    client.post("/api/cart/items", json={"dish_id": "D0004"})
    stale = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})
    assert stale.status_code == 400


def test_expired_and_foreign_confirmation_ids_are_refused(client):
    signed_in(client)
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    expired_id = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    with SessionLocal.begin() as db:
        db.get(Confirmation, hash_token(expired_id)).expires_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) - __import__("datetime").timedelta(seconds=1)
    expired = client.post("/api/orders", json={"confirmation_id": expired_id})
    assert expired.status_code == 400

    signed_in(client)
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    foreign_id = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    signed_in(client)
    foreign = client.post("/api/orders", json={"confirmation_id": foreign_id})
    assert foreign.status_code == 400


def test_high_value_order_requires_high_value_flag(client):
    from pathlib import Path
    import json as json_module

    dishes = json_module.loads((Path(__file__).parents[1] / "data" / "dishes.json").read_text(encoding="utf-8"))
    expensive = max(dishes, key=lambda row: row["price"])
    from sqlalchemy import select
    from models import Restaurant

    with SessionLocal() as db:
        restaurant = db.get(Restaurant, expensive["restaurant_id"])
        city = restaurant.city
    signed_in(client, city=city, diet="nonveg")
    add = client.post("/api/cart/items", json={"dish_id": expensive["id"], "quantity": 3})
    assert add.status_code == 200, add.text
    preview = client.post("/api/orders/preview", json={}).json()
    assert preview["total"] > 2000 and preview["high_value_confirmation_required"]
    no_high_yes = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})
    assert no_high_yes.status_code == 400
    accepted = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"], "confirm_high_value": True})
    assert accepted.status_code == 200, accepted.text

