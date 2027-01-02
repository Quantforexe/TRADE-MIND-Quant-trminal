"""AGENT AUTONOMY 1–8 — dual-mode agent autonomy."""

from __future__ import annotations

import threading
import time

from fastapi.testclient import TestClient

from conftest import ADMIN_PASSWORD, FakeProvider, create_doc, login, make_user
from hail.api.app import create_app
from hail.config import Settings


def _approve_all(client, h, task_id, max_rounds=6):
    """Approve every pending approval for a task and resume it until it stops waiting."""
    t = client.get(f"/api/agents/tasks/{task_id}").json()
    for _ in range(max_rounds):
        if t["status"] != "waiting_approval":
            return t
        for a in client.get("/api/agents/approvals").json()["approvals"]:
            if a["task_id"] == task_id:
                client.post(f"/api/agents/approvals/{a['id']}/decide", headers=h, json={"approve": True})
        t = client.post(f"/api/agents/tasks/{task_id}/run", headers=h).json()
    return t


def _submit(client, h, task_type, payload, mode="approval", agent="agent-1"):
    r = client.post("/api/agents/tasks", headers=h, json={"agent_id": agent, "task_type": task_type,
                                                          "payload": payload, "mode": mode})
    assert r.status_code == 201, r.text
    return r.json()


# 1 ---------------------------------------------------------------- Mode A
def test_autonomy_1_mode_a_requires_approval_with_full_request(env, client):
    h = login(client)
    create_doc(client, h, title="Gold sweep", content="Liquidity sweeps above the Asian range.", source="terminal")
    t = _submit(client, h, "research_summary", {"query": "liquidity sweeps"})
    assert t["status"] == "waiting_approval" and t["next_step"] == 1
    assert env.primary.calls == 0, "the model must not be called before approval in Mode A"
    ap = client.get("/api/agents/approvals").json()["approvals"][0]
    assert ap["tool_name"] == "provider.complete" and ap["task_id"] == t["id"] and ap["step_index"] == 1
    for field in ("action", "target", "expected_changes", "permission", "risks"):
        assert ap[field], f"approval request must show {field}"
    assert ap["permission"] == "agents:run" and any("provider" in r for r in ap["risks"])
    # rejecting stops the task without executing the step
    r = client.post(f"/api/agents/approvals/{ap['id']}/decide", headers=h, json={"approve": False}).json()
    assert r["status"] == "rejected" and r["decided_by"] == 1
    t = client.get(f"/api/agents/tasks/{t['id']}").json()
    assert t["status"] == "failed" and "rejected" in t["error"] and env.primary.calls == 0
    # a fresh task, approved at each consequential step, completes and writes the document
    t = _submit(client, h, "research_summary", {"query": "liquidity sweeps"})
    seen = []
    while t["status"] == "waiting_approval":
        a = client.get("/api/agents/approvals").json()["approvals"][0]
        seen.append((a["step_index"], a["tool_name"], a["target"]))
        client.post(f"/api/agents/approvals/{a['id']}/decide", headers=h, json={"approve": True})
        t = client.post(f"/api/agents/tasks/{t['id']}/run", headers=h).json()
    assert t["status"] == "completed", t
    assert [x[:2] for x in seen] == [(1, "provider.complete"), (2, "memory.create_document")]
    assert seen[1][2] == "Research summary: liquidity sweeps", "approval names the document that will be created"
    assert t["result"]["sources_used"] == [1] and t["result"]["document_id"]
    assert t["model_used"] == "primary/model-a"


# 2 ---------------------------------------------------------------- Mode B
def test_autonomy_2_mode_b_runs_reversible_authorised_actions(env, client):
    h = login(client)
    t = _submit(client, h, "tidy_workspace", {}, mode="autonomous")
    assert t["status"] == "completed" and t["next_step"] == 2
    assert client.get("/api/agents/approvals").json()["approvals"] == []
    t = _submit(client, h, "market_brief", {"source": "fake", "key": "GC=F"}, mode="autonomous")
    assert t["status"] == "completed"
    assert t["model_used"] == "primary/model-a" and t["outputs"]["market.data"]["is_live"] is True
    assert client.get("/api/agents/approvals").json()["approvals"] == []


