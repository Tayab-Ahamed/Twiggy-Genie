"""Commerce operations shared by the REST API and MCP tools."""

from __future__ import annotations

import json
import math
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from auth import as_utc, hash_token
from guardrails import (
    budget_warning,
    cart_restaurant_allows,
    check_allergens,
    city_delivery_check,
    diet_allows,
    high_value_confirmation_required,
    hours_allow,
    max_total_allows,
    restaurant_is_orderable,
)
from models import Cart, CartItem, Confirmation, Dish, Order, OrderItem, Restaurant, User


class CommerceError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _dish_allowed(user: User, dish: Dish) -> tuple[bool, str | None]:
    if not diet_allows(user.diet, dish.veg_type, dish.jain_friendly):
        return False, f"{dish.name} does not meet your {user.diet} diet."
    check = check_allergens(json.loads(user.allergens), json.loads(dish.allergens), dish.name)
    return check.allowed, check.message


def _restaurant_available(restaurant: Restaurant) -> None:
    if not restaurant_is_orderable(restaurant.is_open):
        raise CommerceError("This restaurant is currently closed.")
    if not hours_allow(restaurant.open_hours, now_utc()):
        raise CommerceError("This restaurant is outside its opening hours.")


def search_restaurants(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    limit: int = 20,
    dish_query: str | None = None,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_eta: int | None = None,
    min_rating: float | None = None,
    max_spice: int | None = None,
) -> list[dict]:
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes)).where(
        Restaurant.city == (city or user.city), Restaurant.is_open.is_(True))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if query:
        term = f"%{query.strip()}%"
        stmt = stmt.where((Restaurant.name.ilike(term)) | (Restaurant.cuisine.ilike(term)))
    restaurants = db.scalars(stmt.order_by(Restaurant.rating.desc(), Restaurant.id)).all()
    dish_filters = any(value is not None for value in (dish_query, max_price, min_spice, max_spice, max_eta))
    centre = _city_centre(db, user.city) if dish_filters else None
    dish_name = (dish_query or "").strip().casefold()
    result = []
    for restaurant in restaurants:
        if not hours_allow(restaurant.open_hours, now_utc()):
            continue
        travel = _haversine_km(*centre, restaurant.lat, restaurant.lng) * 3 if centre else 0
        matches = [dish for dish in restaurant.dishes if dish_name in dish.name.casefold()
                   and (max_price is None or dish.price <= max_price)
                   and (min_spice is None or dish.spice_level >= min_spice)
                   and (max_spice is None or dish.spice_level <= max_spice)
                   and (max_eta is None or round(dish.prep_minutes + travel) <= max_eta)
                   and _dish_allowed(user, dish)[0]]
        if not matches:
            continue
        entry = {"id": restaurant.id, "name": restaurant.name, "city": restaurant.city,
                 "cuisine": restaurant.cuisine, "rating": restaurant.rating,
                 "is_open": restaurant.is_open, "open_hours": restaurant.open_hours}
        if dish_filters:
            matches.sort(key=lambda dish: (dish.price, -dish.rating, dish.id))
            entry["matching_dishes"] = [{"id": dish.id, "name": dish.name, "price": dish.price,
                                         "eta_minutes": round(dish.prep_minutes + travel),
                                         "spice_level": dish.spice_level} for dish in matches[:3]]
        result.append(entry)
        if len(result) >= max(1, min(limit, 50)):
            break
    return result


def get_menu(db: Session, user: User, restaurant_id: str) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found.", 404)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.name)).all()
    visible = []
    for dish in dishes:
        allowed, reason = _dish_allowed(user, dish)
        if allowed:
            visible.append({"id": dish.id, "name": dish.name, "veg_type": dish.veg_type,
                            "jain_friendly": dish.jain_friendly, "spice_level": dish.spice_level,
                            "allergens": json.loads(dish.allergens), "price": dish.price,
                            "prep_minutes": dish.prep_minutes, "rating": dish.rating})
    return {"restaurant": {"id": restaurant.id, "name": restaurant.name, "city": restaurant.city,
                            "cuisine": restaurant.cuisine, "is_open": restaurant.is_open}, "dishes": visible}


def _get_cart(db: Session, user: User) -> Cart:
    cart = db.get(Cart, user.id)
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def _cart_details(db: Session, user: User) -> dict:
    cart = _get_cart(db, user)
    rows = db.execute(select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
                      .where(CartItem.user_id == user.id).order_by(CartItem.id)).all()
    items = []
    total = 0
    for item, dish in rows:
        line = dish.price * item.quantity
        total += line
        items.append({"dish_id": dish.id, "name": dish.name, "quantity": item.quantity,
                      "unit_price": dish.price, "line_total": line})
    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    warning = city_delivery_check(restaurant.city, user.city)[1] if restaurant else None
    eta = _delivery_eta(db, user, restaurant, max(dish.prep_minutes for _, dish in rows)) if restaurant and rows else None
    return {"restaurant_id": cart.restaurant_id, "restaurant": restaurant.name if restaurant else None,
            "eta_minutes": eta, "version": cart.version, "items": items,
            "total": total, "budget_warning": budget_warning(total, user.budget), "delivery_warning": warning}


