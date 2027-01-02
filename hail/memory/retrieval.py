"""Retrieval: Search -> Permission verification -> Relevant documents ->
Context assembly. Every retrieved passage carries its source references so
researchers can trace the origin of conclusions. Semantic retrieval is an
extension point (`SemanticIndex`); the default index is keyword-based.
"""

from __future__ import annotations

from ..audit import record
from ..models import Document, DocumentIndex, DocumentVersion
from ..permissions import can_read_document


def _terms(query: str) -> list[str]:
    return [t for t in query.lower().split() if len(t) >= 2][:12]


def _score(text: str, terms: list[str], title: str) -> float:
    s = sum(1 for t in terms if t in text)
    s += 0.5 * sum(1 for t in terms if t in title.lower())
    return s


def search_documents(db, actor, query: str, *, project_id: int | None = None,
                     doc_type: str | None = None, limit: int = 20) -> list[dict]:
    terms = _terms(query)
    index_rows = db.query(DocumentIndex).all()
    results = []
    for row in index_rows:
        doc = db.get(Document, row.document_id)
        if doc is None or doc.deleted_at is not None:
            continue
        if project_id is not None and doc.project_id != project_id:
            continue
        if doc_type and doc.doc_type != doc_type:
            continue
        # permission verification happens BEFORE anything is returned
        if not can_read_document(db, actor, doc):
            continue
        sc = _score(row.search_text, terms, doc.title)
        if terms and sc <= 0:
            continue
        results.append((sc, doc, row))
    results.sort(key=lambda r: (-r[0], -r[1].id))
    return [_summarise(db, doc, row, sc) for sc, doc, row in results[:limit]]


def _summarise(db, doc: Document, row: DocumentIndex, score: float) -> dict:
    ver = db.get(DocumentVersion, row.document_version_id)
    snippet = ver.content[:240].replace("\n", " ") if ver else ""
    return {
        "document_id": doc.id, "version": ver.version_no if ver else None, "title": doc.title,
        "doc_type": doc.doc_type, "sensitivity": doc.sensitivity, "project_id": doc.project_id,
        "source": doc.source, "author_id": doc.author_id, "created_at": doc.created_at.isoformat(),
        "snippet": snippet, "score": round(score, 2),
    }


def assemble_context(db, actor, query: str, k: int = 5, *, task_id: int | None = None,
                    agent_id: str | None = None) -> list[dict]:
    hits = search_documents(db, actor, query, limit=k)
    sources = [{
        "document_id": h["document_id"], "version": h["version"], "title": h["title"],
        "snippet": h["snippet"], "source": h["source"], "author_id": h["author_id"],
        "created_at": h["created_at"], "sensitivity": h["sensitivity"], "score": h["score"],
    } for h in hits]
    if task_id is not None:
        record(db, actor_type="agent", actor_id=agent_id or f"task:{task_id}", action="agent.memory.retrieve",
               details={"query": query, "sources_used": [s["document_id"] for s in sources]},
               task_id=task_id)
        db.commit()
    return sources
