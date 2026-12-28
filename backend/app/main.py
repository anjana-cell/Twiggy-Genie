
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.routes.restaurants import router as restaurant_router
from app.routes.auth import router as auth_router
from app.routes.cart import router as cart_router
from app.routes.orders import router as orders_router
from app.routes.chat import router as chat_router
from app.mcp_server import MCP_SERVER_URL, mcp


def _validated_frontend_origin(origin: str) -> str:
    origin = origin.strip().rstrip("/")
    try:
        parsed = urlsplit(origin)
        _ = parsed.port
    except ValueError:
        raise RuntimeError(
            "FRONTEND_ORIGIN must be one absolute HTTP(S) origin without a path"
        ) from None
    if (
        origin == "*"
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or not parsed.hostname
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise RuntimeError(
            "FRONTEND_ORIGIN must be one absolute HTTP(S) origin without a path"
        )
    return origin


FRONTEND_ORIGIN = _validated_frontend_origin(
    os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
)


def _mcp_transport_security_settings(
    server_url: str,
    frontend_origin: str,
) -> TransportSecuritySettings:
    hostname = urlsplit(server_url).hostname
    if not hostname:
        raise RuntimeError("MCP_SERVER_URL must include a hostname")

    host_pattern = f"[{hostname}]" if ":" in hostname else hostname
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "127.0.0.1",
            "127.0.0.1:*",
            "localhost",
            "localhost:*",
            "[::1]",
            "[::1]:*",
            host_pattern,
            f"{host_pattern}:*",
        ],
        allowed_origins=[
            "http://127.0.0.1",
            "http://127.0.0.1:*",
            "http://localhost",
            "http://localhost:*",
            "http://[::1]",
            "http://[::1]:*",
            frontend_origin,
        ],
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description="Food ordering backend powered by AI and MCP",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Accept", "Authorization", "Content-Type"],
)


# Register API routers
app.include_router(restaurant_router)
app.include_router(auth_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(chat_router)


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


# Mount MCP server
app.mount(
    "/",
    mcp.streamable_http_app(
        transport_security=_mcp_transport_security_settings(
            MCP_SERVER_URL,
            FRONTEND_ORIGIN,
        )
    ),
)
