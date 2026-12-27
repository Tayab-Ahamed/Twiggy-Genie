import json
import os
import uuid
import asyncio
import contextlib
import re
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import select

from auth import (
    EVAL_TOKEN_TTL,
    as_utc,
    SESSION_COOKIE,
    create_user,
    find_user_by_email,
    hash_token,
    issue_api_token,
    issue_session,
    public_profile,
    user_for_session,
    validate_profile,
    verify_password,
)
from db import SessionLocal
from models import AuthSession, Cart, Confirmation, Conversation, Order, User
import commerce
import genie
from chat_execution import execute_chat


router = APIRouter(prefix="/api")
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class ProfileFields(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=32)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=0, le=1_000_000)
    address: str | None = Field(default=None, max_length=500)


class SignupRequest(ProfileFields):
    email: str
    password: str = Field(min_length=8, max_length=256)


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=256)


class ProfileUpdate(BaseModel):
    diet: Diet | None = None
    allergens: list[str] | None = Field(default=None, max_length=32)
    city: str | None = None
    budget: int | None = Field(default=None, ge=0, le=1_000_000)
    address: str | None = Field(default=None, min_length=1, max_length=500)


def set_session_cookie(response: Response, token: str, request: Request) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=7 * 24 * 60 * 60,
        httponly=True,
        secure=request.url.scheme == "https" or os.getenv("APP_ENV") == "production",
        samesite="strict",
        path="/",
    )


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = user_for_session(db, request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def _commerce_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


class AddCartItem(BaseModel):
    dish_id: str = Field(min_length=5, max_length=8)
    quantity: int = Field(default=1, ge=1, le=20)


class CartQuantity(BaseModel):
    quantity: int = Field(ge=0, le=20)


class PreviewRequest(BaseModel):
    max_total: int | None = Field(default=None, ge=0)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=20)
    confirm_high_value: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=36)


@router.get("/restaurants")
def restaurants(query: str | None = None, cuisine: str | None = None, city: str | None = None,
                limit: int = Query(20, ge=1, le=50), dish_query: str | None = None,
                max_price: int | None = Query(None, ge=0), min_rating: float | None = Query(None, ge=0, le=5),
                min_spice: int | None = Query(None, ge=0, le=5), max_spice: int | None = Query(None, ge=0, le=5),
                max_eta: int | None = Query(None, ge=0),
                db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"restaurants": commerce.search_restaurants(db, user, query=query, cuisine=cuisine, city=city,
            limit=limit, dish_query=dish_query, max_price=max_price, min_rating=min_rating,
            min_spice=min_spice, max_spice=max_spice, max_eta=max_eta)}


def conversation_view(db: Session, user: User, conversation: Conversation | None) -> dict:
    if conversation is None:
        return {"conversation_id": None, "messages": [], "approval": None}
    messages = [{"role": row["role"], "text": row["content"]} for row in json.loads(conversation.messages)
                if row.get("role") in {"user", "assistant"} and isinstance(row.get("content"), str)]
    for message in messages:
        # This exact sentence is produced by Genie's code-enforced placement branch.
        receipt = re.fullmatch(r"Order placed\. Status: [A-Z_]+\. Order id: ([a-f0-9-]{36})\.", message["text"])
        if message["role"] == "assistant" and receipt:
            order = db.get(Order, receipt[1])
            if order is not None and order.user_id == user.id:
                message["order"] = commerce.order_view(db, user, order)
    approval = None
    if conversation.pending_confirmation:
        confirmation = db.get(Confirmation, hash_token(conversation.pending_confirmation))
        cart = db.get(Cart, user.id)
        # Presentation state only. place_order still performs the authoritative, atomic checks.
        if (confirmation and cart and confirmation.user_id == user.id and confirmation.used_at is None
                and as_utc(confirmation.expires_at) > commerce.now_utc()
                and confirmation.cart_version == cart.version and confirmation.address == user.address):
            details = commerce.view_cart(db, user)
            if details["total"] == confirmation.total:
                approval = {"stage": "high_value" if conversation.high_value_stage else "review",
                            "total": confirmation.total, "items": details["items"], "address": confirmation.address,
                            "restaurant": details["restaurant"], "eta_minutes": details["eta_minutes"],
                            "budget_warning": details["budget_warning"],
                            "expires_at": as_utc(confirmation.expires_at).isoformat()}
    return {"conversation_id": conversation.id, "messages": messages, "approval": approval}


