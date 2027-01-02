"""Passwords (PBKDF2-HMAC-SHA256, per-user salt, constant-time compare) and
server-side revocable sessions with per-session CSRF tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from .models import Session, User
from .util import utcnow

ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(stored: str, password: str) -> bool:
    """Return True when ``password`` matches the stored ``pbkdf2$iters$salt$digest`` hash."""
    try:
        _, iters, salt_hex, digest_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), digest_hex)
    except Exception:  # noqa: BLE001 - malformed hash never authenticates
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db, user: User, ttl_hours: int) -> tuple[str, Session]:
    token = new_token()
    sess = Session(
        id=token_id(token), user_id=user.id, csrf_token=secrets.token_urlsafe(16),
        created_at=utcnow(), expires_at=utcnow() + timedelta(hours=ttl_hours),
    )
    db.add(sess)
    db.commit()
    return token, sess


def resolve_session(db, token: str):
    if not token:
        return None
    sess = db.get(Session, token_id(token))
    if sess is None or sess.revoked or sess.expires_at < utcnow():
        return None
    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        return None
    return sess, user


def revoke_session(db, token: str) -> bool:
    sess = db.get(Session, token_id(token)) if token else None
    if sess is None:
        return False
    sess.revoked = True
    db.commit()
    return True
