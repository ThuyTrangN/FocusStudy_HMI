"""Admin-only handling metadata, independent of participant survey payload/history."""
import hashlib
import json
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from ...core.contracts import Model, UTC
from ...core.errors import ConflictError, NotFoundError
from .models import (SessionSurveyRecord, FinalSurveyRecord, SessionSurveyRevision,
                     FinalSurveyRevision, SessionFeedbackReview, FinalFeedbackReview, stamp)
from .repository import begin_write

class ReviewPatch(Model):
    source_token: str = Field(pattern=r"^[0-9]+:[0-9a-f]{64}$", max_length=85)
    internal_note: str = Field(default="", max_length=2000)
    viewed: bool = Field(default=False, strict=True)
    handled: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set.intersection({"internal_note", "viewed", "handled"}):
            raise ValueError("At least one handling field is required")
        return self


class ReviewView(Model):
    kind: Literal["session", "final"]
    target_id: UUID
    source_revision: int
    source_token: str
    source_payload: dict
    internal_note: str = ""
    viewed: bool = False
    handled: bool = False
    updated_by: UUID | None = None
    updated_at: UTC | None = None


def mappings(kind):
    if kind == "session":
        return SessionSurveyRecord, SessionSurveyRevision, SessionFeedbackReview, "session_id"
    return FinalSurveyRecord, FinalSurveyRevision, FinalFeedbackReview, "evaluation_id"


def source(db, kind, target):
    survey, revisions, review, key = mappings(kind)
    row = db.get(survey, str(target))
    if row is None:
        raise NotFoundError(message="Chưa có khảo sát cho mục tiêu này.")
    try:
        payload = json.loads(row.payload)
        if not isinstance(payload, dict) or not isinstance(payload.get("questionnaire_version"), str):
            raise ValueError()
    except (ValueError, TypeError):
        raise ConflictError(code="INVALID_SURVEY_SOURCE",
                            message="Dữ liệu khảo sát không hợp lệ; chưa thể xử lý góp ý.") from None
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()
    latest = db.scalar(select(revisions).filter_by(**{key: str(target)}).order_by(revisions.revision.desc()).limit(1))
    # Legacy surveys may have no revision; never manufacture participant history.
    revision = latest.revision if latest else 0
    return payload, revision, digest


def view(kind, target, payload, revision, digest, row=None):
    return ReviewView(
        kind=kind, target_id=target, source_revision=revision,
        source_token=f"{revision}:{digest}", source_payload=payload,
        internal_note=row.internal_note if row else "",
        viewed=bool(row.viewed) if row else False, handled=bool(row.handled) if row else False,
        updated_by=row.updated_by if row else None, updated_at=row.updated_at if row else None,
    )


def current(db, kind, target):
    payload, revision, digest = source(db, kind, target)
    _, _, model, key = mappings(kind)
    # Composite PK ordering is mapper-dependent; explicit query avoids assumptions.
    row = db.scalar(select(model).filter_by(**{key: str(target), "source_revision": revision, "source_hash": digest}))
    return view(kind, target, payload, revision, digest, row)


def update(db, kind, target, body, admin):
    begin_write(db)
    payload, revision, digest = source(db, kind, target)
    if body.source_token != f"{revision}:{digest}":
        raise ConflictError(code="SURVEY_CHANGED", message="Khảo sát đã thay đổi. Đọc lại trước khi xử lý.")
    _, _, model, key = mappings(kind)
    values = body.model_dump(exclude_unset=True, exclude={"source_token"})
    values.update(updated_by=admin.id, updated_at=stamp())
    statement = insert(model).values(**{
        key: str(target), "source_revision": revision, "source_hash": digest,
        "source_payload": json.dumps(payload, ensure_ascii=False),
        "internal_note": body.internal_note, "viewed": body.viewed, "handled": body.handled,
        "updated_by": admin.id, "updated_at": values["updated_at"],
    })
    db.execute(statement.on_conflict_do_update(
        index_elements=[key, "source_revision", "source_hash"], set_=values))
    db.flush()
    db.expire_all()
    result = current(db, kind, target)
    db.commit()
    return result


def history(db, kind, target, offset=0, limit=20):
    source(db, kind, target)  # Verify survey exists, including legacy targets.
    _, _, model, key = mappings(kind)
    rows = list(db.scalars(select(model).filter_by(**{key: str(target)})
                          .order_by(model.source_revision, model.source_hash).offset(offset).limit(limit + 1)))
    return {"items": [view(kind, target, json.loads(r.source_payload),
                          r.source_revision, r.source_hash, r) for r in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}
