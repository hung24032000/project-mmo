"""Database writer for new_id_collector.

Primary path uses PostgreSQL function `sp_add_discovered_account` from the
migration. A small ORM fallback is kept so local development still works if the
function has not been created yet.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from server.database import SessionLocal
from server.models import Account, AccountDiscoveryLog
from server.time_utils import utc_now


class DiscoveryWriter:
    def __init__(self, session_factory=SessionLocal):
        self.session_factory = session_factory

    def add_discovered_account(
        self,
        username,
        source=None,
        source_url=None,
        device_id=None,
        worker_id=None,
        raw_text=None,
        country_code=None,
        country_name=None,
    ):
        username = str(username or "").strip().lstrip("@")
        if not username:
            return -1

        db = self.session_factory()
        try:
            try:
                value = db.execute(
                    text(
                        """
                        SELECT sp_add_discovered_account(
                            :username,
                            :source,
                            :source_url,
                            :device_id,
                            :worker_id,
                            :raw_text,
                            :country_code,
                            :country_name
                        )
                        """
                    ),
                    {
                        "username": username,
                        "source": source,
                        "source_url": source_url,
                        "device_id": device_id,
                        "worker_id": worker_id,
                        "raw_text": raw_text,
                        "country_code": country_code,
                        "country_name": country_name,
                    },
                ).scalar()
                db.commit()
                return int(value)
            except SQLAlchemyError:
                db.rollback()
                return self._fallback_insert(
                    db=db,
                    username=username,
                    source=source,
                    source_url=source_url,
                    device_id=device_id,
                    worker_id=worker_id,
                    raw_text=raw_text,
                    country_code=country_code,
                    country_name=country_name,
                )
        finally:
            db.close()

    def _fallback_insert(
        self,
        db,
        username,
        source=None,
        source_url=None,
        device_id=None,
        worker_id=None,
        raw_text=None,
        country_code=None,
        country_name=None,
    ):
        inserted = 0
        existing = db.query(Account).filter(Account.username == username).first()
        if not existing:
            account = Account(
                username=username,
                group="C",
                group_name="C",
                priority_score=0,
                next_scan_at=utc_now(),
                last_result="new_discovered",
                status="new",
                source=source,
                source_url=source_url,
                country_code=str(country_code or "").strip().upper() or None,
                country_name=str(country_name or "").strip() or None,
                created_at=utc_now(),
                updated_at=utc_now(),
            )
            db.add(account)
            inserted = 1

        log = AccountDiscoveryLog(
            username=username,
            source=source,
            source_url=source_url,
            country_code=str(country_code or "").strip().upper() or None,
            country_name=str(country_name or "").strip() or None,
            discovered_by_worker_id=worker_id,
            device_id=device_id,
            raw_text=raw_text,
            inserted_to_accounts=inserted,
            created_at=utc_now(),
        )
        db.add(log)
        db.commit()
        return inserted
