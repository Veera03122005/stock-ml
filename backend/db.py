"""Database engine, session management, and schema initialization.

Note for Supabase + Render deployments:
  Use the Supabase **Session pooler** URI (port 5432, e.g.
  `postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`),
  NOT the direct `db.<ref>.supabase.co` host (IPv6-only on free tier, unreachable from Render IPv4)
  and NOT the Transaction pooler on port 6543 (incompatible with SQLAlchemy session state / prepared statements).
"""

from contextlib import contextmanager
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker

from backend.config import Config, _normalize_database_url


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all models."""


def _sqlalchemy_url(database_url: str | None = None) -> str:
    """Return SQLAlchemy engine URL, mapping bare postgres/postgresql to psycopg2 when needed."""
    url = _normalize_database_url(database_url or Config.DATABASE_URL)
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def _make_engine(database_url: str | None = None):
    url = _sqlalchemy_url(database_url)
    if url.startswith("sqlite"):
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )
    return create_engine(
        url,
        connect_args={
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 10,
            "keepalives_count": 5,
        },
        pool_pre_ping=True,
        pool_recycle=280,
        pool_size=5,
        max_overflow=2,
        future=True,
    )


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
    # Add nullable columns safely on pre-existing databases
    _migrations = (
        ("items", "supplier_id", "ALTER TABLE items ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)"),
        ("restaurants", "entry_mode", "ALTER TABLE restaurants ADD COLUMN entry_mode VARCHAR(16) NOT NULL DEFAULT 'manual'"),
        ("daily_entries", "opening_source", "ALTER TABLE daily_entries ADD COLUMN opening_source VARCHAR(16) NOT NULL DEFAULT 'manual'"),
        ("daily_entries", "closing_source", "ALTER TABLE daily_entries ADD COLUMN closing_source VARCHAR(16) NOT NULL DEFAULT 'manual'"),
        ("daily_entries", "opening_reading_id", "ALTER TABLE daily_entries ADD COLUMN opening_reading_id INTEGER"),
        ("daily_entries", "closing_reading_id", "ALTER TABLE daily_entries ADD COLUMN closing_reading_id INTEGER"),
    )
    for tbl, col, ddl in _migrations:
        try:
            cols = {c["name"] for c in inspect(eng).get_columns(tbl)}
            if col not in cols:
                with eng.begin() as conn:
                    conn.execute(text(ddl))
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


def reset_postgres_sequences(target_engine=None) -> int:
    """Reset PostgreSQL primary-key sequences to MAX(id) on every table with a serial id."""
    import backend.models  # noqa: F401

    eng = target_engine or engine
    if eng.dialect.name != "postgresql":
        return 0
    reset_count = 0
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if "id" not in table.c:
                continue
            seq_name = conn.execute(
                text("SELECT pg_get_serial_sequence(:tbl, 'id')"),
                {"tbl": table.name},
            ).scalar()
            if not seq_name:
                continue
            conn.execute(
                text(
                    f'SELECT setval(pg_get_serial_sequence(:tbl, \'id\'), '
                    f'COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM "{table.name}"'
                ),
                {"tbl": table.name},
            )
            reset_count += 1
    return reset_count


def check_db_health() -> bool:
    """Verify database connectivity with a lightweight query."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db_dialect() -> str:
    """Return active SQLAlchemy dialect name ('sqlite' or 'postgresql')."""
    try:
        return str(engine.dialect.name)
    except Exception:
        return "unknown"
