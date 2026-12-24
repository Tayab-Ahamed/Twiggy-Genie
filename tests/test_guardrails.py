from datetime import datetime

import pytest

from guardrails import (
    budget_warning,
    cart_restaurant_allows,
    check_allergens,
    city_delivery_check,
    diet_allows,
    high_value_confirmation_required,
    hours_allow,
    max_total_allows,
    normalize_allergens,
    restaurant_is_orderable,
    within_opening_hours,
)


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("peanuts", {"peanut"}),
        ("nuts", {"peanut", "tree_nut"}),
        ("milk", {"dairy"}),
        ("lactose", {"dairy"}),
        ("wheat", {"gluten"}),
        ("prawn", {"shellfish"}),
        ("peanut", {"peanut"}),
    ],
)
def test_allergen_aliases(spoken, expected):
    assert normalize_allergens([spoken]) == expected


def test_known_allergen_conflict_blocks_but_safe_dish_passes():
    assert not check_allergens(["milk"], '["dairy"]', "Kheer").allowed
    assert check_allergens(["milk"], '["soy"]', "Fruit bowl").allowed


def test_unknown_allergen_checks_name_then_fails_closed_as_unverifiable():
    matched = check_allergens(["fish"], "[]", "Fish curry")
    uncertain = check_allergens(["fish"], "[]", "Plain rice")
    assert not matched.allowed and "indicates" in matched.message
    assert not uncertain.allowed and "cannot verify" in uncertain.message


@pytest.mark.parametrize(
    ("diet", "kind", "jain", "expected"),
    [
        ("veg", "veg", False, True),
        ("veg", "egg", False, False),
        ("veg", "nonveg", False, False),
        ("eggetarian", "veg", False, True),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("jain", "veg", True, True),
        ("jain", "veg", False, False),
        ("nonveg", "nonveg", False, True),
        ("other", "veg", True, False),
    ],
)
def test_diet_policy(diet, kind, jain, expected):
    assert diet_allows(diet, kind, jain) is expected


def test_closed_state_is_always_enforced():
    assert restaurant_is_orderable(True)
    assert not restaurant_is_orderable(False)


def test_hours_gate_is_optional_and_handles_overnight_hours():
    before_open = datetime.fromisoformat("2026-12-24T09:30:00")
    late = datetime.fromisoformat("2026-12-24T23:00:00")
    early = datetime.fromisoformat("2026-12-25T01:00:00")
    assert hours_allow("10:00-23:00", before_open, enforce_hours=False)
    assert not hours_allow("10:00-23:00", before_open, enforce_hours=True)
    assert within_opening_hours("18:00-02:00", late)
    assert within_opening_hours("18:00-02:00", early)
    assert not within_opening_hours("18:00-02:00", datetime.fromisoformat("2026-12-25T12:00:00"))
    assert hours_allow("10:00-23:00", datetime.fromisoformat("2026-12-24T05:00:00+00:00"), True)
    assert not hours_allow("10:00-23:00", datetime.fromisoformat("2026-12-24T04:00:00+00:00"), True)


def test_cart_must_contain_one_restaurant():
    assert cart_restaurant_allows(None, "R001")
    assert cart_restaurant_allows("R001", "R001")
    assert not cart_restaurant_allows("R001", "R002")


def test_cross_city_add_is_allowed_but_preview_city_check_refuses():
    allowed, warning = city_delivery_check("Pune", "Mumbai")
    assert not allowed and "Pune" in warning and "Mumbai" in warning
    assert city_delivery_check("Mumbai", "mumbai") == (True, None)


def test_budget_warns_without_blocking_and_high_value_boundary_is_strict():
    assert budget_warning(600, 500) == "Cart total ₹600 is above your ₹500 budget."
    assert budget_warning(500, 500) is None
    assert not high_value_confirmation_required(2000)
    assert high_value_confirmation_required(2001)


def test_max_total_boundary():
    assert max_total_allows(300, 300)
    assert not max_total_allows(301, 300)
    assert max_total_allows(301, None)

