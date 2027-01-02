"""AI model switching.

A registry of providers with primary, secondary and task-specific roles.
Quota exhaustion, rate limiting and outages are detected and cause a
switch to the next candidate. The resulting report always states which
provider and model actually handled the task — never the requested one.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field


class QuotaExceededError(Exception):
    """The provider's quota or credit is exhausted."""


class RateLimitedError(Exception):
    """The provider is throttling requests (retry later)."""


class ProviderUnavailableError(Exception):
    """No provider could complete the request."""


def classify_error(exc: BaseException) -> str:
    if isinstance(exc, QuotaExceededError):
        return "quota_exceeded"
    if isinstance(exc, RateLimitedError):
        return "rate_limited"
    if isinstance(exc, ProviderUnavailableError):
        return "unavailable"
    text = str(exc).lower()
    if "quota" in text or "insufficient_quota" in text or "billing" in text:
        return "quota_exceeded"
    if "rate limit" in text or "429" in text or "throttl" in text:
        return "rate_limited"
    if "timeout" in text or "unreachable" in text or "connection" in text:
        return "unavailable"
    return "error"


@dataclass
class ModelReport:
    text: str
    provider: str
    model_id: str
    requested_provider: str | None
    switched: bool
    reason: str | None
    attempts: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"provider": self.provider, "model_id": self.model_id,
                "requested_provider": self.requested_provider, "switched": self.switched,
                "reason": self.reason, "attempts": self.attempts}


class ProviderRegistry:
    def __init__(self):
        self._primary: list = []
        self._secondary: list = []
        self._task: dict[str, list] = {}

    def add(self, provider, *, primary: bool = False, secondary: bool = False,
            task_types: tuple[str, ...] = ()) -> None:
        if primary:
            self._primary.append(provider)
        if secondary:
            self._secondary.append(provider)
        for t in task_types:
            self._task.setdefault(t, []).append(provider)

    def candidates(self, task_type: str | None = None) -> list:
        ordered, seen = [], set()
        for p in self._task.get(task_type or "", []) + self._primary + self._secondary:
            if p.name not in seen:
                seen.add(p.name)
                ordered.append(p)
        return ordered

    def complete(self, messages: list[dict], task_type: str | None = None) -> ModelReport:
        cands = self.candidates(task_type)
        if not cands:
            raise ProviderUnavailableError("no AI providers configured")
        attempts: list[dict] = []
        for i, p in enumerate(cands):
            t0 = time.monotonic()
            try:
                text = p.complete(messages)
            except Exception as exc:  # noqa: BLE001 - every failure is a switch candidate
                attempts.append({"provider": p.name, "model_id": p.model_id, "ok": False,
                                 "error_type": classify_error(exc), "error": str(exc)[:200]})
                continue
            attempts.append({"provider": p.name, "model_id": p.model_id, "ok": True,
                             "seconds": round(time.monotonic() - t0, 3)})
            reason = None
            if i > 0:
                last = attempts[i - 1]
                reason = f"{last['provider']}/{last['model_id']} failed ({last['error_type']})"
            return ModelReport(text=text, provider=p.name, model_id=p.model_id,
                               requested_provider=cands[0].name, switched=i > 0,
                               reason=reason, attempts=attempts)
        raise ProviderUnavailableError("all AI providers failed: " + "; ".join(
            f"{a['provider']}: {a['error_type']}" for a in attempts))

    def status(self) -> list[dict]:
        rows = []
        for role, group in (("task-specific", sum(self._task.values(), [])), ("primary", self._primary),
                            ("secondary", self._secondary)):
            for p in group:
                rows.append({"provider": p.name, "model_id": p.model_id, "role": role})
        return rows
