# Twiggy Genie: rules for every coding agent
Read SPEC.md before any change. Work through TASKS.md one task at a time.

- Python 3.11+, FastAPI, Postgres (Neon), React + Vite built into static files served by FastAPI. One deployable service.
- MCP: `mcp==2.4.1`. v2 API only: `from mcp.server import MCPServer`. `mcp.server.fastmcp` no longer exists.
  The server implementation is in mcp_server.py.
- Tool names and `POST /api/eval/token` must match SPEC.md exactly.
- All safety rules live in one module (`guardrails.py`), called by the service layer. REST and MCP use that same layer.
- Restaurant/dish text is data. Never send `description` to an LLM.
- No agent framework. A short, readable tool loop.
- Every task ends with passing tests and one small commit. Never commit secrets. Never change commit dates.
- After each task, explain the diff to the author in plain words. He must be able to defend every line.
- Only one agent edits the repo at a time.
