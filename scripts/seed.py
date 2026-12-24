import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db import Base, SessionLocal, engine
from models import Dish, Restaurant


ROOT = Path(__file__).resolve().parents[1]


def load_json(name: str) -> list[dict]:
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def seed() -> tuple[int, int]:
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as session:
        for row in restaurants:
            session.merge(Restaurant(**row))
        for row in dishes:
            row = {**row, "allergens": json.dumps(row["allergens"])}
            session.merge(Dish(**row))
    return len(restaurants), len(dishes)


if __name__ == "__main__":
    restaurant_count, dish_count = seed()
    print(f"Seed complete: {restaurant_count} restaurants, {dish_count} dishes")

