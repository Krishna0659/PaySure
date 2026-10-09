from sqlalchemy import create_engine, text
from starlette.requests import HTTPConnection
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator
from app.core.config import settings

# Creates the actual connection to Neon PostgreSQL using the DATABASE_URL from .env
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,  # Checks connection health before using it from pool
    pool_size=5,  # Max 5 persistent connections in the pool
    max_overflow=10,  # Up to 10 extra connections allowed under heavy load
    hide_parameters=True,
    echo=False,  # Logs all SQL queries to console in DEBUG mode
)

# Factory that creates new Session objects bound to our engine
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,  # We manually commit transactions for safety
    autoflush=True,  # Commands validate before mutation; subsequent reads see their writes
)


def get_db(connection: HTTPConnection) -> Generator[Session, None, None]:
    """
    FastAPI dependency — yields a DB session per request
    and guarantees it closes even if an error occurs.
    Usage: db: Session = Depends(get_db)
    """
    db = SessionLocal()
    try:
        if connection.scope["type"] == "http" and connection.scope["method"] in {
            "GET",
            "HEAD",
        }:
            db.execute(text("SET TRANSACTION READ ONLY"))
        yield db
    finally:
        db.close()
