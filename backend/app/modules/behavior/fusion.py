"""Fuse head/gaze tri-state observations and deduplicate prompt-worthy episodes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FusionResult:
    status: str  # agree, head_only, gaze_only, conflict, invalid
    departed: bool | None
    emit_prompt: bool
    reason: str


def fuse(head_departed: bool | None, gaze_departed: bool | None) -> FusionResult:
    if head_departed is None and gaze_departed is None:
        return FusionResult("invalid", None, False, "no_valid_branch")
    if head_departed is None:
        return FusionResult("gaze_only", gaze_departed, gaze_departed is True, "head_invalid")
    if gaze_departed is None:
        return FusionResult("head_only", head_departed, head_departed is True, "gaze_invalid")
    if head_departed != gaze_departed:
        return FusionResult("conflict", None, False, "branch_disagreement")
    return FusionResult("agree", head_departed, head_departed, "both_agree")


class PromptDeduplicator:
    """Permit at most one prompt per episode until a quiet interval has elapsed."""
    def __init__(self, cooldown_ms: int = 60_000, quiet_reset_ms: int = 10_000):
        if cooldown_ms < 0 or quiet_reset_ms < 1:
            raise ValueError("invalid deduplication durations")
        self.cooldown_ms, self.quiet_reset_ms = cooldown_ms, quiet_reset_ms
        self._last_prompt_ms: int | None = None
        self._quiet_since_ms: int | None = None
        self._armed = True

    def allow(self, result: FusionResult, now_ms: int) -> bool:
        if not result.emit_prompt:
            if result.departed is False:
                if self._quiet_since_ms is None:
                    self._quiet_since_ms = now_ms
                if now_ms - self._quiet_since_ms >= self.quiet_reset_ms:
                    self._armed = True
            else:
                self._quiet_since_ms = None
            return False
        self._quiet_since_ms = None
        if not self._armed:
            return False
        if self._last_prompt_ms is not None and now_ms - self._last_prompt_ms < self.cooldown_ms:
            return False
        self._last_prompt_ms = now_ms
        self._armed = False
        return True
