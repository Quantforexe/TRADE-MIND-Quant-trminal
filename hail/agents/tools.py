"""Structured HAIL tool API.

Agents never touch the operating system or the database directly. Every
capability is a registered tool with a required scope, a human-readable
description, a risk list and an approval policy. The approval policy has
three layers:

* consequential tools need approval in Mode A (approval-based);
* tools on the always-approve list need approval in BOTH modes;
* some tools need approval only for a specific target (for example reading a
  restricted research collection).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..audit import record
from ..memory.cache import ExternalUnavailable
from ..memory.pipeline import get_document, ingest_document, update_document
from ..models import Document, DocumentVersion, Project, ProjectGrant, User
from ..permissions import check, has_scope, require

# Actions that require approval regardless of autonomy mode (addendum list).
ALWAYS_APPROVAL_ACTIONS = (
    "deleting important research records",
    "overwriting protected documents",
    "changing user permissions",
    "changing system configuration",
    "adding or removing provider credentials",
    "external publication or sharing",
    "exporting confidential information",
    "accessing restricted research collections",
    "live trading or financial execution",
    "irreversible operations",
)

MODES = ("approval", "autonomous")


@dataclass
class ToolContext:
    db: object
    actor: User
    task: object
    providers: object | None = None
    external_sources: dict | None = None
    documents_dir: str | None = None
    approval_id: int | None = None


@dataclass
class Tool:
    name: str
    required_scope: str
    description: str
    handler: Callable[[ToolContext, dict], dict]
    risks: list[str] = field(default_factory=list)
    reversible: bool = True
    consequential: bool = False
    always_requires_approval: bool = False
    approval_reason: str = ""
    needs_approval_for: Callable[[ToolContext, dict], bool] | None = None

    def describe(self, params: dict) -> dict:
        target = (params.get("document_id") or params.get("target") or params.get("key")
                  or params.get("project_id") or params.get("user_id") or params.get("title"))
        if target is None and params.get("document_ids"):
            target = ",".join(str(d) for d in params["document_ids"])
        return {"tool": self.name, "action": self.description, "target": target,
                "expected_changes": self.expected_changes(params),
                "permission": self.required_scope, "risks": list(self.risks),
                "reversible": self.reversible}

    def expected_changes(self, params: dict) -> str:
        return self.description

    def requires_approval(self, ctx: ToolContext, params: dict, mode: str) -> tuple[bool, str]:
        if self.always_requires_approval:
            return True, self.approval_reason
        if self.needs_approval_for is not None and self.needs_approval_for(ctx, params):
            return True, "target requires approval"
        if mode == "approval" and self.consequential:
            return True, "consequential action in approval mode"
        if mode == "autonomous" and (self.consequential and not self.reversible):
            return True, "non-reversible action"
        return False, ""


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        check(name in self._tools, f"unknown tool '{name}'")
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def describe_all(self) -> list[dict]:
        return [{"name": t.name, "scope": t.required_scope, "description": t.description,
                 "risks": t.risks, "reversible": t.reversible, "consequential": t.consequential,
                 "always_requires_approval": t.always_requires_approval} for t in self._tools.values()]


# ----------------------------------------------------------------- handlers

def _search(ctx: ToolContext, params: dict) -> dict:
    from ..memory.retrieval import assemble_context

    sources = assemble_context(ctx.db, ctx.actor, params["query"], int(params.get("k", 5)),
                               task_id=ctx.task.id, agent_id=ctx.task.agent_id)
    return {"query": params["query"], "count": len(sources), "sources": sources}


def _read(ctx: ToolContext, params: dict) -> dict:
    doc = get_document(ctx.db, ctx.actor, int(params["document_id"]))
    ver = ctx.db.get(DocumentVersion, doc.current_version_id)
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.memory.read",
           target=f"document:{doc.id}", task_id=ctx.task.id,
           details={"version": ver.version_no if ver else None, "sensitivity": doc.sensitivity},
           approval_id=ctx.approval_id)
    ctx.db.commit()
    return {"document_id": doc.id, "title": doc.title, "version": ver.version_no if ver else None,
            "sensitivity": doc.sensitivity, "content": ver.content if ver else "",
            "provenance": ver.provenance if ver else {}}


def _read_needs_approval(ctx: ToolContext, params: dict) -> bool:
    doc = ctx.db.get(Document, int(params["document_id"]))
    return doc is not None and doc.sensitivity == "restricted"


def _create_document(ctx: ToolContext, params: dict) -> dict:
    doc = ingest_document(
        ctx.db, ctx.actor, title=params["title"], content=params["content"],
        project_id=params.get("project_id"), sensitivity=params.get("sensitivity", "organisation"),
        doc_type=params.get("doc_type", "agent_output"), source=params.get("source", "hail:agent"),
        documents_dir=ctx.documents_dir, actor_type="agent")
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.memory.write",
           target=f"document:{doc.id}", task_id=ctx.task.id, approval_id=ctx.approval_id)
    ctx.db.commit()
    return {"document_id": doc.id, "version": 1, "title": doc.title}


def _update_document(ctx: ToolContext, params: dict) -> dict:
    ver = update_document(ctx.db, ctx.actor, int(params["document_id"]), params["content"],
                          documents_dir=ctx.documents_dir, approval_id=ctx.approval_id,
                          actor_type="agent")
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.memory.write",
           target=f"document:{ver.document_id}", task_id=ctx.task.id, approval_id=ctx.approval_id,
           details={"version": ver.version_no})
    ctx.db.commit()
    return {"document_id": ver.document_id, "version": ver.version_no}


def _update_needs_approval(ctx: ToolContext, params: dict) -> bool:
    doc = ctx.db.get(Document, int(params["document_id"]))
    return doc is not None and doc.is_protected


def _export(ctx: ToolContext, params: dict) -> dict:
    from ..memory.pipeline import get_document as _get

    rows = []
    for did in params["document_ids"]:
        doc = _get(ctx.db, ctx.actor, int(did))
        ver = ctx.db.get(DocumentVersion, doc.current_version_id)
        rows.append({"document_id": doc.id, "title": doc.title, "content": ver.content if ver else ""})
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.memory.export",
           target=",".join(str(r["document_id"]) for r in rows), task_id=ctx.task.id,
           approval_id=ctx.approval_id, details={"count": len(rows)})
    ctx.db.commit()
    return {"exported": rows, "count": len(rows)}


def _market_data(ctx: ToolContext, params: dict) -> dict:
    check(ctx.external_sources and params["source"] in ctx.external_sources,
            f"unknown market source '{params['source']}'")
    result = ctx.external_sources[params["source"]].get(ctx.db, params["key"])
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.market.data",
           target=f"{params['source']}:{params['key']}", task_id=ctx.task.id,
           details={"is_live": result["is_live"]})
    ctx.db.commit()
    return result


def _provider_complete(ctx: ToolContext, params: dict) -> dict:
    check(ctx.providers is not None, "no AI providers configured")
    report = ctx.providers.complete([{"role": "user", "content": params["prompt"]}],
                                    task_type=params.get("task_type"))
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.model.call",
           target=f"{report.provider}/{report.model_id}", task_id=ctx.task.id,
           details={"switched": report.switched, "reason": report.reason})
    ctx.db.commit()
    return {"text": report.text, "model_used": f"{report.provider}/{report.model_id}",
            "model_report": report.as_dict()}


def _workspace_open(ctx: ToolContext, params: dict) -> dict:
    return {"opened": params.get("path", "workspace")}


def _layout_save(ctx: ToolContext, params: dict) -> dict:
    return {"saved": True, "layout": params.get("layout", {})}


def _admin_delete(ctx: ToolContext, params: dict) -> dict:
    from ..memory.pipeline import soft_delete_document

    soft_delete_document(ctx.db, ctx.actor, int(params["document_id"]), approval_id=ctx.approval_id,
                         actor_type="agent")
    return {"deleted_document_id": int(params["document_id"])}


def _admin_change_permissions(ctx: ToolContext, params: dict) -> dict:
    user = ctx.db.get(User, int(params["user_id"]))
    project = ctx.db.get(Project, int(params["project_id"]))
    check(user is not None and project is not None, "user or project not found")
    level = params.get("level", "member")
    check(level in ("member", "restricted"), "level must be member or restricted")
    grant = ctx.db.query(ProjectGrant).filter_by(user_id=user.id, project_id=project.id).first()
    if grant is None:
        grant = ProjectGrant(user_id=user.id, project_id=project.id, level=level)
        ctx.db.add(grant)
    else:
        grant.level = level
    ctx.db.commit()
    record(ctx.db, actor_type="agent", actor_id=ctx.task.agent_id, action="agent.permissions.change",
           target=f"user:{user.id}:project:{project.id}", task_id=ctx.task.id,
           approval_id=ctx.approval_id, details={"level": level})
    ctx.db.commit()
    return {"user_id": user.id, "project_id": project.id, "level": level}


def _describe_delete(params: dict) -> str:
    return f"Soft-delete research record document:{params.get('document_id')}"


def _describe_permissions(params: dict) -> str:
    return (f"Set user:{params.get('user_id')} access to project:{params.get('project_id')} "
            f"to '{params.get('level', 'member')}'")


def _describe_export(params: dict) -> str:
    return f"Export {len(params.get('document_ids', []))} document(s) with full content"


def _describe_update(params: dict) -> str:
    return f"Create a new version of document:{params.get('document_id')}"


def build_default_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(Tool("memory.search", "memory:read", "Search organisational memory", _search,
                      risks=["May surface information the requester is entitled to see; sources are logged."]))
    reg.register(Tool("memory.read", "memory:read", "Read a research document", _read,
                      risks=["Reading a restricted research collection requires approval."],
                      needs_approval_for=_read_needs_approval))
    reg.register(Tool("memory.create_document", "memory:write", "Create a research document",
                      _create_document, risks=["Adds a new record to shared memory."],
                      consequential=True))
    reg.register(Tool("memory.update_document", "memory:write", "Update a research document",
                      _update_document, risks=["Overwriting a protected document requires approval."],
                      consequential=True, needs_approval_for=_update_needs_approval))
    reg.register(Tool("memory.export", "memory:read", "Export research documents", _export,
                      risks=["Exporting confidential information."], consequential=True,
                      always_requires_approval=True,
                      approval_reason="exporting confidential information"))
    reg.register(Tool("market.data", "market:read", "Retrieve external market data", _market_data,
                      risks=["External source may be unavailable; cached data is labelled."]))
    reg.register(Tool("provider.complete", "agents:run", "Call the AI model registry", _provider_complete,
                      risks=["Sends the prompt to the configured AI provider (data leaves the LAN)."],
                      consequential=True))
    reg.register(Tool("workspace.open", "agents:run", "Open a workspace in the client UI", _workspace_open))
    reg.register(Tool("layout.save", "agents:run", "Save the client layout", _layout_save))
    reg.register(Tool("admin.delete_document", "admin", "Delete a research record", _admin_delete,
                      risks=["Deleting important research records.", "Irreversible for other users "
                             "until an administrator restores it."], reversible=False,
                      consequential=True, always_requires_approval=True,
                      approval_reason="deleting important research records"))
    reg.get("admin.delete_document").expected_changes = _describe_delete
    reg.register(Tool("admin.change_permissions", "admin", "Change user permissions",
                      _admin_change_permissions, risks=["Changing user permissions.",
                      "May grant access to restricted research."], reversible=True, consequential=True,
                      always_requires_approval=True, approval_reason="changing user permissions"))
    reg.get("admin.change_permissions").expected_changes = _describe_permissions
    reg.get("memory.export").expected_changes = _describe_export
    reg.get("memory.update_document").expected_changes = _describe_update
    return reg
