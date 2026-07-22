"""Fork replay base state and divergence recording (RPL-004).

Forks MUST inherit a content-addressed base state and record all divergent
inputs and side effects.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

RPL004_REQUIREMENT_ID = "RPL-004"


class ForkReplayError(ValueError):
    """Raised when fork replay invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPL004_REQUIREMENT_ID


@dataclass(frozen=True)
class ForkBaseState:
    """Content-addressed base state inherited by a fork (RPL-004)."""

    base_state_digest: str
    parent_run_id: str
    parent_trial_id: str
    requirement_id: str = RPL004_REQUIREMENT_ID


@dataclass
class ForkDivergenceRecord:
    """Recorded divergent inputs and side effects for a fork (RPL-004)."""

    fork_run_id: str
    base: ForkBaseState
    divergent_inputs: list[dict[str, Any]] = field(default_factory=list)
    divergent_side_effects: list[dict[str, Any]] = field(default_factory=list)
    audit: list[str] = field(default_factory=list)


def content_address_base_state(state: Mapping[str, Any]) -> str:
    """Compute content-addressed digest for fork base state."""
    canonical = json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def require_fork_base_state(
    *,
    base_state: Mapping[str, Any] | None,
    parent_run_id: str,
    parent_trial_id: str,
) -> ForkBaseState:
    """RPL-004: forks MUST inherit a content-addressed base state."""
    if base_state is None or not base_state:
        raise ForkReplayError(
            "RPL-004 requires non-empty content-addressed base state for forks",
            reason="missing_base_state",
        )
    if not parent_run_id.strip():
        raise ForkReplayError("parent_run_id is required", reason="missing_parent_run_id")
    if not parent_trial_id.strip():
        raise ForkReplayError("parent_trial_id is required", reason="missing_parent_trial_id")
    digest = content_address_base_state(base_state)
    return ForkBaseState(
        base_state_digest=digest,
        parent_run_id=parent_run_id.strip(),
        parent_trial_id=parent_trial_id.strip(),
    )


def record_fork_divergence(
    record: ForkDivergenceRecord,
    *,
    divergent_input: Mapping[str, Any] | None = None,
    side_effect: Mapping[str, Any] | None = None,
) -> ForkDivergenceRecord:
    """Record divergent inputs or side effects for a fork (RPL-004)."""
    if divergent_input is not None:
        record.divergent_inputs.append(dict(divergent_input))
        record.audit.append("rpl004_divergent_input_recorded")
    if side_effect is not None:
        record.divergent_side_effects.append(dict(side_effect))
        record.audit.append("rpl004_divergent_side_effect_recorded")
    return record


def fork_divergence_payload(record: ForkDivergenceRecord) -> dict[str, Any]:
    """Serialize fork divergence record for evidence."""
    return {
        "fork_run_id": record.fork_run_id,
        "base_state_digest": record.base.base_state_digest,
        "parent_run_id": record.base.parent_run_id,
        "parent_trial_id": record.base.parent_trial_id,
        "divergent_inputs": list(record.divergent_inputs),
        "divergent_side_effects": list(record.divergent_side_effects),
        "audit": list(record.audit),
        "requirement_id": RPL004_REQUIREMENT_ID,
    }


def create_fork_record(
    *,
    fork_run_id: str,
    base_state: Mapping[str, Any],
    parent_run_id: str,
    parent_trial_id: str,
    initial_divergent_inputs: Sequence[Mapping[str, Any]] = (),
) -> ForkDivergenceRecord:
    """Create a fork record with inherited base state and initial divergences."""
    base = require_fork_base_state(
        base_state=base_state,
        parent_run_id=parent_run_id,
        parent_trial_id=parent_trial_id,
    )
    record = ForkDivergenceRecord(fork_run_id=fork_run_id.strip(), base=base)
    for item in initial_divergent_inputs:
        record_fork_divergence(record, divergent_input=item)
    record.audit.append("rpl004_fork_created")
    return record