@router.get("/chat/latest")
def latest_chat(db: Session = Depends(get_db), user: User = Depends(current_user)):
    conversation = db.scalar(select(Conversation).where(Conversation.user_id == user.id)
                             .order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(1))
    return conversation_view(db, user, conversation)


@router.post("/chat/new")
def new_chat(db: Session = Depends(get_db), user: User = Depends(current_user)):
    conversation = Conversation(id=str(uuid.uuid4()), user_id=user.id)
    db.add(conversation)
    db.commit()
    return conversation_view(db, user, conversation)


@router.post("/chat")
async def chat(body: ChatRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user_id = user.id
    await run_in_threadpool(db.close)
    try:
        return await execute_chat(user_id, body.message, body.conversation_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=503, detail="The request took too long. Check your saved cart before trying again.") from exc


def tool_event_view(update: dict) -> dict:
    event = {"tool": update["tool"], "state": update["state"]}
    if update["tool"] == "search_restaurants" and update["state"] == "completed":
        result = update.get("result", {})
        restaurants = result.get("result", []) if isinstance(result, dict) else []
        event["choices"] = [{"restaurant_id": restaurant["id"], "restaurant": restaurant["name"],
                             "dish_id": dish["id"], "name": dish["name"], "price": dish["price"],
                             "eta_minutes": dish["eta_minutes"], "spice_level": dish["spice_level"]}
                            for restaurant in restaurants for dish in restaurant.get("matching_dishes") or []][:3]
    return event


def sse_frame(event: str, data: dict) -> str:
    frame = f"event: {event}\ndata: {json.dumps(data)}\n\n"
    # Legal SSE comments force tiny updates through buffering intermediaries.
    return frame + ": " + " " * max(0, 2048 - len(frame.encode("utf-8"))) + "\n\n"


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user_id = user.id
    await run_in_threadpool(db.close)
    reference = uuid.uuid4().hex[:12]
    log = logging.getLogger(__name__)
    async def events():
        log.info("Chat stream %s started", reference)
        queue = asyncio.Queue()
        task = asyncio.create_task(execute_chat(user_id, body.message, body.conversation_id, on_event=queue.put_nowait))
        try:
            while not task.done() or not queue.empty():
                try:
                    update = await asyncio.wait_for(queue.get(), timeout=0.5)
                    yield sse_frame("tool", tool_event_view(update))
                except asyncio.TimeoutError:
                    yield ": waiting " + " " * 2048 + "\n\n"
            result = await task
            log.info("Chat stream %s worker completed", reference)
            approval = result["approval"]
            order = result["order"]
            yield sse_frame("meta", {"conversation_id": result["conversation_id"]})
            for word in result["reply"].split(" "):
                yield sse_frame("delta", {"text": word + " "})
                await asyncio.sleep(0.015)
            yield sse_frame("done", {"tool_trace": result["tool_trace"], "usage": result.get("usage", {}), "approval": approval, "order": order})
            log.info("Chat stream %s completion sent", reference)
        except Exception as exc:
            logging.getLogger(__name__).warning("Chat stream failed: %s", type(exc).__name__)
            message = str(exc) if isinstance(exc, (commerce.CommerceError, RuntimeError)) else "The request was interrupted. Check your saved conversation and cart before trying again."
            yield sse_frame("error", {"message": message})
        finally:
            log.info("Chat stream %s closed; worker_done=%s", reference, task.done())
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-store, no-transform", "X-Accel-Buffering": "no", "X-Chat-Reference": reference})


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _commerce_call(commerce.get_menu, db, user, restaurant_id)


@router.get("/cart")
def cart(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return commerce.view_cart(db, user)


@router.post("/cart/items")
def add_cart_item(body: AddCartItem, db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = _commerce_call(commerce.add_to_cart, db, user, body.dish_id, body.quantity)
    db.commit()
    return result


@router.patch("/cart/items/{dish_id}")
def update_cart_item(dish_id: str, body: CartQuantity, db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = _commerce_call(commerce.set_cart_quantity, db, user, dish_id, body.quantity)
    db.commit()
    return result


@router.post("/orders/preview")
def order_preview(body: PreviewRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = _commerce_call(commerce.preview_order, db, user, body.max_total)
    db.commit()
    return result


@router.post("/orders")
def create_order(body: PlaceOrderRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = _commerce_call(commerce.place_order, db, user, body.confirmation_id, body.confirm_high_value)
    db.commit()
    return result


@router.get("/orders")
def orders(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"orders": commerce.list_orders(db, user)}


@router.get("/orders/{order_id}")
def order_status(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _commerce_call(commerce.track_order, db, user, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = _commerce_call(commerce.cancel_order, db, user, order_id)
    db.commit()
    return result


def _order_event_state(user_id: str, order_id: str):
    with SessionLocal() as db:
        return _commerce_call(commerce.track_order, db, db.get(User, user_id), order_id)


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user_id = user.id
    await run_in_threadpool(db.close)
    await run_in_threadpool(_order_event_state, user_id, order_id)
    async def events():
        previous = None
        for _ in range(15):
            if await request.is_disconnected():
                break
            try:
                state = await run_in_threadpool(_order_event_state, user_id, order_id)
            except HTTPException:
                break
            if state["status"] != previous:
                previous = state["status"]
                yield f"event: status\ndata: {json.dumps(state)}\n\n"
            if previous in {"DELIVERED", "CANCELLED"}:
                break
            await asyncio.sleep(1)
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/auth/signup", status_code=201)
def signup(body: SignupRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        user = create_user(db, email=body.email, password=body.password, **body.model_dump(exclude={"email", "password"}))
        token = issue_session(db, user)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered") from exc
    set_session_cookie(response, token, request)
    return {"user": public_profile(user)}


@router.post("/auth/login")
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        user = find_user_by_email(db, body.email)
    except ValueError:
        user = None
    if user is None or not verify_password(user, body.password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = issue_session(db, user)
    db.commit()
    set_session_cookie(response, token, request)
    return {"user": public_profile(user)}


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        row = db.get(AuthSession, hash_token(token))
        if row is not None:
            db.delete(row)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")
    return {"ok": True}


@router.get("/auth/profile")
def get_profile(user: User = Depends(current_user)):
    return {"user": public_profile(user)}


@router.patch("/auth/profile")
def update_profile(body: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    values = body.model_dump(exclude_unset=True)
    next_values = {
        "diet": values.get("diet", user.diet),
        "allergens": values.get("allergens", json.loads(user.allergens)),
        "city": values.get("city", user.city),
        "budget": values.get("budget", user.budget),
    }
    try:
        validate_profile(**next_values)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    user.diet = next_values["diet"]
    user.allergens = json.dumps(sorted(set(item.strip().lower() for item in next_values["allergens"])))
    user.city = next_values["city"]
    user.budget = next_values["budget"]
    if "address" in values:
        address = values["address"]
        if address is None or not address.strip():
            raise HTTPException(status_code=422, detail="address must not be blank")
        user.address = address.strip()
    commerce.invalidate_cart_preview(db, user)
    db.commit()
    db.refresh(user)
    return {"user": public_profile(user)}


@router.post("/eval/token")
def eval_token(body: ProfileFields, db: Session = Depends(get_db)):
    user_id = uuid.uuid4().hex
    try:
        user = create_user(
            db,
            email=f"eval-{user_id}@twiggy.local",
            password=None,
            **body.model_dump(),
        )
        token = issue_api_token(db, user, "eval", EVAL_TOKEN_TTL)
        db.commit()
        return {"token": token}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
