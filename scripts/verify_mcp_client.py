"""Check the deployed MCP contract using the official SDK client."""

import argparse
import asyncio

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def main(origin):
    async with httpx.AsyncClient() as api:
        response = await api.post(f"{origin}/api/eval/token", json={
            "diet": "veg", "allergens": [], "city": "Pune", "budget": 500,
        })
        response.raise_for_status()
        token = response.json()["token"]
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
        transport = streamable_http_client(f"{origin}/mcp", http_client=http)
        async with Client(transport) as client:
            tools = (await client.list_tools()).tools
            assert len(tools) == 8
            assert all(tool.input_schema and tool.output_schema for tool in tools)
            print("PASS official MCP SDK initialized and listed eight input/output schemas", flush=True)
            menu = await client.call_tool("get_menu", {"restaurant_id": "R001"})
            assert not menu.is_error
            assert "description" not in menu.structured_content["restaurant"]
            print("PASS official SDK called get_menu(R001) with validated output", flush=True)
            added = await client.call_tool("add_to_cart", {"dish_id": "D0001"})
            assert not added.is_error
            preview = await client.call_tool("preview_order", {})
            assert preview.is_error
            print("PASS D0001 add for Pune user, followed by rejected cross-city preview", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    asyncio.run(main(parser.parse_args().origin.rstrip("/")))
