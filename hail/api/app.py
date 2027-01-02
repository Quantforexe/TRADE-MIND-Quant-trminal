"""TradeMind — Made by HAIL: backend application.

One backend, one database; browser and desktop clients are thin and talk to
this API only. Every /api route except login and health requires a valid
session; every mutating request requires the CSRF token bound to it.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import __version__
from ..agents.runtime import AgentRuntime, PLANS
from ..agents.tools import build_default_registry
from ..audit import record
from ..config import Settings
from ..db import init_db, make_engine, make_session_factory
from ..memory import training
from ..memory.analytical import AnalyticsStore
from ..memory.cache import ExternalUnavailable, purge_expired
from ..memory.pipeline import (ApprovalRequired, apply_retention, get_document, ingest_document,
                               soft_delete_document, update_document)
from ..memory.retrieval import assemble_context, search_documents
from ..models import (AgentTask, ApprovalRequest, AuditEvent, Document, DocumentVersion, Project,
                      ProjectGrant, User)
from ..permissions import NotFound, has_scope, is_admin, require
from ..market_sources import make_fred_source, make_twelvedata_source, make_yahoo_source
from ..providers import ProviderRegistry
from ..providers_http import providers_from_env
from ..security import create_session, hash_password, new_token, resolve_session, revoke_session, verify_password
from ..util import utcnow
from .schemas import (AnalyticsQuery, AnalyticsSave, ApprovalDecision, DatasetCreate, DatasetItem,
                      DocumentCreate, DocumentUpdate, GrantCreate, LoginRequest, ProjectCreate,
                      TaskSubmit, TrainingRights, UserCreate)

log = logging.getLogger("hail")
COOKIE_NAME = "hail_session"
PUBLIC_PATHS = {"/api/auth/login", "/api/health"}
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class _LoginThrottle:
    def __init__(self, max_failures: int = 5, lock_seconds: int = 60):
        self.max_failures, self.lock_seconds = max_failures, lock_seconds
        self._fails: dict[str, list] = {}
        self._lock = threading.Lock()

    def blocked(self, username: str) -> bool:
        with self._lock:
            f = self._fails.get(username)
            return bool(f and f[0] >= self.max_failures and time.monotonic() - f[1] < self.lock_seconds)

    def fail(self, username: str) -> None:
        with self._lock:
            f = self._fails.get(username)
            self._fails[username] = [(f[0] if f else 0) + 1, time.monotonic()]

    def reset(self, username: str) -> None:
        with self._lock:
            self._fails.pop(username, None)


# ----------------------------------------------------------------- serializers

def user_dict(u: User) -> dict:
    return {"id": u.id, "username": u.username, "role": u.role, "is_active": u.is_active}


def document_dict(db, d: Document) -> dict:
    ver = db.get(DocumentVersion, d.current_version_id) if d.current_version_id else None
    return {"id": d.id, "title": d.title, "doc_type": d.doc_type, "classification": d.classification,
            "sensitivity": d.sensitivity, "project_id": d.project_id, "source": d.source,
            "author_id": d.author_id, "created_at": d.created_at.isoformat(), "updated_at": d.updated_at.isoformat(),
            "retained_until": d.retained_until.isoformat() if d.retained_until else None,
            "training_authorised": d.training_authorised, "is_protected": d.is_protected, "tags": d.tags,
            "current_version": ver.version_no if ver else None,
            "content": ver.content if ver else None, "provenance": ver.provenance if ver else None,
            "quality": ver.quality if ver else None}


def version_dict(v: DocumentVersion) -> dict:
    return {"id": v.id, "document_id": v.document_id, "version_no": v.version_no,
            "content_hash": v.content_hash, "quality": v.quality, "provenance": v.provenance,
            "created_by": v.created_by, "created_at": v.created_at.isoformat()}


def task_dict(t: AgentTask) -> dict:
    return {"id": t.id, "agent_id": t.agent_id, "task_type": t.task_type, "mode": t.mode, "owner_id": t.owner_id,
            "status": t.status, "payload": t.payload, "next_step": t.next_step, "outputs": t.outputs,
            "result": t.result, "model_used": t.model_used, "provider_report": t.provider_report,
            "error": t.error, "cancel_requested": t.cancel_requested, "created_at": t.created_at.isoformat(),
            "finished_at": t.finished_at.isoformat() if t.finished_at else None}


def approval_dict(a: ApprovalRequest) -> dict:
    return {"id": a.id, "task_id": a.task_id, "step_index": a.step_index, "tool_name": a.tool_name,
            "action": a.action, "target": a.target_resource, "expected_changes": a.expected_changes,
            "permission": a.permission_required, "risks": a.risks, "status": a.status,
            "requested_at": a.requested_at.isoformat(), "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            "decided_by": a.decided_by}


# ----------------------------------------------------------------- application

def create_app(settings: Settings | None = None, *, engine=None, providers: ProviderRegistry | None = None,
               external_sources: dict | None = None, analytics: AnalyticsStore | None = None,
               runtime: AgentRuntime | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if engine is None:
        engine = make_engine(settings.database_url)
    init_db(engine)
    SessionLocal = make_session_factory(engine)
    if providers is None:
        providers = ProviderRegistry()
        providers_from_env(providers)          # HAIL_AI_PROVIDERS (optional)
    if external_sources is None:
        external_sources = {"yahoo": make_yahoo_source(), "fred": make_fred_source(),
                            "twelvedata": make_twelvedata_source()}
    external_sources = external_sources or {}
    analytics = analytics or AnalyticsStore(settings.analytics_dir)
    Path(settings.documents_dir).mkdir(parents=True, exist_ok=True)
    runtime = runtime or AgentRuntime(SessionLocal, build_default_registry(), providers, external_sources,
                                      settings.documents_dir, max_steps=settings.max_steps_per_task,
                                      step_timeout=settings.step_timeout_seconds,
                                      max_concurrent=settings.max_concurrent_agents)

    from .. import PRODUCT_NAME, TAGLINE, product_title

    app = FastAPI(title=product_title(), version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings, app.state.SessionLocal, app.state.providers = settings, SessionLocal, providers
    app.state.external_sources, app.state.analytics, app.state.runtime = external_sources, analytics, runtime
    throttle = _LoginThrottle()

    _seed_admin(SessionLocal, settings)

    def _secure(resp: JSONResponse, api: bool) -> JSONResponse:
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if api:
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        api = path.startswith("/api/")
        if api and path not in PUBLIC_PATHS:
            token = request.cookies.get(COOKIE_NAME)
            db = SessionLocal()
            try:
                resolved = resolve_session(db, token) if token else None
                if resolved is None:
                    db.close()
                    return _secure(JSONResponse({"detail": "authentication required", "code": "unauthenticated"},
                                                status_code=401), api)
                sess, user = resolved
                if request.method in MUTATING and request.headers.get("X-CSRF-Token") != sess.csrf_token:
                    db.close()
                    return _secure(JSONResponse({"detail": "invalid or missing CSRF token", "code": "csrf"},
                                                status_code=403), api)
                request.state.db, request.state.user, request.state.session = db, user, sess
            except Exception:
                db.close()
                raise
        response = await call_next(request)
        db = getattr(request.state, "db", None)
        if db is not None:
            db.close()
        return _secure(response, api)

    def get_db(request: Request) -> Session:
        return request.state.db

    def get_user(request: Request) -> User:
        return request.state.user

    Db = Depends(get_db)
    Actor = Depends(get_user)

    @app.exception_handler(PermissionError)
    async def _perm(request: Request, exc: PermissionError):
        code = "approval_required" if isinstance(exc, ApprovalRequired) else "permission_denied"
        return JSONResponse({"detail": str(exc), "code": code}, status_code=403)

    @app.exception_handler(NotFound)
    async def _nf(request: Request, exc: NotFound):
        return JSONResponse({"detail": str(exc), "code": "not_found"}, status_code=404)

    @app.exception_handler(ValueError)
    async def _bad(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc), "code": "invalid_input"}, status_code=400)

    @app.exception_handler(KeyError)
    async def _key(request: Request, exc: KeyError):
        return JSONResponse({"detail": f"missing payload field {exc}", "code": "invalid_input"}, status_code=400)

    @app.exception_handler(ExternalUnavailable)
    async def _ext(request: Request, exc: ExternalUnavailable):
        return JSONResponse({"detail": str(exc), "code": "external_unavailable", "cached": None}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def _valid(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "invalid request", "errors": exc.errors(), "code": "invalid_input"}, status_code=422)

    @app.exception_handler(IntegrityError)
    async def _integrity(request: Request, exc: IntegrityError):
        return JSONResponse({"detail": "conflicts with an existing record", "code": "conflict"}, status_code=409)

    @app.exception_handler(Exception)
    async def _err(request: Request, exc: Exception):
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "internal server error", "code": "internal"}, status_code=500)

    # ----------------------------------------------------------------- health
    @app.get("/api/health")
    def health():
        return {"status": "ok", "product": PRODUCT_NAME, "tagline": TAGLINE, "version": __version__,
                "environment": settings.environment, "time": utcnow().isoformat()}

    # ------------------------------------------------------------------ auth
    @app.post("/api/auth/login")
    def login(body: LoginRequest, request: Request):
        db = SessionLocal()
        try:
            if throttle.blocked(body.username):
                raise PermissionError("too many failed attempts; try again later")
            user = db.query(User).filter_by(username=body.username).first()
            if user is None or not user.is_active or not verify_password(user.password_hash, body.password):
                throttle.fail(body.username)
                record(db, actor_type="system", actor_id="auth", action="auth.login.failed",
                       target=body.username, details={"remote": request.client.host if request.client else None})
                db.commit()
                raise PermissionError("invalid credentials")
            throttle.reset(body.username)
            token, sess = create_session(db, user, settings.session_ttl_hours)
            record(db, actor_type="user", actor_id=user.id, action="auth.login", target=f"session:{sess.id}")
            db.commit()
            resp = JSONResponse({"user": user_dict(user), "csrf_token": sess.csrf_token,
                                 "expires_at": sess.expires_at.isoformat()})
            resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict",
                            secure=settings.environment == "production",
                            max_age=settings.session_ttl_hours * 3600, path="/")
            return resp
        finally:
            db.close()

    @app.post("/api/auth/logout")
    def logout(request: Request, db=Db, user=Actor):
        token = request.cookies.get(COOKIE_NAME)
        if token:
            revoke_session(db, token)
        record(db, actor_type="user", actor_id=user.id, action="auth.logout")
        db.commit()
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE_NAME, path="/")
        return resp

    @app.get("/api/auth/me")
    def me(user=Actor):
        return {"user": user_dict(user), "scopes": sorted(_scopes(user))}

    # ---------------------------------------------------------------- memory
    @app.get("/api/memory/search")
    def memory_search(q: str, project_id: int | None = None, doc_type: str | None = None, limit: int = 20,
                      db=Db, user=Actor):
        return {"results": search_documents(db, user, q, project_id=project_id, doc_type=doc_type, limit=limit)}

    @app.get("/api/memory/context")
    def memory_context(q: str, k: int = 5, db=Db, user=Actor):
        return {"query": q, "sources": assemble_context(db, user, q, k)}

    @app.post("/api/memory/documents", status_code=201)
    def memory_create(body: DocumentCreate, db=Db, user=Actor):
        d = ingest_document(db, user, title=body.title, content=body.content, project_id=body.project_id,
                            sensitivity=body.sensitivity, doc_type=body.doc_type, source=body.source,
                            training_authorised=body.training_authorised, is_protected=body.is_protected,
                            tags=body.tags, documents_dir=settings.documents_dir,
                            retain_days=settings.default_retention_days)
        return document_dict(db, d)

    @app.get("/api/memory/documents/{document_id}")
    def memory_get(document_id: int, db=Db, user=Actor):
        return document_dict(db, get_document(db, user, document_id))

    @app.put("/api/memory/documents/{document_id}")
    def memory_update(document_id: int, body: DocumentUpdate, db=Db, user=Actor):
        ver = update_document(db, user, document_id, body.content, documents_dir=settings.documents_dir)
        return {"document_id": ver.document_id, "version": version_dict(ver)}

    @app.get("/api/memory/documents/{document_id}/versions")
    def memory_versions(document_id: int, db=Db, user=Actor):
        get_document(db, user, document_id)
        rows = db.query(DocumentVersion).filter_by(document_id=document_id).order_by(DocumentVersion.version_no).all()
        return {"versions": [version_dict(v) for v in rows]}

    @app.get("/api/memory/projects")
    def memory_projects(db=Db, user=Actor):
        rows = db.query(Project).all()
        return {"projects": [{"id": p.id, "name": p.name, "description": p.description,
                              "is_restricted": p.is_restricted,
                              "my_level": _grant_level(db, user, p.id)} for p in rows]}

    # ---------------------------------------------------------------- market
    @app.get("/api/market/{source}/{key:path}")
    def market(source: str, key: str, db=Db, user=Actor):
        require(has_scope(user, "market:read"), "market:read scope required")
        require(source in external_sources, f"unknown market source '{source}'")
        result = external_sources[source].get(db, key)
        return {**result, "presented_as": "live" if result["is_live"] else "cached"}

    # ---------------------------------------------------------------- agents
    @app.post("/api/agents/tasks", status_code=201)
    def agents_submit(body: TaskSubmit, db=Db, user=Actor):
        require(has_scope(user, "agents:run"), "agents:run scope required")
        if body.background:
            task = runtime.submit_background(db, user, agent_id=body.agent_id, task_type=body.task_type,
                                             payload=body.payload, mode=body.mode)
            return task_dict(task)
        task = runtime.submit(db, user, agent_id=body.agent_id, task_type=body.task_type,
                              payload=body.payload, mode=body.mode)
        db.commit()
        task_id = task.id
        db.close()
        try:
            t = runtime.run(task_id)
            return task_dict(t)
        except RuntimeError as exc:
            return JSONResponse({"detail": str(exc), "code": "capacity"}, status_code=429)

    @app.get("/api/agents/tasks")
    def agents_tasks(db=Db, user=Actor):
        rows = db.query(AgentTask).order_by(AgentTask.id.desc()).limit(100).all()
        if not has_scope(user, "agents:approve"):
            rows = [t for t in rows if t.owner_id == user.id]
        return {"tasks": [task_dict(t) for t in rows]}

    @app.get("/api/agents/tasks/{task_id}")
    def agents_task(task_id: int, db=Db, user=Actor):
        t = db.get(AgentTask, task_id)
        if t is None:
            raise NotFound("task not found")
        require(t.owner_id == user.id or has_scope(user, "agents:approve"), "not permitted to view this task")
        return task_dict(t)

    @app.post("/api/agents/tasks/{task_id}/run")
    def agents_run(task_id: int, db=Db, user=Actor):
        t = db.get(AgentTask, task_id)
        if t is None:
            raise NotFound("task not found")
        require(t.owner_id == user.id or has_scope(user, "agents:approve"), "not permitted to run this task")
        db.commit()
        db.close()
        try:
            return task_dict(runtime.run(task_id))
        except RuntimeError as exc:
            return JSONResponse({"detail": str(exc), "code": "capacity"}, status_code=429)

    @app.post("/api/agents/tasks/{task_id}/cancel")
    def agents_cancel(task_id: int, db=Db, user=Actor):
        return task_dict(runtime.cancel(db, user, task_id))

    @app.get("/api/agents/approvals")
    def agents_approvals(status: str = "pending", db=Db, user=Actor):
        require(has_scope(user, "agents:approve"), "not permitted to list approvals")
        q = db.query(ApprovalRequest)
        if status != "all":
            q = q.filter_by(status=status)
        return {"approvals": [approval_dict(a) for a in q.order_by(ApprovalRequest.id).all()]}

    @app.post("/api/agents/approvals/{approval_id}/decide")
    def agents_decide(approval_id: int, body: ApprovalDecision, db=Db, user=Actor):
        return approval_dict(runtime.decide(db, user, approval_id, body.approve))

    @app.get("/api/agents/health")
    def agents_health(db=Db, user=Actor):
        return runtime.health(db)

    @app.get("/api/agents/tools")
    def agents_tools(user=Actor):
        return {"tools": runtime.registry.describe_all(), "task_types": sorted(PLANS)}

    @app.get("/api/agents/providers")
    def agents_providers(user=Actor):
        return {"providers": providers.status()}

    # ----------------------------------------------------------------- admin
    def admin(user: User = Actor) -> User:
        require(is_admin(user), "administrator role required")
        return user

    Admin = Depends(admin)

    @app.get("/api/admin/users")
    def admin_users(db=Db, user=Admin):
        return {"users": [user_dict(u) for u in db.query(User).order_by(User.id).all()]}

    @app.post("/api/admin/users", status_code=201)
    def admin_user_create(body: UserCreate, db=Db, user=Admin):
        u = User(username=body.username, password_hash=hash_password(body.password), role=body.role)
        db.add(u)
        db.commit()
        record(db, actor_type="user", actor_id=user.id, action="admin.user.create", target=f"user:{u.id}",
               details={"role": body.role})
        db.commit()
        return user_dict(u)

    @app.post("/api/admin/projects", status_code=201)
    def admin_project_create(body: ProjectCreate, db=Db, user=Admin):
        p = Project(name=body.name, description=body.description, is_restricted=body.is_restricted)
        db.add(p)
        db.commit()
        record(db, actor_type="user", actor_id=user.id, action="admin.project.create", target=f"project:{p.id}")
        db.commit()
        return {"id": p.id, "name": p.name}

    @app.post("/api/admin/projects/{project_id}/grants", status_code=201)
    def admin_grant(project_id: int, body: GrantCreate, db=Db, user=Admin):
        if db.get(Project, project_id) is None or db.get(User, body.user_id) is None:
            raise NotFound("project or user not found")
        g = db.query(ProjectGrant).filter_by(user_id=body.user_id, project_id=project_id).first()
        if g is None:
            g = ProjectGrant(user_id=body.user_id, project_id=project_id, level=body.level)
            db.add(g)
        else:
            g.level = body.level
        db.commit()
        record(db, actor_type="user", actor_id=user.id, action="admin.permissions.change",
               target=f"user:{body.user_id}:project:{project_id}", details={"level": body.level})
        db.commit()
        return {"user_id": body.user_id, "project_id": project_id, "level": g.level}

    @app.delete("/api/admin/documents/{document_id}")
    def admin_document_delete(document_id: int, db=Db, user=Admin):
        soft_delete_document(db, user, document_id)
        return {"ok": True, "deleted_document_id": document_id}

    @app.post("/api/admin/documents/{document_id}/training-rights")
    def admin_training_rights(document_id: int, body: TrainingRights, db=Db, user=Admin):
        d = training.set_document_training_authorisation(db, user, document_id, body.authorised)
        return {"document_id": d.id, "training_authorised": d.training_authorised}

    @app.post("/api/admin/training/datasets", status_code=201)
    def admin_dataset_create(body: DatasetCreate, db=Db, user=Admin):
        ds = training.create_dataset(db, user, body.name, authorised=body.authorised, note=body.note)
        return {"id": ds.id, "name": ds.name, "authorised": ds.authorised}

    @app.post("/api/admin/training/datasets/{dataset_id}/items", status_code=201)
    def admin_dataset_item(dataset_id: int, body: DatasetItem, db=Db, user=Admin):
        item = training.add_item(db, user, dataset_id, body.document_version_id)
        return {"included": item.included, "reason": item.reason}

    @app.get("/api/admin/training/datasets/{dataset_id}")
    def admin_dataset_get(dataset_id: int, db=Db, user=Admin):
        return training.build_dataset(db, dataset_id)

    @app.post("/api/admin/retention/run")
    def admin_retention(db=Db, user=Admin):
        n = apply_retention(db)
        purge_expired(db)
        record(db, actor_type="user", actor_id=user.id, action="admin.retention.run", details={"archived": n})
        db.commit()
        return {"archived": n}

    @app.get("/api/admin/audit")
    def admin_audit(limit: int = 200, task_id: int | None = None, db=Db, user=Admin):
        q = db.query(AuditEvent)
        if task_id is not None:
            q = q.filter_by(task_id=task_id)
        rows = q.order_by(AuditEvent.id.desc()).limit(min(limit, 1000)).all()
        return {"events": [{"id": e.id, "actor_type": e.actor_type, "actor_id": e.actor_id, "action": e.action,
                            "target": e.target, "details": e.details, "task_id": e.task_id,
                            "approval_id": e.approval_id, "created_at": e.created_at.isoformat()} for e in rows]}

    @app.get("/api/admin/audit/tasks/{task_id}")
    def admin_audit_task(task_id: int, db=Db, user=Admin):
        rows = db.query(AuditEvent).filter_by(task_id=task_id).order_by(AuditEvent.id).all()
        return {"events": [{"id": e.id, "actor_type": e.actor_type, "actor_id": e.actor_id, "action": e.action,
                            "target": e.target, "details": e.details, "task_id": e.task_id,
                            "approval_id": e.approval_id, "created_at": e.created_at.isoformat()} for e in rows]}

    # ------------------------------------------------------------- analytics
    @app.get("/api/analytics/datasets")
    def analytics_datasets(user=Actor):
        return {"datasets": analytics.datasets()}

    @app.post("/api/analytics/datasets", status_code=201)
    def analytics_save(body: AnalyticsSave, db=Db, user=Actor):
        import pandas as pd

        info = analytics.save(body.name, pd.DataFrame(body.records))
        record(db, actor_type="user", actor_id=user.id, action="analytics.save", target=body.name,
               details={"rows": info["rows"]})
        db.commit()
        return info

    @app.post("/api/analytics/query")
    def analytics_query(body: AnalyticsQuery, db=Db, user=Admin):
        rows = analytics.query(body.sql)
        return {"rows": [list(r) for r in rows]}

    # ---------------------------------------------------------------- static
    if (WEB_DIR / "index.html").exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(WEB_DIR / "index.html")

        @app.get("/favicon.ico", include_in_schema=False)
        def favicon():
            return JSONResponse({}, status_code=204)

    return app


def _scopes(user: User) -> set:
    from ..permissions import ROLE_SCOPES

    return ROLE_SCOPES.get(user.role, set())


def _grant_level(db, user: User, project_id: int) -> str | None:
    if is_admin(user):
        return "admin"
    g = db.query(ProjectGrant).filter_by(user_id=user.id, project_id=project_id).first()
    return g.level if g else None


def _seed_admin(SessionLocal, settings: Settings) -> None:
    with SessionLocal() as db:
        if db.query(User).filter_by(username=settings.admin_username).first() is None:
            if not settings.admin_password:
                log.warning("no admin password configured; the admin account was not created")
                return
            db.add(User(username=settings.admin_username, password_hash=hash_password(settings.admin_password),
                        role="admin"))
            db.commit()


seed_admin = _seed_admin   # public alias used by hail.initdb
