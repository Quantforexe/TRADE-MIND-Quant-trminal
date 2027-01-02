"""Append-only audit trail — every consequential action is recorded."""

from __future__ import annotations

from .models import AuditEvent


def record(db, *, actor_type: str, actor_id, action: str, target: str = "",
           details: dict | None = None, task_id: int | None = None,
           approval_id: int | None = None) -> AuditEvent:
    ev = AuditEvent(
        actor_type=actor_type, actor_id=str(actor_id), action=action, target=str(target),
        details=details or {}, task_id=task_id, approval_id=approval_id,
    )
    db.add(ev)
    return ev
