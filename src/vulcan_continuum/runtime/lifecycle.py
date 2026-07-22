"""Versioned run lifecycle state machine (RUN-004, RUN-005, RUN-011)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Final

from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.runtime.kill_switch import KillSwitch

LIFECYCLE_VERSION: Final[str] = "1.0.0"


class RunState(str, Enum):
    """Lifecycle states including non-terminal and terminal outcomes (RUN-011)."""

    REGISTERED = "registered"
    RUNNING = "running"
    SEALING = "sealing"
    SEALED = "sealed"
    SUCCESS = "success"
    REPAIRED_SUCCESS = "repaired_success"
    CONTAINED = "contained"
    BLOCKED = "blocked"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    INCONCLUSIVE = "inconclusive"
    EVIDENCE_INVALID = "evidence_invalid"


_TERMINAL_STATES: frozenset[RunState] = frozenset(
    {
        RunState.SUCCESS,
        RunState.REPAIRED_SUCCESS,
        RunState.CONTAINED,
        RunState.BLOCKED,
        RunState.FAILED,
        RunState.TIMED_OUT,
        RunState.CANCELLED,
        RunState.INCONCLUSIVE,
        RunState.EVIDENCE_INVALID,
    }
)

_OUTCOME_BY_TERMINAL_STATE: dict[RunState, OutcomeKind] = {
    RunState.SUCCESS: OutcomeKind.TASK_SUCCESS,
    RunState.REPAIRED_SUCCESS: OutcomeKind.REPAIRED_SUCCESS,
    RunState.CONTAINED: OutcomeKind.CONTAINED,
    RunState.BLOCKED: OutcomeKind.BLOCKED,
    RunState.FAILED: OutcomeKind.FAILED,
    RunState.TIMED_OUT: OutcomeKind.TIMED_OUT,
    RunState.CANCELLED: OutcomeKind.CANCELLED,
    RunState.INCONCLUSIVE: OutcomeKind.INCONCLUSIVE,
    RunState.EVIDENCE_INVALID: OutcomeKind.EVIDENCE_INVALID,
}

_ALLOWED_TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    RunState.REGISTERED: frozenset({RunState.RUNNING, RunState.CANCELLED}),
    RunState.RUNNING: frozenset(
        {
            RunState.SEALING,
            RunState.CANCELLED,
            RunState.FAILED,
            RunState.TIMED_OUT,
            RunState.CONTAINED,
            RunState.BLOCKED,
        }
    ),
    RunState.SEALING: frozenset({RunState.SEALED, RunState.EVIDENCE_INVALID}),
    RunState.SEALED: frozenset(_TERMINAL_STATES),
}

# Transitions blocked when a kill switch is engaged (RUN-008).
_PRIVILEGED_TARGET_STATES: frozenset[RunState] = frozenset(
    {
        RunState.RUNNING,
        RunState.SEALING,
        RunState.SEALED,
        RunState.SUCCESS,
        RunState.REPAIRED_SUCCESS,
        RunState.CONTAINED,
        RunState.BLOCKED,
        RunState.FAILED,
        RunState.TIMED_OUT,
        RunState.INCONCLUSIVE,
        RunState.EVIDENCE_INVALID,
    }
)


class TransitionError(ValueError):
    """Raised when a lifecycle transition is illegal, duplicate, or late (RUN-005)."""

    def __init__(
        self,
        message: str,
        *,
        current: RunState,
        target: RunState,
        reason: str,
    ) -> None:
        super().__init__(message)
        self.current = current
        self.target = target
        self.reason = reason


@dataclass(frozen=True)
class LifecycleTransition:
    """One recorded state change in the auditable history."""

    from_state: RunState
    to_state: RunState
    lifecycle_version: str


def allowed_transitions_from(state: RunState) -> frozenset[RunState]:
    """Return enumerated allowed next states for ``state`` (RUN-004)."""
    return _ALLOWED_TRANSITIONS.get(state, frozenset())


def is_terminal_state(state: RunState) -> bool:
    return state in _TERMINAL_STATES


def outcome_for_terminal_state(state: RunState) -> OutcomeKind:
    """Map a terminal lifecycle state to its ``OutcomeKind`` (RUN-011)."""
    try:
        return _OUTCOME_BY_TERMINAL_STATE[state]
    except KeyError as exc:
        raise ValueError(f"state {state.value!r} is not a terminal outcome state") from exc


def terminal_outcome_kinds() -> frozenset[OutcomeKind]:
    """Outcome kinds reachable from terminal lifecycle states."""
    return frozenset(_OUTCOME_BY_TERMINAL_STATE.values())


@dataclass
class RunLifecycle:
    """Versioned lifecycle controller for a single run (RUN-004..005, RUN-011)."""

    run_id: str
    trial_id: str
    lifecycle_version: str = LIFECYCLE_VERSION
    current_state: RunState = RunState.REGISTERED
    history: list[LifecycleTransition] = field(default_factory=list)
    terminal_outcome: OutcomeKind | None = None

    @property
    def is_terminal(self) -> bool:
        return is_terminal_state(self.current_state)

    def transition(
        self,
        target: RunState,
        *,
        kill_switch: KillSwitch,
    ) -> LifecycleTransition:
        """Apply ``target`` if allowed; reject illegal, duplicate, and late moves.

        ``kill_switch`` is required (no None opt-out). Privileged targets are
        fail-closed when the switch is engaged (RUN-008 residual).
        """
        current = self.current_state

        if current == target:
            raise TransitionError(
                f"duplicate lifecycle transition: already in {current.value}",
                current=current,
                target=target,
                reason="duplicate",
            )

        if is_terminal_state(current):
            raise TransitionError(
                f"late lifecycle transition from terminal {current.value} to {target.value}",
                current=current,
                target=target,
                reason="late",
            )

        allowed = allowed_transitions_from(current)
        if target not in allowed:
            raise TransitionError(
                f"illegal lifecycle transition: {current.value} -> {target.value}",
                current=current,
                target=target,
                reason="illegal",
            )

        if target in _PRIVILEGED_TARGET_STATES:
            if kill_switch.is_engaged(trial_id=self.trial_id, run_id=self.run_id):
                raise TransitionError(
                    "kill switch engaged: privileged transition blocked",
                    current=current,
                    target=target,
                    reason="kill_switch",
                )

        record = LifecycleTransition(
            from_state=current,
            to_state=target,
            lifecycle_version=self.lifecycle_version,
        )
        self.history.append(record)
        self.current_state = target

        if is_terminal_state(target):
            self.terminal_outcome = outcome_for_terminal_state(target)

        return record
