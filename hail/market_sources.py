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
from datetime import datetime, timedelta, timezone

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


def yahoo_fetch(key: str) -> dict:
    """Cached-key dispatcher: 'quote:<symbol>', 'chart:<symbol>:<interval>:<days>' or a bare symbol."""
    kind, _, rest = key.partition(":")
    if kind == "quote":
        return yahoo_quote(rest)
    if kind == "chart":
        symbol, interval, days = rest.rsplit(":", 2)
        return yahoo_chart(symbol, interval, int(days))
    return yahoo_quote(key)


def make_yahoo_source(retention=timedelta(minutes=15)) -> ExternalSource:
    return ExternalSource("yahoo", yahoo_fetch, retention=retention)


def _yahoo_chart(symbol: str, interval: str, query: str) -> dict:
    url = ("https://query2.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(symbol, safe="")
           + f"?interval={interval}&{query}&includeAdjustedClose=true")
    req = urllib.request.Request(url, headers=USER_AGENT)
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    result = (payload.get("chart") or {}).get("result")
    if not result:
        raise ConnectionError("no data for this symbol/interval/range")
    result = result[0]
    stamps = result.get("timestamp") or []
    quote = (result["indicators"].get("quote") or [{}])[0]
    adj = (result["indicators"].get("adjclose") or [{}])[0].get("adjclose")
    rows = []
    for i, ts in enumerate(stamps):
        o, h, l, c = (quote.get(k, [None] * len(stamps))[i] for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c):
            continue
        rows.append({"t": int(ts), "o": o, "h": h, "l": l, "c": c, "v": (quote.get("volume") or [0] * len(stamps))[i],
                     "a": adj[i] if adj and i < len(adj) else None})
    if not rows:
        raise ConnectionError("empty price series")
    return {"symbol": symbol, "interval": interval, "currency": result.get("meta", {}).get("currency"),
            "exchange": result.get("meta", {}).get("fullExchangeName"), "rows": rows}


def yahoo_chart(symbol: str, interval: str, period_days: int) -> dict:
    """Daily or intraday OHLCV history from Yahoo Finance (key: the chart API needs none).

    `period_days` is converted to a date window so the call is deterministic and cacheable."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=period_days)
    query = (f"period1={int(start.timestamp())}&period2={int(end.timestamp()) + 86400}")
    return _yahoo_chart(symbol, interval, query)


def fred_fetch(key: str) -> dict:
    """Cached-key dispatcher: 'series:<id>:<limit>' (history) or a bare series id (latest observation)."""
    kind, _, rest = key.partition(":")
    if kind == "series":
        series_id, _, limit = rest.partition(":")
        return fred_observations(series_id, int(limit or 24))
    return fred_latest(key)


def make_fred_source(retention=timedelta(hours=6)) -> ExternalSource:
    return ExternalSource("fred", fred_fetch, retention=retention)


def fred_observations(series_id: str, limit: int = 24) -> dict:
    """Most recent observations of a FRED series, oldest first (for sparklines). Key: FRED_API_KEY."""
    key = _api_key("FRED_API_KEY")
    url = ("https://api.stlouisfed.org/fred/series/observations?" +
           urllib.parse.urlencode({"series_id": series_id, "api_key": key, "file_type": "json",
                                   "sort_order": "desc", "limit": limit}))
    obs = list(reversed(_get_json(url)["observations"]))
    points = [{"date": o["date"], "value": None if o["value"] in (".", "") else float(o["value"])} for o in obs]
    return {"series_id": series_id, "points": points}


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


def make_twelvedata_source(retention=timedelta(minutes=5)) -> ExternalSource:
    return ExternalSource("twelvedata", lambda key: twelvedata_quote(key.removeprefix("quote:")), retention=retention)
