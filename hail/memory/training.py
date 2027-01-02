"""Curated training datasets — a separate, controlled process.

Nothing enters a training dataset automatically. A document version is only
eligible when an administrator explicitly marked the material training-
authorised (data rights verified), and only administrators may create or
authorise datasets. Every item records lineage to the exact document version.
"""

from __future__ import annotations

from ..audit import record
from ..models import Document, DocumentVersion, TrainingDataset, TrainingDatasetItem
from ..permissions import check, found, is_admin, require


def create_dataset(db, actor, name: str, *, authorised: bool = False, note: str = "") -> TrainingDataset:
    require(is_admin(actor), "only an administrator may create training datasets")
    ds = TrainingDataset(name=name, authorised=authorised, note=note, created_by=actor.id)
    db.add(ds)
    db.commit()
    record(db, actor_type="user", actor_id=actor.id, action="training.dataset.create",
           target=f"dataset:{ds.id}", details={"authorised": authorised})
    db.commit()
    return ds


def add_item(db, actor, dataset_id: int, document_version_id: int) -> TrainingDatasetItem:
    require(is_admin(actor), "only an administrator may curate training datasets")
    ds = db.get(TrainingDataset, dataset_id)
    ver = db.get(DocumentVersion, document_version_id)
    found(ds is not None and ver is not None, "dataset or document version not found")
    doc = db.get(Document, ver.document_id)
    included, reason = True, ""
    if not ds.authorised:
        included, reason = False, "dataset_not_authorised"
    elif doc is None or doc.deleted_at is not None:
        included, reason = False, "document_unavailable"
    elif not doc.training_authorised:
        included, reason = False, "document_not_authorised_for_training"
    item = db.query(TrainingDatasetItem).filter_by(dataset_id=ds.id, document_version_id=ver.id).first()
    if item is None:
        item = TrainingDatasetItem(dataset_id=ds.id, document_version_id=ver.id)
        db.add(item)
    item.included, item.reason = included, reason
    db.commit()
    record(db, actor_type="user", actor_id=actor.id, action="training.dataset.item",
           target=f"dataset:{ds.id}", details={"document_version_id": ver.id, "included": included,
                                               "reason": reason})
    db.commit()
    return item


def set_document_training_authorisation(db, actor, document_id: int, authorised: bool) -> Document:
    require(is_admin(actor), "only an administrator may change data-rights flags")
    doc = db.get(Document, document_id)
    check(doc is not None, "document not found")
    doc.training_authorised = authorised
    db.commit()
    record(db, actor_type="user", actor_id=actor.id, action="document.training_rights",
           target=f"document:{doc.id}", details={"training_authorised": authorised})
    db.commit()
    return doc


def build_dataset(db, dataset_id: int) -> dict:
    ds = db.get(TrainingDataset, dataset_id)
    found(ds is not None, "dataset not found")
    items = db.query(TrainingDatasetItem).filter_by(dataset_id=ds.id).all()
    included = [i for i in items if i.included]
    excluded = [{"document_version_id": i.document_version_id, "reason": i.reason}
                for i in items if not i.included]
    return {"dataset_id": ds.id, "name": ds.name, "version": ds.version, "authorised": ds.authorised,
            "included_count": len(included), "excluded": excluded,
            "lineage": [{"document_version_id": i.document_version_id} for i in included]}
