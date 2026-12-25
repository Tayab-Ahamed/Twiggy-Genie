"""Check the deployed MCP contract using the official SDK client."""

import argparse
import asyncio
import shutil
import subprocess

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def main(origin, inspector=False):
    async with httpx.AsyncClient() as api:
        response = await api.post(f"{origin}/api/eval/token", json={
            "diet": "veg", "allergens": [], "city": "Pune", "budget": 500,
        })
        response.raise_for_status()
        token = response.json()["token"]
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30,
                                  limits=httpx2.Limits(max_keepalive_connections=0)) as http:
        transport = streamable_http_client(f"{origin}/mcp", http_client=http)
        async with Client(transport) as client:
            tools = (await client.list_tools()).tools
            assert len(tools) == 8
            assert all(tool.input_schema and tool.output_schema for tool in tools)
            schemas = {tool.name: tool.output_schema for tool in tools}
            assert "confirmation_id" in schemas["preview_order"]["properties"]
            assert "status" in schemas["track_order"]["properties"]
            assert schemas["get_menu"]["additionalProperties"] is False
            print("PASS official MCP SDK initialized and listed eight input/output schemas", flush=True)
            search = await client.call_tool("search_restaurants", {"dish_query": "", "max_price": 300, "limit": 5})
            assert not search.is_error and search.structured_content
            print("PASS official SDK validated nested search response fields", flush=True)
            menu = await client.call_tool("get_menu", {"restaurant_id": "R001"})
            assert not menu.is_error
            assert "description" not in menu.structured_content["restaurant"]
            print("PASS official SDK called get_menu(R001) with validated output", flush=True)
            added = await client.call_tool("add_to_cart", {"dish_id": "D0001"})
            assert not added.is_error
            preview = await client.call_tool("preview_order", {})
            assert preview.is_error
            print("PASS D0001 add for Pune user, followed by rejected cross-city preview", flush=True)
    if inspector:
        executable = shutil.which("npx.cmd") or shutil.which("npx")
        if not executable:
            raise SystemExit("Install Node.js to run MCP Inspector.")
        common = [executable, "--yes", "@modelcontextprotocol/inspector@v1-latest", "--cli", f"{origin}/mcp",
                  "--transport", "http", "--header", f"Authorization: Bearer {token}"]
        for arguments in (["--method", "tools/list"],
                          ["--method", "tools/call", "--tool-name", "get_menu", "--tool-arg", "restaurant_id=R001"]):
            result = subprocess.run(common + arguments, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
            if result.returncode:
                raise SystemExit(f"MCP Inspector exited {result.returncode}; credentials and raw output suppressed.")
            expected = "search_restaurants" if arguments[1] == "tools/list" else "R001"
            assert expected in result.stdout
        print("PASS MCP Inspector CLI listed tools and called get_menu on the live URL", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--inspector", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.origin.rstrip("/"), args.inspector))
