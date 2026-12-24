import uuid

from fastapi.testclient import TestClient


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
    preview = client.post("/api/orders/preview", json={})
    assert preview.status_code == 400
    assert "Bengaluru" in preview.json()["detail"]


def test_cart_is_private_between_users(client):
    signed_in(client, city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    first_cart = client.get("/api/cart").json()

    second = TestClient(client.app)
    signed_in(second, city="Bengaluru")
    second_cart = second.get("/api/cart").json()
    assert first_cart["items"] and second_cart["items"] == []

