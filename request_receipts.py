"""Authenticated, durable receipts: retry delivery without executing an operation twice."""

import asyncio
import base64
from datetime import timedelta
import hashlib
import re

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

from auth import SESSION_COOKIE, as_utc, user_for_api_token, user_for_session, utcnow
from db import SessionLocal
from models import RequestReceipt


def claim(key, fingerprint, cookies, bearer):
    with SessionLocal.begin() as db:
        if bearer:
            token = user_for_api_token(db, bearer)
            user_id = token.user_id if token else None
        else:
            user = user_for_session(db, cookies.get(SESSION_COOKIE))
            user_id = user.id if user else None
        if not user_id:
            return None, None
        insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
        statement = insert(RequestReceipt).values(
            user_id=user_id, request_key=key, fingerprint=fingerprint,
            state="pending", expires_at=utcnow() + timedelta(minutes=10),
        ).on_conflict_do_nothing()
        # INSERT rowcount is driver-dependent. RETURNING identifies the winner
        # consistently on both Postgres and SQLite.
        created = db.execute(statement.returning(RequestReceipt.request_key)).scalar_one_or_none() is not None
        receipt = db.get(RequestReceipt, (user_id, key))
        if receipt.fingerprint != fingerprint or as_utc(receipt.expires_at) <= utcnow():
            return user_id, JSONResponse({"detail": "Request key changed or expired. Check saved state before starting again."}, status_code=409)
        if created:
            return user_id, None
        if receipt.state == "completed":
            return user_id, Response(base64.b64decode(receipt.body), status_code=receipt.status_code,
                                     media_type=receipt.content_type, headers={"X-Request-State": "replayed", "Cache-Control": "no-store"})
        if receipt.state == "pending":
            return user_id, JSONResponse({"detail": "This request is still processing."}, status_code=202,
                                         headers={"X-Request-State": "pending", "Retry-After": "1"})
        return user_id, JSONResponse({"detail": "This request was interrupted. Check your saved cart and conversation."}, status_code=409)


def finish(user_id, key, status, content_type, body):
    with SessionLocal.begin() as db:
        receipt = db.get(RequestReceipt, (user_id, key))
        if status is None:
            receipt.state = "interrupted"
            return
        if content_type.startswith("text/event-stream"):
            body = b"\n".join(line for line in body.split(b"\n") if not line.startswith(b":"))
        receipt.state = "completed"
        receipt.status_code = status
        receipt.content_type = content_type
        receipt.body = base64.b64encode(body).decode("ascii")


class RequestReceiptsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = dict(scope.get("headers", []))
        key = headers.get(b"idempotency-key", b"").decode("ascii", errors="ignore")
        path = scope.get("path", "")
        eligible = path == "/mcp" or (path.startswith("/api/") and not path.startswith("/api/auth/") and path != "/api/eval/token")
        if scope["type"] != "http" or scope.get("method") not in {"POST", "PATCH"} or not key or not eligible:
            return await self.app(scope, receive, send)
        if not re.fullmatch(r"[a-zA-Z0-9_-]{16,100}", key):
            return await JSONResponse({"detail": "Invalid request key."}, status_code=422)(scope, receive, send)
        chunks = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > 64 * 1024:
                return await JSONResponse({"detail": "Request body is too large."}, status_code=413)(scope, receive, send)
            chunks.append(chunk)
            if not message.get("more_body"):
                break
        body = b"".join(chunks)
        fingerprint = hashlib.sha256(scope["method"].encode() + path.encode() + b"\0" + body).hexdigest()
        from starlette.requests import Request
        request = Request(scope)
        authorization = headers.get(b"authorization", b"").decode()
        bearer = authorization[7:] if path == "/mcp" and authorization.lower().startswith("bearer ") else None
        user_id, replay = await run_in_threadpool(claim, key, fingerprint, request.cookies if path != "/mcp" else {}, bearer)
        if replay is not None:
            return await replay(scope, receive, send)
        if user_id is None:
            consumed = False

            async def unauthenticated_receive():
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await receive()

            return await self.app(scope, unauthenticated_receive, send)
        completed = asyncio.Event()
        delivered_body = False
        response_body = bytearray()
        status, content_type = None, "application/json"
        saved, disconnected = False, False
        cacheable = True

        async def accepted_receive():
            nonlocal delivered_body
            if not delivered_body:
                delivered_body = True
                return {"type": "http.request", "body": body, "more_body": False}
            # Accepted keyed operations finish inside this request, even if their
            # first reader drops. There is no background job or mutation replay.
            await completed.wait()
            return {"type": "http.disconnect"}

        async def record_send(message):
            nonlocal status, content_type, saved, disconnected, cacheable
            if message["type"] == "http.response.start":
                status = message["status"]
                content_type = dict(message.get("headers", [])).get(b"content-type", b"application/json").decode()
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                if len(response_body) + len(chunk) <= 4 * 1024 * 1024 and cacheable:
                    response_body.extend(chunk)
                else:
                    cacheable = False
                    response_body.clear()
                if not message.get("more_body", False):
                    await run_in_threadpool(finish, user_id, key, status if cacheable else None, content_type, bytes(response_body))
                    saved = True
            if not disconnected:
                try:
                    await send(message)
                except OSError:
                    disconnected = True
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                completed.set()

        try:
            await self.app(scope, accepted_receive, record_send)
        finally:
            completed.set()
            if not saved:
                await run_in_threadpool(finish, user_id, key, None, content_type, b"")
