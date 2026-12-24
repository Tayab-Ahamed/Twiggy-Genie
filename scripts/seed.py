import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db import Base, SessionLocal, engine
from models import Dish, Restaurant


ROOT = Path(__file__).resolve().parents[1]


def load_json(name: str) -> list[dict]:
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def seed(db=None) -> tuple[int, int]:
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    Base.metadata.create_all(engine)
    if db is None:
        with SessionLocal.begin() as session:
            _merge_data(session, restaurants, dishes)
    else:
        _merge_data(db, restaurants, dishes)
    return len(restaurants), len(dishes)


def seed_if_empty(session) -> tuple[int, int] | None:
    """Seed once on first production startup; serialize PostgreSQL cold starts."""
    if session.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        session.execute(text("SELECT pg_advisory_xact_lock(741902824)"))
    if session.query(Restaurant.id).first() is not None:
        return None
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    session.bulk_save_objects([Restaurant(**row) for row in restaurants])
    session.bulk_save_objects([Dish(**{**row, "allergens": json.dumps(row["allergens"])}) for row in dishes])
    return len(restaurants), len(dishes)


def _merge_data(session, restaurants: list[dict], dishes: list[dict]) -> None:
    for row in restaurants:
        session.merge(Restaurant(**row))
    for row in dishes:
        session.merge(Dish(**{**row, "allergens": json.dumps(row["allergens"])}))


if __name__ == "__main__":
    restaurant_count, dish_count = seed()
    print(f"Seed complete: {restaurant_count} restaurants, {dish_count} dishes")

