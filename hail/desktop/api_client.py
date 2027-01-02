"""HTTP client for the HAIL API used by the desktop client.

The transport is injectable so the client can be exercised in-process
against the ASGI app; in production it uses urllib with an optional
internal CA bundle for TLS.
"""

from __future__ import annotations

import http.cookiejar
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request


class HailError(Exception):
    def __init__(self, status: int, detail: str, code: str | None = None):
        super().__init__(f"{status}: {detail}")
        self.status, self.detail, self.code = status, detail, code


def urllib_transport(ca_bundle: str | None = None, timeout: float = 15.0):
    jar = http.cookiejar.CookieJar()
    ctx = ssl.create_default_context(cafile=ca_bundle) if ca_bundle else ssl.create_default_context()

    def transport(method: str, url: str, headers: dict, body: bytes | None):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar),
                                             urllib.request.HTTPSHandler(context=ctx))
        try:
            with opener.open(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    return transport


class HailClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8080", transport=None):
        self.base_url = base_url.rstrip("/")
        self._transport = transport or urllib_transport()
        self.csrf_token: str | None = None
        self.user: dict | None = None

    def request(self, method: str, path: str, body=None) -> dict:
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.csrf_token and method != "GET":
            headers["X-CSRF-Token"] = self.csrf_token
        status, _, raw = self._transport(method, self.base_url + path, headers, data)
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            payload = {"detail": raw.decode("utf-8", "replace")[:200]}
        if status >= 400:
            raise HailError(status, str(payload.get("detail", payload)), payload.get("code"))
        return payload

    # ---- auth
    def login(self, username: str, password: str) -> dict:
        out = self.request("POST", "/api/auth/login", {"username": username, "password": password})
        self.csrf_token, self.user = out["csrf_token"], out["user"]
        return out

    def logout(self) -> None:
        self.request("POST", "/api/auth/logout")
        self.csrf_token, self.user = None, None

    def me(self) -> dict:
        return self.request("GET", "/api/auth/me")

    # ---- memory
    def search(self, q: str, limit: int = 20) -> list[dict]:
        return self.request("GET", f"/api/memory/search?q={urllib.parse.quote(q)}&limit={limit}")["results"]

    def get_document(self, document_id: int) -> dict:
        return self.request("GET", f"/api/memory/documents/{document_id}")

    def create_document(self, title: str, content: str, source: str = "desktop", **kw) -> dict:
        return self.request("POST", "/api/memory/documents", {"title": title, "content": content,
                                                              "source": source, **kw})

    # ---- market
    def market(self, source: str, key: str) -> dict:
        return self.request("GET", f"/api/market/{urllib.parse.quote(source, safe='')}/{urllib.parse.quote(key, safe='')}")

    # ---- agents
    def submit_task(self, agent_id: str, task_type: str, payload: dict | None = None,
                    mode: str = "approval") -> dict:
        return self.request("POST", "/api/agents/tasks", {"agent_id": agent_id, "task_type": task_type,
                                                          "payload": payload or {}, "mode": mode})

    def tasks(self) -> list[dict]:
        return self.request("GET", "/api/agents/tasks")["tasks"]

    def task(self, task_id: int) -> dict:
        return self.request("GET", f"/api/agents/tasks/{task_id}")

    def cancel_task(self, task_id: int) -> dict:
        return self.request("POST", f"/api/agents/tasks/{task_id}/cancel")

    def approvals(self, status: str = "pending") -> list[dict]:
        return self.request("GET", f"/api/agents/approvals?status={status}")["approvals"]

    def decide(self, approval_id: int, approve: bool) -> dict:
        return self.request("POST", f"/api/agents/approvals/{approval_id}/decide", {"approve": approve})

    def agent_health(self) -> dict:
        return self.request("GET", "/api/agents/health")

    def health(self) -> dict:
        return self.request("GET", "/api/health")
