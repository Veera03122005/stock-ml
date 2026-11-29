"""One-time cloud PostgreSQL seed entry point (invoked by scripts/seed_cloud.ps1).

Never prints or writes DATABASE_URL credentials to disk; prints only target host,
database name, per-table row counts, demo login emails, and insights source.
"""

from __future__ import annotations

import getpass
import os
import sys
from urllib.parse import urlparse

from sqlalchemy import func, select

from backend.config import Config, _normalize_database_url
from backend.db import Base, SessionLocal, configure_db, init_db, reset_postgres_sequences


def validate_cloud_database_url(raw_url: str) -> tuple[str, str, str]:
    """Validate non-SQLite PostgreSQL URL and return (normalized_url, host, db_name)."""
    url = (raw_url or "").strip()
    if not url:
        raise ValueError("DATABASE_URL is empty. Provide a PostgreSQL connection string.")
    if url.lower().startswith("sqlite:"):
        raise ValueError("Refusing to run cloud seed on a sqlite:// URL. Use reset_demo.ps1 for SQLite.")
    normalized = _normalize_database_url(url)
    if not normalized.startswith("postgresql://"):
        raise ValueError("DATABASE_URL must be a postgres:// or postgresql:// URL.")
    parsed = urlparse(normalized)
    host = parsed.hostname or "<unknown-host>"
    db_name = parsed.path.lstrip("/") or "<default>"
    return normalized, host, db_name


def run_cloud_seed(
    raw_url: str | None = None,
    *,
    confirmation: str | None = None,
) -> dict:
    """Wipe & re-seed the target PostgreSQL database safely after typed confirmation."""
    url_input = raw_url if raw_url is not None else os.getenv("DATABASE_URL", "")
    normalized_url, host, db_name = validate_cloud_database_url(url_input)

    print(f"Target PostgreSQL host={host} database={db_name}")
    reply = confirmation if confirmation is not None else input("Type RESET CLOUD to wipe and seed this database: ")
    if reply.strip() != "RESET CLOUD":
        raise RuntimeError("Aborted: confirmation did not match 'RESET CLOUD'.")

    os.environ["DATABASE_URL"] = normalized_url
    Config.DATABASE_URL = normalized_url
    configure_db(normalized_url)
    init_db()

    from backend.seed.reset_demo import reset_demo_db

    summary = reset_demo_db()
    reset_count = reset_postgres_sequences()

    db = SessionLocal()
    table_counts: dict[str, int] = {}
    try:
        for table in Base.metadata.sorted_tables:
            cnt = int(db.execute(select(func.count()).select_from(table)).scalar() or 0)
            table_counts[table.name] = cnt
    finally:
        db.close()

    emails = [u["email"] for u in summary.get("remaining_users", [])]
    return {
        "host": host,
        "database": db_name,
        "sequences_reset": reset_count,
        "table_counts": table_counts,
        "demo_emails": emails,
        "insights_source": summary.get("insights_source", "template"),
        "pending_approvals": summary.get("pending_approvals", 0),
        "smart_pending_approvals": summary.get("smart_pending_approvals", 0),
    }


def main() -> int:
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        raw_url = getpass.getpass("Enter PostgreSQL DATABASE_URL (input hidden): ").strip()

    try:
        result = run_cloud_seed(raw_url)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Cloud seed complete on {result['host']}/{result['database']} "
        f"(sequences reset: {result['sequences_reset']})"
    )
    print("Table row counts:")
    for tbl, cnt in result["table_counts"].items():
        print(f"  - {tbl}: {cnt}")
    print("Demo login emails (passwords unchanged/from env):")
    for email in result["demo_emails"]:
        print(f"  - {email}")
    print(f"Insights source: {result['insights_source']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
