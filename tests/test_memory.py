"""MEMORY 1–7 — shared organisational intelligence memory."""

from __future__ import annotations

import json

import pandas as pd
from conftest import create_doc, login, make_user
from hail.memory import training
from hail.memory.analytical import AnalyticsStore
from hail.memory.retrieval import assemble_context
from hail.models import AuditEvent, Document, DocumentIndex, DocumentVersion


def test_memory_1_retention_pipeline_stages(env, client):
    h = login(client)
    raw = "Gold sweep notes.\r\nLine two\x00 with control chars."
    d = create_doc(client, h, title="Gold sweep", content=raw, source="terminal-3", tags=["gold", "sweep"],
                   doc_type="research_note")
    assert d["current_version"] == 1 and d["tags"] == ["gold", "sweep"]          # classification
    assert d["content"] == "Gold sweep notes.\nLine two with control chars."     # normalisation
    prov = d["provenance"]
    assert prov["source"] == "terminal-3" and "acquired_at" in prov and len(prov["content_hash"]) == 64
    assert d["quality"]["passed"] is True
    with env.SessionLocal() as db:
        assert db.query(DocumentIndex).filter_by(document_id=d["id"]).count() == 1     # indexed
        ev = db.query(AuditEvent).filter_by(action="document.create").one()
        assert ev.actor_type == "user" and ev.target == f"document:{d['id']}"
    # quality flags a very short document; invalid sensitivity / empty content are rejected
    assert create_doc(client, h, title="tiny", content="short.")["quality"]["warnings"] == ["very_short_content"]
    assert client.post("/api/memory/documents", headers=h, json={"title": "x", "content": "abc", "sensitivity": "secret"}).status_code == 422
    r = client.post("/api/memory/documents", headers=h, json={"title": "x", "content": "   "})
    assert r.status_code in (400, 422)


def test_memory_2_versioned_document_storage(env, client):
    h = login(client)
    d = create_doc(client, h, title="Versioned", content="First version body.")
    r = client.put(f"/api/memory/documents/{d['id']}", headers=h, json={"content": "Second version body."})
    assert r.status_code == 200 and r.json()["version"]["version_no"] == 2
    versions = client.get(f"/api/memory/documents/{d['id']}/versions").json()["versions"]
    assert [v["version_no"] for v in versions] == [1, 2]
    assert versions[0]["content_hash"] != versions[1]["content_hash"]
    assert client.get(f"/api/memory/documents/{d['id']}").json()["content"] == "Second version body."
    files = sorted(p.name for p in (env.tmp_path / "documents" / f"doc_{d['id']}").iterdir())
    assert files == ["v1.txt", "v2.txt"]
    assert (env.tmp_path / "documents" / f"doc_{d['id']}" / "v1.txt").read_text() == "First version body."


def test_memory_3_retrieval_returns_source_references(env, client):
    h = login(client)
    a = create_doc(client, h, title="Gold sweep", content="Liquidity sweeps above the Asian range.", source="terminal")
    create_doc(client, h, title="FX carry", content="Carry trade unwind in JPY.", source="desk-notes")
    hits = client.get("/api/memory/search?q=liquidity+sweeps").json()["results"]
    assert [x["document_id"] for x in hits] == [a["id"]]
    assert {"document_id", "version", "title", "source", "author_id", "created_at", "snippet"} <= set(hits[0])
    ctx = client.get("/api/memory/context?q=sweeps&k=3").json()
    assert ctx["sources"][0]["document_id"] == a["id"] and ctx["sources"][0]["source"] == "terminal"
    with env.SessionLocal() as db:
        admin = db.query(Document).first().author_id
        from hail.models import User
        user = db.get(User, admin)
        assemble_context(db, user, "sweeps", task_id=42)
        ev = db.query(AuditEvent).filter_by(action="agent.memory.retrieve").one()
        assert ev.task_id == 42 and ev.details["sources_used"] == [a["id"]]


