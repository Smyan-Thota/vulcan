"""Visible non-success trial retention (CLM-006)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

CLM006_REQUIREMENT_ID = "CLM-006"


class TrialVisibilityError(ValueError):
    """Raised when non-success trials are silently excluded (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = CLM006_REQUIREMENT_ID


class VisibleTrialStatus(str, Enum):
    """CLM-006 statuses that MUST remain visible and not silently excluded."""

    MISSING = "missing"
    CORRUPTED = "corrupted"
    POLICY_BLOCKED = "policy_blocked"
    TIMED_OUT = "timed_out"
    INCONCLUSIVE = "inconclusive"
    SUCCESS = "success"
    FAILED = "failed"
    OTHER = "other"


MUST_REMAIN_VISIBLE: frozenset[VisibleTrialStatus] = frozenset(
    {
        VisibleTrialStatus.MISSING,
        VisibleTrialStatus.CORRUPTED,
        VisibleTrialStatus.POLICY_BLOCKED,
        VisibleTrialStatus.TIMED_OUT,
        VisibleTrialStatus.INCONCLUSIVE,
    }
)


@dataclass(frozen=True)
class VisibleTrialRecord:
    """One trial row that participates in claim/result surfaces."""

    trial_id: str
    status: VisibleTrialStatus
    visible: bool
    included_in_denominator: bool
    silently_excluded: bool = False
    notes: str = ""
    requirement_id: str = CLM006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.trial_id.strip():
            raise TrialVisibilityError(
                "CLM-006 trial_id is required",
                reason="missing_trial_id",
            )


def _as_status(value: VisibleTrialStatus | str) -> VisibleTrialStatus:
    if isinstance(value, VisibleTrialStatus):
        return value
    try:
        return VisibleTrialStatus(str(value).strip().lower())
    except ValueError as exc:
        raise TrialVisibilityError(
            f"CLM-006 unknown trial status: {value!r}",
            reason="unknown_status",
        ) from exc


def refuse_silent_exclusion(
    trials: Sequence[VisibleTrialRecord | Mapping[str, Any]] | None,
) -> None:
    """CLM-006: missing/corrupted/policy-blocked/timed-out/inconclusive stay visible."""
    if trials is None:
        raise TrialVisibilityError(
            "CLM-006 requires trial visibility records",
            reason="missing_trials",
        )
    for raw in trials:
        if isinstance(raw, VisibleTrialRecord):
            status = raw.status
            visible = raw.visible
            silently = raw.silently_excluded
            trial_id = raw.trial_id
            in_denom = raw.included_in_denominator
        else:
            status = _as_status(str(raw.get("status", "")))
            visible = bool(raw.get("visible", False))
            silently = bool(raw.get("silently_excluded", False))
            trial_id = str(raw.get("trial_id", "")).strip()
            in_denom = bool(raw.get("included_in_denominator", False))
        if status in MUST_REMAIN_VISIBLE:
            if silently:
                raise TrialVisibilityError(
                    f"CLM-006 refuses silently excluding {status.value} trial "
                    f"{trial_id!r}",
                    reason="silent_exclusion",
                )
            if not visible:
                raise TrialVisibilityError(
                    f"CLM-006 {status.value} trial {trial_id!r} MUST remain visible",
                    reason="hidden_required_status",
                )
            if not in_denom:
                raise TrialVisibilityError(
                    f"CLM-006 {status.value} trial {trial_id!r} MUST remain in "
                    "the visible denominator (not silently dropped from counts)",
                    reason="dropped_from_denominator",
                )


def require_visible_non_success_trials(
    trials: Sequence[VisibleTrialRecord | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """CLM-006: validate required statuses remain visible and counted."""
    if trials is None or not trials:
        raise TrialVisibilityError(
            "CLM-006 requires at least one trial visibility record",
            reason="missing_trials",
        )
    refuse_silent_exclusion(trials)
    parsed: list[VisibleTrialRecord] = []
    for raw in trials:
        if isinstance(raw, VisibleTrialRecord):
            parsed.append(raw)
        else:
            parsed.append(
                VisibleTrialRecord(
                    trial_id=str(raw.get("trial_id", "")),
                    status=_as_status(str(raw.get("status", ""))),
                    visible=bool(raw.get("visible", False)),
                    included_in_denominator=bool(
                        raw.get("included_in_denominator", False)
                    ),
                    silently_excluded=bool(raw.get("silently_excluded", False)),
                    notes=str(raw.get("notes", "")),
                )
            )
    required_counts = {
        status.value: sum(1 for t in parsed if t.status is status)
        for status in MUST_REMAIN_VISIBLE
    }
    return {
        "requirement_id": CLM006_REQUIREMENT_ID,
        "trial_count": len(parsed),
        "must_remain_visible_counts": required_counts,
        "no_silent_exclusion": True,
        "qualified": False,
    }
