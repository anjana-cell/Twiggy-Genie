from sqlalchemy import (
    String, Integer, Float, Boolean,
    ForeignKey, JSON, DateTime, func,
    UniqueConstraint
)
import uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from datetime import datetime


class Restaurant(Base):
    __tablename__ = "restaurants"

    # Primary key
    id: Mapped[str] = mapped_column(String(10), primary_key=True)

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(50), nullable=False)
    cuisine: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String, nullable=False)

    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)

    rating: Mapped[float] = mapped_column(Float, nullable=False)
    open_hours: Mapped[str] = mapped_column(String(50), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False)
    price_band: Mapped[int] = mapped_column(Integer, nullable=False)

    # One restaurant can have many dishes
    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant"
    )


class Dish(Base):
    __tablename__ = "dishes"

    # Primary key
    id: Mapped[str] = mapped_column(String(10), primary_key=True)

    # Foreign key connecting dish to its restaurant
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id"),
        nullable=False,
        index=True
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    veg_type: Mapped[str] = mapped_column(String(20), nullable=False)

    jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False)
    spice_level: Mapped[int] = mapped_column(Integer, nullable=False)

    # Stores allergens as a JSON list
    allergens: Mapped[list] = mapped_column(JSON, nullable=False)

    price: Mapped[int] = mapped_column(Integer, nullable=False)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)

    # Each dish belongs to one restaurant
    restaurant: Mapped["Restaurant"] = relationship(
        back_populates="dishes"
    )
class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    diet: Mapped[str] = mapped_column(String(20), nullable=False)

    allergens: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list
    )

    city: Mapped[str] = mapped_column(String(50), nullable=False)

    budget: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[DateTime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )
class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), unique=True, nullable=False
    )

    created_at: Mapped[DateTime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart",
        cascade="all, delete-orphan"
    )


class CartItem(Base):
    __tablename__ = "cart_items"

    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    cart_id: Mapped[str] = mapped_column(
        ForeignKey("carts.id"), nullable=False
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id"), nullable=False
    )

    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )

    cart: Mapped["Cart"] = relationship(back_populates="items")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="placed"
    )

    total_amount: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    created_at: Mapped[DateTime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id"), nullable=False
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id"), nullable=False
    )

    dish_name: Mapped[str] = mapped_column(
        String(150), nullable=False
    )

    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    unit_price: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    order: Mapped["Order"] = relationship(
        back_populates="items"
    )
class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    cart_snapshot: Mapped[str] = mapped_column(String, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )