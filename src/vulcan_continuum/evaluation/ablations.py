"""Causal ablation paths from registered base state (EVL-007)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Sequence

EVL007_REQUIREMENT_ID = "EVL-007"


class AblationError(ValueError):
    """Raised when ablation invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL007_REQUIREMENT_ID


@dataclass(frozen=True)
class RegisteredBaseState:
    """Content-addressed base state registered before ablation execution."""

    base_state_digest: str
    registered_at: datetime
    requirement_id: str = EVL007_REQUIREMENT_ID


@dataclass(frozen=True)
class AblationArm:
    """One independent treatment path executed from a registered base state."""

    arm_id: str
    base_state_digest: str
    treatment_path_id: str
    executed: bool
    post_hoc_field_deletion: bool = False
    requirement_id: str = EVL007_REQUIREMENT_ID


def refuse_post_hoc_field_deletion_ablation(
    *,
    post_hoc_field_deletion: bool,
) -> None:
    """EVL-007: deleting fields after execution is not a causal ablation."""
    if post_hoc_field_deletion:
        raise AblationError(
            "EVL-007 refuses post-hoc field deletion as a causal ablation",
            reason="post_hoc_field_deletion",
        )


def require_causal_ablation_arm(
    arm: AblationArm | None,
    base: RegisteredBaseState | None,
) -> dict[str, Any]:
    """EVL-007: ablations MUST execute independent paths from the same base state."""
    if base is None:
        raise AblationError(
            "EVL-007 requires a registered base state",
            reason="missing_base_state",
        )
    if not base.base_state_digest.strip():
        raise AblationError(
            "EVL-007 base_state_digest is required",
            reason="missing_base_state",
        )
    if base.registered_at.tzinfo is None:
        raise AblationError(
            "EVL-007 registered_at must be timezone-aware",
            reason="invalid_base_state",
        )
    if arm is None:
        raise AblationError(
            "EVL-007 requires an ablation arm declaration",
            reason="missing_ablation_arm",
        )
    if not arm.arm_id.strip() or not arm.treatment_path_id.strip():
        raise AblationError(
            "EVL-007 arm_id and treatment_path_id are required",
            reason="incomplete_ablation_arm",
        )
    if not arm.executed:
        raise AblationError(
            "EVL-007 ablation arm must be executed (not post-hoc declared)",
            reason="ablation_not_executed",
        )
    refuse_post_hoc_field_deletion_ablation(
        post_hoc_field_deletion=arm.post_hoc_field_deletion,
    )
    if arm.base_state_digest != base.base_state_digest:
        raise AblationError(
            "EVL-007 ablation arm base_state_digest must match registered base state",
            reason="base_state_mismatch",
        )
    return {
        "requirement_id": EVL007_REQUIREMENT_ID,
        "arm_id": arm.arm_id,
        "treatment_path_id": arm.treatment_path_id,
        "base_state_digest": base.base_state_digest,
        "causal_ablation": True,
    }


def require_independent_ablation_paths(
    arms: Sequence[AblationArm] | None,
    base: RegisteredBaseState | None,
) -> dict[str, Any]:
    """EVL-007: each ablation arm MUST be an independent treatment path."""
    if arms is None or not arms:
        raise AblationError(
            "EVL-007 requires at least one ablation arm",
            reason="missing_ablation_arm",
        )
    validated: list[dict[str, Any]] = []
    path_ids: set[str] = set()
    for arm in arms:
        payload = require_causal_ablation_arm(arm, base)
        if arm.treatment_path_id in path_ids:
            raise AblationError(
                "EVL-007 ablation treatment paths must be independent "
                f"(duplicate path={arm.treatment_path_id!r})",
                reason="non_independent_paths",
            )
        path_ids.add(arm.treatment_path_id)
        validated.append(payload)
    return {
        "requirement_id": EVL007_REQUIREMENT_ID,
        "arms": validated,
        "independent_paths": True,
    }
