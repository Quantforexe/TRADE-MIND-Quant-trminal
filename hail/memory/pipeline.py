"""Intelligence retention pipeline.

Validation -> Normalisation -> Provenance -> Quality checks -> Classification
-> Permission checks -> Storage -> Indexing. Every document is versioned;
every version carries provenance and a quality report.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from ..audit import record
from ..models import Document, DocumentIndex, DocumentVersion
from ..permissions import can_read_document, can_write_project, check, found, is_admin, require
from ..util import utcnow

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAX_BYTES = 5_000_000


class ApprovalRequired(PermissionError):
    """Raised when a write needs an approval that has not been granted."""


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    return CONTROL_CHARS.sub("", text).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def quality_checks(title: str, content: str, source: str) -> dict:
    warnings = []
    if not title.strip():
        warnings.append("missing_title")
    if not source.strip():
        warnings.append("missing_source")
    if len(content) < 20:
        warnings.append("very_short_content")
    if len(content.encode("utf-8")) > MAX_BYTES:
        warnings.append("too_large")
    return {"passed": "too_large" not in warnings and "missing_title" not in warnings,
            "length": len(content), "warnings": warnings}


def classify(doc_type: str, sensitivity: str, tags: list | None) -> dict:
    from ..models import SENSITIVITY

    check(sensitivity in SENSITIVITY, f"unknown sensitivity '{sensitivity}'")
    return {"doc_type": doc_type, "sensitivity": sensitivity, "tags": sorted(set(tags or []))}


def _write_version_file(documents_dir, document_id: int, version_no: int, content: str) -> str | None:
    if not documents_dir:
        return None
    d = Path(documents_dir) / f"doc_{document_id}"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"v{version_no}.txt"
    p.write_text(content, encoding="utf-8")
    return str(p)


def _index_version(db, doc: Document, ver: DocumentVersion) -> None:
    db.query(DocumentIndex).filter_by(document_id=doc.id).delete()
    db.add(DocumentIndex(document_id=doc.id, document_version_id=ver.id,
                         search_text=(doc.title + "\n" + ver.content).lower()))


def ingest_document(db, actor, *, title: str, content: str, project_id: int | None = None,
                    sensitivity: str = "organisation", doc_type: str = "research_note",
                    source: str, classification: str = "general",
                    training_authorised: bool = False, is_protected: bool = False,
                    tags: list | None = None, documents_dir: str | None = None,
                    retain_days: int | None = 3650, actor_type: str = "user") -> Document:
    # permission checks (before anything is stored)
    require(can_write_project(db, actor, project_id), "not permitted to write to this project")
    if sensitivity == "restricted":
        require(is_admin(actor), "only an administrator may file restricted material")
    require(not training_authorised or is_admin(actor),
            "only an administrator may mark material as training-authorised")
    # validation + normalisation
    title, content, source = normalise(title), normalise(str(content)), normalise(source)
    check(len(content) > 0, "content is empty")
    check(len(content.encode("utf-8")) <= MAX_BYTES, "content exceeds size limit")
    cls = classify(doc_type, sensitivity, tags)
    doc = Document(project_id=project_id, title=title, doc_type=doc_type,
                   classification=classification, sensitivity=sensitivity, source=source,
                   author_id=actor.id, training_authorised=training_authorised,
                   is_protected=is_protected, tags=cls["tags"],
                   retained_until=utcnow() + timedelta(days=retain_days) if retain_days else None)
    db.add(doc)
    db.flush()
    ver = _new_version(db, doc, actor, content, documents_dir, actor_type)
    doc.current_version_id = ver.id
    db.commit()
    record(db, actor_type=actor_type, actor_id=actor.id, action="document.create", target=f"document:{doc.id}",
           details={"version": ver.version_no, "sensitivity": sensitivity, "project_id": project_id})
    db.commit()
    return doc


def _new_version(db, doc: Document, actor, content: str, documents_dir, actor_type) -> DocumentVersion:
    version_no = (db.query(DocumentVersion).filter_by(document_id=doc.id).count()) + 1
    provenance = {"source": doc.source, "author_id": actor.id, "acquired_at": utcnow().isoformat(),
                  "content_hash": content_hash(content), "actor_type": actor_type}
    quality = quality_checks(doc.title, content, doc.source)
    ver = DocumentVersion(document_id=doc.id, version_no=version_no, content=content,
                          content_hash=provenance["content_hash"],
                          file_path=_write_version_file(documents_dir, doc.id, version_no, content),
                          quality=quality, provenance=provenance, created_by=actor.id)
    db.add(ver)
    db.flush()
    doc.updated_at = utcnow()
    _index_version(db, doc, ver)
    return ver


def update_document(db, actor, document_id: int, content: str, *, documents_dir=None,
                    approval_id: int | None = None, actor_type: str = "user") -> DocumentVersion:
    doc = db.get(Document, document_id)
    found(doc is not None and doc.deleted_at is None, "document not found")
    require(can_read_document(db, actor, doc), "not permitted to read this document")
    require(can_write_project(db, actor, doc.project_id), "not permitted to write to this project")
    if doc.is_protected and approval_id is None and not is_admin(actor):
        raise ApprovalRequired("overwriting a protected document requires approval")
    content = normalise(str(content))
    check(len(content) > 0, "content is empty")
    ver = _new_version(db, doc, actor, content, documents_dir, actor_type)
    doc.current_version_id = ver.id
    db.commit()
    record(db, actor_type=actor_type, actor_id=actor.id, action="document.update", target=f"document:{doc.id}",
           details={"version": ver.version_no}, approval_id=approval_id)
    db.commit()
    return ver


def soft_delete_document(db, actor, document_id: int, *, approval_id=None, actor_type="user") -> None:
    doc = db.get(Document, document_id)
    found(doc is not None, "document not found")
    require(is_admin(actor), "only an administrator may delete research records")
    doc.deleted_at = utcnow()
    db.query(DocumentIndex).filter_by(document_id=doc.id).delete()
    db.commit()
    record(db, actor_type=actor_type, actor_id=actor.id, action="document.delete", target=f"document:{doc.id}",
           approval_id=approval_id, details={"title": doc.title})
    db.commit()


def apply_retention(db) -> int:
    """Archive documents whose retention window has expired. Returns the count."""
    now = utcnow()
    expired = db.scalars(select(Document).where(Document.retained_until.isnot(None),
                                                Document.retained_until < now,
                                                Document.deleted_at.is_(None))).all()
    for doc in expired:
        doc.deleted_at = now
        db.query(DocumentIndex).filter_by(document_id=doc.id).delete()
        record(db, actor_type="system", actor_id="retention", action="document.archive",
               target=f"document:{doc.id}")
    db.commit()
    return len(expired)


def get_document(db, actor, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    found(doc is not None and doc.deleted_at is None, "document not found")
    require(can_read_document(db, actor, doc), "not permitted to access this document")
    return doc
