import os
from collections.abc import Mapping

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Load environment variables from the project's .env file
load_dotenv()


def _database_url_from_env(environment: Mapping[str, str] | None = None) -> URL:
    settings = os.environ if environment is None else environment
    configured_url = settings.get("DATABASE_URL", "").strip()

    if configured_url:
        try:
            url = make_url(configured_url)
        except (ArgumentError, ValueError):
            raise RuntimeError(
                "DATABASE_URL must be a valid PostgreSQL connection URL"
            ) from None

        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
        elif url.drivername != "postgresql+psycopg":
            raise RuntimeError("DATABASE_URL must use PostgreSQL")

        if not url.host or not url.database:
            raise RuntimeError(
                "DATABASE_URL must include a PostgreSQL host and database"
            )
        return url

    if settings.get("RENDER", "").strip().lower() == "true":
        raise RuntimeError(
            "DATABASE_URL is required in the Render environment"
        )

    required_fields = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_NAME")
    missing_fields = [
        name for name in required_fields if not settings.get(name)
    ]
    if missing_fields:
        raise RuntimeError(
            "Missing database configuration: " + ", ".join(missing_fields)
        )

    return URL.create(
        drivername="postgresql+psycopg",
        username=settings["DB_USER"],
        password=settings["DB_PASSWORD"],
        host=settings["DB_HOST"],
        port=int(settings.get("DB_PORT") or "5432"),
        database=settings["DB_NAME"],
    )


# DATABASE_URL takes precedence; DB_* remains the local configuration path.
DATABASE_URL = _database_url_from_env()

# Create database engine
engine = create_engine(DATABASE_URL, echo=False)

# Base class for all database models
class Base(DeclarativeBase):
    pass

# Create database sessions
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)