from fastapi.testclient import TestClient

from app import app


def test_health_and_mcp_spike():
    headers = {
        "Authorization": "Bearer good",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    with TestClient(app) as client:
        health = client.get("/health")
        listed = client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        called = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "whoami", "arguments": {}},
            },
        )
        unauthorized = client.post(
            "/mcp",
            headers={**headers, "Authorization": "Bearer bad"},
            json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
        )

    assert health.status_code == 200
    assert health.json() == {"ok": True}
    assert listed.status_code == 200
    assert listed.json()["result"]["tools"][0]["name"] == "whoami"
    assert called.status_code == 200
    assert called.json()["result"]["structuredContent"] == {"user": "u1"}
    assert unauthorized.status_code == 401

