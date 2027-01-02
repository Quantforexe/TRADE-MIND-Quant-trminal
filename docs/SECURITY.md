# Security — TradeMind (Made by HAIL)

## Two supported topologies

1. **Cloud (primary):** Render terminates TLS at its edge and forwards to the backend over its
   private network (`HAIL_TLS_TERMINATED_UPSTREAM=1`, `HAIL_HOST=0.0.0.0`, `HAIL_ALLOW_PUBLIC=1`
   only inside the container). Cookies are `Secure`; `X-Forwarded-*` headers are trusted from the
   proxy only. Neon is reached over TLS (`sslmode=require`). The internet sees only Render's URL.
2. **Private LAN (self-hosted):** the backend binds to a private address and serves TLS from the
   internal CA. `0.0.0.0` is refused unless `HAIL_ALLOW_PUBLIC=1`.

In both, a network boundary is never assumed to be secure: every request is authenticated and
authorised (below). Secrets exist only in the host's environment-variable store (Render) or a
local, git-ignored `.env`; the public repository carries placeholders only and a test fails if a
credential appears in the tree.

## Network posture (self-hosted LAN)

- Default bind `127.0.0.1:8080`. A LAN deployment sets `HAIL_HOST` to a **private** address.
  `0.0.0.0` is refused unless `HAIL_ALLOW_PUBLIC=1`; the deployment guide never uses it on a
  host directly exposed to a LAN/WAN.
- Production mode (`HAIL_ENV=production`) refuses to start without a ≥32-character
  `HAIL_SECRET_KEY`, an admin password, PostgreSQL and either a TLS certificate or the
  `HAIL_TLS_TERMINATED_UPSTREAM=1` proxy mode.
- TLS uses an **internal certificate authority** (`deploy/create_internal_ca.sh`). Clients trust
  `ca.crt` only (desktop: `HAIL_CA_BUNDLE`). The CA key stays offline.
- Firewall: allow the HAIL port from the LAN subnet only; do not port-forward on the router.
- A private LAN is **not** assumed to be secure: every request is authenticated and authorised.

## Authentication and sessions

- Passwords: PBKDF2-HMAC-SHA256, 200,000 iterations, 16-byte random salt per user,
  constant-time comparison. Plaintext passwords are never stored or logged.
- Sessions are **server-side and revocable** (`sessions` table). The browser holds only a random
  token; the database stores its SHA-256. Logout revokes the session; expiry after
  `HAIL_SESSION_TTL_HOURS`. Cookies are `HttpOnly`, `SameSite=Strict`, `Secure` in production.
- Login throttling: five failures for a username lock further attempts for 60 seconds.
- CSRF: every mutating request must carry `X-CSRF-Token` matching the session's token.
- Security headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`; API responses are `Cache-Control: no-store`.

## Authorisation

| Role | Scopes |
|---|---|
| admin | `*` (includes `agents:approve`) |
| researcher | `memory:read`, `memory:write`, `market:read`, `agents:run` |
| member | `memory:read`, `market:read`, `agents:run` |

- Document visibility is evaluated per document: organisation-wide → any user; project → grant
  holders; restricted → `restricted` grant holders. Administrators bypass grants but every
  administrative action is audited.
- Writing into a project requires `memory:write` **and** a grant on that project.
- Only administrators: file restricted material, mark training rights, create/curate training
  datasets, delete records, change grants, decide approvals, read the audit trail, run SQL.

## Agent autonomy

- Agents reach the system only through the **structured tool API**; there is no shell, file
  system or raw database tool.
- Scopes are checked against the whole plan at submission and again at every step.
- **Always-approve list** (both modes): deleting important research records; overwriting protected
  documents; changing user permissions; changing system configuration; adding or removing provider
  credentials; external publication or sharing; exporting confidential information; accessing
  restricted research collections; live trading or financial execution; irreversible operations.
- Provider credentials live only in environment variables on the server; they are never stored in
  the database, returned by the API, included in model reports or written to logs.
- Limits: step count, step timeout, concurrent agents; cancellation is honoured between steps and
  immediately for queued/waiting/paused tasks; pending approvals of a cancelled task are closed.
- Audit: submission, every step, approvals requested/decided (with approver), tool denials,
  retrievals with sources used, model calls with the provider/model that answered.

## Operational notes

- Run the service as an unprivileged user with the supplied systemd hardening.
- Back up PostgreSQL and `/var/lib/hail` (documents, Parquet datasets) together.
- Rotate `HAIL_SECRET_KEY` during a maintenance window (invalidates sessions).
- Report which model handled each task is visible in the UI and API; identity is never
  misrepresented — if no provider answered, the task is `paused_external` with no text.
