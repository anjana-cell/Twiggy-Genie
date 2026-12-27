import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Cart,
    Dish,
    OrderConfirmation,
    User
)
from app.routes.auth import get_current_user


router = APIRouter(prefix="/api/orders", tags=["Orders"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def validate_dish(dish: Dish, user: User):

    if dish.veg_type == "nonveg" and user.diet in [
        "veg", "jain", "eggetarian"
    ]:
        raise HTTPException(
            status_code=400,
            detail=f"{dish.name} does not match your dietary preference"
        )

    if dish.veg_type == "egg" and user.diet in ["veg", "jain"]:
        raise HTTPException(
            status_code=400,
            detail=f"{dish.name} is not allowed for your dietary preference"
        )

    if user.diet == "jain" and not dish.jain_friendly:
        raise HTTPException(
            status_code=400,
            detail=f"{dish.name} is not Jain-friendly"
        )

    user_allergens = {
        allergen.lower() for allergen in user.allergens
    }

    dish_allergens = {
        allergen.lower() for allergen in dish.allergens
    }

    unsafe_allergens = user_allergens.intersection(dish_allergens)

    if unsafe_allergens:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Dish contains allergens in your profile",
                "allergens": sorted(unsafe_allergens)
            }
        )


@router.post("/preview")
def preview_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    if not cart or not cart.items:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty"
        )

    items = []
    subtotal = 0
    snapshot_items = []

    for cart_item in cart.items:

        dish = db.query(Dish).filter(
            Dish.id == cart_item.dish_id
        ).first()

        if not dish:
            raise HTTPException(
                status_code=404,
                detail="Dish not found"
            )

        validate_dish(dish, current_user)

        if not dish.restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail=f"{dish.restaurant.name} is currently closed"
            )

        item_total = dish.price * cart_item.quantity
        subtotal += item_total

        items.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant": dish.restaurant.name,
            "quantity": cart_item.quantity,
            "unit_price": dish.price,
            "item_total": item_total
        })

        snapshot_items.append({
            "dish_id": dish.id,
            "quantity": cart_item.quantity,
            "unit_price": dish.price
        })

    if subtotal > current_user.budget:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Order exceeds your budget",
                "subtotal": subtotal,
                "budget": current_user.budget
            }
        )

    snapshot_items.sort(key=lambda item: item["dish_id"])

    cart_snapshot = json.dumps(
        snapshot_items,
        sort_keys=True
    )

    confirmation = OrderConfirmation(
        user_id=current_user.id,
        cart_snapshot=cart_snapshot,
        total_amount=subtotal,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5)
    )

    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return {
        "message": "Order preview generated successfully",
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at,
        "items": items,
        "subtotal": subtotal,
        "total_amount": subtotal,
        "budget": current_user.budget,
        "requires_confirmation": True
    }