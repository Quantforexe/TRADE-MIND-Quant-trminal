"""Cached external information with a retention policy.

External integrations fail independently. When a provider is unavailable,
previously retrieved data is served with its age and source — and is never
presented as live data.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Callable

from ..models import CachedItem
from ..util import utcnow


class ExternalUnavailable(Exception):
    def __init__(self, message: str, cached: dict | None = None):
        super().__init__(message)
        self.cached = cached


class ExternalSource:
    def __init__(self, name: str, fetch: Callable[[str], dict], retention=timedelta(hours=1)):
        self.name = name
        self.fetch = fetch
        self.retention = retention

    def get(self, db, key: str) -> dict:
        now = utcnow()
        try:
            data = self.fetch(key)
            db.query(CachedItem).filter_by(source=self.name, key=key).delete()
            db.add(CachedItem(source=self.name, key=key, payload=data, fetched_at=now,
                              retain_until=now + self.retention))
            db.commit()
            return {"source": self.name, "key": key, "is_live": True, "stale": False,
                    "fetched_at": now.isoformat(), "age_seconds": 0, "data": data}
        except Exception as exc:  # noqa: BLE001 - any provider failure degrades to cache
            item = db.query(CachedItem).filter_by(source=self.name, key=key).first()
            if item is None or item.retain_until < now:
                db.rollback()
                raise ExternalUnavailable(f"{self.name}: unavailable and no usable cache ({exc})") from exc
            item.last_error = str(exc)
            db.commit()
            age = int((now - item.fetched_at).total_seconds())
            return {"source": self.name, "key": key, "is_live": False, "stale": True,
                    "fetched_at": item.fetched_at.isoformat(), "age_seconds": age,
                    "error": str(exc), "data": item.payload}

    def purge_expired(self, db) -> int:
        gone = db.query(CachedItem).filter(CachedItem.source == self.name,
                                           CachedItem.retain_until < utcnow()).delete()
        db.commit()
        return gone


def purge_expired(db) -> int:
    gone = db.query(CachedItem).filter(CachedItem.retain_until < utcnow()).delete()
    db.commit()
    return gone
