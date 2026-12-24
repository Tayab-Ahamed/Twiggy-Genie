import hashlib
import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import ApiToken, AuthSession, User


SESSION_COOKIE = "twiggy_session"
SESSION_TTL = timedelta(days=7)
EVAL_TOKEN_TTL = timedelta(days=30)
MCP_TOKEN_TTL = timedelta(minutes=10)
PASSWORDS = PasswordHasher()
DIETS = {"veg", "jain", "eggetarian", "nonveg"}
CITIES = {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("Enter a valid email address")
    return value


def validate_profile(diet: str, allergens: list[str], city: str, budget: int) -> None:
    if diet not in DIETS:
        raise ValueError("diet must be veg, jain, eggetarian, or nonveg")
    if city not in CITIES:
        raise ValueError("city must be one of the supported delivery cities")
    if budget < 0 or budget > 1_000_000:
        raise ValueError("budget must be between 0 and 1000000 rupees")
    if len(allergens) > 32 or any(not isinstance(item, str) or len(item) > 80 for item in allergens):
        raise ValueError("allergens must be a list of short names")


def public_profile(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "diet": user.diet,
        "allergens": json.loads(user.allergens),
        "city": user.city,
        "budget": user.budget,
        "address": user.address,
    }


def create_user(
    db: Session,
    *,
    email: str,
    password: str | None,
    diet: str,
    allergens: list[str],
    city: str,
    budget: int,
    address: str | None = None,
) -> User:
    validate_profile(diet, allergens, city, budget)
    if password is not None and len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    user = User(
        id=str(uuid.uuid4()),
        email=normalize_email(email),
        password_hash=PASSWORDS.hash(password) if password is not None else None,
        diet=diet,
        allergens=json.dumps(sorted(set(value.strip().lower() for value in allergens))),
        city=city,
        budget=budget,
        address=(address or f"{city} city centre").strip(),
    )
    if not user.address or len(user.address) > 500:
        raise ValueError("address must be between 1 and 500 characters")
    db.add(user)
    db.flush()
    return user


def issue_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=hash_token(token), user_id=user.id, expires_at=utcnow() + SESSION_TTL))
    db.flush()
    return token


def issue_api_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    db.add(ApiToken(token_hash=hash_token(token), user_id=user.id, purpose=purpose, expires_at=utcnow() + ttl))
    db.flush()
    return token


def issue_short_lived_mcp_token(db: Session, user: User) -> str:
    """Issue a raw token for server-side Genie-to-MCP calls; never include it in model context."""
    return issue_api_token(db, user, "mcp", MCP_TOKEN_TTL)


def user_for_session(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    now = utcnow()
    row = db.get(AuthSession, hash_token(raw_token))
    if row is None or as_utc(row.expires_at) <= now:
        return None
    return db.get(User, row.user_id)


def user_for_api_token(db: Session, raw_token: str) -> ApiToken | None:
    token = db.get(ApiToken, hash_token(raw_token))
    if token is None or token.revoked_at is not None or as_utc(token.expires_at) <= utcnow():
        return None
    return token


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def verify_password(user: User, password: str) -> bool:
    if not user.password_hash:
        return False
    try:
        return PASSWORDS.verify(user.password_hash, password)
    except Exception:
        return False


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))

