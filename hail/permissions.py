"""Permission scopes and access rules.

Organisation-wide / project-level / restricted collections: storage is shared,
but a researcher never gains access to confidential projects merely because the
information lives in shared infrastructure.
"""

from __future__ import annotations

from .models import Document, ProjectGrant, User

ROLE_SCOPES = {
    "admin": {"*"},
    "researcher": {"memory:read", "memory:write", "market:read", "agents:run", "research:read", "research:run"},
    "member": {"memory:read", "market:read", "agents:run", "research:read"},
}


def is_admin(user: User) -> bool:
    return user is not None and user.role == "admin"


def has_scope(user: User, scope: str) -> bool:
    if user is None:
        return False
    scopes = ROLE_SCOPES.get(user.role, set())
    return "*" in scopes or scope in scopes


def grant_level(db, user: User, project_id: int | None) -> str | None:
    if project_id is None:
        return None
    g = db.query(ProjectGrant).filter_by(user_id=user.id, project_id=project_id).first()
    return g.level if g else None


def can_read_document(db, user: User, doc: Document) -> bool:
    if doc is None or doc.deleted_at is not None:
        return False
    if is_admin(user):
        return True
    if doc.sensitivity == "organisation":
        return True
    level = grant_level(db, user, doc.project_id)
    if doc.sensitivity == "project":
        return level is not None
    if doc.sensitivity == "restricted":
        return level == "restricted"
    return False


def can_write_project(db, user: User, project_id: int | None) -> bool:
    if is_admin(user):
        return True
    if not has_scope(user, "memory:write"):
        return False
    if project_id is None:
        return True
    return grant_level(db, user, project_id) is not None


def require(condition: bool, message: str) -> None:
    """Authorisation gate — raises PermissionError (HTTP 403)."""
    if not condition:
        raise PermissionError(message)


def check(condition: bool, message: str) -> None:
    """Input validation gate — raises ValueError (HTTP 400)."""
    if not condition:
        raise ValueError(message)


class NotFound(LookupError):
    """The target does not exist (HTTP 404)."""


def found(condition: bool, message: str) -> None:
    if not condition:
        raise NotFound(message)
