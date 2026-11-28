"""Database engine, session management, and schema initialization."""

from contextlib import contextmanager
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker

from backend.config import Config


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all models."""


def _make_engine(database_url: str | None = None):
    url = database_url or Config.DATABASE_URL
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)


engine = _make_engine()
SessionLocal = scoped_session(
    sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
)


def configure_db(database_url: str) -> None:
    """Reconfigure engine and SessionLocal (used by tests and dynamic config)."""
    global engine
    SessionLocal.remove()
    engine.dispose()
    engine = _make_engine(database_url)
    SessionLocal.configure(bind=engine)


def init_db(target_engine=None) -> None:
    """Create all tables defined on Base.metadata and enable RLS on PostgreSQL."""
    import backend.models  # noqa: F401 - ensures all models are registered

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    # Add nullable items.supplier_id on pre-existing databases safely
    try:
        cols = {c["name"] for c in inspect(eng).get_columns("items")}
        if "supplier_id" not in cols:
            with eng.begin() as conn:
                conn.execute(text("ALTER TABLE items ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)"))
    except Exception:
        pass
    if eng.dialect.name == "postgresql":
        with eng.begin() as conn:
            for table_name in sorted(Base.metadata.tables.keys()):
                conn.execute(
                    text(f'ALTER TABLE IF EXISTS "{table_name}" ENABLE ROW LEVEL SECURITY')
                )


@contextmanager
def get_db():
    """Yield a SQLAlchemy session with commit/rollback handling."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_db_health() -> bool:
    """Verify database connectivity with a lightweight query."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
