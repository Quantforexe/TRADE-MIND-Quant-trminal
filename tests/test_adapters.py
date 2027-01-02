"""Adapters (HTTP AI provider, market source) — logic tested without network access."""

import io
import json
import urllib.error

import pytest

from hail.market_sources import make_yahoo_source, yahoo_quote
from hail.providers import ProviderRegistry, QuotaExceededError, RateLimitedError
from hail.providers_http import HTTPProvider, providers_from_env


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code: int, body: str):
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(body.encode()))


def test_http_provider_success_and_error_classification(monkeypatch):
    monkeypatch.setenv("HAIL_AI_KEY", "secret-key")
    seen = {}

    def opener(req, timeout):
        seen["auth"] = req.headers.get("Authorization")
        seen["body"] = json.loads(req.data)
        return _Resp(json.dumps({"choices": [{"message": {"content": "Answer."}}]}).encode())

    p = HTTPProvider("primary", "model-x", "https://api.internal/v1/chat/completions", "HAIL_AI_KEY", opener=opener)
    assert p.complete([{"role": "user", "content": "hi"}]) == "Answer."
    assert seen["auth"] == "Bearer secret-key" and seen["body"]["model"] == "model-x"
    monkeypatch.setattr(p, "_opener", lambda req, timeout: (_ for _ in ()).throw(_http_error(429, "slow down")))
    with pytest.raises(RateLimitedError):
        p.complete([])
    monkeypatch.setattr(p, "_opener", lambda req, timeout: (_ for _ in ()).throw(_http_error(429, "quota exceeded")))
    with pytest.raises(QuotaExceededError):
        p.complete([])
    # z.ai style: HTTP 429 with error 1113 means no balance — a quota problem, not throttling
    monkeypatch.setattr(p, "_opener", lambda req, timeout: (_ for _ in ()).throw(_http_error(
        429, '{"error":{"code":"1113","message":"Insufficient balance or no resource package."}}')))
    with pytest.raises(QuotaExceededError):
        p.complete([])
    monkeypatch.setattr(p, "_opener", lambda req, timeout: (_ for _ in ()).throw(urllib.error.URLError("down")))
    with pytest.raises(ConnectionError):
        p.complete([])
    monkeypatch.delenv("HAIL_AI_KEY")
    with pytest.raises(QuotaExceededError):
        HTTPProvider("x", "m", "https://x", "HAIL_AI_KEY", opener=opener).complete([])


def test_http_provider_error_messages_never_contain_the_key(monkeypatch):
    monkeypatch.setenv("HAIL_AI_KEY", "top-secret-value")
    p = HTTPProvider("primary", "m", "https://x", "HAIL_AI_KEY",
                     opener=lambda req, timeout: (_ for _ in ()).throw(_http_error(403, "denied")))
    try:
        p.complete([])
    except Exception as exc:
        assert "top-secret-value" not in str(exc)


def test_providers_from_env_and_registry_fallback(monkeypatch):
    monkeypatch.setenv("K1", "k1")
    monkeypatch.setenv("K2", "k2")
    monkeypatch.setenv("HAIL_AI_PROVIDERS",
                       "primary|model-a|https://a.internal/v1/chat/completions|K1;"
                       "secondary|model-b|https://b.internal/v1/chat/completions|K2;"
                       "task|model-t|https://t.internal/v1/chat/completions|K2|research_summary")
    reg = ProviderRegistry()
    assert providers_from_env(reg) == 3
    assert [p.name for p in reg.candidates()] == ["primary", "secondary"]
    assert [p.name for p in reg.candidates("research_summary")] == ["task", "primary", "secondary"]
    for p in reg.candidates():
        monkeypatch.setattr(p, "_opener", lambda req, timeout, name=p.name: (
            _Resp(json.dumps({"choices": [{"message": {"content": f"from {name}"}}]}).encode()) if name != "primary"
            else (_ for _ in ()).throw(QuotaExceededError("quota"))))
    rep = reg.complete([{"role": "user", "content": "hi"}])
    assert rep.text == "from secondary" and rep.switched and rep.reason.startswith("primary")
    with pytest.raises(ValueError):
        _bad(monkeypatch)


def _bad(monkeypatch):
    monkeypatch.setenv("HAIL_AI_PROVIDERS", "only-one-field")
    providers_from_env(ProviderRegistry())


def test_yahoo_market_source_parses_meta(monkeypatch):
    canned = {"chart": {"result": [{"meta": {"symbol": "GC=F", "regularMarketPrice": 1900.5,
                                              "regularMarketTime": 1700000000, "currency": "USD",
                                              "previousClose": 1890.0}}]}}

    def fake(req, timeout):
        assert "query2.finance.yahoo.com" in req.full_url and "GC%3DF" in req.full_url
        return _Resp(json.dumps(canned).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert yahoo_quote("GC=F")["regularMarketPrice"] == 1900.5
    src = make_yahoo_source()
    assert src.name == "yahoo" and src.retention.total_seconds() == 900
