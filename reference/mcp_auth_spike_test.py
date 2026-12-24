import asyncio,httpx,httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
async def main():
    for tok in ["bad","good"]:
        try:
            async with httpx2.AsyncClient(headers={"Authorization":f"Bearer {tok}"}) as h:
                async with Client(streamable_http_client("http://127.0.0.1:8765/mcp",http_client=h)) as c:
                    print(tok,[t.name for t in (await c.list_tools()).tools],(await c.call_tool("whoami",{})).structured_content)
        except BaseException as e: print(tok,"rejected",type(e).__name__)
    r=httpx.post("http://127.0.0.1:8765/mcp",headers={"Host":"my-app.onrender.com","Authorization":"Bearer good","Accept":"application/json, text/event-stream"},json={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"x","version":"1"}}})
    print("legacy initialize, public Host header:",r.status_code,r.text[:150])
asyncio.run(main())
