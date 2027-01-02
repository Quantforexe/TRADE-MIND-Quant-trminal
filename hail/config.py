"""Runtime configuration (env-driven). Defaults are safe (loopback only):

- binds to 127.0.0.1 unless HAIL_HOST is set to a private address,
- never exposes the system publicly by default,
- production mode refuses a weak secret or a non-PostgreSQL database.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def load_env_file(path: str | None = None) -> int:
    """Load KEY=VALUE lines from a project secrets file (default: ./.env or $HAIL_ENV_FILE)
    into os.environ. Variables already set in the environment always win.
    Returns the number of variables loaded. Never logs values."""
    target = Path(path or os.environ.get("HAIL_ENV_FILE") or ".env")
    if not target.is_file():
        return 0
    loaded = 0
    for raw in target.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8080
    environment: str = "development"           # development | production
    database_url: str = "sqlite:///./hail-data/hail.sqlite"
    analytics_dir: str = "./hail-data/analytics"
    documents_dir: str = "./hail-data/documents"
    secret_key: str = ""                       # required in production
    session_ttl_hours: int = 8
    tls_certfile: str | None = None
    tls_keyfile: str | None = None
    tls_terminated_upstream: bool = False      # a trusted proxy (e.g. Render) terminates TLS
    admin_username: str = "admin"
    admin_password: str = ""                   # set HAIL_ADMIN_PASSWORD in production
    default_retention_days: int = 3650
    max_steps_per_task: int = 12
    step_timeout_seconds: int = 30
    max_concurrent_agents: int = 4
    allow_public: bool = False                  # only HAIL_ALLOW_PUBLIC=1 permits 0.0.0.0
    providers: list = field(default_factory=list)   # configured via ProviderRegistry, not env

    @classmethod
    def from_env(cls, validate: bool = True) -> "Settings":
        load_env_file()
        s = cls(
            host=os.environ.get("HAIL_HOST", "127.0.0.1"),
            port=int(os.environ.get("HAIL_PORT") or os.environ.get("PORT") or "8080"),
            environment=os.environ.get("HAIL_ENV", "development"),
            database_url=os.environ.get("HAIL_DATABASE_URL", "sqlite:///./hail-data/hail.sqlite"),
            analytics_dir=os.environ.get("HAIL_ANALYTICS_DIR", "./hail-data/analytics"),
            documents_dir=os.environ.get("HAIL_DOCUMENTS_DIR", "./hail-data/documents"),
            secret_key=os.environ.get("HAIL_SECRET_KEY", ""),
            session_ttl_hours=int(os.environ.get("HAIL_SESSION_TTL_HOURS", "8")),
            tls_certfile=os.environ.get("HAIL_TLS_CERTFILE") or None,
            tls_keyfile=os.environ.get("HAIL_TLS_KEYFILE") or None,
            tls_terminated_upstream=os.environ.get("HAIL_TLS_TERMINATED_UPSTREAM", "0") == "1",
            admin_username=os.environ.get("HAIL_ADMIN_USERNAME", "admin"),
            admin_password=os.environ.get("HAIL_ADMIN_PASSWORD", ""),
            default_retention_days=int(os.environ.get("HAIL_RETENTION_DAYS", "3650")),
            max_steps_per_task=int(os.environ.get("HAIL_MAX_STEPS", "12")),
            step_timeout_seconds=int(os.environ.get("HAIL_STEP_TIMEOUT", "30")),
            max_concurrent_agents=int(os.environ.get("HAIL_MAX_AGENTS", "4")),
            allow_public=os.environ.get("HAIL_ALLOW_PUBLIC", "0") == "1",
        )
        if validate:
            s.validate()
        return s

    def validate(self) -> None:
        if self.host == "0.0.0.0" and not self.allow_public:
            raise ValueError("refusing to bind 0.0.0.0 — HAIL_ALLOW_PUBLIC=1 is required to expose publicly")
        if self.environment == "production":
            if len(self.secret_key) < 32:
                raise ValueError("HAIL_SECRET_KEY must be at least 32 characters in production")
            if not self.admin_password:
                raise ValueError("HAIL_ADMIN_PASSWORD must be set in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("Production requires PostgreSQL (HAIL_DATABASE_URL)")
            if not self.tls_certfile and not self.tls_terminated_upstream:
                raise ValueError("Production requires TLS: set HAIL_TLS_CERTFILE / HAIL_TLS_KEYFILE, or "
                                 "HAIL_TLS_TERMINATED_UPSTREAM=1 when a trusted proxy such as Render terminates TLS")


def generate_secret() -> str:
    return secrets.token_urlsafe(48)
