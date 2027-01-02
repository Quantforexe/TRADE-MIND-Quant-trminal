"""Offline behaviour — external failures degrade honestly; cached data is
never presented as live data."""

from __future__ import annotations

from datetime import timedelta

from conftest import login
from hail.memory.cache import ExternalSource, ExternalUnavailable, purge_expired


def _get(client, key="GC=F"):
    r = client.get(f"/api/market/fake/{key}")
    return r


def test_live_then_cached_is_labelled_with_age_and_source(client):
    login(client)
    r = _get(client)
    assert r.status_code == 200
    body = r.json()
    assert body["is_live"] is True and body["presented_as"] == "live" and body["stale"] is False
    assert body["source"] == "fake" and body["data"]["price"] == 1900.5
    client.app.state.external_sources["fake"].fetch = lambda k: (_ for _ in ()).throw(ConnectionError("source down"))
    r = _get(client)
    assert r.status_code == 200
    body = r.json()
    assert body["is_live"] is False and body["presented_as"] == "cached" and body["stale"] is True
    assert body["age_seconds"] >= 0 and body["fetched_at"] and "source down" in body["error"]
    assert body["data"]["price"] == 1900.5, "the last good value is still served, labelled as cached"


def test_no_cache_and_no_source_gives_503_not_fake_data(client):
    login(client)
    client.app.state.external_sources["fake"].fetch = lambda k: (_ for _ in ()).throw(ConnectionError("source down"))
    r = _get(client, "NEVER-SEEN")
    assert r.status_code == 503
    body = r.json()
    assert body["code"] == "external_unavailable" and body["cached"] is None
    assert "data" not in body, "no fabricated market data may be returned"


def test_expired_cache_is_not_served(client):
    login(client)
    _get(client, "OLD")
    client.app.state.external_sources["fake"].fetch = lambda k: (_ for _ in ()).throw(ConnectionError("down"))
    from hail.models import CachedItem
    from hail.util import utcnow
    SessionLocal = client.app.state.SessionLocal
    with SessionLocal() as db:
        for item in db.query(CachedItem).all():
            item.retain_until = utcnow() - timedelta(seconds=1)
        db.commit()
        assert purge_expired(db) == 1
    r = _get(client, "OLD")
    assert r.status_code == 503


def test_market_source_must_be_known_and_scope_checked(env, client):
    login(client)
    assert client.get("/api/market/nope/X").status_code == 403
    from conftest import make_user
    make_user(env, "viewer", "member")
    u = client.post("/api/auth/login", json={"username": "viewer", "password": "user-password-1"}).json()
    client.headers.update({"X-CSRF-Token": u["csrf_token"]})
    assert client.get("/api/market/fake/X").status_code == 200


def test_cache_module_direct_behaviour(env):
    calls = {"n": 0}

    def flaky(key):
        calls["n"] += 1
        if calls["n"] > 1:
            raise ConnectionError("offline")
        return {"v": calls["n"]}

    src = ExternalSource("unit", flaky)
    with env.SessionLocal() as db:
        first = src.get(db, "k")
        second = src.get(db, "k")
        assert first["is_live"] is True
        assert second["is_live"] is False and second["data"] == {"v": 1} and second["age_seconds"] >= 0
        try:
            src.get(db, "other")
            raised = False
        except ExternalUnavailable:
            raised = True
        assert raised
