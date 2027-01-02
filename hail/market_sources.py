"""External market data sources behind the labelled cache.

Each source returns a small JSON payload; the cache layer decides whether
the result is live or a cached copy and labels it accordingly.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta

from .memory.cache import ExternalSource

USER_AGENT = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) HAIL-Enterprise/0.1"}
QUOTE_FIELDS = ("symbol", "regularMarketPrice", "regularMarketTime", "currency", "previousClose")


def yahoo_quote(symbol: str) -> dict:
    url = ("https://query2.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(symbol, safe="")
           + "?interval=1d&range=1d")
    req = urllib.request.Request(url, headers=USER_AGENT)
    with urllib.request.urlopen(req, timeout=10) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    meta = payload["chart"]["result"][0]["meta"]
    return {k: meta.get(k) for k in QUOTE_FIELDS}


def make_yahoo_source(retention=timedelta(minutes=15)) -> ExternalSource:
    return ExternalSource("yahoo", yahoo_quote, retention=retention)


def _get_json(url: str, headers: dict | None = None, timeout: float = 10.0) -> dict:
    """Fetch JSON. Error messages never include the URL (it may carry an API key)."""
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ConnectionError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ConnectionError(f"unreachable ({getattr(exc, 'reason', exc)})") from exc
    except ValueError as exc:
        raise ConnectionError("invalid JSON response") from exc


def _api_key(env: str) -> str:
    key = os.environ.get(env, "")
    if not key:
        raise ConnectionError(f"{env} not configured")
    return key


def fred_latest(series_id: str) -> dict:
    """Latest observation of a FRED series (macro data). Key: FRED_API_KEY."""
    key = _api_key("FRED_API_KEY")
    url = ("https://api.stlouisfed.org/fred/series/observations?" +
           urllib.parse.urlencode({"series_id": series_id, "api_key": key, "file_type": "json",
                                   "sort_order": "desc", "limit": 1}))
    obs = _get_json(url)["observations"][0]
    value = None if obs["value"] in (".", "") else float(obs["value"])
    return {"series_id": series_id, "date": obs["date"], "value": value}


def twelvedata_quote(symbol: str) -> dict:
    """Latest quote from Twelve Data (fx, commodities, equities). Key: TWELVEDATA_API_KEY."""
    key = _api_key("TWELVEDATA_API_KEY")
    url = "https://api.twelvedata.com/quote?" + urllib.parse.urlencode({"symbol": symbol, "apikey": key})
    data = _get_json(url)
    if data.get("status") == "error" or "code" in data:
        raise ConnectionError(f"provider error: {data.get('code', 'unknown')}")
    return {k: data.get(k) for k in ("symbol", "name", "currency", "open", "high", "low", "close",
                                     "previous_close", "datetime")}


def make_fred_source(retention=timedelta(hours=6)) -> ExternalSource:
    return ExternalSource("fred", fred_latest, retention=retention)


def make_twelvedata_source(retention=timedelta(minutes=5)) -> ExternalSource:
    return ExternalSource("twelvedata", twelvedata_quote, retention=retention)
