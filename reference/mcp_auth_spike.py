import contextlib
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings

class Verifier(TokenVerifier):
    async def verify_token(self, token):
        # Temporary task 1 verifier. Task 3 replaces it with DB-backed tokens.
        if token != os.getenv("MCP_SPIKE_TOKEN", "good"):
            return None
        return AccessToken(token=token, client_id="u1", scopes=[], subject="u1")

mcp=MCPServer("twiggy", token_verifier=Verifier(),
    auth=AuthSettings(issuer_url="https://example.com", resource_server_url="https://example.com/mcp", validate_token_resource=False))

@mcp.tool()
def whoami() -> dict[str,str]:
    """Return the caller's user id."""
    return {"user": get_access_token().subject}

mcp_app=mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
@contextlib.asynccontextmanager
async def life(app):
    async with mcp.session_manager.run(): yield
app=FastAPI(lifespan=life)
@app.get("/health")
def h(): return {"ok":True}
web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"
if web_dist.exists():
    app.mount("/assets", StaticFiles(directory=web_dist / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(web_dist / "index.html")

# Keep the MCP ASGI app at the root mount: its own route is `/mcp`.
app.mount("/", mcp_app)
