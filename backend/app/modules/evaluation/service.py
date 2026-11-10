from uuid import UUID
from .schemas import Batch, Accepted, Annotation, Survey, EvaluationInput, Evaluation, FinalSurvey
from ...core.errors import unavailable


def interactions(sid: UUID, body: Batch) -> Accepted:
    raise unavailable("evaluation.interactions")


def annotate(sid: UUID, body: Annotation) -> Annotation:
    raise unavailable("evaluation.annotate")


def session_survey(sid: UUID, body: Survey) -> Survey:
    raise unavailable("evaluation.session_survey")


def create(body: EvaluationInput) -> Evaluation:
    raise unavailable("evaluation.create")


def evaluation(eid: UUID) -> Evaluation:
    raise unavailable("evaluation.evaluation")


def final_survey(eid: UUID, body: FinalSurvey) -> FinalSurvey:
    raise unavailable("evaluation.final_survey")
