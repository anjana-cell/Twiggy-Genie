from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Cart, CartItem, Dish, User
from app.routes.auth import get_current_user


router = APIRouter(
    prefix="/api/cart",
    tags=["Cart"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


@router.post("/add")
def add_to_cart(
    request: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    dish = db.query(Dish).filter(
        Dish.id == request.dish_id
    ).first()

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    restaurant = dish.restaurant

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed"
        )

    # Check dietary restrictions

    if dish.veg_type == "nonveg" and current_user.diet in ["veg", "jain"]:
        raise HTTPException(
            status_code=400,
            detail="This dish does not match your dietary preference"
        )

    if dish.veg_type == "egg" and current_user.diet in ["veg", "jain"]:
        raise HTTPException(
            status_code=400,
            detail="Egg dishes are not allowed for this dietary preference"
        )

    if current_user.diet == "jain" and not dish.jain_friendly:
        raise HTTPException(
            status_code=400,
            detail="This dish is not Jain-friendly"
        )

    # Check allergen restrictions

    user_allergens = {
        allergen.lower()
        for allergen in current_user.allergens
    }

    dish_allergens = {
        allergen.lower()
        for allergen in dish.allergens
    }

    unsafe_allergens = user_allergens.intersection(dish_allergens)

    if unsafe_allergens:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Dish contains allergens in your profile",
                "allergens": list(unsafe_allergens)
            }
        )

    # Retrieve existing cart

    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    # Calculate existing cart subtotal

    current_subtotal = 0

    if cart:
        for item in cart.items:
            existing_dish = db.query(Dish).filter(
                Dish.id == item.dish_id
            ).first()

            if existing_dish:
                current_subtotal += existing_dish.price * item.quantity

    # Check whether the dish already exists in cart

    existing_item = None

    if cart:
        existing_item = db.query(CartItem).filter(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id
        ).first()

    new_quantity = request.quantity

    if existing_item:
        new_quantity += existing_item.quantity

    # Calculate updated subtotal

    new_total = current_subtotal

    if existing_item:
        new_total -= dish.price * existing_item.quantity

    new_total += dish.price * new_quantity

    if new_total > current_user.budget:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Adding this item exceeds your total cart budget",
                "current_subtotal": current_subtotal,
                "new_total": new_total,
                "budget": current_user.budget
            }
        )

    # Create cart if it does not exist

    if not cart:
        cart = Cart(user_id=current_user.id)
        db.add(cart)
        db.flush()

    # Add or update cart item

    if existing_item:
        existing_item.quantity = new_quantity
    else:
        cart_item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=request.quantity
        )
        db.add(cart_item)

    db.commit()

    return {
        "message": "Item added to cart successfully",
        "dish_id": dish.id,
        "dish_name": dish.name,
        "quantity": new_quantity,
        "cart_subtotal": new_total,
        "budget": current_user.budget
    }


@router.get("/")
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    if not cart:
        return {
            "items": [],
            "total_items": 0,
            "subtotal": 0
        }

    items = []
    subtotal = 0

    for cart_item in cart.items:
        dish = db.query(Dish).filter(
            Dish.id == cart_item.dish_id
        ).first()

        if dish:
            item_total = dish.price * cart_item.quantity
            subtotal += item_total

            items.append({
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": cart_item.quantity,
                "unit_price": dish.price,
                "item_total": item_total
            })

    return {
        "items": items,
        "total_items": sum(item["quantity"] for item in items),
        "subtotal": subtotal
    }


@router.delete("/items/{dish_id}")
def remove_from_cart(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    cart_item = db.query(CartItem).filter(
        CartItem.cart_id == cart.id,
        CartItem.dish_id == dish_id
    ).first()

    if not cart_item:
        raise HTTPException(
            status_code=404,
            detail="Item not found in cart"
        )

    db.delete(cart_item)
    db.commit()

    return {
        "message": "Item removed from cart successfully",
        "dish_id": dish_id
    }