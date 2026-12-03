from collections.abc import Generator
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from .config import settings

URL = settings.database_url
engine = create_engine(URL, connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def initialize_schema() -> None:
    """Create tables and apply the small additive SQLite development migration."""
    Base.metadata.create_all(bind=engine)
    if URL.startswith("sqlite") and "privacy_settings" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("privacy_settings")}
        if "daily_budget" not in columns:
            with engine.begin() as connection:
                connection.execute(text(
                    "ALTER TABLE privacy_settings ADD COLUMN daily_budget FLOAT NOT NULL DEFAULT 20.0"
                ))


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped database session and always close it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
