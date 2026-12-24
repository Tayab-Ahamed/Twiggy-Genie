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

from api import router as api_router
from auth import as_utc, user_for_api_token
from db import Base, SessionLocal, engine

import models  # Register all tables before create_all.


class Verifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        with SessionLocal() as db:
            record = user_for_api_token(db, token)
            if record is None:
                return None
            return AccessToken(
                token=token,
                client_id="twiggy-genie",
                scopes=[record.purpose],
                subject=record.user_id,
                expires_at=int(as_utc(record.expires_at).timestamp()),
            )


public_url = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")
mcp = MCPServer(
    "twiggy",
    token_verifier=Verifier(),
    auth=AuthSettings(
        issuer_url=public_url,
        resource_server_url=f"{public_url}/mcp",
        validate_token_resource=False,
    ),
)


@mcp.tool()
def whoami() -> dict[str, str]:
    """Return the caller's user id."""
    user = get_access_token().subject
    return {"user": user or ""}


mcp_app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    async with mcp.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)
app.include_router(api_router)


@app.get("/health")
def health():
    return {"ok": True}


if web_dist.exists():
    app.mount("/assets", StaticFiles(directory=web_dist / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(web_dist / "index.html")


# Keep the MCP ASGI app at the root mount: its own route is `/mcp`.
app.mount("/", mcp_app)
