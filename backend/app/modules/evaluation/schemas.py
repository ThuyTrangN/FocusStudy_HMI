from uuid import UUID
from typing import Literal, Annotated
from pydantic import Field, StrictInt, field_validator, model_validator
from ...core.contracts import UTC, Model

Score = Annotated[StrictInt, Field(ge=1, le=5)]
Count = Annotated[StrictInt, Field(ge=0, le=10000)]
class Interaction(Model):
    type: Literal["click", "scroll", "key"]
    at: UTC
    count: Count
class Batch(Model):
    batch_id: UUID
    items: list[Interaction] = Field(min_length=1, max_length=100)
class Annotation(Model):
    event_id: UUID
    label: Literal["head_down", "head_turned", "gaze_away", "no_face", "neutral", "unlabelable"]
    start_ms: Annotated[StrictInt, Field(ge=0)]
    end_ms: Annotated[StrictInt, Field(ge=0)]
    scope: Literal["technical-test"]
    protocol_version: Literal["pilot-v1"] = "pilot-v1"
    @model_validator(mode="after")
    def ordered(self):
        if self.end_ms < self.start_ms: raise ValueError("end before start")
        return self
class EvaluationInput(Model):
    participant_code: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    order: Literal["A_FIRST", "B_FIRST"]
    document_codes: list[str] = Field(min_length=2, max_length=2)
    protocol_version: Literal["pilot-v1"] = "pilot-v1"
    phase: Literal["pilot"] = "pilot"
    consent: Literal[True]
    consent_version: Literal["participation-demo-v1"] | None = None

    @field_validator("consent", mode="before")
    @classmethod
    def explicit_consent(cls, value):
        if value is not True:
            raise ValueError("Explicit consent is required")
        return value

    @model_validator(mode="after")
    def documents(self):
        if len(set(self.document_codes)) != 2 or any(not x.strip() or x != x.strip() or len(x) > 64 for x in self.document_codes):
            raise ValueError("Two distinct document codes required")
        return self
class SurveyAnswers(Model):
    annoyance: Score
    helpfulness: Score | None
    control: Score
    self_reported_focus: Score
class SurveyV1(Model):
    questionnaire_version: Literal["session-pilot-v1"]
    answers: SurveyAnswers
class FinalSurveyV1(Model):
    questionnaire_version: Literal["sus-vi-pilot-v1"]
    sus_answers: list[Score] = Field(min_length=10, max_length=10)
    comments: str | None = Field(default=None, max_length=2000)
Difficulty = Literal["login", "open_session", "choose_pdf", "read_pdf", "session_controls", "survey", "other"]
Priority = Literal["pdf", "navigation", "session_controls", "prompts", "surveys", "performance", "other"]

class SurveyV2(Model):
    questionnaire_version: Literal["session-pilot-v2"]
    answers: SurveyAnswers
    difficulty_steps: list[Difficulty] | None = Field(default=None, min_length=1, max_length=3)
    actual_experience: str | None = Field(default=None, min_length=1, max_length=2000)
    expected_experience: str | None = Field(default=None, min_length=1, max_length=2000)
    prompt_exposure: Literal["seen", "not_seen", "unsure"] | None = None
    prompt_timeliness: Score | None = None
    prompt_clarity: Score | None = None

    @model_validator(mode="after")
    def feedback(self):
        if self.difficulty_steps and len(set(self.difficulty_steps)) != len(self.difficulty_steps):
            raise ValueError("Duplicate difficulty steps")
        for value in (self.actual_experience, self.expected_experience):
            if value is not None and not value.strip():
                raise ValueError("Use null for unanswered text")
        if self.prompt_exposure == "seen":
            if self.prompt_timeliness is None or self.prompt_clarity is None:
                raise ValueError("Timeliness and clarity required when prompts were seen")
        elif self.prompt_timeliness is not None or self.prompt_clarity is not None:
            raise ValueError("Prompt scores must be null unless exposure is seen")
        return self

class FinalSurveyV2(Model):
    questionnaire_version: Literal["sus-vi-pilot-v2"]
    sus_answers: list[Score] = Field(min_length=10, max_length=10)
    comments: str | None = Field(default=None, max_length=2000)
    improvement_priority: list[Priority] | None = Field(default=None, min_length=1, max_length=3)

    @field_validator("improvement_priority")
    @classmethod
    def unique_priorities(cls, value):
        if value and len(set(value)) != len(value):
            raise ValueError("Duplicate priorities")
        return value

Survey = Annotated[SurveyV1 | SurveyV2, Field(discriminator="questionnaire_version")]
FinalSurvey = Annotated[FinalSurveyV1 | FinalSurveyV2, Field(discriminator="questionnaire_version")]

class Accepted(Model):
    accepted: bool

class LinkedSession(Model):
    id: UUID
    condition: Literal["A", "B"]
    status: str
    state_version: int
    surveyed: bool

class Evaluation(EvaluationInput):
    consented_at: UTC | None = None
    id: UUID
    session_ids: list[UUID]
    sessions: list[LinkedSession]
    next_condition: Literal["A", "B"] | None
    pair_complete: bool
    final_submitted: bool