def test_memory_4_permissions_organisation_project_restricted(env, client):
    admin = login(client)
    client.post("/api/admin/projects", headers=admin, json={"name": "secret-project", "is_restricted": True})
    make_user(env, "member1", "member")
    make_user(env, "researcher1", "researcher")
    org = create_doc(client, admin, title="Org wide", content="Organisation-wide liquidity playbook.", source="team")
    proj = create_doc(client, admin, title="Project note", content="Project-only liquidity plan.", source="team",
                      sensitivity="project", project_id=1)
    restr = create_doc(client, admin, title="Restricted note", content="Restricted liquidity plan.", source="team",
                       sensitivity="restricted", project_id=1)
    for username in ("member1", "researcher1"):
        c = SecondClient(client)
        u = c.post("/api/auth/login", json={"username": username, "password": "user-password-1"}).json()
        c.headers.update({"X-CSRF-Token": u["csrf_token"]})
        ids = {x["document_id"] for x in c.get("/api/memory/search?q=liquidity").json()["results"]}
        assert ids == {org["id"]}, f"{username} must only see organisation-wide material"
        assert c.get(f"/api/memory/documents/{restr['id']}").status_code == 403
        assert c.get(f"/api/memory/documents/{proj['id']}").status_code == 403
        # a researcher cannot write into a project they have no grant for
        r = c.post("/api/memory/documents", json={"title": "x", "content": "y" * 30, "project_id": 1, "sensitivity": "project"})
        assert r.status_code == 403
        # members cannot file restricted material or mark training rights
        r = c.post("/api/memory/documents", json={"title": "x", "content": "y" * 30, "sensitivity": "restricted"})
        assert r.status_code == 403
    client.post("/api/admin/projects/1/grants", headers=admin, json={"user_id": 2, "level": "member"})
    c = SecondClient(client)
    u = c.post("/api/auth/login", json={"username": "member1", "password": "user-password-1"}).json()
    c.headers.update({"X-CSRF-Token": u["csrf_token"]})
    ids = {x["document_id"] for x in c.get("/api/memory/search?q=liquidity").json()["results"]}
    assert ids == {org["id"], proj["id"]}, "member grant reveals the project document but not the restricted one"
    assert c.get(f"/api/memory/documents/{restr['id']}").status_code == 403
    client.post("/api/admin/projects/1/grants", headers=admin, json={"user_id": 2, "level": "restricted"})
    ids = {x["document_id"] for x in c.get("/api/memory/search?q=liquidity").json()["results"]}
    assert restr["id"] in ids


class SecondClient:
    """A second cookie jar over the same backend (simulates another user's client)."""

    def __init__(self, client):
        from fastapi.testclient import TestClient
        self.c = TestClient(client.app)
        self.headers = {}

    def get(self, p, **kw):
        return self.c.get(p, headers=self.headers, **kw)

    def post(self, p, **kw):
        return self.c.post(p, headers=self.headers, **kw)


