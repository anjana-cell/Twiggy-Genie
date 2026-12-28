
import os
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

import jwt
from dotenv import load_dotenv

from mcp.server import MCPServer
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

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

load_dotenv()

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    "http://localhost:8000/mcp",
)


def _validate_http_url(name: str, value: str):
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError:
        raise RuntimeError(f"{name} must be an absolute HTTP(S) URL") from None
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise RuntimeError(f"{name} must be an absolute HTTP(S) URL")
    return parsed


def _mcp_auth_urls(server_url: str) -> tuple[str, str]:
    parsed_server_url = _validate_http_url("MCP_SERVER_URL", server_url)
    issuer_url = urlunsplit(
        (
            parsed_server_url.scheme,
            parsed_server_url.netloc,
            "",
            "",
            "",
        )
    )
    resource_server_url = server_url
    _validate_http_url("MCP_ISSUER_URL", issuer_url)
    _validate_http_url("MCP_RESOURCE_SERVER_URL", resource_server_url)
    return issuer_url, resource_server_url


MCP_ISSUER_URL, MCP_RESOURCE_SERVER_URL = _mcp_auth_urls(MCP_SERVER_URL)


# --------------------------------------------------
# MCP AUTHENTICATION
# --------------------------------------------------

class TwiggyTokenVerifier(TokenVerifier):

    async def verify_token(self, token: str) -> AccessToken | None:
        print("MCP AUTH: Verifier called")

        if not JWT_SECRET_KEY:
            print("MCP AUTH: JWT_SECRET_KEY is missing")
            return None

        try:
            payload = jwt.decode(
                token,
                JWT_SECRET_KEY,
                algorithms=[JWT_ALGORITHM]
            )

            print("MCP AUTH: JWT decoded successfully")

            user_id = payload.get("sub")

            if not user_id:
                print("MCP AUTH: Missing subject claim")
                return None

            db = SessionLocal()

            try:
                user = db.query(User).filter(
                    User.id == user_id
                ).first()

                if not user:
                    print("MCP AUTH: User not found")
                    return None

            finally:
                db.close()

            print("MCP AUTH: Token accepted")

            return AccessToken(
                token=token,
                client_id="twiggy-genie",
                scopes=[],
                subject=user_id,
                expires_at=payload.get("exp"),
                claims=payload
            )

        except jwt.InvalidTokenError as e:
            print("MCP AUTH: JWT error:", type(e).__name__)
            return None

        except Exception as e:
            print("MCP AUTH: Unexpected error:", repr(e))
            raise


# --------------------------------------------------
# MCP SERVER CONFIGURATION
# --------------------------------------------------

mcp = MCPServer(
    name="Twiggy Genie",
    version="1.0.0",
    description="AI-powered food ordering through MCP",
    token_verifier=TwiggyTokenVerifier(),
    auth=AuthSettings(
        issuer_url=MCP_ISSUER_URL,
        resource_server_url=MCP_RESOURCE_SERVER_URL,
        validate_token_resource=False
    )
)


# --------------------------------------------------
# TOOL 1: SEARCH RESTAURANTS
# --------------------------------------------------

