"""SQLAlchemy engine / session setup (SQLite)."""
from backend.config import env_str

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker


DATABASE_URL = env_str("DATABASE_URL", "sqlite:///./wattle.db")

# check_same_thread=False is required because FastAPI hands sessions across
# threads when using the default sync executor.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def add_missing_columns() -> None:
    """create_all() never changes a table that exists, so add newer columns to it here."""
    have = {c["name"] for c in inspect(engine).get_columns("signups")}
    with engine.begin() as con:
        for name in ("first_name", "games"):
            if name not in have:
                con.execute(text(f"ALTER TABLE signups ADD COLUMN {name} TEXT"))


def get_db():
    """FastAPI dependency that yields a request-scoped DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
