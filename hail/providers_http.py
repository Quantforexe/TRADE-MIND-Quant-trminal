"""Concrete AI provider adapter (OpenAI-compatible chat completions API).

Works with any compatible endpoint (OpenAI, Azure OpenAI, local gateways
such as Ollama/vLLM, z.ai). Credentials are read from an environment
variable at construction time and never stored in the database or logged.

Adding or removing provider credentials is an administrative action and is
on the always-approve list for agents: the registry is built at startup
from the environment, not from agent-reachable configuration.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .providers import QuotaExceededError, RateLimitedError


# Zhipu / z.ai answers HTTP 429 with error code 1113 when the account has no balance or
# resource package — a quota problem, not throttling.
QUOTA_MARKERS = ("quota", "billing", "balance", "insufficient", "1113", "1112", "exceeded your credit")


def _is_quota_error(code: int, detail: str) -> bool:
    text = detail.lower()
    return code in (402, 403) or any(m in text for m in QUOTA_MARKERS)


class HTTPProvider:
    def __init__(self, name: str, model_id: str, endpoint: str, api_key_env: str = "HAIL_AI_API_KEY",
                 *, timeout: float = 30.0, extra_headers: dict | None = None, opener=None):
        self.name, self.model_id, self.endpoint = name, model_id, endpoint
        self.api_key_env = api_key_env
        self.api_key = os.environ.get(api_key_env, "")
        self.timeout, self.extra_headers = timeout, extra_headers or {}
        self._opener = opener or urllib.request.urlopen

    def __repr__(self) -> str:   # never expose the key
        return (f"HTTPProvider(name={self.name!r}, model_id={self.model_id!r}, "
                f"key={'set' if self.api_key else 'missing'})")

    def complete(self, messages: list[dict]) -> str:
        if not self.api_key:
            raise QuotaExceededError(f"{self.name}: no API key configured (${self.api_key_env})")
        body = json.dumps({"model": self.model_id, "messages": messages}).encode("utf-8")
        req = urllib.request.Request(self.endpoint, data=body, method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}", **self.extra_headers})
        try:
            with self._opener(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            if _is_quota_error(exc.code, detail):
                raise QuotaExceededError(f"{self.name}: {exc.code} {detail}") from exc
            if exc.code == 429:
                raise RateLimitedError(f"{self.name}: 429 {detail}") from exc
            raise ConnectionError(f"{self.name}: HTTP {exc.code} {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ConnectionError(f"{self.name}: unreachable ({exc})") from exc
        try:
            return payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError(f"{self.name}: unexpected response shape") from exc


def providers_from_env(registry) -> int:
    """Configure providers from HAIL_AI_PROVIDERS. Entries are separated by
    ";" and fields by "|" (URLs contain colons):

    HAIL_AI_PROVIDERS="primary|model-x|https://api.example.com/v1/chat/completions|HAIL_AI_KEY_1;
    secondary|model-y|https://backup.example.com/v1/chat/completions|HAIL_AI_KEY_2;
    task|model-z|https://local.internal/v1/chat/completions|HAIL_AI_KEY_3|research_summary"

    Fields: role, model_id, endpoint, api_key_env[, task_type]. Roles: primary | secondary | task.
    The provider's display name is its role. Returns the number of providers added.
    """
    spec = os.environ.get("HAIL_AI_PROVIDERS", "").strip()
    added = 0
    for part in filter(None, (p.strip() for p in spec.split(";"))):
        fields = part.split("|")
        if len(fields) < 4:
            raise ValueError(f"malformed HAIL_AI_PROVIDERS entry: {part!r}")
        role, model_id, endpoint, key_env = fields[:4]
        provider = HTTPProvider(role, model_id, endpoint, key_env)
        if role == "primary":
            registry.add(provider, primary=True)
        elif role == "secondary":
            registry.add(provider, secondary=True)
        elif role == "task":
            registry.add(provider, task_types=(fields[4],) if len(fields) > 4 else ())
        else:
            raise ValueError(f"unknown provider role {role!r}")
        added += 1
    return added
