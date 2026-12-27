from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.routes.restaurants import router as restaurant_router
from app.routes.auth import router as auth_router
from app.routes.cart import router as cart_router
from app.routes.orders import router as orders_router

from app.database import SessionLocal

app = FastAPI(
    title="Twiggy Genie API",
    description="Food ordering backend powered by AI and MCP",
    version="1.0.0"
)
app.include_router(restaurant_router)
app.include_router(auth_router)
app.include_router(cart_router)
app.include_router(orders_router)

# Database session dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Root endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie API!",
        "status": "running"
    }


# Health check endpoint
@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "status": "healthy",
        "database": "connected"
    }