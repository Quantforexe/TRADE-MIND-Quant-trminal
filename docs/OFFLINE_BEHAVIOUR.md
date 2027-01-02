# Offline behaviour — TradeMind (Made by HAIL)

External dependencies (market data providers, AI providers) fail independently. The system must
stay useful and must never misrepresent what it knows.

## Market data (`GET /api/market/{source}/{key}`)

| Situation | Response |
|---|---|
| Provider reachable | `200`, `is_live: true`, `presented_as: "live"`, `fetched_at` = now, `age_seconds: 0` |
| Provider down, cached copy within retention | `200`, `is_live: false`, `presented_as: "cached"`, `stale: true`, `fetched_at` = original time, `age_seconds`, `error` = reason, `data` = last good value |
| Provider down, no usable cache | `503` `external_unavailable`, `cached: null` — **no data is fabricated** |

Both clients render cached data with an explicit **CACHED — NOT live · fetched Ns ago** label.
The browser never caches API responses (`Cache-Control: no-store`).

## AI providers

- Quota exhaustion, rate limiting and outages are classified; the registry switches to the next
  candidate (task-specific → primary → secondary) and records every attempt.
- The task and the UI show the provider/model that **actually** answered, and whether a switch
  happened and why.
- If every candidate fails the agent task becomes `paused_external`; it produces no text and
  reports `model_used: null`. When the provider returns, `POST /api/agents/tasks/{id}/run`
  resumes the task.

## Local-first components

Organisational memory, retrieval, analytics (DuckDB/Parquet), audit and permissions work with
no network at all. Only market data and AI model calls depend on external services.