# 3 ------------------------------------------------------- always-approve list
def test_autonomy_3_always_approve_actions_in_both_modes(env, client):
    h = login(client)
    client.post("/api/admin/projects", headers=h, json={"name": "core"})
    make_user(env, "someone", "researcher")
    protected = create_doc(client, h, title="Protected", content="Protected research body.", source="team",
                           is_protected=True)
    for i in range(4):
        create_doc(client, h, title=f"Record {i}", content=f"Research record {i} body.", source="team")
    make_doc = lambda i: {"document_id": protected["id"] + 1 + i}  # noqa: E731
    cases = [("delete_record", make_doc(0), "admin.delete_document"),
             ("export_records", {"document_ids": [protected["id"] + 2]}, "memory.export"),
             ("change_permissions", {"user_id": 2, "project_id": 1, "level": "member"}, "admin.change_permissions"),
             ("update_document", {"document_id": protected["id"], "content": "Overwritten body."}, "memory.update_document")]
    for mode in ("approval", "autonomous"):
        for task_type, payload, tool in cases:
            t = _submit(client, h, task_type, payload, mode=mode, agent="agent-3")
            assert t["status"] == "waiting_approval", f"{task_type} in {mode} mode must wait for approval"
            ap = client.get("/api/agents/approvals").json()["approvals"][0]
            assert ap["tool_name"] == tool and ap["risks"]
            assert ap["expected_changes"] != ap["action"] and str(ap["target"]) != "None"
            client.post(f"/api/agents/approvals/{ap['id']}/decide", headers=h, json={"approve": True})
            t = client.post(f"/api/agents/tasks/{t['id']}/run", headers=h).json()
            assert t["status"] == "completed", (task_type, mode, t["error"])
    # nothing happened before approval: the protected document was overwritten exactly twice (once per mode)
    assert client.get(f"/api/memory/documents/{protected['id']}").json()["current_version"] == 3
    # reading a restricted collection requires approval in both modes
    vault = create_doc(client, h, title="Vault", content="Vault material.", source="team",
                       sensitivity="restricted", project_id=1)
    for mode in ("approval", "autonomous"):
        t = _submit(client, h, "read_document", {"document_id": vault["id"]}, mode=mode, agent="agent-3")
        assert t["status"] == "waiting_approval"
        assert _approve_all(client, h, t["id"])["status"] == "completed"
    # a rejection on the always-approve list leaves the record untouched
    t = _submit(client, h, "delete_record", make_doc(1), mode="autonomous", agent="agent-3")
    ap = client.get("/api/agents/approvals").json()["approvals"][0]
    client.post(f"/api/agents/approvals/{ap['id']}/decide", headers=h, json={"approve": False})
    assert client.get(f"/api/memory/documents/{protected['id'] + 2}").status_code == 200


