"""HOSTING 1–6 — central backend on a private LAN."""

from __future__ import annotations

import ssl

import pytest
from fastapi.testclient import TestClient

from conftest import ADMIN_PASSWORD, login, make_user
from hail import __main__ as hail_main
from hail.api.app import PUBLIC_PATHS, create_app
from hail.config import Settings
from hail.desktop import HailClient, HailError

PROTECTED = [r for r in create_app(Settings(database_url="sqlite:///:memory:", analytics_dir="/tmp/x",
                                             documents_dir="/tmp/x", secret_key="x" * 32,
                                             admin_password=ADMIN_PASSWORD)).routes
             if getattr(r, "path", "").startswith("/api/") and r.path not in PUBLIC_PATHS]


def test_hosting_1_backend_binds_private_by_default():
    assert Settings().host == "127.0.0.1", "default bind must be loopback, not a public interface"
    with pytest.raises(ValueError):
        Settings(host="0.0.0.0").validate()
    Settings(host="0.0.0.0", allow_public=True).validate()          # explicit operator override only
    Settings(host="192.168.10.20").validate()                       # private LAN address is fine


def test_hosting_1b_cli_refuses_public_bind_without_override(monkeypatch):
    monkeypatch.setenv("HAIL_HOST", "0.0.0.0")
    monkeypatch.delenv("HAIL_ALLOW_PUBLIC", raising=False)
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: pytest.fail("server must not start"))
    assert hail_main.main() == 2


def test_hosting_2_every_api_endpoint_requires_authentication(client):
    methods = {"GET", "POST", "PUT", "PATCH", "DELETE"}
    for route in PROTECTED:
        for m in route.methods & methods:
            r = client.request(m, route.path, json={})
            assert r.status_code == 401, f"{m} {route.path} returned {r.status_code} without a session"
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 403


def test_hosting_3_browser_and_desktop_share_one_backend(env, client):
    desktop_http = TestClient(env.app)          # the desktop application has its own cookie jar
    desktop = HailClient("http://hail.internal:8080", transport=lambda m, url, h, b: _via(desktop_http, m, url, h, b))
    desktop.login("admin", ADMIN_PASSWORD)
    web_headers = login(client)                   # the browser application signs in separately
    d1 = client.post("/api/memory/documents", headers=web_headers,
                     json={"title": "From browser", "content": "Browser-side liquidity note.", "source": "browser"}).json()
    d2 = desktop.create_document("From desktop", "Desktop-side liquidity note.", source="desktop")
    assert d1["id"] == 1 and d2["id"] == 2, "one database, sequential ids across clients"
    assert {h["source"] for h in desktop.search("liquidity")} == {"browser", "desktop"}
    assert {h["source"] for h in client.get("/api/memory/search?q=liquidity").json()["results"]} == {"browser", "desktop"}
    # the desktop client is thin: it imports no database layer
    import hail.desktop.api_client as mod
    assert "sqlalchemy" not in open(mod.__file__).read()


def _via(client, method, url, headers, body):
    r = client.request(method, url.replace("http://hail.internal:8080", ""), headers=dict(headers), content=body)
    return r.status_code, dict(r.headers), r.content


def test_hosting_4_tls_and_production_configuration(tmp_path, monkeypatch):
    cert, key = tmp_path / "hail.crt", tmp_path / "hail.key"
    cert.write_text("-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n")
    key.write_text("-----BEGIN PRIVATE KEY-----\nMIIB\n-----END PRIVATE KEY-----\n")
    base = dict(environment="production", admin_password=ADMIN_PASSWORD,
                database_url="postgresql://user:password@db:5432/hail")
    with pytest.raises(ValueError):
        Settings(secret_key="short", **base).validate()
    with pytest.raises(ValueError):
        Settings(secret_key="x" * 40, **{**base, "database_url": "sqlite:///./x.sqlite"}).validate()
    with pytest.raises(ValueError):
        Settings(secret_key="x" * 40, **base).validate()            # no TLS
    settings = Settings(secret_key="x" * 40, tls_certfile=str(cert), tls_keyfile=str(key), **base)
    settings.validate()
    # cloud topology: a trusted proxy (Render) terminates TLS -> no local certificate needed
    Settings(secret_key="x" * 40, tls_terminated_upstream=True, **base).validate()
    # PORT injected by the host is honoured when HAIL_PORT is not set
    monkeypatch.setenv("PORT", "10000"); monkeypatch.delenv("HAIL_HOST", raising=False); monkeypatch.delenv("HAIL_PORT", raising=False)
    assert Settings.from_env(validate=False).port == 10000
    for k, v in {"HAIL_ENV": "production", "HAIL_SECRET_KEY": "y" * 40, "HAIL_ADMIN_PASSWORD": ADMIN_PASSWORD,
                 "HAIL_DATABASE_URL": base["database_url"], "HAIL_TLS_CERTFILE": str(cert),
                 "HAIL_TLS_KEYFILE": str(key)}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("HAIL_HOST", raising=False)
    captured = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **kw: captured.update(kw))
    monkeypatch.setattr("hail.api.app.create_app", lambda settings: object())   # no PostgreSQL driver needed here
    assert hail_main.main() == 0
    assert captured["ssl_certfile"] == str(cert) and captured["ssl_keyfile"] == str(key)
    assert captured["host"] == "127.0.0.1"
    from hail.desktop.api_client import urllib_transport
    # the desktop client reads the internal CA bundle from the environment for TLS verification
    import hail.desktop.app as desk
    seen = {}
    monkeypatch.setattr(desk, "urllib_transport", lambda ca_bundle=None, timeout=15.0: seen.update(ca_bundle=ca_bundle))
    monkeypatch.setenv("HAIL_CA_BUNDLE", str(cert))
    monkeypatch.setenv("HAIL_URL", "https://hail.internal:8443")
    dc = desk.build_client()
    assert dc.base_url == "https://hail.internal:8443" and seen["ca_bundle"] == str(cert)
    # a missing CA bundle must fail loudly rather than silently disable TLS verification
    with pytest.raises(ssl.SSLError):
        urllib_transport(ca_bundle=str(cert))


def test_hosting_5_sessions_csrf_logout_and_login_throttle(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Secure" not in cookie  # dev: no TLS
    csrf = r.json()["csrf_token"]
    assert len(csrf) >= 16
    body = {"title": "t", "content": "c" * 30}
    assert client.post("/api/memory/documents", json=body).status_code == 403          # no CSRF token
    assert client.post("/api/memory/documents", json=body, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.post("/api/memory/documents", json=body, headers={"X-CSRF-Token": csrf}).status_code == 201
    assert client.get("/api/auth/me").json()["user"]["username"] == "admin"
    # login throttle after repeated failures
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "throttled", "password": "nope"})
    r = client.post("/api/auth/login", json={"username": "throttled", "password": "nope"})
    assert r.status_code == 403 and "too many" in r.json()["detail"]
    # logout revokes the server-side session
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    stale = client.get("/api/memory/search?q=x")
    assert stale.status_code == 401


def test_hosting_6_health_and_security_headers(client):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert set(h.json()) == {"status", "product", "tagline", "version", "environment", "time"}, \
        "health must not leak configuration"
    assert h.json()["product"] == "TradeMind" and h.json()["tagline"] == "Made by HAIL"
    for headers in (h.headers, client.get("/api/memory/search?q=x").headers, client.get("/").headers):
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
    for r in (h, client.get("/api/memory/search?q=x")):
        assert r.headers["cache-control"] == "no-store", "API responses must never be cached"
    assert client.get("/").status_code == 200 and "TRADEMIND" in client.get("/").text
