import json

from scripts.seed import load_json


def test_seed_data_has_expected_counts_and_ids():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    assert len(restaurants) == 120
    assert len(dishes) == 3000
    assert restaurants[0]["id"] == "R001"
    assert dishes[0]["id"] == "D0001"
    assert any(dish["spice_level"] == 0 for dish in dishes)

