import pytest
from pydantic import ValidationError

from tool_schemas import MenuResult


def test_menu_contract_rejects_accidental_description_disclosure():
    restaurant = {"id": "R001", "name": "A kitchen", "city": "Bengaluru", "cuisine": "South Indian", "is_open": True}
    with pytest.raises(ValidationError):
        MenuResult.model_validate({"restaurant": {**restaurant, "description": "untrusted text"}, "dishes": []})


def test_live_tool_discovery_declares_response_fields(client):
    token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
    response = client.post("/mcp", headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
                           json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    schemas = {tool["name"]: tool["outputSchema"] for tool in response.json()["result"]["tools"]}
    assert {"confirmation_id", "total", "high_value_confirmation_required"} <= schemas["preview_order"]["properties"].keys()
    assert {"status", "items", "address"} <= schemas["place_order"]["properties"].keys()
    assert schemas["get_menu"]["additionalProperties"] is False
