"""Application startup helpers.

This module owns database initialization and optional account seeding from
`data/accounts.csv`. It avoids SQLite fallback and uses the PostgreSQL migration
file when available.
"""

import csv
import re
from pathlib import Path

from sqlalchemy import inspect, text

from server.database import Base, SessionLocal, engine
from server.models import Account
from server.time_utils import utc_now

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"
ACCOUNTS_CSV = PROJECT_ROOT / "data" / "accounts.csv"
USERNAME_RE = re.compile(r"^[A-Za-z0-9._]+$")


_INITIALIZED = False


def _run_sql_file(path):
    sql = path.read_text(encoding="utf-8").strip()
    if not sql:
        return
    # psycopg2 accepts a migration file containing multiple statements and
    # dollar-quoted PL/pgSQL bodies when sent as one driver SQL string.
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)


def init_database():
    """Create/update all required PostgreSQL objects.

    Prefer the SQL migration because it contains PostgreSQL-specific indexes and
    the `sp_add_discovered_account` function used by the new collector. Use
    SQLAlchemy `create_all` as a final safety net for ORM tables.
    """
    global _INITIALIZED
    if _INITIALIZED:
        return

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if migration_files:
        for path in migration_files:
            _run_sql_file(path)
    else:
        Base.metadata.create_all(bind=engine)

    # Safety net: if future models are added but no SQL migration is present for
    # them, create missing ORM tables without touching existing data.
    Base.metadata.create_all(bind=engine)
    _INITIALIZED = True


def normalize_username(value):
    username = str(value or "").strip().lstrip("@").split("?", 1)[0].strip().strip("/")
    if not username or not USERNAME_RE.match(username):
        return ""
    return username


def normalize_group(value):
    group = str(value or "C").strip().upper() or "C"
    return group if group in {"S", "A", "B", "C", "D"} else "C"


def _float_or_default(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def init_accounts_from_csv(csv_path=None):
    """Seed accounts from CSV without overwriting existing accounts.

    Expected columns: username, group, priority_score. Extra columns are ignored.
    """
    init_database()
    path = Path(csv_path) if csv_path else ACCOUNTS_CSV
    if not path.exists():
        return {"inserted": 0, "skipped": 0, "path": str(path)}

    inserted = 0
    skipped = 0
    db = SessionLocal()
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                username = normalize_username(row.get("username"))
                if not username:
                    skipped += 1
                    continue

                exists = db.query(Account).filter(Account.username == username).first()
                if exists:
                    skipped += 1
                    continue

                group = normalize_group(row.get("group") or row.get("group_name"))
                account = Account(
                    username=username,
                    group=group,
                    group_name=group,
                    priority_score=_float_or_default(row.get("priority_score"), 0.0),
                    next_scan_at=utc_now(),
                    last_result="seeded_from_csv",
                    status="active",
                    source="accounts_csv",
                    created_at=utc_now(),
                    updated_at=utc_now(),
                )
                db.add(account)
                inserted += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return {"inserted": inserted, "skipped": skipped, "path": str(path)}


def database_tables():
    """Small diagnostic helper for health checks/manual debugging."""
    inspector = inspect(engine)
    return sorted(inspector.get_table_names())
