"""SQLite database engine and session management."""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    future=True,
)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_schema_migrations() -> None:
    """Safely add any new columns to existing SQLite tables without losing data."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    new_page_cols = {
        "original_ocr_text": "TEXT",
        "preprocessed_ocr_text": "TEXT",
        "selected_preprocessing": "VARCHAR(64)",
        "detected_language": "VARCHAR(32)",
        "ocr_diagnostics_json": "TEXT",
    }
    with engine.begin() as conn:
        existing = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(document_pages)")).fetchall()
        }
        for col_name, col_type in new_page_cols.items():
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE document_pages ADD COLUMN {col_name} {col_type}"))


def get_db():
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
