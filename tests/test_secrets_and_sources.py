"""Project secrets file (.env loader), new data sources, and the schema init command."""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

from hail.config import Settings, load_env_file
from hail.initdb import main as initdb_main, redact
from hail.market_sources import fred_latest, make_fred_source, make_twelvedata_source, twelvedata_quote

FAKE_KEY = "FAKE-KEY-DO-NOT-LEAK-123"


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_env_file_loaded_and_environment_wins(tmp_path, monkeypatch):
    env = tmp_path / "hail.env"
    env.write_text('# comment\n\nA_KEY="quoted value"\nB_KEY=plain\nEMPTY=\n')
    monkeypatch.delenv("A_KEY", raising=False)
    monkeypatch.setenv("B_KEY", "from-environment")
    monkeypatch.setenv("HAIL_ENV_FILE", str(env))
    assert load_env_file() == 2, "only variables missing from the environment are loaded (A_KEY, EMPTY)"
    import os
    assert os.environ["A_KEY"] == "quoted value" and os.environ["B_KEY"] == "from-environment"
    assert os.environ["EMPTY"] == ""
    assert load_env_file(str(tmp_path / "missing.env")) == 0
    # Settings.from_env picks up values from the file
    env.write_text("HAIL_PORT=9123\nHAIL_RETENTION_DAYS=30\n")
    monkeypatch.delenv("HAIL_PORT", raising=False)
    monkeypatch.delenv("HAIL_RETENTION_DAYS", raising=False)
    s = Settings.from_env(validate=False)
    assert s.port == 9123 and s.default_retention_days == 30


def _stub(monkeypatch, payload, fail=None, seen=None):
    def fake(req, timeout=None):
        if seen is not None:
            seen.append(req.full_url)
        if fail:
            raise fail
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake)


def test_fred_and_twelvedata_sources_parse(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", FAKE_KEY)
    monkeypatch.setenv("TWELVEDATA_API_KEY", FAKE_KEY)
    seen = []
    _stub(monkeypatch, {"observations": [{"date": "2027-01-02", "value": "4.12"}]}, seen=seen)
    assert fred_latest("DGS10") == {"series_id": "DGS10", "date": "2027-01-02", "value": 4.12}
    assert "series_id=DGS10" in seen[0] and FAKE_KEY in seen[0], "key is sent as a query parameter"
    _stub(monkeypatch, {"status": "ok", "symbol": "XAU/USD", "close": "2645.10", "currency": "USD"})
    q = twelvedata_quote("XAU/USD")
    assert q["symbol"] == "XAU/USD" and q["close"] == "2645.10"
    assert make_fred_source().name == "fred" and make_twelvedata_source().name == "twelvedata"


def test_source_errors_never_expose_the_key(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", FAKE_KEY)
    monkeypatch.setenv("TWELVEDATA_API_KEY", FAKE_KEY)
    _stub(monkeypatch, {}, fail=urllib.error.HTTPError("https://x?" + FAKE_KEY, 400, "bad", {}, io.BytesIO(b"")))
    for fn, arg in ((fred_latest, "DGS10"), (twelvedata_quote, "XAU/USD")):
        with pytest.raises(ConnectionError) as exc:
            fn(arg)
        assert FAKE_KEY not in str(exc.value), "API keys must not leak through error messages"
    _stub(monkeypatch, {"status": "error", "code": 401, "message": "invalid key"})
    with pytest.raises(ConnectionError, match="provider error: 401"):
        twelvedata_quote("XAU/USD")
    monkeypatch.delenv("FRED_API_KEY")
    with pytest.raises(ConnectionError, match="FRED_API_KEY not configured"):
        fred_latest("DGS10")


def test_initdb_creates_schema_and_redacts_password(tmp_path, monkeypatch, capsys):
    url = f"sqlite:///{tmp_path}/init.sqlite"
    monkeypatch.setenv("HAIL_DATABASE_URL", url)
    monkeypatch.setenv("HAIL_ADMIN_PASSWORD", "pw-admin-1234")
    assert initdb_main() == 0
    out = capsys.readouterr().out
    assert "tables present: 13" in out and "created now: 13" in out and "password configured" in out
    assert initdb_main() == 0 and "created now: 0" in capsys.readouterr().out, "re-run adds nothing"
    assert redact("postgresql+psycopg://hail:password@ep-pooler.neon.tech/hail") == \
        "postgresql+psycopg://hail:***@ep-pooler.neon.tech/hail"
