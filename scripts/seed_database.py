import sys
import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import text

# Add backend to Python import path
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.database import engine
from app.models import Restaurant, Dish


# Dataset location
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"


def load_json(filename):
    file_path = DATA_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def seed_database():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    with engine.begin() as connection:

        # Insert restaurants without duplicating existing IDs
        restaurant_query = (
            insert(Restaurant)
            .values(restaurants)
            .on_conflict_do_nothing(index_elements=["id"])
        )

        connection.execute(restaurant_query)

        # Insert dishes without duplicating existing IDs
        dish_query = (
            insert(Dish)
            .values(dishes)
            .on_conflict_do_nothing(index_elements=["id"])
        )

        connection.execute(dish_query)

        # Verify database record counts
        restaurant_count = connection.execute(
            text("SELECT COUNT(*) FROM restaurants")
        ).scalar()

        dish_count = connection.execute(
            text("SELECT COUNT(*) FROM dishes")
        ).scalar()

    print("\nDATABASE SEEDING COMPLETED")
    print("--------------------------")
    print("Restaurants in database:", restaurant_count)
    print("Dishes in database:", dish_count)


if __name__ == "__main__":
    try:
        seed_database()
    except Exception as error:
        print("Database seeding failed!")
        print(error)
    finally:
        engine.dispose()