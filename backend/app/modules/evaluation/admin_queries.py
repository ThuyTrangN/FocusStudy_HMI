"""Additive query/response contracts for the v4 admin screens."""
from typing import Literal
from pydantic import Field, model_validator
from ...core.contracts import Model, UTC
from .schemas import AdminFilters, AdminListFilters, AdminExportFilters, AdminEvaluationPage

EvaluationSort = Literal['created_at', 'participant_code', 'status', 'order', 'protocol_version']

class EvaluationQuery(AdminListFilters):
    page: int | None = Field(default=None, ge=1)
    sort_by: EvaluationSort | None = None
    sort_order: Literal['asc', 'desc'] | None = None
    snapshot_token: str | None = Field(default=None, max_length=4096)

    @model_validator(mode='after')
    def pagination(self):
        if self.page is not None and self.cursor is not None:
            raise ValueError('page and cursor are mutually exclusive')
        if self.snapshot_token is not None and self.page is None:
            raise ValueError('snapshot_token requires page')
        return self

class EvaluationNumberedPage(AdminEvaluationPage):
    page: int
    limit: int
    total_pages: int
    has_previous: bool
    has_next: bool
    snapshot_token: str

class FeedbackQuery(AdminFilters):
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=100)
    kind: Literal['session', 'final'] | None = None
    condition: Literal['A', 'B'] | None = None
    q: str | None = Field(default=None, max_length=200)
    participant_query: str | None = Field(default=None, max_length=32)
    viewed: bool | None = None
    handled: bool | None = None
    sort_by: Literal['submitted_at', 'participant_code', 'updated_at'] = 'submitted_at'
    sort_order: Literal['asc', 'desc'] = 'desc'
    snapshot_token: str | None = Field(default=None, max_length=4096)

class FeedbackItem(Model):
    kind: Literal['session', 'final']
    target_id: str
    evaluation_id: str
    participant_code: str
    order: str
    protocol_version: str
    condition: str | None
    questionnaire_version: str | None
    survey_status: str
    submitted_at: str | None
    participant_feedback: dict
    can_review: bool
    review: dict | None

class FeedbackPage(Model):
    items: list[FeedbackItem]
    page: int
    limit: int
    total_items: int
    total_pages: int
    as_of: UTC
    has_previous: bool
    has_next: bool
    snapshot_token: str

class ExportQuery(AdminExportFilters):
    preview_token: str | None = Field(default=None, max_length=4096)

class PreviewQuery(ExportQuery):
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=10, ge=1, le=100)

class ExportPreview(Model):
    columns: list[str]
    rows: list[list[str]]
    page: int
    limit: int
    total_rows: int
    total_pages: int
    as_of: UTC
    captured_at: UTC
    groups: list[str] | None
    has_previous: bool
    has_next: bool
    preview_token: str


class ReadableResultsQuery(ExportQuery):
    groups: list[Literal['sessions', 'surveys', 'feedback']] = Field(
        default_factory=lambda: ['sessions', 'surveys', 'feedback'], min_length=1, max_length=3)
