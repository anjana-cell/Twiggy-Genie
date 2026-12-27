import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import User
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

load_dotenv()

router = APIRouter(
    prefix="/api/eval",
    tags=["Authentication"]
)

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRY_MINUTES = int(os.getenv("JWT_EXPIRY_MINUTES", "60"))


# User profile request format
class UserProfile(BaseModel):
    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int = Field(gt=0)


# Database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/token")
def create_user_token(
    profile: UserProfile,
    db: Session = Depends(get_db)
):
    # Validate diet preference
    allowed_diets = ["veg", "jain", "eggetarian", "nonveg"]

    if profile.diet not in allowed_diets:
        raise HTTPException(
            status_code=400,
            detail="Invalid diet preference"
        )

    if not JWT_SECRET_KEY:
        raise HTTPException(
            status_code=500,
            detail="JWT secret key is not configured"
        )

    # Create user in database
    user = User(
        diet=profile.diet,
        allergens=profile.allergens,
        city=profile.city,
        budget=profile.budget
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

        # Generate JWT token
        expiry = datetime.now(timezone.utc) + timedelta(
            minutes=JWT_EXPIRY_MINUTES
        )

        payload = {
            "sub": user.id,
            "exp": expiry
        }

        token = jwt.encode(
            payload,
            JWT_SECRET_KEY,
            algorithm=JWT_ALGORITHM
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": JWT_EXPIRY_MINUTES * 60,
            "user": {
                "id": user.id,
                "diet": user.diet,
                "allergens": user.allergens,
                "city": user.city,
                "budget": user.budget
            }
        }

    except Exception:
        db.rollback()
        raise
# JWT authentication dependency

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail="Authentication token has expired"
        )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token"
        )

    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return user


# Protected endpoint for testing authentication

@router.get("/me")
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return {
        "id": current_user.id,
        "diet": current_user.diet,
        "allergens": current_user.allergens,
        "city": current_user.city,
        "budget": current_user.budget
    }