def invalidate_cart_preview(db: Session, user: User) -> None:
    cart = db.get(Cart, user.id)
    if cart is not None:
        cart.version += 1


def _delivery_eta(db: Session, user: User, restaurant: Restaurant, prep_minutes: int) -> int:
    distance = _haversine_km(restaurant.lat, restaurant.lng, *_city_centre(db, user.city))
    return round(prep_minutes + distance / 20 * 60)


def view_cart(db: Session, user: User) -> dict:
    result = _cart_details(db, user)
    recent = db.scalars(select(Order).where(Order.user_id == user.id, Order.cancelled_at.is_(None))
                        .order_by(Order.placed_at.desc()).limit(3)).all()
    result["recent_orders"] = [order_view(db, user, order) for order in recent]
    return result


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1,
                operation: str = "add", replace_dish_id: str | None = None) -> dict:
    if operation == "set" and quantity > 0:
        existing = db.scalar(select(CartItem.id).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
        if existing is None:
            operation = "add"  # Set an absent line through the same safety checks as any new add.
    if operation in {"set", "remove"}:
        return set_cart_quantity(db, user, dish_id, 0 if operation == "remove" else quantity)
    if operation == "replace":
        if not replace_dish_id or replace_dish_id == dish_id:
            raise CommerceError("Specify a different existing dish to replace.")
        # A failed replacement restores the original cart, including its version.
        with db.begin_nested():
            set_cart_quantity(db, user, replace_dish_id, 0)
            result = add_to_cart(db, user, dish_id, quantity)
        return result
    if operation != "add":
        raise CommerceError("Operation must be add, set, remove or replace.")
    if quantity < 1 or quantity > 20:
        raise CommerceError("Quantity must be between 1 and 20.")
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise CommerceError("Dish not found.", 404)
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found.", 404)
    _restaurant_available(restaurant)
    allowed, reason = _dish_allowed(user, dish)
    if not allowed:
        raise CommerceError(reason or "This dish does not meet your dietary requirements.")
    cart = _get_cart(db, user)
    if not cart_restaurant_allows(cart.restaurant_id, restaurant.id):
        raise CommerceError("A cart can contain dishes from one restaurant only. Clear it first.")
    cart.restaurant_id = restaurant.id
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish.id))
    if item:
        item.quantity += quantity
        if item.quantity > 20:
            raise CommerceError("A dish quantity cannot exceed 20.")
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish.id, quantity=quantity))
    cart.version += 1
    db.flush()
    return _cart_details(db, user)


