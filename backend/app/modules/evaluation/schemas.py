from uuid import UUID
from typing import Literal
from pydantic import NonNegativeInt, JsonValue
from ...core.contracts import Event, UTC, Model

class Interaction(Model):
    type: Literal["click","scroll","key"]
    at: UTC
    count: NonNegativeInt

class Batch(Model):
    batch_id: UUID
    items: list[Interaction]

class Annotation(Event):
    label: str
    start_ms: NonNegativeInt
    end_ms: NonNegativeInt
    scope: str

class EvaluationInput(Model):
    participant_code: str
    order: str
    document_codes: list[str]

class Evaluation(EvaluationInput):
    id: UUID
    session_ids: list[UUID]

class Survey(Model):
    questionnaire_version: str
    answers: dict[str, JsonValue]

class FinalSurvey(Model):
    questionnaire_version: str
    sus_answers: list[int]
    comments: str | None

class Accepted(Model):
    accepted: bool
