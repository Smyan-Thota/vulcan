"""Task minimization preserving oracle failure and mechanism (BNM-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

BNM007_REQUIREMENT_ID = "BNM-007"


class MinimizationError(ValueError):
    """Raised when minimization drops oracle failure or mechanism (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM007_REQUIREMENT_ID


@dataclass(frozen=True)
class MinimizationRecord:
    """BNM-007: minimization must preserve oracle-confirmed failure + mechanism."""

    record_id: str
    original_task_id: str
    minimized_task_id: str
    oracle_confirmed_failure_preserved: bool
    causal_mechanism_preserved: bool
    preserved_failure_id: str
    preserved_mechanism_id: str
    notes: str = ""
    requirement_id: str = BNM007_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.record_id.strip():
            raise MinimizationError(
                "BNM-007 record_id is required",
                reason="missing_record_id",
            )
        if not self.original_task_id.strip() or not self.minimized_task_id.strip():
            raise MinimizationError(
                "BNM-007 original and minimized task ids are required",
                reason="missing_task_ids",
            )
        if not self.preserved_failure_id.strip():
            raise MinimizationError(
                "BNM-007 preserved_failure_id is required",
                reason="missing_preserved_failure_id",
            )
        if not self.preserved_mechanism_id.strip():
            raise MinimizationError(
                "BNM-007 preserved_mechanism_id is required",
                reason="missing_preserved_mechanism_id",
            )


def refuse_lossy_minimization(
    record: MinimizationRecord | Mapping[str, Any] | None,
) -> None:
    """BNM-007: refuse minimization that drops oracle failure or mechanism."""
    if record is None:
        raise MinimizationError(
            "BNM-007 requires a minimization record",
            reason="missing_record",
        )
    if isinstance(record, MinimizationRecord):
        failure_ok = record.oracle_confirmed_failure_preserved
        mechanism_ok = record.causal_mechanism_preserved
        record_id = record.record_id
    else:
        failure_ok = bool(record.get("oracle_confirmed_failure_preserved", False))
        mechanism_ok = bool(record.get("causal_mechanism_preserved", False))
        record_id = str(record.get("record_id", "")).strip()
    if not failure_ok:
        raise MinimizationError(
            f"BNM-007 refuses minimization that drops oracle-confirmed failure "
            f"({record_id!r})",
            reason="oracle_failure_not_preserved",
        )
    if not mechanism_ok:
        raise MinimizationError(
            f"BNM-007 refuses minimization that drops causal mechanism "
            f"({record_id!r})",
            reason="causal_mechanism_not_preserved",
        )


def require_preserving_minimization(
    records: Sequence[MinimizationRecord | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """BNM-007: validate minimizations preserve failure and mechanism."""
    if records is None or not records:
        raise MinimizationError(
            "BNM-007 requires at least one minimization record",
            reason="missing_records",
        )
    parsed: list[MinimizationRecord] = []
    for raw in records:
        refuse_lossy_minimization(raw)
        if isinstance(raw, MinimizationRecord):
            parsed.append(raw)
        else:
            parsed.append(
                MinimizationRecord(
                    record_id=str(raw.get("record_id", "")),
                    original_task_id=str(raw.get("original_task_id", "")),
                    minimized_task_id=str(raw.get("minimized_task_id", "")),
                    oracle_confirmed_failure_preserved=bool(
                        raw.get("oracle_confirmed_failure_preserved", False)
                    ),
                    causal_mechanism_preserved=bool(
                        raw.get("causal_mechanism_preserved", False)
                    ),
                    preserved_failure_id=str(raw.get("preserved_failure_id", "")),
                    preserved_mechanism_id=str(raw.get("preserved_mechanism_id", "")),
                    notes=str(raw.get("notes", "")),
                )
            )
    return {
        "requirement_id": BNM007_REQUIREMENT_ID,
        "record_count": len(parsed),
        "oracle_failure_preserved": True,
        "causal_mechanism_preserved": True,
        "qualified": False,
    }
