> Historical record: this report was written during the foundations phase, before the product was
> named **TradeMind — Made by HAIL** (it was then called "HAIL ENTERPRISE"). Test counts and file
> paths reflect that phase; the current suite is described in `docs/ACCEPTANCE_TESTS.md`.

# HAIL ENTERPRISE — Phase report: foundations

Date: 2027-01-02 · Version 0.1.0 · Scope: mandatory architectural addendum (hosting, memory, agent autonomy)

## Summary

The foundations are built and verified: one backend with one database, a shared organisational
intelligence memory, dual-mode agent autonomy behind a structured tool API, browser and desktop
clients that share the backend, and a deployment kit for a private LAN with internal TLS.

**All 21 acceptance tests pass** (33 automated tests in total) on the development stack
(Python 3.12, SQLite, in-process ASGI, fake AI providers and market source). Items that need
real infrastructure — a live TLS handshake on the LAN, a PostgreSQL connection, container start —
are configuration-validated and documented but **not** claimed as verified.

## Files created (3,755 lines of Python + web client + deployment kit)

| Area | Files |
|---|---|
| Core | `hail/config.py` (env settings, production validation), `db.py`, `models.py`, `security.py` (PBKDF2, revocable sessions, CSRF), `permissions.py`, `audit.py`, `util.py` |
| Memory | `hail/memory/pipeline.py` (validation → normalisation → provenance → quality → classification → permission → storage → indexing; versioned documents), `retrieval.py` (permission-verified search, source references, audited agent retrieval), `analytical.py` (DuckDB + Parquet), `training.py` (curated datasets with lineage), `cache.py` (labelled external cache) |
| AI switching | `hail/providers.py` (primary / secondary / task-specific registry, quota & rate-limit detection, fallback, `ModelReport`), `providers_http.py` (OpenAI-compatible adapter; keys only from env) |
| Agents | `hail/agents/tools.py` (structured tool API, always-approve list), `runtime.py` (resumable tasks, Mode A / Mode B, approvals, cancellation, timeouts, concurrency limits, audit) |
| API | `hail/api/app.py` (auth guard on every `/api/*` except login/health, CSRF, login throttle, security headers, routers, error codes), `schemas.py`, `hail/__main__.py` |
| Clients | `hail/web/index.html` (browser client), `hail/desktop/` (Tkinter desktop client over the same API, no local database) |
| Market | `hail/market_sources.py` (Yahoo chart source behind the cache) |
| Tests | `tests/` — 5 files, 33 tests |
| Docs | `docs/ARCHITECTURE.md`, `SECURITY.md`, `OFFLINE_BEHAVIOUR.md`, `ACCEPTANCE_TESTS.md` |
| Deploy | `deploy/README.md`, `deploy/create_internal_ca.sh` (validated with `openssl verify`), `deploy/hail.service`, `Dockerfile`, `docker-compose.yml`, `.env.example` |

## Tests executed

`python -m pytest -o addopts="" -q` → **33 passed**, repeated three times with the same result.

| Group | Tests | Result |
|---|---|---|
| HOSTING 1–6 | private bind by default / public bind refused; every endpoint requires auth (every route × method); browser + desktop share one backend; TLS + production config; sessions, CSRF, logout, login throttle; health + security headers | 7 pass |
| MEMORY 1–7 | retention pipeline stages; versioned storage with per-version files; retrieval with source references; organisation/project/restricted permissions; curated training datasets only; analytics store offline; retention expiry + audit | 7 pass |
| AGENT AUTONOMY 1–8 | Mode A approval with action/target/expected changes/permission/risks; Mode B reversible autonomy; always-approve list in both modes; identity, scopes, tool API; cancellation + timeouts; limits/queues/concurrency; complete per-task audit; model switching with honest reporting | 10 pass |
| Offline | cached data labelled with age/source; 503 (no fabricated data) when no cache; expired cache not served | 5 pass |
| Adapters | HTTP provider error classification, API key never leaked, env-based registry, market source parsing | 4 pass |

## Defects found and fixed during verification

Recorded because they were real faults in the first draft, caught by the tests:

1. `verify_password` argument order was swapped — no user could log in.
2. JSON columns were re-assigned the same dict object, so SQLAlchemy silently dropped later
   agent-step outputs (`task.outputs`, `task.plan`).
3. Approving an approval belonging to a cancelled task resurrected the task; cancellations from
   another session were not seen by a running task (stale object).
4. `ApprovalRequest.risks` was a text column receiving a list (insert failed).
5. Early 401/403 responses from the auth middleware lacked the security headers.
6. The internal-CA script wrote one `subjectAltName` line per IP (invalid extension file).
7. `python -m hail` crashed instead of exiting with a configuration error on invalid env values.
8. Web client `<label>` elements were not associated with their inputs.

Design changes made while verifying: agent scopes are checked against the **whole plan** at
submission (not only step by step); in Mode A, calling an external AI provider is treated as a
consequential step (data leaves the LAN) and needs approval.

## Limitations

- **Not exercised here** (no LAN, PostgreSQL or Docker in the build environment): live TLS
  handshake, PostgreSQL connection, container start. Configuration validation and the certificate
  chain are verified; the deployment guide lists the checks to run on the LAN.
- Retrieval is keyword-based; semantic retrieval is an extension point, not implemented.
- A step timeout cancels the step's future but cannot kill a running thread; a stuck handler holds
  a worker slot until it returns.
- The desktop client's Tkinter GUI could not be launched headless here; its HTTP client was tested
  against the real backend in-process.
- No real AI provider credentials were used: switching is verified with fake providers and an
  HTTP adapter tested with stubbed responses.

## Next task

Integrate the terminals (Global · Markets · Macro · Quant) on top of these foundations — one
terminal at a time, each backed by the memory, market and agent surfaces already in place — and
run the LAN deployment checklist (`deploy/README.md` §5).
