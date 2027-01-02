# Deployment guide — Render + Neon (TradeMind — Made by HAIL)

Topology: members access one central backend over the internet. GitHub holds the code, Render
runs the backend behind TLS, Neon holds the shared PostgreSQL database. Nobody's PC is a server,
and there is one production database for the whole organisation.

```
https://<service>.onrender.com  ──▶  Render web service (python -m hail, port $PORT)  ──▶  Neon (PostgreSQL, TLS)
```

## 1. Prerequisites

- GitHub repository `Quantforexe/TRADE-MIND-Quant-trminal` (this project at the repository root).
- A Neon project. In the Neon console open the branch, choose **Connect → Connection pooling**,
  copy the string and change the scheme to `postgresql+psycopg://` (keep `sslmode=require`).
- API keys you want enabled (FRED, Twelve Data, GLM). Missing keys only disable that source.

## 2. Render settings (dashboard)

Either apply the Blueprint once (**New → Blueprint**, select the repository) or enter these
values manually on the existing web service:

| Setting | Value |
|---|---|
| Runtime | Python (`PYTHON_VERSION` = `3.12.16`) |
| **Root directory** | *(empty — the project is at the repository root)* |
| Build command | `pip install --upgrade pip && pip install -r requirements.txt` |
| Pre-deploy command | `python -m hail.initdb` |
| Start command | `python -m hail` |
| Health check path | `/api/health` |
| Auto-deploy | on (deploys from `main`) |

Environment variables (dashboard → Environment):

| Key | Value |
|---|---|
| `HAIL_DATABASE_URL` | the Neon pooled string (`postgresql+psycopg://…?sslmode=require`) — secret |
| `HAIL_SECRET_KEY` | generate once (`python -c "from hail.config import generate_secret; print(generate_secret())"`) — secret |
| `HAIL_ADMIN_PASSWORD` | your chosen long administrator password — secret (creates user `admin` on first start) |
| `FRED_API_KEY`, `TWELVEDATA_API_KEY`, `GLM_API_KEY` | the keys — secrets |
| `HAIL_ENV` `HAIL_HOST` `HAIL_ALLOW_PUBLIC` `HAIL_TLS_TERMINATED_UPSTREAM` `HAIL_ADMIN_USERNAME` `HAIL_DOCUMENTS_DIR` `HAIL_ANALYTICS_DIR` `HAIL_AI_PROVIDERS` | exactly as in `render.yaml` |

`render.yaml` contains no secret values: entries marked `sync: false` are typed into the dashboard
when the Blueprint is applied; `HAIL_SECRET_KEY` uses `generateValue: true`.

## 3. What happens on deploy

1. Build installs the pinned dependencies (`requirements.txt`).
2. Pre-deploy runs `python -m hail.initdb`: connects to Neon over TLS, creates any missing
   tables (13 on a fresh database), creates the administrator if the username does not exist.
   Repeatable; it never alters or drops tables.
3. Start runs `python -m hail`: production validation (secret, admin password, PostgreSQL,
   TLS-proxy mode), binds `0.0.0.0:$PORT` behind Render's proxy, creates missing tables again
   (no-op) and serves `/api/health`.

## 4. Verify after the first deploy

```bash
curl -s https://<service>.onrender.com/api/health          # {"status":"ok","product":"TradeMind",...}
curl -s -o /dev/null -w "%{http_code}\n" https://<service>.onrender.com/api/memory/search?q=x   # 401
```

Then sign in at `https://<service>.onrender.com/` as `admin` with `HAIL_ADMIN_PASSWORD`, create
users (**Admin → Create user**) and projects, and share the URL with members. Every member uses
their own account; the desktop client points at the same URL
(`HAIL_URL=https://<service>.onrender.com python -m hail.desktop`).

## 5. Database maintenance

- **Backups:** Neon keeps point-in-time history for the branch (see Neon docs for the retention
  of your plan); no application-level backup job is required.
- **Schema changes:** `create_all` only adds tables. Before changing an existing table introduce
  Alembic (`alembic init`, autogenerate a revision, run `alembic upgrade head` as the pre-deploy
  command) so every environment applies the same ordered migrations.
- **Connection handling:** the pooled endpoint is used with `prepare_threshold=0` (pooler
  compatibility), `pool_pre_ping`, 5 connections + 5 overflow. If you move to the direct
  (non-pooled) endpoint, keep `sslmode=require`.

## 6. Known limitations on Render

- **Ephemeral disk:** document *file copies* and **Parquet analytics datasets** live in `/tmp`
  and are lost on every deploy/restart. Document content itself is stored in Neon and is safe.
  For durable analytics either attach a Render Disk (paid; mount at `/var/lib/hail` and point
  `HAIL_ANALYTICS_DIR`/`HAIL_DOCUMENTS_DIR` there) or move analytics into PostgreSQL (future work).
- **Single instance:** the login throttle and agent queue are in-memory per instance; scale to
  multiple instances only after moving them to the database.
- **Free plans sleep:** the first request after idle takes ~30–60 s; the health check covers this.
- Administrative endpoints are protected by role, not by network. Do not share the admin account;
  create per-user accounts with the `researcher`/`member` roles.

## 7. Self-hosted alternative (private LAN)

`Dockerfile`, `docker-compose.yml` and [deploy/README.md](../deploy/README.md) describe a
single-host LAN deployment with the internal certificate authority. Use either that **or**
Render — not both against the same database.
