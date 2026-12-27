import json
from pathlib import Path

DATA_DIR = Path("data/twiggy_genie_v1")

# Load JSON files
with open(DATA_DIR / "restaurants.json", encoding="utf-8") as file:
    restaurants = json.load(file)

with open(DATA_DIR / "dishes.json", encoding="utf-8") as file:
    dishes = json.load(file)

# Check record counts
print("DATASET VALIDATION")
print("------------------")

print("Total restaurants:", len(restaurants))
print("Total dishes:", len(dishes))

# Check unique IDs
restaurant_ids = [restaurant["id"] for restaurant in restaurants]
dish_ids = [dish["id"] for dish in dishes]

print("\nUnique restaurant IDs:", len(set(restaurant_ids)))
print("Unique dish IDs:", len(set(dish_ids)))

# Check dish-to-restaurant relationships
valid_restaurant_ids = set(restaurant_ids)

invalid_dishes = [
    dish["id"]
    for dish in dishes
    if dish["restaurant_id"] not in valid_restaurant_ids
]

print("\nDishes with invalid restaurant references:", len(invalid_dishes))

# Final result
if (
    len(restaurants) == 120
    and len(dishes) == 3000
    and len(set(restaurant_ids)) == 120
    and len(set(dish_ids)) == 3000
    and len(invalid_dishes) == 0
):
    print("\nSUCCESS: Dataset validation passed!")
else:
    print("\nERROR: Dataset validation failed!")