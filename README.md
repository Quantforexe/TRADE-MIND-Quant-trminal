# TradeMind — Made by HAIL

**TradeMind** (by **Quantforexe**) is the trading and market-intelligence terminal. **HAIL** ("HAIL
AI infrastructure") is the underlying technology: one backend with a shared organisational
intelligence memory, dual-mode agent autonomy and AI model switching. The internal Python package
keeps the name `hail`; the product you see is TradeMind.

```
Browser / desktop clients (members, anywhere)  ──HTTPS──▶  Render (TradeMind backend)  ──TLS──▶  Neon (PostgreSQL)
                                                         │
                                                         └─▶ AI providers (GLM) · market data (Twelve Data, Yahoo) · macro (FRED)
```

## Repository layout

```
.
├── hail/                      TradeMind backend (package name kept as `hail`)
│   ├── api/                   FastAPI app: auth guard on every route, CSRF, routers
│   ├── agents/                structured tool API + resumable dual-mode agent runtime
│   ├── memory/                versioned documents, retrieval with source refs, DuckDB/Parquet analytics,
│   │                          curated training datasets, labelled external-data cache
│   ├── providers*.py          AI model registry (primary / secondary / task-specific) + HTTP adapter
│   ├── market_sources.py      Yahoo, FRED and Twelve Data sources behind the cache
│   ├── config.py db.py models.py security.py permissions.py audit.py
│   ├── initdb.py              python -m hail.initdb  (create missing tables, seed admin)
│   ├── web/index.html         browser client   ·   desktop/  desktop client (same API, no local DB)
├── modules/quant-research/    quant research module (`quant_research`: QML, key levels, synthetic data, event studies)
├── tests/                     40 automated tests (21 acceptance tests, offline, adapters, hygiene)
├── scripts/check_sources.py   one-request credential check · scripts/package.py  zip without secrets
├── render.yaml                Render Blueprint (the single cloud deployment config)
├── requirements.txt           pinned runtime dependencies
├── Dockerfile, docker-compose.yml, deploy/   self-hosted (private LAN) alternative
└── docs/                      ARCHITECTURE · SECURITY · OFFLINE_BEHAVIOUR · ACCEPTANCE_TESTS · DEPLOYMENT
```

## Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt "psycopg[binary]" pytest httpx
cp .env.example .env            # fill in what you need locally; SQLite works with no credentials
python -m pytest -o addopts="" -q          # 40 tests
python -m hail                              # http://127.0.0.1:8080  (admin created if HAIL_ADMIN_PASSWORD is set)
python -m hail.desktop                      # desktop client (Tkinter), same backend
python scripts/check_sources.py             # optional: verify FRED / Twelve Data / GLM credentials
```

Tests never read your `.env`. The browser client needs no build step.

## Environment variables

| Variable | Purpose | Where |
|---|---|---|
| `HAIL_DATABASE_URL` | SQLite locally; `postgresql+psycopg://…?sslmode=require` (Neon) in production | local `.env` / Render secret |
| `HAIL_SECRET_KEY` | session secret (≥32 chars in production) | Render: generated |
| `HAIL_ADMIN_USERNAME`, `HAIL_ADMIN_PASSWORD` | initial administrator, created on first start if absent | Render secret |
| `HAIL_ENV=production`, `HAIL_HOST=0.0.0.0`, `HAIL_ALLOW_PUBLIC=1`, `HAIL_TLS_TERMINATED_UPSTREAM=1` | cloud topology (Render terminates TLS) | render.yaml |
| `PORT` | injected by Render (used when `HAIL_PORT` is unset) | Render |
| `FRED_API_KEY`, `TWELVEDATA_API_KEY` | macro and market data (optional; a missing key disables only that source) | Render secrets |
| `GLM_API_KEY` + `HAIL_AI_PROVIDERS` | AI providers: `role\|model\|endpoint\|key-var` entries separated by `;` | Render secret + render.yaml |
| `HAIL_DOCUMENTS_DIR`, `HAIL_ANALYTICS_DIR` | file copies of document versions; Parquet analytics | render.yaml (`/tmp`, ephemeral) |

Secrets live only in your local `.env` (git-ignored) and in Render's environment variables. The
repository is public: never commit credentials. `tests/test_repo_hygiene.py` fails if one appears.

## Database: Neon PostgreSQL

- Connection uses the **pooled** endpoint with TLS (`sslmode=require`); psycopg prepared
  statements are disabled for the pooler; connections are pre-pinged and pooled (5 + 5).
- Schema: `python -m hail.initdb` creates the 13 missing tables and the administrator. It is
  additive and repeatable — it never alters or drops existing tables or data. Render runs it
  before every deploy; the service also creates missing tables on start.
- Schema **changes** to existing tables are not handled by `create_all`; introduce Alembic
  migrations before the first such change (see docs/DEPLOYMENT.md).

## Deploy on Render

Everything is in [`render.yaml`](render.yaml) and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): root
directory = repository root, `pip install -r requirements.txt`, `python -m hail`, health check
`/api/health`. Secrets are entered in the Render dashboard (the Blueprint marks them `sync: false`).

## Agents, data and honesty

Agents act only through registered tools. Mode A needs approval for consequential steps; Mode B
runs reversible authorised actions. Deleting records, overwriting protected documents, changing
permissions/configuration/credentials, exporting or publishing, restricted collections and
irreversible actions always need approval. Live data is labelled live; cached data is labelled
with its age; unavailable data returns an error — nothing is simulated or fabricated. Every task
reports which AI model actually answered; if no provider is available the task pauses.

## Documentation

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/SECURITY.md](docs/SECURITY.md) ·
[docs/OFFLINE_BEHAVIOUR.md](docs/OFFLINE_BEHAVIOUR.md) · [docs/ACCEPTANCE_TESTS.md](docs/ACCEPTANCE_TESTS.md) ·
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) · [modules/quant-research/README.md](modules/quant-research/README.md)