@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None
) -> dict:
    """
    Search restaurants by city, cuisine, and minimum rating.
    Uses the authenticated user's city when no city is provided.
    """

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        search_city = city or user.city

        query = db.query(Restaurant)

        if search_city:
            query = query.filter(
                Restaurant.city.ilike(search_city)
            )

        if cuisine:
            query = query.filter(
                Restaurant.cuisine.ilike(cuisine)
            )

        if min_rating is not None:
            if not 0 <= min_rating <= 5:
                raise ValueError(
                    "Minimum rating must be between 0 and 5"
                )

            query = query.filter(
                Restaurant.rating >= min_rating
            )

        restaurants = query.all()

        return {
            "total": len(restaurants),
            "search_criteria": {
                "city": search_city,
                "cuisine": cuisine,
                "min_rating": min_rating
            },
            "restaurants": [
                {
                    "id": restaurant.id,
                    "name": restaurant.name,
                    "city": restaurant.city,
                    "cuisine": restaurant.cuisine,
                    "rating": restaurant.rating,
                    "is_open": restaurant.is_open,
                    "price_band": restaurant.price_band
                }
                for restaurant in restaurants
            ]
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 2: GET MENU
# --------------------------------------------------

@mcp.tool()
def get_menu(restaurant_id: str) -> dict:
    """
    Retrieve all menu items for a restaurant.
    Returns dietary information, allergens, prices,
    ratings, and preparation time.
    """

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        restaurant = db.query(Restaurant).filter(
            Restaurant.id == restaurant_id
        ).first()

        if not restaurant:
            raise ValueError("Restaurant not found")

        dishes = db.query(Dish).filter(
            Dish.restaurant_id == restaurant_id
        ).all()

        return {
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "city": restaurant.city,
            "is_open": restaurant.is_open,
            "total_dishes": len(dishes),
            "menu": [
                {
                    "id": dish.id,
                    "name": dish.name,
                    "veg_type": dish.veg_type,
                    "jain_friendly": dish.jain_friendly,
                    "spice_level": dish.spice_level,
                    "allergens": dish.allergens,
                    "price": dish.price,
                    "prep_minutes": dish.prep_minutes,
                    "rating": dish.rating
                }
                for dish in dishes
            ]
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 3: ADD TO CART
# --------------------------------------------------

@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """
    Add a dish to the authenticated user's cart.
    Validates restaurant availability, dietary preferences,
    allergens, quantity limits, and budget.
    """

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    if quantity < 1 or quantity > 20:
        raise ValueError("Quantity must be between 1 and 20")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        dish = db.query(Dish).filter(
            Dish.id == dish_id
        ).first()

        if not dish:
            raise ValueError("Dish not found")

        restaurant = dish.restaurant

        if not restaurant.is_open:
            raise ValueError("Restaurant is currently closed")

        # Dietary validation
        if user.diet == "veg" and dish.veg_type != "veg":
            raise ValueError(
                "This dish does not match your vegetarian preference"
            )

        if user.diet == "jain":
            if dish.veg_type != "veg":
                raise ValueError(
                    "Jain preference does not allow egg or non-vegetarian dishes"
                )

            if not dish.jain_friendly:
                raise ValueError("This dish is not Jain-friendly")

        if user.diet == "eggetarian" and dish.veg_type == "nonveg":
            raise ValueError(
                "Non-vegetarian dishes are not allowed for eggetarian users"
            )

        # Allergen validation
        user_allergens = {
            allergen.lower()
            for allergen in (user.allergens or [])
        }

        dish_allergens = {
            allergen.lower()
            for allergen in (dish.allergens or [])
        }

        unsafe_allergens = user_allergens.intersection(dish_allergens)

        if unsafe_allergens:
            raise ValueError(
                f"Dish contains restricted allergens: {sorted(unsafe_allergens)}"
            )

        # Retrieve user's cart
        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        current_subtotal = 0

        if cart:
            for item in cart.items:
                existing_dish = db.query(Dish).filter(
                    Dish.id == item.dish_id
                ).first()

                if existing_dish:
                    current_subtotal += (
                        existing_dish.price * item.quantity
                    )

        existing_item = None

        if cart:
            existing_item = db.query(CartItem).filter(
                CartItem.cart_id == cart.id,
                CartItem.dish_id == dish.id
            ).first()

        new_quantity = quantity

        if existing_item:
            new_quantity += existing_item.quantity

        if new_quantity > 20:
            raise ValueError("Maximum quantity per dish is 20")

        new_total = current_subtotal

        if existing_item:
            new_total -= dish.price * existing_item.quantity

        new_total += dish.price * new_quantity

        if new_total > user.budget:
            raise ValueError(
                f"Cart budget exceeded. "
                f"New total: ₹{new_total}, Budget: ₹{user.budget}"
            )

        # Create cart if required
        if not cart:
            cart = Cart(user_id=user.id)
            db.add(cart)
            db.flush()

        # Add or update item
        if existing_item:
            existing_item.quantity = new_quantity
        else:
            db.add(
                CartItem(
                    cart_id=cart.id,
                    dish_id=dish.id,
                    quantity=quantity
                )
            )

        db.commit()

        return {
            "message": "Item added to cart successfully",
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_name": restaurant.name,
            "quantity": new_quantity,
            "cart_subtotal": new_total,
            "budget": user.budget
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# TOOL 4: VIEW CART
# --------------------------------------------------

@mcp.tool()
def view_cart() -> dict:
    """
    View the authenticated user's cart,
    including dish details, quantities, and subtotal.
    """

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        if not cart:
            return {
                "items": [],
                "total_items": 0,
                "subtotal": 0,
                "budget": user.budget,
                "remaining_budget": user.budget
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
            "total_items": sum(
                item["quantity"] for item in items
            ),
            "subtotal": subtotal,
            "budget": user.budget,
            "remaining_budget": user.budget - subtotal
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 5: PREVIEW ORDER
# --------------------------------------------------

@mcp.tool()
def preview_order() -> dict:
    """
    Generate a secure order preview and a five-minute confirmation ID.
    Revalidates dietary restrictions, allergens,
    restaurant availability, and budget.
    """

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        if not cart or not cart.items:
            raise ValueError("Your cart is empty")

        items = []
        subtotal = 0
        snapshot_items = []

        for cart_item in cart.items:

            dish = db.query(Dish).filter(
                Dish.id == cart_item.dish_id
            ).first()

            if not dish:
                raise ValueError(
                    f"Dish {cart_item.dish_id} not found"
                )

            # Dietary validation
            if user.diet == "veg" and dish.veg_type != "veg":
                raise ValueError(
                    f"{dish.name} does not match your vegetarian preference"
                )

            if user.diet == "jain":
                if dish.veg_type != "veg" or not dish.jain_friendly:
                    raise ValueError(
                        f"{dish.name} is not suitable for Jain preference"
                    )

            if user.diet == "eggetarian" and dish.veg_type == "nonveg":
                raise ValueError(
                    f"{dish.name} is not allowed for eggetarian preference"
                )

            # Allergen validation
            user_allergens = {
                a.lower() for a in (user.allergens or [])
            }

            dish_allergens = {
                a.lower() for a in (dish.allergens or [])
            }

            unsafe = user_allergens.intersection(dish_allergens)

            if unsafe:
                raise ValueError(
                    f"{dish.name} contains restricted allergens: {sorted(unsafe)}"
                )

            if not dish.restaurant.is_open:
                raise ValueError(
                    f"{dish.restaurant.name} is currently closed"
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

        if subtotal > user.budget:
            raise ValueError(
                f"Order exceeds your budget. "
                f"Subtotal: ₹{subtotal}, Budget: ₹{user.budget}"
            )

        snapshot_items.sort(key=lambda item: item["dish_id"])

        cart_snapshot = json.dumps(
            snapshot_items,
            sort_keys=True
        )

        confirmation = OrderConfirmation(
            user_id=user.id,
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
            "expires_at": confirmation.expires_at.isoformat(),
            "items": items,
            "subtotal": subtotal,
            "total_amount": subtotal,
            "budget": user.budget,
            "requires_confirmation": True,
            "instruction": (
                "Show this complete order preview to the user and wait "
                "for explicit affirmative confirmation before calling place_order."
            )
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# TOOL 6: PLACE ORDER
# --------------------------------------------------

@mcp.tool()
def place_order(confirmation_id: str) -> dict:
    """
    Place an order using a valid confirmation ID generated by preview_order.
    Rejects expired, reused, invalid, or modified confirmations.
    """

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        # Find confirmation belonging to this user
        confirmation = (
            db.query(OrderConfirmation)
            .filter(
                OrderConfirmation.id == confirmation_id,
                OrderConfirmation.user_id == user.id
            )
            .with_for_update()
            .first()
        )

        if not confirmation:
            raise ValueError("Invalid confirmation ID")

        # Check confirmation expiry
        now = datetime.now(timezone.utc)
        expiry_time = confirmation.expires_at

        if expiry_time.tzinfo is None:
            expiry_time = expiry_time.replace(tzinfo=timezone.utc)

        if expiry_time <= now:
            raise ValueError(
                "Order confirmation has expired. Please preview again."
            )

        # Prevent confirmation reuse
        if confirmation.used_at is not None:
            raise ValueError(
                "This confirmation has already been used"
            )

        # Retrieve current cart
        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        if not cart or not cart.items:
            raise ValueError("Your cart is empty")

        current_items = []
        order_items = []
        subtotal = 0

        # Revalidate every item
        for cart_item in cart.items:

            dish = db.query(Dish).filter(
                Dish.id == cart_item.dish_id
            ).first()

            if not dish:
                raise ValueError(
                    f"Dish {cart_item.dish_id} not found"
                )

            # Dietary validation
            if user.diet == "veg" and dish.veg_type != "veg":
                raise ValueError(
                    f"{dish.name} does not match your vegetarian preference"
                )

            if user.diet == "jain":
                if dish.veg_type != "veg" or not dish.jain_friendly:
                    raise ValueError(
                        f"{dish.name} is not suitable for Jain preference"
                    )

            if user.diet == "eggetarian" and dish.veg_type == "nonveg":
                raise ValueError(
                    f"{dish.name} is not allowed for eggetarian preference"
                )

            # Allergen validation
            user_allergens = {
                a.lower() for a in (user.allergens or [])
            }

            dish_allergens = {
                a.lower() for a in (dish.allergens or [])
            }

            unsafe = user_allergens.intersection(dish_allergens)

            if unsafe:
                raise ValueError(
                    f"{dish.name} contains restricted allergens: "
                    f"{sorted(unsafe)}"
                )

            # Restaurant availability
            if not dish.restaurant.is_open:
                raise ValueError(
                    f"{dish.restaurant.name} is currently closed"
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

        # Verify cart has not changed
        current_items.sort(key=lambda item: item["dish_id"])

        current_snapshot = json.dumps(
            current_items,
            sort_keys=True
        )

        if current_snapshot != confirmation.cart_snapshot:
            raise ValueError(
                "Your cart has changed. Please preview your order again."
            )

        if subtotal != confirmation.total_amount:
            raise ValueError(
                "Order total has changed. Please preview again."
            )

        if subtotal > user.budget:
            raise ValueError("Order exceeds your budget")

        # Create order
        new_order = Order(
            user_id=user.id,
            status="placed",
            total_amount=subtotal
        )

        db.add(new_order)
        db.flush()

        # Save order item snapshots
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

        # Mark confirmation as used
        confirmation.used_at = now

        # Clear cart
        for cart_item in list(cart.items):
            db.delete(cart_item)

        order_id = new_order.id

        db.commit()

        return {
            "message": "Order placed successfully",
            "order_id": order_id,
            "status": "placed",
            "total_amount": subtotal,
            "items": order_items
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# TOOL 7: TRACK ORDER
# --------------------------------------------------

@mcp.tool()
def track_order(order_id: str) -> dict:
    """Track an order belonging to the authenticated user."""

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        order = db.query(Order).filter(
            Order.id == order_id,
            Order.user_id == user.id
        ).first()

        if not order:
            raise ValueError("Order not found")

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
            "created_at": (
                order.created_at.isoformat()
                if order.created_at else None
            )
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 8: CANCEL ORDER
# --------------------------------------------------

@mcp.tool()
def cancel_order(
    order_id: str | None = None,
    latest: bool = False,
) -> dict:
    """Cancel a placed order by ID, or the latest eligible order when requested."""

    access_token = get_access_token()

    if not access_token or not access_token.subject:
        raise ValueError("Authentication required")

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == access_token.subject
        ).first()

        if not user:
            raise ValueError("Authenticated user not found")

        if latest:
            order = (
                db.query(Order)
                .filter(
                    Order.user_id == user.id,
                    Order.status == "placed",
                )
                .order_by(Order.created_at.desc(), Order.id.desc())
                .with_for_update()
                .first()
            )
            if not order:
                raise ValueError("No placed order is eligible for cancellation")
        elif order_id:
            order = (
                db.query(Order)
                .filter(
                    Order.id == order_id,
                    Order.user_id == user.id
                )
                .with_for_update()
                .first()
            )
        else:
            raise ValueError(
                "Provide an order ID or request cancellation of your latest order"
            )

        if not order:
            raise ValueError("Order not found")

        if order.status != "placed":
            raise ValueError(
                f"Order cannot be cancelled because its status is '{order.status}'"
            )

        order.status = "cancelled"

        db.commit()
        db.refresh(order)

        return {
            "message": "Order cancelled successfully",
            "order_id": order.id,
            "status": order.status
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
