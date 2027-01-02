"""Shared fixtures: a fresh application per test with fake AI providers and a
controllable fake market source. Nothing touches the network."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from hail.api.app import create_app
from hail.config import Settings
from hail.memory.cache import ExternalSource
from hail.models import User
from hail.providers import ProviderRegistry, QuotaExceededError, RateLimitedError
from hail.security import hash_password

ADMIN_PASSWORD = "admin-password-1"


class FakeProvider:
    def __init__(self, name: str, model_id: str, behaviour="ok", text="Model output text."):
        self.name, self.model_id, self.behaviour, self.text = name, model_id, behaviour, text
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        if callable(self.behaviour):
            return self.behaviour(messages)
        if self.behaviour == "ok":
            return self.text
        if self.behaviour == "quota":
            raise QuotaExceededError("monthly quota exceeded")
        if self.behaviour == "rate":
            raise RateLimitedError("rate limit hit")
        if self.behaviour == "down":
            raise ConnectionError("connection refused")
        if self.behaviour == "slow":
            time.sleep(1.5)
            return self.text
        raise AssertionError(f"unknown behaviour {self.behaviour}")


class FakeMarket:
    name = "fake"
    up = True

    def fetch(self, key: str) -> dict:
        if not self.up:
            raise ConnectionError("market source unreachable")
        return {"symbol": key, "price": 1900.5, "unit": "USD"}


@pytest.fixture(autouse=True)
def _no_project_secrets_in_tests(monkeypatch, tmp_path):
    """Tests never load the real project .env (which may hold live credentials)."""
    monkeypatch.setenv("HAIL_ENV_FILE", str(tmp_path / "no-such.env"))
    for var in ("HAIL_DATABASE_URL", "HAIL_ADMIN_PASSWORD", "HAIL_AI_PROVIDERS", "FRED_API_KEY",
                "TWELVEDATA_API_KEY", "GLM_API_KEY", "HAIL_ENV", "HAIL_HOST", "HAIL_PORT", "PORT"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def env(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path}/hail.sqlite",
                        analytics_dir=str(tmp_path / "analytics"), documents_dir=str(tmp_path / "documents"),
                        secret_key="test-secret-key-" * 3, admin_password=ADMIN_PASSWORD)
    providers = ProviderRegistry()
    primary = FakeProvider("primary", "model-a")
    secondary = FakeProvider("secondary", "model-b")
    providers.add(primary, primary=True)
    providers.add(secondary, secondary=True)
    market = FakeMarket()
    app = create_app(settings, providers=providers,
                     external_sources={"fake": ExternalSource("fake", market.fetch)})
    return SimpleNamespace(app=app, settings=settings, providers=providers, primary=primary,
                           secondary=secondary, market=market, runtime=app.state.runtime,
                           SessionLocal=app.state.SessionLocal, tmp_path=tmp_path)


@pytest.fixture
def client(env):
    with TestClient(env.app) as c:
        yield c


def make_user(env, username: str, role: str, password: str = "user-password-1") -> User:
    with env.SessionLocal() as db:
        u = User(username=username, password_hash=hash_password(password), role=role)
        db.add(u)
        db.commit()
        return u


def login(client, username: str = "admin", password: str = ADMIN_PASSWORD) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def create_doc(client, headers, title="Gold liquidity notes", content="Notes on liquidity sweeps in gold.",
               **kw):
    r = client.post("/api/memory/documents", headers=headers, json={"title": title, "content": content,
                                                                      "source": kw.pop("source", "test"), **kw})
    assert r.status_code == 201, r.text
    return r.json()
