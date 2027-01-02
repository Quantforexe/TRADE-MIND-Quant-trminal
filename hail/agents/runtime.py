"""Agent runtime.

Tasks are resumable state machines: queued -> running -> (waiting_approval |
paused_external | completed | failed | cancelled). Every step goes through
the structured tool API; the runtime enforces scopes, the two autonomy modes,
the always-approve list, cancellation, per-step timeouts, concurrency limits
and writes an audit event for each transition.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Callable

from ..audit import record
from ..memory.cache import ExternalUnavailable
from ..models import AgentTask, ApprovalRequest, User
from ..permissions import check, found, has_scope, require
from ..providers import ProviderUnavailableError
from .tools import MODES, ToolContext, ToolRegistry

STATUSES = ("queued", "running", "waiting_approval", "paused_external", "completed", "failed",
            "cancelled")


@dataclass
class Step:
    tool: str
    build: Callable[[dict, dict], dict]


def _p(tool: str, build: Callable[[dict, dict], dict]) -> Step:
    return Step(tool, build)


def _research_prompt(payload: dict, outputs: dict) -> dict:
    sources = outputs.get("memory.search", {}).get("sources", [])
    ctx = "\n".join(f"- [{s['title']}] (document {s['document_id']} v{s['version']}, source: {s['source']}): "
                    f"{s['snippet']}" for s in sources)
    return {"prompt": f"Research question: {payload['query']}\n\nSources:\n{ctx}\n\nSummarise with "
                      f"source references.", "task_type": "research_summary"}


def _research_doc(payload: dict, outputs: dict) -> dict:
    model = outputs.get("provider.complete", {}).get("model_used", "none")
    return {"title": payload.get("title", f"Research summary: {payload['query']}"),
            "content": outputs.get("provider.complete", {}).get("text", ""),
            "source": f"hail:agent via {model}", "doc_type": "agent_output"}


def _market_prompt(payload: dict, outputs: dict) -> dict:
    d = outputs.get("market.data", {})
    label = "live" if d.get("is_live") else f"CACHED ({d.get('age_seconds')}s old, NOT live)"
    return {"prompt": f"Market data for {payload['source']}:{payload['key']} ({label}): "
                      f"{json.dumps(d.get('data'))}\nWrite a brief market note and state clearly "
                      f"whether the data is live or cached.", "task_type": "market_brief"}


PLANS: dict[str, list[Step]] = {
    "research_summary": [_p("memory.search", lambda p, o: {"query": p["query"], "k": p.get("k", 5)}),
                         _p("provider.complete", _research_prompt),
                         _p("memory.create_document", _research_doc)],
    "market_brief": [_p("market.data", lambda p, o: {"source": p["source"], "key": p["key"]}),
                     _p("provider.complete", _market_prompt)],
    "tidy_workspace": [_p("workspace.open", lambda p, o: {"path": p.get("path", "workspace")}),
                       _p("layout.save", lambda p, o: {"layout": p.get("layout", {"default": True})})],
    "read_document": [_p("memory.read", lambda p, o: {"document_id": p["document_id"]})],
    "update_document": [_p("memory.update_document", lambda p, o: {"document_id": p["document_id"],
                                                                   "content": p["content"]})],
    "delete_record": [_p("admin.delete_document", lambda p, o: {"document_id": p["document_id"]})],
    "export_records": [_p("memory.export", lambda p, o: {"document_ids": p["document_ids"]})],
    "change_permissions": [_p("admin.change_permissions", lambda p, o: {
        "user_id": p["user_id"], "project_id": p["project_id"], "level": p.get("level", "member")})],
    "model_only": [_p("provider.complete", lambda p, o: {"prompt": p["prompt"], "task_type": "model_only"})],
}


class StepTimeout(Exception):
    pass


class AgentRuntime:
    def __init__(self, session_factory, registry: ToolRegistry, providers=None, external_sources=None,
                 documents_dir: str | None = None, *, max_steps: int = 12, step_timeout: float = 30.0,
                 max_concurrent: int = 4):
        self.session_factory = session_factory
        self.registry = registry
        self.providers = providers
        self.external_sources = external_sources or {}
        self.documents_dir = documents_dir
        self.max_steps = max_steps
        self.step_timeout = step_timeout
        self.max_concurrent = max_concurrent
        self._slots = threading.BoundedSemaphore(max_concurrent)
        self._lock = threading.Lock()
        self._executor: ThreadPoolExecutor | None = None
        self._step_pool = ThreadPoolExecutor(max_workers=max_concurrent)

    # ------------------------------------------------------------- lifecycle
    def submit(self, db, actor: User, *, agent_id: str, task_type: str, payload: dict,
               mode: str = "approval") -> AgentTask:
        check(mode in MODES, f"mode must be one of {MODES}")
        check(task_type in PLANS, f"unknown task type '{task_type}'")
        check(bool(agent_id.strip()), "agent_id is required")
        check(len(PLANS[task_type]) <= self.max_steps, "plan exceeds the step limit")
        missing = sorted({self.registry.get(st.tool).required_scope for st in PLANS[task_type]
                          if not has_scope(actor, self.registry.get(st.tool).required_scope)})
        if missing:
            record(db, actor_type="agent", actor_id=agent_id.strip(), action="agent.task.denied",
                   details={"task_type": task_type, "missing_scopes": missing, "owner_id": actor.id})
            db.commit()
            raise PermissionError(f"agent '{agent_id.strip()}' (owner {actor.username}) lacks scope(s) "
                                  f"{missing} required by task type '{task_type}'")
        task = AgentTask(agent_id=agent_id.strip(), task_type=task_type, mode=mode, owner_id=actor.id,
                         payload=payload, plan={}, outputs={}, status="queued")
        db.add(task)
        db.commit()
        record(db, actor_type="user", actor_id=actor.id, action="agent.task.submit",
               target=f"task:{task.id}", task_id=task.id,
               details={"agent_id": task.agent_id, "task_type": task_type, "mode": mode})
        db.commit()
        return task

    def cancel(self, db, actor: User, task_id: int) -> AgentTask:
        task = db.get(AgentTask, task_id)
        found(task is not None, "task not found")
        require(task.owner_id == actor.id or has_scope(actor, "agents:approve"),
                "not permitted to cancel this task")
        task.cancel_requested = True
        if task.status in ("queued", "waiting_approval", "paused_external"):
            task.status = "cancelled"
            task.finished_at = _now()
        for ap in db.query(ApprovalRequest).filter_by(task_id=task.id, status="pending"):
            ap.status = "cancelled"
            ap.decided_at, ap.decided_by = _now(), actor.id
        db.commit()
        record(db, actor_type="user", actor_id=actor.id, action="agent.task.cancel",
               target=f"task:{task.id}", task_id=task.id, details={"status": task.status})
        db.commit()
        return task

    def decide(self, db, approver: User, approval_id: int, approve: bool) -> ApprovalRequest:
        require(has_scope(approver, "agents:approve"), "not permitted to decide approvals")
        ap = db.get(ApprovalRequest, approval_id)
        found(ap is not None, "approval not found")
        require(ap.status == "pending", f"approval already {ap.status}")
        task = db.get(AgentTask, ap.task_id)
        require(task.status == "waiting_approval", f"task is {task.status}, not awaiting approval")
        ap.status = "approved" if approve else "rejected"
        ap.decided_at, ap.decided_by = _now(), approver.id
        if approve:
            task.status = "queued"
            plan = dict(task.plan or {})
            plan["approved_step"] = task.next_step
            plan["approval_id"] = ap.id
            task.plan = plan
        else:
            task.status = "failed"
            task.error = f"approval rejected for step {ap.step_index} ({ap.tool_name})"
            task.finished_at = _now()
        db.commit()
        record(db, actor_type="user", actor_id=approver.id, action="agent.approval.decide",
               target=f"approval:{ap.id}", task_id=task.id, approval_id=ap.id,
               details={"decision": ap.status, "tool": ap.tool_name})
        db.commit()
        return ap

    def pending_approvals(self, db) -> list[ApprovalRequest]:
        return db.query(ApprovalRequest).filter_by(status="pending").order_by(ApprovalRequest.id).all()

    def health(self, db) -> dict:
        counts = {s: 0 for s in STATUSES}
        for t in db.query(AgentTask).all():
            counts[t.status] = counts.get(t.status, 0) + 1
        providers = self.providers.status() if self.providers is not None else []
        degraded = counts["paused_external"] > 0 or not providers
        return {"status": "degraded" if degraded else "ok", "tasks": counts,
                "max_steps": self.max_steps, "step_timeout_seconds": self.step_timeout,
                "max_concurrent_agents": self.max_concurrent, "providers": providers,
                "tools": self.registry.names(), "always_approval_actions": _always_list()}

    # ------------------------------------------------------------- execution
    def run(self, task_id: int) -> AgentTask:
        """Execute a task until it completes, pauses or needs approval. Resumable."""
        with self.session_factory() as db:
            task = db.get(AgentTask, task_id)
            found(task is not None, "task not found")
            if task.status in ("completed", "failed", "cancelled"):
                return task
            if not self._slots.acquire(blocking=False):
                raise RuntimeError("agent capacity reached: max_concurrent_agents")
            try:
                task.status = "running"
                task.started_at = task.started_at or _now()
                db.commit()
                self._execute(db, task)
            finally:
                self._slots.release()
            db.refresh(task)
            return task

    def _execute(self, db, task: AgentTask) -> None:
        plan = PLANS[task.task_type]
        outputs = dict(task.outputs or {})
        plan_state = dict(task.plan or {})
        actor = db.get(User, task.owner_id)
        while task.next_step < len(plan):
            db.refresh(task)          # pick up cancellation / status changes made from other sessions
            if task.cancel_requested:
                self._finish(db, task, "cancelled", "cancelled by user", record_action="agent.task.cancelled")
                return
            if task.next_step >= self.max_steps:
                self._finish(db, task, "failed", "step limit exceeded", record_action="agent.task.failed")
                return
            step = plan[task.next_step]
            tool = self.registry.get(step.tool)
            ctx = ToolContext(db=db, actor=actor, task=task, providers=self.providers,
                              external_sources=self.external_sources, documents_dir=self.documents_dir)
            params = step.build(dict(task.payload or {}), outputs)
            # scope enforcement
            if not has_scope(actor, tool.required_scope):
                record(db, actor_type="agent", actor_id=task.agent_id, action="agent.step.denied",
                       target=f"task:{task.id}", task_id=task.id,
                       details={"step": task.next_step, "tool": tool.name, "required_scope": tool.required_scope})
                self._finish(db, task, "failed", f"unauthorised: tool {tool.name} requires scope "
                              f"{tool.required_scope}", record_action=None)
                return
            approved_step = plan_state.get("approved_step")
            approval_id = None
            if approved_step == task.next_step and plan_state.get("approval_id"):
                approval_id = int(plan_state["approval_id"])
                ctx.approval_id = approval_id
            else:
                needs, reason = tool.requires_approval(ctx, params, task.mode)
                if needs:
                    desc = tool.describe(params)
                    ap = ApprovalRequest(task_id=task.id, step_index=task.next_step, tool_name=tool.name,
                                         action=desc["action"], target_resource=str(desc["target"]),
                                         expected_changes=desc["expected_changes"],
                                         permission_required=tool.required_scope, risks=tool.risks,
                                         status="pending", requested_at=_now())
                    db.add(ap)
                    db.flush()
                    task.status = "waiting_approval"
                    db.commit()
                    record(db, actor_type="agent", actor_id=task.agent_id, action="agent.approval.requested",
                           target=f"approval:{ap.id}", task_id=task.id, approval_id=ap.id,
                           details={"tool": tool.name, "reason": reason, "mode": task.mode})
                    db.commit()
                    return
            # execute with timeout
            try:
                result = self._call(tool.handler, ctx, params)
            except (ProviderUnavailableError, ExternalUnavailable) as exc:
                self._finish(db, task, "paused_external", f"external dependency unavailable: {exc}",
                             record_action="agent.task.paused")
                return
            except StepTimeout:
                self._finish(db, task, "failed", f"step {task.next_step} ({tool.name}) timed out after "
                             f"{self.step_timeout}s", record_action="agent.task.failed")
                return
            except PermissionError as exc:
                record(db, actor_type="agent", actor_id=task.agent_id, action="agent.step.denied",
                       target=f"task:{task.id}", task_id=task.id,
                       details={"step": task.next_step, "tool": tool.name, "error": str(exc)})
                self._finish(db, task, "failed", f"permission denied: {exc}", record_action=None)
                return
            except Exception as exc:  # noqa: BLE001 - a failing step fails the task, never the service
                self._finish(db, task, "failed", f"step {task.next_step} ({tool.name}) failed: {exc}",
                             record_action="agent.task.failed")
                return
            db.refresh(task)
            if task.cancel_requested:   # cancelled while the step was executing
                self._finish(db, task, "cancelled", "cancelled by user", record_action="agent.task.cancelled")
                return
            outputs[tool.name] = _jsonable(result)
            if tool.name == "provider.complete":
                task.model_used = result.get("model_used")
                task.provider_report = result.get("model_report")
            task.outputs = dict(outputs)   # new object so the JSON column registers the change
            task.next_step += 1
            plan_state.pop("approved_step", None)
            plan_state.pop("approval_id", None)
            task.plan = dict(plan_state)
            db.commit()
            record(db, actor_type="agent", actor_id=task.agent_id, action="agent.step",
                   target=f"task:{task.id}", task_id=task.id, approval_id=approval_id,
                   details={"step": task.next_step - 1, "tool": tool.name,
                            "model_used": result.get("model_used") if tool.name == "provider.complete" else None})
            db.commit()
        task.result = _summarise(task, outputs)
        self._finish(db, task, "completed", None, record_action="agent.task.completed")

    def _call(self, handler, ctx: ToolContext, params: dict):
        fut = self._step_pool.submit(handler, ctx, params)
        try:
            return fut.result(timeout=self.step_timeout)
        except FutureTimeout:
            fut.cancel()
            raise StepTimeout() from None

    def _finish(self, db, task: AgentTask, status: str, error: str | None, record_action: str | None) -> None:
        task.status = status
        task.error = error
        task.finished_at = _now() if status in ("completed", "failed", "cancelled") else None
        db.commit()
        if record_action:
            record(db, actor_type="agent", actor_id=task.agent_id, action=record_action,
                   target=f"task:{task.id}", task_id=task.id, details={"status": status, "error": error,
                                                                       "model_used": task.model_used})
            db.commit()

    # ------------------------------------------------------------- background
    def start(self, workers: int = 1) -> None:
        with self._lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(max_workers=workers)

    def submit_background(self, db, actor: User, **kwargs) -> AgentTask:
        task = self.submit(db, actor, **kwargs)
        self.start()
        self._executor.submit(self._run_safe, task.id)
        return task

    def _run_safe(self, task_id: int) -> None:
        try:
            self.run(task_id)
        except Exception:  # noqa: BLE001 - background failures are recorded on the task
            pass

    def stop(self) -> None:
        with self._lock:
            if self._executor is not None:
                self._executor.shutdown(wait=False)
                self._executor = None
        self._step_pool.shutdown(wait=False)


def _now():
    from ..util import utcnow

    return utcnow()


def _always_list():
    from .tools import ALWAYS_APPROVAL_ACTIONS

    return list(ALWAYS_APPROVAL_ACTIONS)


def _jsonable(value):
    try:
        json.dumps(value)
        return value
    except TypeError:
        return {"value": str(value)}


def _summarise(task: AgentTask, outputs: dict) -> dict:
    summary = {"task_id": task.id, "task_type": task.task_type, "mode": task.mode,
               "steps_completed": task.next_step, "model_used": task.model_used,
               "provider_report": task.provider_report}
    if task.task_type == "research_summary":
        summary["document_id"] = outputs.get("memory.create_document", {}).get("document_id")
        summary["sources_used"] = [s["document_id"] for s in outputs.get("memory.search", {}).get("sources", [])]
    elif task.task_type == "market_brief":
        d = outputs.get("market.data", {})
        summary["market_data_is_live"] = d.get("is_live")
        summary["market_data_fetched_at"] = d.get("fetched_at")
    elif task.task_type in ("delete_record", "update_document", "export_records", "change_permissions"):
        summary["effect"] = outputs
    return summary
