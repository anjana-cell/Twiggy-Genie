import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import SessionLocal

from app.models import (
    User,
    Restaurant,
    Dish,
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderConfirmation
)
from app.routes.auth import get_current_user


router = APIRouter(prefix="/api/orders", tags=["Orders"])
from pydantic import BaseModel


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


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
@router.post("/place")
def place_order(
    request: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # 1. Find confirmation belonging to this user
    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.id == request.confirmation_id,
            OrderConfirmation.user_id == current_user.id
        )
        .with_for_update()
        .first()
    )

    if not confirmation:
        raise HTTPException(
            status_code=404,
            detail="Invalid confirmation ID"
        )

    # 2. Check expiry
    now = datetime.now(timezone.utc)

    expiry_time = confirmation.expires_at

    if expiry_time.tzinfo is None:
        expiry_time = expiry_time.replace(tzinfo=timezone.utc)

    if expiry_time <= now:
        raise HTTPException(
            status_code=400,
            detail="Order confirmation has expired. Please preview again."
        )

    # 3. Prevent confirmation reuse
    if confirmation.used_at is not None:
        raise HTTPException(
            status_code=400,
            detail="This confirmation has already been used"
        )

    # 4. Retrieve current cart
    cart = (
        db.query(Cart)
        .filter(Cart.user_id == current_user.id)
        .first()
    )

    if not cart or not cart.items:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty"
        )

    # 5. Revalidate cart and calculate current total
    current_items = []
    subtotal = 0
    order_items = []

    for cart_item in cart.items:

        dish = (
            db.query(Dish)
            .filter(Dish.id == cart_item.dish_id)
            .first()
        )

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

        current_items.append({
            "dish_id": dish.id,
            "quantity": cart_item.quantity,
            "unit_price": dish.price
        })

        order_items.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity": cart_item.quantity,
            "unit_price": dish.price
        })

    current_items.sort(key=lambda item: item["dish_id"])

    current_snapshot = json.dumps(
        current_items,
        sort_keys=True
    )

    # 6. Ensure cart has not changed since preview
    if current_snapshot != confirmation.cart_snapshot:
        raise HTTPException(
            status_code=400,
            detail="Your cart has changed. Please preview your order again."
        )

    if subtotal != confirmation.total_amount:
        raise HTTPException(
            status_code=400,
            detail="Order total has changed. Please preview again."
        )

    if subtotal > current_user.budget:
        raise HTTPException(
            status_code=400,
            detail="Order exceeds your budget"
        )

    # 7. Create order
    new_order = Order(
        user_id=current_user.id,
        status="placed",
        total_amount=subtotal
    )

    db.add(new_order)
    db.flush()

    # 8. Save order item snapshots
    for item in order_items:
        db.add(
            OrderItem(
                order_id=new_order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"]
            )
        )

    # 9. Mark confirmation as used
    confirmation.used_at = now

    # 10. Clear cart
    for cart_item in list(cart.items):
        db.delete(cart_item)

    db.commit()

    return {
        "message": "Order placed successfully",
        "order_id": new_order.id,
        "status": new_order.status,
        "total_amount": new_order.total_amount,
        "items": order_items
    }
@router.get("/{order_id}")
def track_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.user_id == current_user.id
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    items = []

    for item in order.items:
        items.append({
            "dish_id": item.dish_id,
            "dish_name": item.dish_name,
            "quantity": item.quantity,
            "unit_price": item.unit_price
        })

    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "items": items,
        "created_at": order.created_at
    }
@router.post("/{order_id}/cancel")
def cancel_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.user_id == current_user.id
        )
        .with_for_update()
        .first()
    )

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status != "placed":
        raise HTTPException(
            status_code=400,
            detail=f"Order cannot be cancelled because its status is '{order.status}'"
        )

    order.status = "cancelled"
    db.commit()
    db.refresh(order)

    return {
        "message": "Order cancelled successfully",
        "order_id": order.id,
        "status": order.status
    }