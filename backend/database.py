"""SQLAlchemy engine / session setup (SQLite)."""
from backend.config import env_str

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


DATABASE_URL = env_str("DATABASE_URL", "sqlite:///./wattle.db")

# check_same_thread=False is required because FastAPI hands sessions across
# threads when using the default sync executor.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a request-scoped DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
