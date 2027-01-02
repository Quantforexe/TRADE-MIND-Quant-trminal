# Acceptance tests — specification → automated test

Run: `python -m pytest -o addopts="" -q` (40 tests). Status: **all passing** on the development
stack (Python 3.12, SQLite, in-process ASGI). Items marked "LAN verification" exercise
infrastructure that does not exist in the build sandbox (real TLS handshake on the LAN, PostgreSQL,
container start) and must be confirmed during deployment — they are **not** claimed as passed.

## HOSTING

| # | Requirement | Automated test | Result |
|---|---|---|---|
| 1 | Backend runs on the private LAN with configurable host/port; not public by default | `test_hosting_1_backend_binds_private_by_default`, `test_hosting_1b_cli_refuses_public_bind_without_override` | pass |
| 2 | Every endpoint requires authentication | `test_hosting_2_every_api_endpoint_requires_authentication` (enumerates every protected route × method) | pass |
| 3 | Browser and desktop clients share the backend (no separate databases) | `test_hosting_3_browser_and_desktop_share_one_backend` | pass |
| 4 | TLS with internal certificates; production configuration enforced | `test_hosting_4_tls_and_production_configuration`; CA script validated with `openssl verify` | pass (config + cert chain). LAN verification: live TLS handshake, PostgreSQL connection |
| 5 | Sessions, CSRF, logout revocation, login throttling | `test_hosting_5_sessions_csrf_logout_and_login_throttle` | pass |
| 6 | Health endpoint and security headers | `test_hosting_6_health_and_security_headers` | pass |

## MEMORY

| # | Requirement | Automated test | Result |
|---|---|---|---|
| 1 | Retention pipeline: validation, normalisation, provenance, quality, classification, permission, storage, indexing | `test_memory_1_retention_pipeline_stages` | pass |
| 2 | Versioned document storage | `test_memory_2_versioned_document_storage` | pass |
| 3 | Retrieval returns source references; agent retrieval audited | `test_memory_3_retrieval_returns_source_references` | pass |
| 4 | Permissions: organisation / project / restricted | `test_memory_4_permissions_organisation_project_restricted` | pass |
| 5 | Separate curated training datasets; no automatic training | `test_memory_5_training_datasets_are_curated_only` | pass |
| 6 | DuckDB + Parquet analytical storage, offline | `test_memory_6_analytics_store_separate_and_offline` | pass |
| 7 | Retention expiry and audit trail | `test_memory_7_retention_expiry_and_audit` | pass |

## AGENT AUTONOMY

| # | Requirement | Automated test | Result |
|---|---|---|---|
| 1 | Mode A: approval required; approval UI fields (action, target, expected changes, permission, risks) | `test_autonomy_1_mode_a_requires_approval_with_full_request` | pass |
| 2 | Mode B: reversible authorised actions run without approval | `test_autonomy_2_mode_b_runs_reversible_authorised_actions` | pass |
| 3 | Always-approve actions require approval in both modes | `test_autonomy_3_always_approve_actions_in_both_modes` | pass |
| 4 | Agent identity, scopes, structured tool API only | `test_autonomy_4_agent_identity_scopes_and_tool_api` | pass |
| 5 | Cancellation and timeouts | `test_autonomy_5_cancellation_and_step_timeouts`, `test_autonomy_5b_cancel_paused_and_queued_tasks` | pass |
| 6 | Queues, limits, concurrency | `test_autonomy_6_limits_queues_and_concurrency` | pass |
| 7 | Complete audit trail per task | `test_autonomy_7_complete_audit_trail_per_task` | pass |
| 8 | AI model switching with honest reporting | `test_autonomy_8_model_switching_reports_the_model_used`, `test_autonomy_8b_model_identity_is_never_misrepresented` | pass |

## Supporting tests

`test_offline.py` (cached data labelling, 503 without cache, expiry), `test_adapters.py`
(HTTP provider error classification incl. z.ai error 1113 = quota, key never leaked, env-based registry,
market source parsing), `test_secrets_and_sources.py` (`.env` loader precedence, FRED/Twelve Data
sources, keys never leaked in errors, `hail.initdb`), `test_repo_hygiene.py` (no credential in the
public tree, `.gitignore` protects every `.env*`, `render.yaml` carries no secret values).

## Known limitations of this phase

- Semantic retrieval is not implemented; the index is keyword-based (extension point exists).
- The step timeout cancels the future but cannot kill a running Python thread; a stuck tool
  handler would occupy a worker slot until it returns.
- PostgreSQL write paths were verified against Neon (temporary rows, removed afterwards); the
  automated suite itself runs on SQLite. A self-hosted TLS handshake and the Render deployment
  are verified during deployment, not in the build environment.
- Terminals (Global · Markets · Macro · Quant) are not yet integrated; the foundations expose the
  memory, market and agent surfaces they will use.
