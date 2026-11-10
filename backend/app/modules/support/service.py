from uuid import UUID
from ...core.contracts import Page
from ..sessions.schemas import SessionSnapshot, SupportState
from .schemas import Toggle, Prompt, Shown, Feedback, FeedbackResult, Rating
from ...core.errors import unavailable


def toggle(sid: UUID, body: Toggle) -> SessionSnapshot:
    raise unavailable("support.toggle")


def state(sid: UUID) -> SupportState:
    raise unavailable("support.state")


def prompts(sid: UUID, cursor: str | None, limit: int) -> Page[Prompt]:
    raise unavailable("support.prompts")


def shown(sid: UUID, pid: UUID, body: Shown) -> Prompt:
    raise unavailable("support.shown")


def feedback(sid: UUID, pid: UUID, body: Feedback) -> FeedbackResult:
    raise unavailable("support.feedback")


def rate(sid: UUID, pid: UUID, body: Rating) -> Rating:
    raise unavailable("support.rate")
