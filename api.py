import json
import os
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import (
    EVAL_TOKEN_TTL,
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
from models import AuthSession, User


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