def set_cart_quantity(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity < 0 or quantity > 20:
        raise CommerceError("Quantity must be between 0 and 20.")
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
    if item is None:
        raise CommerceError("Dish is not in your cart.", 404)
    cart = _get_cart(db, user)
    if quantity == 0:
        db.delete(item)
    else:
        dish = db.get(Dish, dish_id)
        _restaurant_available(db.get(Restaurant, dish.restaurant_id))
        allowed, reason = _dish_allowed(user, dish)
        if not allowed:
            raise CommerceError(reason or "This dish no longer meets your preferences.")
        item.quantity = quantity
    db.flush()
    if not db.scalar(select(CartItem.id).where(CartItem.user_id == user.id).limit(1)):
        cart.restaurant_id = None
    cart.version += 1
    db.flush()
    return _cart_details(db, user)


def preview_order(db: Session, user: User, max_total: int | None = None) -> dict:
    cart = _get_cart(db, user)
    rows = db.execute(select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
                      .where(CartItem.user_id == user.id)).all()
    if not rows:
        raise CommerceError("Your cart is empty.")
    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found.", 404)
    _restaurant_available(restaurant)
    city_ok, city_message = city_delivery_check(restaurant.city, user.city)
    if not city_ok:
        raise CommerceError(city_message or "Restaurant cannot deliver to your city.")
    total, max_prep = 0, 0
    for item, dish in rows:
        allowed, reason = _dish_allowed(user, dish)
        if not allowed:
            raise CommerceError(reason or "A cart item no longer meets your dietary requirements.")
        total += dish.price * item.quantity
        max_prep = max(max_prep, dish.prep_minutes)
    if not max_total_allows(total, max_total):
        raise CommerceError(f"Cart total ₹{total} exceeds your ₹{max_total} limit.")
    token = secrets.token_urlsafe(32)
    db.add(Confirmation(token_hash=hash_token(token), user_id=user.id, cart_version=cart.version,
                        total=total, address=user.address, expires_at=now_utc() + timedelta(minutes=10)))
    db.flush()
    eta = _delivery_eta(db, user, restaurant, max_prep)
    return {"restaurant": restaurant.name, "items": _cart_details(db, user)["items"],
            "total": total, "address": user.address, "eta_minutes": eta,
            "high_value_confirmation_required": high_value_confirmation_required(total),
            "budget_warning": budget_warning(total, user.budget), "confirmation_id": token}


def place_order(db: Session, user: User, confirmation_id: str, confirm_high_value: bool = False) -> dict:
    cart = _get_cart(db, user)
    preview_total = _cart_details(db, user)["total"]
    if high_value_confirmation_required(preview_total) and not confirm_high_value:
        raise CommerceError(f"Order total is ₹{preview_total}; confirm_high_value=true is required.")
    now = now_utc()
    changed = db.execute(
        update(Confirmation)
        .where(Confirmation.token_hash == hash_token(confirmation_id), Confirmation.user_id == user.id,
               Confirmation.cart_version == cart.version, Confirmation.total == preview_total,
               Confirmation.address == user.address, Confirmation.used_at.is_(None), Confirmation.expires_at > now)
        .values(used_at=now)
    ).rowcount
    if changed != 1:
        raise CommerceError("Confirmation is invalid, expired, already used, or no longer matches the cart.")
    rows = db.execute(select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
                      .where(CartItem.user_id == user.id)).all()
    if not rows:
        raise CommerceError("Your cart is empty.")
    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found.", 404)
    _restaurant_available(restaurant)
    if not city_delivery_check(restaurant.city, user.city)[0]:
        raise CommerceError("Restaurant cannot deliver to your city.")
    for _, dish in rows:
        allowed, reason = _dish_allowed(user, dish)
        if not allowed:
            raise CommerceError(reason or "A cart item no longer meets your dietary requirements.")
    order_id = str(__import__("uuid").uuid4())
    order = Order(id=order_id, user_id=user.id, restaurant_id=restaurant.id, address=user.address,
                  total=preview_total, placed_at=now)
    db.add(order)
    for item, dish in rows:
        db.add(OrderItem(order_id=order_id, dish_id=dish.id, dish_name=dish.name,
                         quantity=item.quantity, unit_price=dish.price))
        db.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    db.flush()
    return order_view(db, user, order)


def _order_status(order: Order, now: datetime | None = None) -> str:
    if order.cancelled_at is not None:
        return "CANCELLED"
    elapsed = max(0, (as_utc(now or now_utc()) - as_utc(order.placed_at)).total_seconds())
    if elapsed < 60:
        return "PLACED"
    if elapsed < 180:
        return "ACCEPTED"
    if elapsed < 480:
        return "PREPARING"
    if elapsed < 900:
        return "OUT_FOR_DELIVERY"
    return "DELIVERED"


def order_view(db: Session, user: User, order: Order) -> dict:
    if order.user_id != user.id:
        raise CommerceError("Order not found.", 404)
    restaurant = db.get(Restaurant, order.restaurant_id)
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    return {"id": order.id, "status": _order_status(order), "restaurant": restaurant.name if restaurant else "",
            "address": order.address, "total": order.total,
            "items": [{"dish_id": item.dish_id, "name": item.dish_name, "quantity": item.quantity,
                       "unit_price": item.unit_price} for item in items]}


def track_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise CommerceError("Order not found.", 404)
    return order_view(db, user, order)


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise CommerceError("Order not found.", 404)
    if _order_status(order) not in {"PLACED", "ACCEPTED"}:
        raise CommerceError("Orders can only be cancelled while placed or accepted.")
    order.cancelled_at = now_utc()
    db.flush()
    return order_view(db, user, order)


def list_orders(db: Session, user: User) -> list[dict]:
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc())).all()
    return [order_view(db, user, order) for order in orders]


def _city_centre(db: Session, city: str) -> tuple[float, float]:
    rows = db.execute(select(Restaurant.lat, Restaurant.lng).where(Restaurant.city == city)).all()
    if not rows:
        return 0.0, 0.0
    return sum(row.lat for row in rows) / len(rows), sum(row.lng for row in rows) / len(rows)


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371.0
    a1, a2 = math.radians(lat1), math.radians(lat2)
    delta_a, delta_b = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    value = math.sin(delta_a / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin(delta_b / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(value)))
