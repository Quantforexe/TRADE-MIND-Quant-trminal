"""Terminal data routes: honest data statuses, caching labels, research execution, provider tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import ADMIN_PASSWORD, make_user
from hail.api.app import create_app
from hail.config import Settings
from hail.api.terminal import market_state, trading_sessions
from hail.memory.cache import ExternalSource
from hail.models import AuditEvent
from hail.permissions import ROLE_SCOPES
from hail.research import monte_carlo
from datetime import datetime, timezone


class FakeYahoo:
    name, calls = "yahoo", {}

    def __init__(self):
        self.up = True

    def fetch(self, key: str) -> dict:
        self.calls[key] = self.calls.get(key, 0) + 1
        if not self.up:
            raise ConnectionError("unreachable")
        if key == "quote:EURUSD=X":
            return {"symbol": "EURUSD=X", "regularMarketPrice": 1.1, "previousClose": 1.0,
                    "regularMarketTime": 1_700_000_000, "currency": "USD"}
        if key == "quote:GBPUSD=X":
            raise ConnectionError("provider error: 401 api_key=SECRET-KEY-VALUE")
        if key.startswith("chart:EURUSD=X:"):
            return {"symbol": "EURUSD=X", "interval": "1d", "currency": "USD",
                    "rows": [{"t": 1_700_000_000 + 86400 * i, "o": 1 + i, "h": 1 + i + 0.5, "l": 1 + i - 0.5,
                              "c": 1.1 + i, "v": 10, "a": None} for i in range(5)]}
        raise ConnectionError("no data")


class FakeFred:
    name = "fred"

    def fetch(self, key: str) -> dict:
        if key.startswith("series:DGS10:"):
            return {"series_id": "DGS10", "points": [{"date": "2026-12-29", "value": 4.9}, {"date": "2026-12-30", "value": 5.06}]}
        raise ConnectionError("HTTP 404")


@pytest.fixture
def terminal(env):
    from types import SimpleNamespace
    yahoo, fred = FakeYahoo(), FakeFred()
    app = create_app(env.settings, providers=env.providers,
                     external_sources={"yahoo": ExternalSource("yahoo", yahoo.fetch),
                                       "fred": ExternalSource("fred", fred.fetch)})
    return SimpleNamespace(app=app, yahoo=yahoo, fred=fred, settings=env.settings, SessionLocal=app.state.SessionLocal)


@pytest.fixture
def tclient(terminal):
    with TestClient(terminal.app) as c:
        yield c


def _login(c, username="admin", password=ADMIN_PASSWORD):
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def test_instrument_catalogue_and_static_assets(tclient):
    h = _login(tclient)
    r = tclient.get("/api/terminal/instruments", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["ticker"] == ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "SPX", "NDQ", "US10Y", "DXY"]
    assert body["instruments"][0]["id"] == "XAUUSD" and body["categories"]["forex"] == "Forex"
    assets = tclient.get("/static/css/terminal.css"), tclient.get("/static/js/app.js"), tclient.get("/")
    assert [a.status_code for a in assets] == [200, 200, 200]
    assert assets[0].headers["cache-control"] == "no-cache"
    assert "TRADEMIND" in assets[2].text and "text/css" in assets[0].headers["content-type"]


def test_quotes_are_live_then_cached_and_never_leak_keys(terminal, tclient):
    h = _login(tclient)
    r = tclient.get("/api/terminal/quotes?ids=EURUSD,GBPUSD,USDJPY", headers=h).json()
    by_id = {q["id"]: q for q in r["quotes"]}
    assert by_id["EURUSD"]["status"] == "live" and by_id["EURUSD"]["price"] == 1.1
    assert by_id["EURUSD"]["change"] == pytest.approx(0.1) and by_id["EURUSD"]["change_pct"] == pytest.approx(10.0)
    assert by_id["EURUSD"]["as_of"].startswith("2023-11")            # regularMarketTime converted to ISO
    assert by_id["GBPUSD"]["status"] == "unavailable" and "SECRET-KEY-VALUE" not in by_id["GBPUSD"]["error"]
    assert "api_key=***" in by_id["GBPUSD"]["error"]
    assert by_id["USDJPY"]["status"] == "unavailable" and by_id["USDJPY"]["price"] is None
    assert r["counts"] == {"live": 1, "cached": 0, "unavailable": 2}
    # within the refresh window the provider is not asked again: the copy is labelled cached with its age
    r2 = tclient.get("/api/terminal/quotes?ids=EURUSD", headers=h).json()
    assert r2["quotes"][0]["status"] == "cached" and terminal.yahoo.calls["quote:EURUSD=X"] == 1
    assert r2["quotes"][0]["price"] == 1.1
    # when the provider fails later, the retained copy is still served as cached — never as live
    terminal.yahoo.up = False
    r3 = tclient.get("/api/terminal/quotes?ids=EURUSD", headers=h).json()
    assert r3["quotes"][0]["status"] == "cached" and r3["quotes"][0]["price"] == 1.1


def test_chart_history_status_validation_and_summary(terminal, tclient):
    h = _login(tclient)
    r = tclient.get("/api/terminal/chart?id=EURUSD&interval=1d&range=1y", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "live" and len(body["rows"]) == 5
    assert body["summary"]["bars"] == 5 and body["summary"]["last_close"] == 5.1
    assert body["summary"]["period_high"] == 5.5 and body["summary"]["period_low"] == 0.5
    assert tclient.get("/api/terminal/chart?id=EURUSD&interval=1d&range=1y", headers=h).json()["status"] == "cached"
    assert tclient.get("/api/terminal/chart?id=NOPE&interval=1d&range=1y", headers=h).status_code == 400
    assert tclient.get("/api/terminal/chart?id=EURUSD&interval=2h&range=1y", headers=h).status_code == 400
    assert tclient.get("/api/terminal/chart?id=EURUSD&interval=1m&range=5y", headers=h).json()["range_applied_days"] == 8
    with TestClient(terminal.app) as anon:                                  # a client without a session
        assert anon.get("/api/terminal/chart?id=EURUSD&interval=1d&range=1y").status_code == 401


def test_macro_series_statuses(terminal, tclient):
    h = _login(tclient)
    body = tclient.get("/api/terminal/macro", headers=h).json()
    by_id = {s["id"]: s for s in body["series"]}
    assert by_id["DGS10"]["status"] == "live" and by_id["DGS10"]["latest"]["value"] == 5.06
    assert by_id["DGS10"]["change"] == pytest.approx(0.16) and by_id["DGS10"]["change_pct"] == pytest.approx(0.16 / 4.9 * 100)
    assert by_id["UNRATE"]["status"] == "unavailable" and by_id["UNRATE"]["points"] == []
    assert tclient.get("/api/terminal/macro", headers=h).json()["series"][0]["status"] == "cached"


def test_calendar_news_and_sessions_are_honest(tclient):
    h = _login(tclient)
    cal = tclient.get("/api/terminal/calendar", headers=h).json()
    assert cal["status"] == "unavailable" and cal["events"] == [] and "provider" in cal["reason"]
    news = tclient.get("/api/terminal/news", headers=h).json()
    assert news["status"] == "unavailable" and news["articles"] == []
    sess = tclient.get("/api/terminal/sessions", headers=h).json()["sessions"]
    assert [s["name"] for s in sess] == ["Sydney", "Tokyo", "London", "New York"]
    assert all(s["state"] in ("open", "closed") and 0 <= s["progress"] <= 1 for s in sess)
    # market timetable is computed from the clock
    sat = datetime(2026, 1, 3, 12, 0, tzinfo=timezone.utc)       # a Saturday
    assert market_state("fx", sat)["state"] == "closed" and market_state("crypto", sat)["state"] == "open"
    tue_ny = datetime(2026, 1, 6, 15, 0, tzinfo=timezone.utc)    # 10:00 in New York
    assert market_state("us", tue_ny)["state"] == "open"
    assert market_state("us", tue_ny.replace(hour=22))["state"] == "closed"      # 17:00 in New York


def test_research_catalog_tables_and_real_backtest_execution(terminal, tclient):
    make_user(terminal, "researcher1", "researcher")
    h = _login(tclient)
    cat = tclient.get("/api/terminal/research/catalog", headers=h).json()
    assert cat["engine"]["available"] is True and cat["engine"]["model_version"].startswith("qml-h1-detector/")
    assert {p["id"] for p in cat["projects"]} >= {"qml-edge", "fx-factor"}
    assert cat["tables"]["qml_pooled_statistics"]["rows"] == 20
    rows = tclient.get("/api/terminal/research/tables/qml_pooled_statistics", headers=h).json()["rows"]
    assert rows and rows[0]["env"] in ("meanrev", "mixed", "no_edge", "trend", "volcluster")
    assert tclient.get("/api/terminal/research/tables/secret", headers=h).status_code == 404
    # a member may read but not run; a researcher runs a study that genuinely executes
    mk = tclient.post("/api/admin/users", headers=h, json={"username": "member9", "password": "member-pass-1", "role": "member"})
    assert mk.status_code == 201
    mh = _login(tclient, "member9", "member-pass-1")
    body = {"environment": "mixed", "seed": 1, "years": 1, "risk": 0.01, "sl_atr": 1.0, "tp_atr": 1.0, "variant": "wick"}
    assert "research:run" not in ROLE_SCOPES["member"] and "research:read" in ROLE_SCOPES["member"]
    assert tclient.get("/api/terminal/research/catalog", headers=mh).status_code == 200
    denied = tclient.post("/api/terminal/research/backtests", headers=mh, json=body)
    assert denied.status_code == 403, denied.text
    rh = _login(tclient, "researcher1", "user-password-1")
    r = tclient.post("/api/terminal/research/backtests", headers=rh, json=body)
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["executed"] is True and run["bars"] == 6003 and run["engine"].startswith("quant_research")
    assert isinstance(run["n_trades"], int) and isinstance(run["metrics"]["expectancy_r"], (int, float))
    assert run["monte_carlo"]["status"] in ("live", "unavailable") and "not evidence of real-market" in run["caveat"]
    runs = tclient.get("/api/terminal/research/runs", headers=mh).json()["runs"]
    assert len(runs) == 1 and runs[0]["created_by"] == "researcher1" and runs[0]["executed"] is True
    detail = tclient.get(f"/api/terminal/research/runs/{run['id']}", headers=h).json()
    assert detail["parameters"]["years"] == 1 and detail["created_by"] == "researcher1"
    with terminal.SessionLocal() as db:
        ev = db.query(AuditEvent).filter_by(action="research.backtest.run").one()
        assert ev.actor_id == "2" and ev.details["environment"] == "mixed"
    bad = tclient.post("/api/terminal/research/backtests", headers=rh, json={**body, "years": 500})
    assert bad.status_code == 422


def test_monte_carlo_is_computed_from_the_sample():
    out = monte_carlo([0.9, -1.0] * 20, 0.01, 5000.0, n_sims=200)
    assert out["status"] == "live" and out["n_trades"] == 40
    assert 0 <= out["p_ruin"] <= 1 and out["final_q05"] <= out["final_q50"] <= out["final_q95"]
    assert monte_carlo([0.5] * 3, 0.01, 5000.0)["status"] == "unavailable"


def test_provider_connection_test_is_admin_only_and_labels_everything(terminal, tclient):
    make_user(terminal, "member1", "member")
    mh = _login(tclient, "member1", "user-password-1")
    assert tclient.post("/api/admin/providers/test", headers=mh).status_code == 403
    h = _login(tclient)
    body = tclient.post("/api/admin/providers/test", headers=h).json()
    by_name = {t["provider"]: t for t in body["tests"]}
    assert by_name["Yahoo Finance"]["status"] == "live" and by_name["Yahoo Finance"]["ms"] >= 0
    assert by_name["FRED"]["status"] == "live" and by_name["FRED"]["sample"] == {"value": 5.06, "date": "2026-12-30"}
    assert by_name["Twelve Data"]["status"] == "unavailable"            # not configured in this app
    assert body["ai"] == [] and body["include_ai"] is False          # AI completions are never spent implicitly
    ai_body = tclient.post("/api/admin/providers/test?include_ai=true", headers=h).json()
    assert ai_body["ai"][0]["status"] == "live" and ai_body["ai"][0]["model_id"] == "model-a"
    assert tclient.post("/api/admin/providers/test", headers=h).json()["cached"] is True
    status = tclient.get("/api/terminal/providers", headers=h).json()
    assert {m["id"]: m["status"] for m in status["market"]}["twelvedata"] == "unavailable"
    assert status["ai_configured"] is True and "model-a" in {a["model_id"] for a in status["ai"]}
    text = tclient.get("/api/terminal/providers", headers=h).text
    assert "credential_env" in text and "=" not in text             # names only, never credential values
    with TestClient(terminal.app) as anon:
        assert anon.post("/api/admin/providers/test").status_code == 401