# 4 ----------------------------------------------- identity, scopes, tool API
def test_autonomy_4_agent_identity_scopes_and_tool_api(env, client):
    make_user(env, "member1", "member")
    u = client.post("/api/auth/login", json={"username": "member1", "password": "user-password-1"}).json()
    hm = {"X-CSRF-Token": u["csrf_token"]}
    # a plan the agent's owner lacks scopes for is refused before anything runs
    r = client.post("/api/agents/tasks", headers=hm, json={"agent_id": "member-agent", "task_type": "research_summary",
                                                          "payload": {"query": "liquidity"}})
    assert r.status_code == 403 and "memory:write" in r.json()["detail"]
    r = client.post("/api/agents/tasks", headers=hm, json={"agent_id": "member-agent", "task_type": "delete_record",
                                                          "payload": {"document_id": 1}})
    assert r.status_code == 403 and "'admin'" in r.json()["detail"]
    assert client.get("/api/agents/tasks").json()["tasks"] == []
    # the refusal itself is audited under the agent identity
    c2 = TestClient(env.app)
    admin = login(c2)
    denied = [e for e in c2.get("/api/admin/audit").json()["events"] if e["action"] == "agent.task.denied"]
    assert denied and all(e["actor_type"] == "agent" and e["actor_id"] == "member-agent" for e in denied)
    assert {"memory:write"} <= set(denied[-1]["details"]["missing_scopes"])
    # an agent may only act on behalf of its owner: members cannot decide approvals or list them
    t = _submit(client, hm, "model_only", {"prompt": "hi"}, agent="member-agent")
    assert t["status"] == "waiting_approval"
    assert client.get("/api/agents/approvals").status_code == 403
    ap = c2.get("/api/agents/approvals").json()["approvals"][0]
    assert client.post(f"/api/agents/approvals/{ap['id']}/decide", headers=hm, json={"approve": True}).status_code == 403
    # members cannot see other users' tasks, approvers can
    assert len(client.get("/api/agents/tasks").json()["tasks"]) == 1, "members see only their own tasks"
    assert len(c2.get("/api/agents/tasks").json()["tasks"]) == 0 + len(client.get("/api/agents/tasks").json()["tasks"])
    # tools exist only through the registry; unknown task types and modes are rejected
    assert client.post("/api/agents/tasks", headers=hm, json={"agent_id": "x", "task_type": "format_disk",
                                                             "payload": {}}).status_code == 400
    assert client.post("/api/agents/tasks", headers=hm, json={"agent_id": "x", "task_type": "model_only",
                                                             "payload": {}, "mode": "yolo"}).status_code == 422
    tools = client.get("/api/agents/tools").json()
    assert "format_disk" not in [t["name"] for t in tools["tools"]]
    assert {"memory.export", "admin.delete_document", "admin.change_permissions"} <= {
        t["name"] for t in tools["tools"] if t["always_requires_approval"]}
    health = client.get("/api/agents/health").json()
    assert "live trading or financial execution" in health["always_approval_actions"]
    assert health["tools"] == sorted(t["name"] for t in tools["tools"])
    assert c2.get("/api/auth/me").json()["user"]["role"] == "admin"


# 5 -------------------------------------------- cancellation and timeouts
def test_autonomy_5_cancellation_and_step_timeouts(env, client):
    h = login(client)
    runtime = client.app.state.runtime
    t = _submit(client, h, "research_summary", {"query": "x"})
    assert t["status"] == "waiting_approval"
    assert client.post(f"/api/agents/tasks/{t['id']}/cancel", headers=h).json()["status"] == "cancelled"
    assert client.post(f"/api/agents/tasks/{t['id']}/run", headers=h).json()["status"] == "cancelled"
    # cancellation while a step is executing (slow provider)
    env.primary.behaviour = "slow"
    t2 = _submit(client, h, "model_only", {"prompt": "hi"}, agent="agent-5")
    a = [x for x in client.get("/api/agents/approvals").json()["approvals"] if x["task_id"] == t2["id"]][0]
    client.post(f"/api/agents/approvals/{a['id']}/decide", headers=h, json={"approve": True})
    result = {}

    def runner():
        result["task"] = runtime.run(t2["id"])

    th = threading.Thread(target=runner)
    th.start()
    _wait_status(client, t2["id"], "running")
    c = client.post(f"/api/agents/tasks/{t2['id']}/cancel", headers=h).json()
    assert c["cancel_requested"] is True and c["status"] == "running"
    th.join(timeout=10)
    assert result["task"].status == "cancelled"
    assert result["task"].model_used is None, "a cancelled task must not report a model result"
    # step timeout fails the task with an explicit reason
    env.primary.behaviour = "ok"
    runtime.step_timeout = 0.2
    env.primary.behaviour = "slow"
    t3 = _submit(client, h, "model_only", {"prompt": "hi"}, mode="autonomous", agent="agent-5")
    assert t3["status"] == "failed" and "timed out" in t3["error"]


