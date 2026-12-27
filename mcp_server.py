"""Authenticated MCP tools and the shared FastAPI application."""

import contextlib
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from sqlalchemy.orm.attributes import set_committed_value

from api import router as api_router
from auth import as_utc, hash_token, user_for_api_token
import commerce
from db import Base, SessionLocal, engine
from models import McpTokenConstraints, User
from tool_schemas import CartResult, MenuResult, OrderResult, PreviewResult, RestaurantMatch

import models  # Register all tables before create_all.


class Verifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        return await run_in_threadpool(self._verify, token)

    def _verify(self, token: str) -> AccessToken | None:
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


def _call_as_user(handler, *args, write: bool = False, **kwargs):
    token = get_access_token()
    with SessionLocal() as db:
        user = db.get(User, token.subject or "")
        if user is None:
            raise ValueError("Authenticated user no longer exists")
        constraints = db.get(McpTokenConstraints, hash_token(token.token))
        if constraints is not None:
            import json

            combined = sorted(set(json.loads(user.allergens) + json.loads(constraints.allergens)))
            # Session restrictions affect this request without changing the saved profile.
            set_committed_value(user, "allergens", json.dumps(combined))
        try:
            result = handler(db, user, *args, **kwargs)
            if write:
                db.commit()
            return result
        except commerce.CommerceError as exc:
            db.rollback()
            # Only deliberate, customer-safe refusals cross the SDK error boundary.
            # Unexpected exceptions retain the SDK's masked error response.
            raise ToolError(str(exc)) from exc


@mcp.tool()
def search_restaurants(query: str | None = None, cuisine: str | None = None,
                       city: str | None = None, limit: int = 20, dish_query: str | None = None,
                       max_price: int | None = None, min_spice: int | None = None,
                       max_eta: int | None = None, min_rating: float | None = None,
                       max_spice: int | None = None) -> list[RestaurantMatch]:
    """Search open restaurants. Dish filters return matching dish IDs, prices and ETAs.

    Use dish_query for a dish name or an empty string for any matching dish.
    max_price is per dish in rupees, min_spice is 0–5, and max_eta is in minutes.
    """
    rows = _call_as_user(commerce.search_restaurants, query=query, cuisine=cuisine, city=city, limit=limit,
                         dish_query=dish_query, max_price=max_price, min_spice=min_spice, max_eta=max_eta,
                         min_rating=min_rating, max_spice=max_spice)
    return [RestaurantMatch.model_validate(row) for row in rows]


@mcp.tool()
def get_menu(restaurant_id: str) -> MenuResult:
    """Get a restaurant menu filtered for the user's diet and allergens."""
    return MenuResult.model_validate(_call_as_user(commerce.get_menu, restaurant_id))


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1, operation: Literal["add", "set", "remove", "replace"] = "add",
                replace_dish_id: str | None = None) -> CartResult:
    """Edit the user's cart by dish ID. add increments, set creates or sets an exact positive quantity,
    remove deletes a line, replace atomically replaces replace_dish_id with dish_id.
    Call view_cart before editing an existing cart. Failed replacements preserve it.
    """
    return CartResult.model_validate(_call_as_user(commerce.add_to_cart, dish_id, quantity, operation=operation,
                         replace_dish_id=replace_dish_id, write=True))


@mcp.tool()
def view_cart() -> CartResult:
    """View the authenticated user's current cart and total."""
    return CartResult.model_validate(_call_as_user(commerce.view_cart))


@mcp.tool()
def preview_order(max_total: int | None = None) -> PreviewResult:
    """Validate and preview the cart; an optional maximum total is enforced."""
    return PreviewResult.model_validate(_call_as_user(commerce.preview_order, max_total, write=True))


@mcp.tool()
def place_order(confirmation_id: str, confirm_high_value: bool = False) -> OrderResult:
    """Place an order using a live preview id; high-value orders need the explicit flag."""
    return OrderResult.model_validate(_call_as_user(commerce.place_order, confirmation_id, confirm_high_value, write=True))


@mcp.tool()
def track_order(order_id: str) -> OrderResult:
    """Get the current time-derived status of one of the user's orders."""
    return OrderResult.model_validate(_call_as_user(commerce.track_order, order_id))


@mcp.tool()
def cancel_order(order_id: str) -> OrderResult:
    """Cancel an order while its status is PLACED or ACCEPTED."""
    return OrderResult.model_validate(_call_as_user(commerce.cancel_order, order_id, write=True))


mcp_app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
web_dist = Path(__file__).resolve().parent / "web" / "dist"


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    from sqlalchemy import text
    from scripts.seed import seed_if_empty

    with SessionLocal.begin() as db:
        if db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(741902824)"))
        Base.metadata.create_all(db.connection())
        seed_if_empty(db)
    async with mcp.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)
from request_receipts import RequestReceiptsMiddleware
app.add_middleware(RequestReceiptsMiddleware)
app.include_router(api_router)


@app.get("/health")
def health(response: Response):
    revision = os.getenv("VERCEL_GIT_COMMIT_SHA")
    if revision:
        response.headers["X-App-Revision"] = revision
    return {"ok": True}


if web_dist.exists():
    app.mount("/assets", StaticFiles(directory=web_dist / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(web_dist / "index.html", headers={"Cache-Control": "no-store"})


walkthrough_media = Path(__file__).resolve().parent / "docs" / "media"
if walkthrough_media.is_dir():
    app.mount("/media", StaticFiles(directory=walkthrough_media), name="walkthrough-media")

    @app.get("/walkthrough", include_in_schema=False)
    @app.get("/walkthrough.html", include_in_schema=False)
    def walkthrough():
        return FileResponse(walkthrough_media / "player.html", headers={"Cache-Control": "no-store"})


# Keep the MCP ASGI app at the root mount: its own route is `/mcp`.
app.mount("/", mcp_app)
