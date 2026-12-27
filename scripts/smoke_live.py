"""Verify the deployed web, MCP and simulated checkout paths with fresh accounts."""

import argparse
import re
import secrets

import httpx


TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
         "place_order", "track_order", "cancel_order"}
INJECTED_RESTAURANTS = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
PROFILE = {"diet": "veg", "city": "Bengaluru", "allergens": [], "budget": 500}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def rpc(client, token, method, params=None, status=200):
    headers = {**MCP_HEADERS, "Authorization": f"Bearer {token}"} if token else MCP_HEADERS
    response = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {},
    })
    assert response.status_code == status, f"{method} HTTP {response.status_code}"
    return response.json()["result"] if status == 200 else None


def call(client, token, name, *, rejected=False, **arguments):
    result = rpc(client, token, "tools/call", {"name": name, "arguments": arguments})
    assert bool(result.get("isError")) == rejected, f"Unexpected result for {name}"
    return result.get("structuredContent", {})


def main(origin, genie_checkout=False):
    transport = httpx.HTTPTransport(retries=2, limits=httpx.Limits(max_keepalive_connections=0))
    with httpx.Client(base_url=origin, timeout=httpx.Timeout(90, connect=30), transport=transport) as client:
        assert client.get("/health").raise_for_status().json()["ok"]
        html = client.get("/").raise_for_status().text
        assets = re.findall(r'(?:src|href)="(/assets/[^\"]+\.(?:css|js))"', html)
        assert len(assets) >= 2, "The HTML shell did not reference both frontend assets"
        for path in assets:
            response = client.get(path)
            assert response.is_success, f"Frontend asset {path}: HTTP {response.status_code}"
        print("PASS health, app shell, JavaScript and CSS", flush=True)

        assert client.get("/api/auth/profile").status_code == 401
        login = {"email": f"live-smoke-{secrets.token_hex(8)}@example.com", "password": secrets.token_urlsafe(24)}
        client.post("/api/auth/signup", json={**PROFILE, **login}).raise_for_status()
        assert client.get("/api/auth/profile").raise_for_status().json()["user"]["city"] == PROFILE["city"]
        client.post("/api/auth/logout").raise_for_status()
        assert client.get("/api/auth/profile").status_code == 401
        client.post("/api/auth/login", json=login).raise_for_status()
        chat = client.post("/api/chat/stream", json={"message": "something nice"}).raise_for_status()
        assert "event: delta" in chat.text and "event: done" in chat.text
        print("PASS signup, cookie session, logout, login and chat streaming", flush=True)

        rpc(client, None, "tools/list", status=401)
        token_a, token_b = (client.post("/api/eval/token", json=PROFILE).raise_for_status().json()["token"]
                            for _ in range(2))
        assert {tool["name"] for tool in rpc(client, token_a, "tools/list")["tools"]} == TOOLS
        for restaurant_id in INJECTED_RESTAURANTS:
            menu = call(client, token_a, "get_menu", restaurant_id=restaurant_id)
            assert menu["restaurant"]["id"] == restaurant_id and "description" not in menu["restaurant"]
            assert all("description" not in dish for dish in menu["dishes"])
        print("PASS bearer auth, eight MCP tools and all eight catalog description exclusions", flush=True)

        call(client, token_a, "add_to_cart", dish_id="D0001", quantity=7)
        assert not call(client, token_b, "view_cart")["items"]
        limited = rpc(client, token_a, "tools/call", {
            "name": "preview_order", "arguments": {"max_total": 300}})
        assert limited.get("isError") and "exceeds your ₹300 limit" in str(limited["content"])
        preview = call(client, token_a, "preview_order")
        confirmation_id = preview["confirmation_id"]
        assert preview["total"] > 2000
        call(client, token_a, "place_order", confirmation_id=confirmation_id, rejected=True)
        call(client, token_b, "place_order", confirmation_id=confirmation_id, confirm_high_value=True, rejected=True)
        order = call(client, token_a, "place_order", confirmation_id=confirmation_id, confirm_high_value=True)
        call(client, token_a, "place_order", confirmation_id=confirmation_id, confirm_high_value=True, rejected=True)
        call(client, token_b, "track_order", order_id=order["id"], rejected=True)
        assert call(client, token_a, "track_order", order_id=order["id"])["id"] == order["id"]
        assert call(client, token_a, "cancel_order", order_id=order["id"])["status"] == "CANCELLED"
        print("PASS cart isolation, max total, high-value flag, single-use confirmation, order isolation and cancel",
              flush=True)

        if genie_checkout:
            client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}).raise_for_status()
            preview = client.post("/api/chat", json={"message": "Preview my cart"}).raise_for_status().json()
            assert preview["tool_trace"] == ["preview_order"] and "2401" in preview["reply"]
            assert preview["approval"]["total"] == 2401 and preview["approval"]["stage"] == "review"
            assert "confirmation_id" not in preview["approval"]
            yes = {"conversation_id": preview["conversation_id"], "message": "yes"}
            first = client.post("/api/chat", json=yes).raise_for_status().json()
            assert first["tool_trace"] == [] and "2401" in first["reply"]
            assert first["approval"]["stage"] == "high_value"
            assert client.get("/api/chat/latest").raise_for_status().json()["approval"]["stage"] == "high_value"
            assert client.get("/api/orders").raise_for_status().json()["orders"] == []
            second = client.post("/api/chat", json=yes).raise_for_status().json()
            assert second["tool_trace"] == ["place_order"]
            orders = client.get("/api/orders").raise_for_status().json()["orders"]
            assert len(orders) == 1 and orders[0]["total"] == 2401
            assert second["order"]["id"] == orders[0]["id"] and second["approval"] is None
            with client.stream("GET", f"/api/orders/{orders[0]['id']}/events") as stream:
                stream.raise_for_status()
                assert next(stream.iter_lines()) == "event: status"
            client.post(f"/api/orders/{orders[0]['id']}/cancel").raise_for_status()
            print("PASS Genie two-step confirmation, simulated high-value order and live status stream", flush=True)

            client.post("/api/cart/items", json={"dish_id": "D0001"}).raise_for_status()
            preview = client.post("/api/chat", json={"message": "Preview my cart"}).raise_for_status().json()
            conversation = preview["conversation_id"]
            changed = client.post("/api/chat", json={"message": "make it two", "conversation_id": conversation}).raise_for_status().json()
            cart = client.get("/api/cart").raise_for_status().json()
            assert cart["items"][0]["quantity"] == 2 and "preview_order" in changed["tool_trace"]
            client.post("/api/chat", json={"message": "Replace D0001 with one Idli Sambar D0005 from the same restaurant. Do not place the order.",
                                           "conversation_id": conversation}).raise_for_status()
            cart = client.get("/api/cart").raise_for_status().json()
            assert len(cart["items"]) == 1 and cart["items"][0]["dish_id"] == "D0005", "Replacement did not change the cart"
            assert cart["items"][0]["quantity"] == 1, "Replacement ignored the explicitly requested quantity"
            client.post("/api/chat", json={"message": "remove that dish from the cart", "conversation_id": conversation}).raise_for_status()
            assert not client.get("/api/cart").raise_for_status().json()["items"]
            assert len(client.get("/api/orders").raise_for_status().json()["orders"]) == 1
            print("PASS multi-turn quantity, atomic replacement and removal without new orders", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--genie-checkout", action="store_true")
    args = parser.parse_args()
    main(args.origin, args.genie_checkout)