def _wait_status(client, task_id, status, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if client.get(f"/api/agents/tasks/{task_id}").json()["status"] == status:
            return
        time.sleep(0.02)
    raise AssertionError(f"task {task_id} never reached {status}")


def test_autonomy_5b_cancel_paused_and_queued_tasks(env, client):
    h = login(client)
    client.app.state.external_sources["fake"].fetch = lambda k: (_ for _ in ()).throw(ConnectionError("down"))
    t = _submit(client, h, "market_brief", {"source": "fake", "key": "X"}, mode="autonomous")
    assert t["status"] == "paused_external" and "unavailable" in t["error"]
    assert client.post(f"/api/agents/tasks/{t['id']}/cancel", headers=h).json()["status"] == "cancelled"
    # another user who is not an approver cannot cancel someone else's task
    make_user(env, "member1", "member")
    c2 = TestClient(client.app)
    u = c2.post("/api/auth/login", json={"username": "member1", "password": "user-password-1"}).json()
    r = c2.post(f"/api/agents/tasks/{t['id']}/cancel", headers={"X-CSRF-Token": u["csrf_token"]})
    assert r.status_code == 403


# 6 -------------------------------------------------- limits and queues
def test_autonomy_6_limits_queues_and_concurrency(env, client):
    h = login(client)
    runtime = client.app.state.runtime
    assert runtime.max_steps == 12 and runtime.max_concurrent == 4
    # concurrency: once the single slot is taken, another agent is refused with 429
    single = create_app(Settings(database_url=f"sqlite:///{env.tmp_path}/single.sqlite", analytics_dir=str(env.tmp_path / "a"),
                                 documents_dir=str(env.tmp_path / "d"), secret_key="x" * 32,
                                 admin_password="pw-admin-1234", max_concurrent_agents=1), providers=env.providers)
    with TestClient(single) as c2:
        h2 = login(c2, "admin", "pw-admin-1234")
        rt = single.state.runtime
        rt._slots.acquire()
        r = c2.post("/api/agents/tasks", headers=h2, json={"agent_id": "a", "task_type": "model_only",
                                                           "payload": {"prompt": "hi"}, "mode": "autonomous"})
        assert r.status_code == 429 and r.json()["code"] == "capacity"
        rt._slots.release()
        assert c2.post("/api/agents/tasks", headers=h2, json={"agent_id": "a", "task_type": "model_only",
                                                              "payload": {"prompt": "hi"}, "mode": "autonomous"}).json()["status"] == "completed"
        rt.stop()
    # step limit
    limited = create_app(Settings(database_url=f"sqlite:///{env.tmp_path}/limited.sqlite", analytics_dir=str(env.tmp_path / "a"),
                                  documents_dir=str(env.tmp_path / "d"), secret_key="x" * 32,
                                  admin_password="pw-admin-1234", max_steps_per_task=2), providers=env.providers)
    with TestClient(limited) as c3:
        h3 = login(c3, "admin", "pw-admin-1234")
        r = c3.post("/api/agents/tasks", headers=h3, json={"agent_id": "a", "task_type": "research_summary",
                                                           "payload": {"query": "x"}, "mode": "autonomous"})
        assert r.status_code == 400 and "step limit" in r.json()["detail"]
        limited.state.runtime.stop()
    # background submission queues and executes the task
    t = client.post("/api/agents/tasks", headers=h, json={"agent_id": "bg", "task_type": "tidy_workspace",
                                                          "payload": {}, "mode": "autonomous",
                                                          "background": True}).json()
    assert t["status"] == "queued"
    _wait_status(client, t["id"], "completed")
    runtime.stop()


# 7 --------------------------------------------------------- audit trail
def test_autonomy_7_complete_audit_trail_per_task(env, client):
    h = login(client)
    create_doc(client, h, title="Gold sweep", content="Liquidity sweeps above the range.", source="terminal")
    t = _submit(client, h, "research_summary", {"query": "liquidity"}, agent="audited-agent")
    t = _approve_all(client, h, t["id"])
    assert t["status"] == "completed"
    events = client.get(f"/api/admin/audit/tasks/{t['id']}").json()["events"]
    actions = [e["action"] for e in events]
    assert actions[0] == "agent.task.submit"
    assert {"agent.step", "agent.approval.requested", "agent.approval.decide", "agent.task.completed"} <= set(actions)
    steps = [e for e in events if e["action"] == "agent.step"]
    assert [s["details"]["tool"] for s in steps] == ["memory.search", "provider.complete", "memory.create_document"]
    assert all(e["task_id"] == t["id"] for e in events)
    agent_events = [e for e in events if e["actor_type"] == "agent"]
    assert agent_events and all(e["actor_id"] == "audited-agent" for e in agent_events)
    decided = [e for e in events if e["action"] == "agent.approval.decide"]
    assert all(e["approval_id"] and e["actor_type"] == "user" for e in decided)
    approved_steps = [s for s in steps if s["details"]["tool"] != "memory.search"]
    assert all(s["approval_id"] for s in approved_steps), "approved steps link to their approval"
    model_step = [s for s in steps if s["details"]["tool"] == "provider.complete"][0]
    assert model_step["details"]["model_used"] == "primary/model-a"
    make_user(env, "member1", "member")
    u = client.post("/api/auth/login", json={"username": "member1", "password": "user-password-1"}).json()
    assert client.get("/api/admin/audit", headers={"X-CSRF-Token": u["csrf_token"]}).status_code == 403


# 8 -------------------------------------------------- AI model switching
def test_autonomy_8_model_switching_reports_the_model_used(client):
    h = login(client)
    env = client.app.state
    env.providers._primary[0].behaviour = "quota"
    t = _submit(client, h, "model_only", {"prompt": "hi"}, mode="autonomous")
    assert t["status"] == "completed"
    assert t["model_used"] == "secondary/model-b", "must report the model that actually answered"
    rep = t["provider_report"]
    assert rep["switched"] is True and rep["requested_provider"] == "primary" and "quota_exceeded" in rep["reason"]
    assert [a["ok"] for a in rep["attempts"]] == [False, True]
    assert rep["attempts"][0]["error_type"] == "quota_exceeded"
    # a rate-limited provider is also switched away from, with the reason recorded
    env.providers._primary[0].behaviour = "rate"
    t = _submit(client, h, "model_only", {"prompt": "hi"}, mode="autonomous")
    assert t["model_used"] == "secondary/model-b" and "rate_limited" in t["provider_report"]["reason"]
    # if every provider fails the task pauses instead of fabricating output
    env.providers._secondary[0].behaviour = "down"
    t = _submit(client, h, "model_only", {"prompt": "hi"}, mode="autonomous")
    assert t["status"] == "paused_external" and t["model_used"] is None
    assert "all AI providers failed" in t["error"]
    # a task-specific provider is preferred for its task type
    env.providers._primary[0].behaviour = "ok"
    special = FakeProvider("task-specific", "model-t")
    env.providers.add(special, task_types=("model_only",))
    t = _submit(client, h, "model_only", {"prompt": "hi"}, mode="autonomous")
    assert t["model_used"] == "task-specific/model-t" and t["provider_report"]["switched"] is False
    assert client.get("/api/agents/providers").json()["providers"][0]["role"] == "task-specific"


def test_autonomy_8b_model_identity_is_never_misrepresented(client):
    h = login(client)
    env = client.app.state
    create_doc(client, h, title="Gold sweep", content="Liquidity sweeps above the range.", source="terminal")
    env.providers._primary[0].behaviour = "quota"
    t = _submit(client, h, "research_summary", {"query": "liquidity"}, mode="autonomous")
    assert t["status"] == "completed" and t["model_used"] == "secondary/model-b"
    doc = client.get(f"/api/memory/documents/{t['result']['document_id']}").json()
    assert "secondary/model-b" in doc["source"] and "primary" not in doc["source"]
    assert client.get("/api/agents/health").json()["status"] == "ok"
