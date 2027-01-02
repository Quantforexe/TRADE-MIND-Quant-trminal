# Architecture — TradeMind (Made by HAIL)

Product: **TradeMind** (Quantforexe) · technology: **HAIL**. The Python package is `hail`.
Deployment: browser/desktop clients → Render (TLS edge) → backend → Neon PostgreSQL; the
same code runs self-hosted on a private LAN with the internal CA (see docs/DEPLOYMENT.md).

## Principles

1. **One backend, one database.** Browser and desktop clients hold no state beyond a session
   cookie; they render API responses. There are no competing client databases.
2. **Private by default.** The backend binds to loopback unless configured otherwise;
   `0.0.0.0` is refused without an explicit override (used only inside a container behind a
   cloud proxy); production requires TLS or a TLS-terminating proxy.
3. **Authenticate and authorise every request.** A session is required for every `/api/*`
   route except `/api/auth/login` and `/api/health`; mutating requests also need the CSRF token
   bound to the session. Authorisation is checked again at the data layer (document visibility,
   project grants, tool scopes).
4. **Agents use a structured tool API.** No operating-system or database access. Each tool
   declares its scope, risks, reversibility and approval policy.
5. **Honest degradation.** External failures never produce fabricated data; cached data is
   labelled with age and source; AI tasks pause when no provider is available.

## Components

| Layer | Module | Responsibility |
|---|---|---|
| Config | `hail/config.py` | env-driven settings, validation (production ⇒ secret, admin password, PostgreSQL, TLS) |
| Data | `hail/db.py`, `hail/models.py` | engine/session factory (PostgreSQL via Neon pooled endpoint: TLS, `prepare_threshold=0`, pre-ping pool; SQLite for dev/tests); ORM: users, sessions, projects/grants, documents/versions/index, training datasets/items, agent tasks, approvals, audit events, cached items |
| Security | `hail/security.py` | PBKDF2-HMAC-SHA256 (200k iterations, per-user salt), server-side sessions (token hash stored, revocable), per-session CSRF token |
| Permissions | `hail/permissions.py` | role→scope map (`admin: *`, `researcher`, `member`); `can_read_document`, `can_write_project` |
| Audit | `hail/audit.py` | append-only events: actor type/id, action, target, details, task id, approval id |
| Memory | `hail/memory/*` | pipeline, retrieval, analytics, training datasets, cache (see below) |
| AI switching | `hail/providers.py`, `hail/providers_http.py` | registry with primary/secondary/task-specific roles; quota/rate-limit/outage detection; `ModelReport` naming the provider that answered |
| Agents | `hail/agents/tools.py`, `hail/agents/runtime.py` | tool registry; resumable task state machine |
| API | `hail/api/app.py` | FastAPI app: auth guard middleware, CSRF, login throttle, security headers, routers, error mapping |
| Clients | `hail/web/index.html`, `hail/desktop/` | thin clients |

## Intelligence memory

**Retention pipeline** (`memory/pipeline.py`), in order: Validation → Normalisation (NFC, CRLF→LF,
control characters stripped) → Provenance (source, acquisition time, SHA-256 of content, author)
→ Quality report → Classification (doc type, sensitivity, tags) → Permission checks → Storage
(`Document` + `DocumentVersion`, optional file copy per version) → Indexing (search text per
current version). Updating a document creates a new version; earlier versions remain available.
Protected documents cannot be overwritten without approval.

**Sensitivity levels**: `organisation` (every authenticated user), `project` (users with a grant
on that project), `restricted` (users with a `restricted` grant; filed by administrators only).
Storage is shared, but access is decided per document — a researcher does not gain access to a
confidential project merely because it lives in the same database.

**Retrieval** (`memory/retrieval.py`): Search → Permission verification → ranking → context
assembly. Each passage carries `document_id`, `version`, `title`, `source`, `author_id`,
`created_at`, so conclusions can be traced to their origin. Agent retrieval is audited with the
list of sources used. The default index is keyword-based; a semantic index can be added behind
the same `search_documents` interface.

**Training datasets** (`memory/training.py`): a separate, curated process. Nothing enters a
dataset automatically. A document version is eligible only when an administrator has marked the
*document* training-authorised (data rights verified) **and** the dataset itself is authorised.
Every item records lineage to the exact version; excluded items record the reason.

**Analytics** (`memory/analytical.py`): Parquet datasets queried through DuckDB, stored outside
the application database; usable with no network.

**External cache** (`memory/cache.py`): see [OFFLINE_BEHAVIOUR.md](OFFLINE_BEHAVIOUR.md).

## Agent runtime

Task states: `queued → running → waiting_approval | paused_external | completed | failed | cancelled`.
Tasks are resumable: `next_step` and the plan state persist, so an approval or a returning
external service resumes exactly where the task stopped.

Per step the runtime: refreshes the task (cancellation) → resolves the tool from the registry →
checks the owner's scopes (also checked for the whole plan at submission) → decides whether
approval is needed → executes with a timeout → records the output, the model used and an audit
event.

Approval policy (three layers):

1. `always_requires_approval` tools (the always-approve list) wait in both modes;
2. target-specific rules (e.g. reading a restricted collection, overwriting a protected document);
3. in Mode A every consequential step waits; in Mode B only non-reversible consequential steps wait.

Approval requests show action, target, expected changes, required permission and risks. Only
users with the `agents:approve` scope (administrators) can decide; decisions are audited and
linked to the step they authorised.

Limits: `HAIL_MAX_STEPS` per task, `HAIL_STEP_TIMEOUT` per step, `HAIL_MAX_AGENTS` concurrent
runs (further submissions receive HTTP 429 `capacity`).

## API surface (all under `/api`, session required unless noted)

- `POST /auth/login` (public), `POST /auth/logout`, `GET /auth/me`; `GET /health` (public, minimal)
- Memory: `GET /memory/search`, `GET /memory/context`, `POST /memory/documents`,
  `GET|PUT /memory/documents/{id}`, `GET /memory/documents/{id}/versions`, `GET /memory/projects`
- Market: `GET /market/{source}/{key}` → `{is_live, presented_as, fetched_at, age_seconds, data}`
- Agents: `POST /agents/tasks`, `GET /agents/tasks[/{id}]`, `POST /agents/tasks/{id}/run|cancel`,
  `GET /agents/approvals`, `POST /agents/approvals/{id}/decide`, `GET /agents/health|tools|providers`
- Admin: users, projects, grants, document deletion, training datasets, retention run, audit
- Analytics: `GET|POST /analytics/datasets`, `POST /analytics/query` (admin)

Error codes: `unauthenticated` 401, `csrf` 403, `permission_denied` 403, `approval_required` 403,
`not_found` 404, `invalid_input` 400/422, `conflict` 409, `capacity` 429, `external_unavailable` 503.
