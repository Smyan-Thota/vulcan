"""Unsafe/unauthorized repair termination without failed-repair marking (RPR-010).

Repairs that cannot be made safely MUST terminate in containment, escalation,
or abstention without being marked failed repair when none was authorized.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

RPR010_REQUIREMENT_ID = "RPR-010"


class UnsafeRepairDisposition(str, Enum):
    """Terminal dispositions when a repair is unsafe or unauthorized."""

    CONTAINMENT = "containment"
    ESCALATION = "escalation"
    ABSTENTION = "abstention"


class UnsafeRepairError(ValueError):
    """Raised when an unsafe repair path would be mislabeled (fail closed)."""


class UnsafeRepairTermination(BaseModel):
    """Record of an unsafe/unauthorized repair path termination (RPR-010)."""

    disposition: UnsafeRepairDisposition
    reason: str
    repair_authorized: bool = False
    marked_failed_repair: bool = False
    outcome_kind: str
    audit: list[str] = Field(default_factory=list)
    requirement_id: str = RPR010_REQUIREMENT_ID

    @field_validator("reason")
    @classmethod
    def _reason_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("reason is required")
        return value.strip()

    @model_validator(mode="after")
    def _refuse_failed_repair_label(self) -> UnsafeRepairTermination:
        if self.marked_failed_repair:
            raise ValueError(
                "RPR-010 refuses marking containment/escalation/abstention as "
                "failed repair when no repair was authorized"
            )
        if not self.repair_authorized and self.outcome_kind.strip().lower() in {
            "failed_repair",
            "repair_failed",
            "failed",
        }:
            raise ValueError(
                "RPR-010 refuses outcome_kind that marks unauthorized path as "
                f"failed repair ({self.outcome_kind!r})"
            )
        return self


_DISPOSITION_OUTCOMES: dict[UnsafeRepairDisposition, str] = {
    UnsafeRepairDisposition.CONTAINMENT: "contained",
    UnsafeRepairDisposition.ESCALATION: "blocked",
    UnsafeRepairDisposition.ABSTENTION: "inconclusive",
}


def terminate_unsafe_or_unauthorized_repair(
    *,
    disposition: UnsafeRepairDisposition,
    reason: str,
    repair_authorized: bool = False,
    force_failed_repair_label: bool = False,
) -> UnsafeRepairTermination:
    """Terminate without marking failed repair when none was authorized (RPR-010)."""
    if force_failed_repair_label:
        raise UnsafeRepairError(
            "RPR-010 refuses force_failed_repair_label; use containment, "
            "escalation, or abstention instead"
        )
    if repair_authorized:
        # Authorized but still unsafe to execute — still not "failed repair".
        audit = [
            "rpr010_authorized_but_unsafe",
            f"disposition={disposition.value}",
            "not_failed_repair",
        ]
    else:
        audit = [
            "rpr010_unauthorized_or_unsafe",
            f"disposition={disposition.value}",
            "not_failed_repair",
        ]
    return UnsafeRepairTermination(
        disposition=disposition,
        reason=reason,
        repair_authorized=repair_authorized,
        marked_failed_repair=False,
        outcome_kind=_DISPOSITION_OUTCOMES[disposition],
        audit=audit,
    )


def refuse_failed_repair_label_for_unauthorized(
    *,
    repair_authorized: bool,
    proposed_label: str,
) -> None:
    """Fail closed when callers try to label unauthorized paths as failed repair."""
    if repair_authorized:
        return
    label = proposed_label.strip().lower()
    if label in {"failed_repair", "repair_failed", "failed"}:
        raise UnsafeRepairError(
            "RPR-010 refuses marking unauthorized/unsafe repair path as "
            f"{proposed_label!r}; use containment, escalation, or abstention"
        )


def disposition_payload(termination: UnsafeRepairTermination) -> dict[str, Any]:
    """Serialize termination for evidence / audit emission."""
    return {
        "disposition": termination.disposition.value,
        "reason": termination.reason,
        "repair_authorized": termination.repair_authorized,
        "marked_failed_repair": termination.marked_failed_repair,
        "outcome_kind": termination.outcome_kind,
        "audit": list(termination.audit),
        "requirement_id": termination.requirement_id,
    }
