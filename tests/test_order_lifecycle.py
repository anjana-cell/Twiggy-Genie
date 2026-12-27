import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    Restaurant,
    User,
)
from app.routes import orders
from app import mcp_server


class OrderLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.user = User(
            id=str(uuid.uuid4()),
            diet="veg",
            allergens=[],
            city="Bengaluru",
            budget=1000,
        )
        restaurant = Restaurant(
            id="R001",
            name="Test Kitchen",
            city="Bengaluru",
            cuisine="Indian",
            description="Test fixture restaurant",
            lat=12.9,
            lng=77.6,
            rating=4.5,
            open_hours="10:00-22:00",
            is_open=True,
            price_band=2,
        )
        dish = Dish(
            id="D001",
            restaurant_id=restaurant.id,
            name="Vegetable bowl",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=250,
            prep_minutes=15,
            rating=4.4,
        )
        self.db.add_all([self.user, restaurant, dish])
        self.db.flush()
        cart = Cart(user_id=self.user.id)
        self.db.add(cart)
        self.db.flush()
        self.db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=1))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def call_mcp_cancel(self, order_id=None, latest=False):
        session_factory = sessionmaker(bind=self.engine)
        with patch(
            "app.mcp_server.get_access_token",
            return_value=SimpleNamespace(subject=self.user.id),
        ), patch(
            "app.mcp_server.SessionLocal",
            side_effect=session_factory,
        ):
            return mcp_server.cancel_order(order_id=order_id, latest=latest)

    def add_order(self, user_id, status="placed", created_at=None, order_id=None):
        order = Order(
            id=order_id or str(uuid.uuid4()),
            user_id=user_id,
            status=status,
            total_amount=250,
            created_at=created_at or datetime.now(timezone.utc),
        )
        self.db.add(order)
        self.db.commit()
        return order

    def test_preview_place_track_and_cancel_lifecycle(self):
        preview = orders.preview_order(self.user, self.db)
        placed = orders.place_order(
            orders.PlaceOrderRequest(
                confirmation_id=preview["confirmation_id"]
            ),
            self.user,
            self.db,
        )

        self.assertEqual(placed["status"], "placed")
        self.assertEqual(placed["total_amount"], 250)

        tracked = orders.track_order(placed["order_id"], self.user, self.db)
        self.assertEqual(tracked["status"], "placed")

        cancelled = orders.cancel_order(placed["order_id"], self.user, self.db)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(
            orders.track_order(placed["order_id"], self.user, self.db)["status"],
            "cancelled",
        )

        with self.assertRaises(HTTPException) as reused:
            orders.place_order(
                orders.PlaceOrderRequest(
                    confirmation_id=preview["confirmation_id"]
                ),
                self.user,
                self.db,
            )
        self.assertEqual(reused.exception.status_code, 400)

        with self.assertRaises(HTTPException) as recancelled:
            orders.cancel_order(placed["order_id"], self.user, self.db)
        self.assertEqual(recancelled.exception.status_code, 400)

    def test_invalid_confirmation_id_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            orders.place_order(
                orders.PlaceOrderRequest(confirmation_id="not-a-confirmation"),
                self.user,
                self.db,
            )

        self.assertEqual(error.exception.status_code, 404)

    def test_expired_confirmation_id_is_rejected(self):
        expired_confirmation = OrderConfirmation(
            id="expired-confirmation",
            user_id=self.user.id,
            cart_snapshot="[]",
            total_amount=250,
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        self.db.add(expired_confirmation)
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            orders.place_order(
                orders.PlaceOrderRequest(
                    confirmation_id=expired_confirmation.id
                ),
                self.user,
                self.db,
            )

        self.assertEqual(error.exception.status_code, 400)

    def test_another_users_confirmation_id_is_rejected(self):
        preview = orders.preview_order(self.user, self.db)
        other_user = User(
            id=str(uuid.uuid4()),
            diet="veg",
            allergens=[],
            city="Bengaluru",
            budget=1000,
        )
        self.db.add(other_user)
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            orders.place_order(
                orders.PlaceOrderRequest(
                    confirmation_id=preview["confirmation_id"]
                ),
                other_user,
                self.db,
            )

        self.assertEqual(error.exception.status_code, 404)

    def test_mcp_cancel_order_by_valid_id(self):
        order = self.add_order(self.user.id)

        result = self.call_mcp_cancel(order_id=order.id)

        self.assertEqual(result["order_id"], order.id)
        self.assertEqual(result["status"], "cancelled")

    def test_mcp_cancel_latest_uses_latest_eligible_order_for_user(self):
        old_placed = self.add_order(
            self.user.id,
            created_at=datetime.now(timezone.utc) - timedelta(days=3),
        )
        latest_eligible = self.add_order(
            self.user.id,
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
        newest_but_ineligible = self.add_order(
            self.user.id,
            status="cancelled",
            created_at=datetime.now(timezone.utc),
        )
        other_user = User(
            id=str(uuid.uuid4()),
            diet="veg",
            allergens=[],
            city="Bengaluru",
            budget=1000,
        )
        self.db.add(other_user)
        self.db.commit()
        another_users_newest_order = self.add_order(
            other_user.id,
            created_at=datetime.now(timezone.utc) + timedelta(days=1),
        )

        result = self.call_mcp_cancel(latest=True)

        self.assertEqual(result["order_id"], latest_eligible.id)
        self.db.expire_all()
        self.assertEqual(self.db.get(Order, latest_eligible.id).status, "cancelled")
        self.assertEqual(self.db.get(Order, old_placed.id).status, "placed")
        self.assertEqual(
            self.db.get(Order, newest_but_ineligible.id).status,
            "cancelled",
        )
        self.assertEqual(
            self.db.get(Order, another_users_newest_order.id).status,
            "placed",
        )

    def test_mcp_cancel_rejects_invalid_order_id(self):
        with self.assertRaisesRegex(ValueError, "Order not found"):
            self.call_mcp_cancel(order_id=str(uuid.uuid4()))

    def test_mcp_cancel_rejects_another_users_order_id(self):
        other_user = User(
            id=str(uuid.uuid4()),
            diet="veg",
            allergens=[],
            city="Bengaluru",
            budget=1000,
        )
        self.db.add(other_user)
        self.db.commit()
        order = self.add_order(other_user.id)

        with self.assertRaisesRegex(ValueError, "Order not found"):
            self.call_mcp_cancel(order_id=order.id)

    def test_mcp_cancel_rejects_already_cancelled_order(self):
        order = self.add_order(self.user.id, status="cancelled")

        with self.assertRaisesRegex(ValueError, "cannot be cancelled"):
            self.call_mcp_cancel(order_id=order.id)


if __name__ == "__main__":
    unittest.main()