def test_memory_5_training_datasets_are_curated_only(env, client):
    admin = login(client)
    make_user(env, "researcher1", "researcher")
    d = create_doc(client, admin, title="Rights cleared", content="Public domain research text.", source="manual")
    d2 = create_doc(client, admin, title="Confidential", content="Confidential client research text.", source="desk")
    # non-admins cannot create datasets or change data-rights flags
    other = SecondClient(client)
    u = other.post("/api/auth/login", json={"username": "researcher1", "password": "user-password-1"}).json()
    other.headers.update({"X-CSRF-Token": u["csrf_token"]})
    assert other.post("/api/admin/training/datasets", json={"name": "x"}).status_code == 403
    ds = client.post("/api/admin/training/datasets", headers=admin, json={"name": "gold-corpus-v1"}).json()
    assert ds["authorised"] is False
    ver_id = client.get(f"/api/memory/documents/{d['id']}/versions").json()["versions"][0]["id"]
    ver2_id = client.get(f"/api/memory/documents/{d2['id']}/versions").json()["versions"][0]["id"]
    item = client.post(f"/api/admin/training/datasets/{ds['id']}/items", headers=admin,
                       json={"document_version_id": ver_id}).json()
    assert item == {"included": False, "reason": "dataset_not_authorised"}
    with env.SessionLocal() as db:
        from hail.models import TrainingDataset
        tds = db.get(TrainingDataset, ds["id"]); tds.authorised = True; db.commit()
    item = client.post(f"/api/admin/training/datasets/{ds['id']}/items", headers=admin,
                       json={"document_version_id": ver_id}).json()
    assert item == {"included": False, "reason": "document_not_authorised_for_training"}
    client.post(f"/api/admin/documents/{d['id']}/training-rights", headers=admin, json={"authorised": True})
    client.post(f"/api/admin/training/datasets/{ds['id']}/items", headers=admin, json={"document_version_id": ver_id})
    client.post(f"/api/admin/training/datasets/{ds['id']}/items", headers=admin, json={"document_version_id": ver2_id})
    built = client.get(f"/api/admin/training/datasets/{ds['id']}", headers=admin).json()
    assert built["included_count"] == 1
    assert built["excluded"] == [{"document_version_id": ver2_id, "reason": "document_not_authorised_for_training"}]
    assert built["lineage"] == [{"document_version_id": ver_id}], "one lineage row per included version"
    # nothing enters a dataset without an explicit add: documents alone never populate it
    create_doc(client, admin, title="Auto?", content="Should never be in any dataset.", source="manual")
    assert client.get(f"/api/admin/training/datasets/{ds['id']}", headers=admin).json()["included_count"] == 1


def test_memory_6_analytics_store_separate_and_offline(env, client):
    store = AnalyticsStore(str(env.tmp_path / "analytics2"))
    info = store.save("equity_curve", pd.DataFrame({"step": [1, 2, 3], "equity": [5000, 5050, 5100]}))
    assert info["rows"] == 3 and info["path"].endswith(".parquet")
    assert [d["name"] for d in store.datasets()] == ["equity_curve"]
    rows = store.query(f"SELECT step, equity FROM '{info['path']}' WHERE equity > 5000 ORDER BY step")
    assert rows == [(2, 5050), (3, 5100)]
    store.close()
    # also reachable through the API; SQL execution is admin-only
    h = login(client)
    r = client.post("/api/analytics/datasets", headers=h, json={"name": "trades", "records": [{"r": 1}, {"r": -1}]})
    assert r.status_code == 201
    assert any(d["name"] == "trades" for d in client.get("/api/analytics/datasets").json()["datasets"])
    assert not list((env.tmp_path / "analytics").glob("*.sqlite*")), "analytics lives outside the app database"


def test_memory_7_retention_expiry_and_audit(env, client):
    h = login(client)
    d = create_doc(client, h, title="Expiring", content="This note has a short retention window.", source="team")
    with env.SessionLocal() as db:
        doc = db.get(Document, d["id"])
        from datetime import timedelta
        from hail.util import utcnow
        doc.retained_until = utcnow() - timedelta(days=1)
        db.commit()
    assert any(x["document_id"] == d["id"] for x in client.get("/api/memory/search?q=retention").json()["results"])
    r = client.post("/api/admin/retention/run", headers=h)
    assert r.json()["archived"] >= 1
    assert all(x["document_id"] != d["id"] for x in client.get("/api/memory/search?q=retention").json()["results"])
    events = client.get("/api/admin/audit").json()["events"]
    actions = {e["action"] for e in events}
    assert {"document.create", "document.archive", "admin.retention.run"} <= actions
    assert client.delete(f"/api/admin/documents/{d['id']}", headers=h).status_code == 200
    assert client.get(f"/api/memory/documents/{d['id']}").status_code == 404
    deleted = [e for e in client.get("/api/admin/audit").json()["events"] if e["action"] == "document.delete"]
    assert deleted and deleted[0]["target"] == f"document:{d['id']}"
