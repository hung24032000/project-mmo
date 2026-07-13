import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

Path("data").mkdir(exist_ok=True)

DB_ENGINE = os.getenv("DB_ENGINE", "postgresql").strip().lower()


def build_database_url():
    """Build the SQLAlchemy URL for the project's PostgreSQL database.

    This project is PostgreSQL-only. Do not silently fall back to SQLite or any
    other engine, because the schema/migrations use PostgreSQL features such as
    TIMESTAMPTZ, GENERATED AS IDENTITY, ON CONFLICT and PL/pgSQL functions.
    """
    explicit_url = os.getenv("DATABASE_URL", "").strip()
    if explicit_url:
        if not explicit_url.startswith(("postgresql://", "postgresql+psycopg2://")):
            raise RuntimeError(
                "DATABASE_URL must be a PostgreSQL URL, for example "
                "postgresql+psycopg2://user:password@localhost:5432/chest_tool"
            )
        return explicit_url

    if DB_ENGINE not in {"postgres", "postgresql"}:
        raise RuntimeError(
            f"Unsupported DB_ENGINE={DB_ENGINE!r}. This project uses PostgreSQL only. "
            "Set DB_ENGINE=postgresql in .env."
        )

    user = quote_plus(os.getenv("DB_USER", "postgres"))
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    name = os.getenv("DB_NAME", "chest_tool")
    sslmode = os.getenv("DB_SSLMODE", "prefer")

    auth = f"{user}:{password}" if password else user
    return f"postgresql+psycopg2://{auth}@{host}:{port}/{name}?sslmode={sslmode}"


DATABASE_URL = build_database_url()

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()
