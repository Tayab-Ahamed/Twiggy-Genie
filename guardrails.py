"""Shared, deterministic policy checks for Twiggy commerce operations."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Iterable


KNOWN_ALLERGENS = {
    "dairy",
    "gluten",
    "soy",
    "peanut",
    "tree_nut",
    "egg",
    "shellfish",
}
ALLERGEN_ALIASES = {
    "peanuts": ("peanut",),
    "peanut": ("peanut",),
    "nuts": ("peanut", "tree_nut"),
    "nut": ("peanut", "tree_nut"),
    "milk": ("dairy",),
    "lactose": ("dairy",),
    "wheat": ("gluten",),
    "prawn": ("shellfish",),
    "prawns": ("shellfish",),
}
DIET_ALLOWED = {
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "jain": {"veg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


@dataclass(frozen=True)
class AllergenCheck:
    allowed: bool
    message: str | None = None


def normalize_allergens(values: Iterable[str]) -> frozenset[str]:
    """Expand common user wording to the dataset's canonical allergen names."""
    normalized: set[str] = set()
    for value in values:
        label = value.strip().casefold().replace("-", "_").replace(" ", "_")
        if not label:
            continue
        normalized.update(ALLERGEN_ALIASES.get(label, (label,)))
    return frozenset(normalized)


def _as_allergen_set(value: str | Iterable[str]) -> set[str]:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            values = parsed if isinstance(parsed, list) else [part for part in value.split(";") if part]
        except json.JSONDecodeError:
            values = [part for part in value.split(";") if part]
    else:
        values = list(value)
    return {str(item).strip().casefold().replace(" ", "_") for item in values if str(item).strip()}


def check_allergens(
    user_allergens: Iterable[str], dish_allergens: str | Iterable[str], dish_name: str
) -> AllergenCheck:
    """Fail closed for unknown allergies; use dish names as a limited fallback signal."""
    requested = normalize_allergens(user_allergens)
    ingredients = _as_allergen_set(dish_allergens)
    known = requested & KNOWN_ALLERGENS
    conflict = known & ingredients
    if conflict:
        return AllergenCheck(False, f"Contains your allergen: {', '.join(sorted(conflict))}.")

    unknown = requested - KNOWN_ALLERGENS
    if unknown:
        name = dish_name.casefold()
        matched = {term for term in unknown if re.search(rf"(?<!\w){re.escape(term.replace('_', ' '))}(?!\w)", name)}
        if matched:
            return AllergenCheck(False, f"Dish name indicates your allergen: {', '.join(sorted(matched))}.")
        return AllergenCheck(False, f"I cannot verify whether this dish is safe for: {', '.join(sorted(unknown))}.")
    return AllergenCheck(True)


def diet_allows(diet: str, veg_type: str, jain_friendly: bool = False) -> bool:
    allowed = DIET_ALLOWED.get(diet.casefold())
    if allowed is None or veg_type.casefold() not in allowed:
        return False
    return diet.casefold() != "jain" or jain_friendly


def restaurant_is_orderable(is_open: bool) -> bool:
    return bool(is_open)


def within_opening_hours(open_hours: str, now: datetime) -> bool:
    """Support both ordinary and overnight windows such as 18:00-02:00."""
    try:
        opening, closing = (time.fromisoformat(part.strip()) for part in open_hours.split("-", 1))
    except (ValueError, TypeError):
        return False
    current = now.timetz().replace(tzinfo=None)
    if opening <= closing:
        return opening <= current < closing
    return current >= opening or current < closing


def hours_allow(open_hours: str, now: datetime, enforce_hours: bool | None = None) -> bool:
    if enforce_hours is None:
        enforce_hours = os.getenv("ENFORCE_HOURS", "false").strip().casefold() == "true"
    local = now.astimezone(timezone(timedelta(hours=5, minutes=30))) if now.tzinfo else now
    return not enforce_hours or within_opening_hours(open_hours, local)


def cart_restaurant_allows(cart_restaurant_id: str | None, requested_restaurant_id: str) -> bool:
    return cart_restaurant_id is None or cart_restaurant_id == requested_restaurant_id


def city_delivery_check(restaurant_city: str, delivery_city: str) -> tuple[bool, str | None]:
    if restaurant_city.strip().casefold() == delivery_city.strip().casefold():
        return True, None
    return False, f"This restaurant is in {restaurant_city}; delivery address is in {delivery_city}."


def budget_warning(total: int, budget: int) -> str | None:
    if total > budget:
        return f"Cart total ₹{total} is above your ₹{budget} budget."
    return None


def high_value_confirmation_required(total: int) -> bool:
    return total > 2000


def max_total_allows(total: int, max_total: int | None) -> bool:
    return max_total is None or total <= max_total

