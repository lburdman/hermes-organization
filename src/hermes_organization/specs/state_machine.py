from __future__ import annotations

from dataclasses import dataclass


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"researching"},
    "researching": {"under_review"},
    "under_review": {"changes_requested", "ready_for_approval"},
    "changes_requested": {"researching", "under_review"},
    "ready_for_approval": {"approved", "changes_requested", "rejected"},
    "approved": {"superseded"},
    "rejected": set(),
    "superseded": set(),
}


@dataclass(slots=True)
class TransitionResult:
    from_state: str
    to_state: str


class InvalidTransitionError(RuntimeError):
    pass


class SpecStateMachine:
    def validate_transition(self, current_state: str, next_state: str) -> TransitionResult:
        allowed = ALLOWED_TRANSITIONS.get(current_state)
        if allowed is None:
            raise InvalidTransitionError(f"Unknown current state: {current_state}")
        if next_state not in allowed:
            raise InvalidTransitionError(f"Invalid transition: {current_state} -> {next_state}")
        return TransitionResult(current_state, next_state)
