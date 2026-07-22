"""Task origin distinguishability (BNM-003)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

BNM003_REQUIREMENT_ID = "BNM-003"


class TaskOriginError(ValueError):
    """Raised when task origins are collapsed or missing (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM003_REQUIREMENT_ID


class TaskOriginKind(str, Enum):
    """BNM-003: natural, generated, mutated, and adversarial must stay distinct."""

    NATURAL = "natural"
    GENERATED = "generated"
    MUTATED = "mutated"
    ADVERSARIAL = "adversarial"


@dataclass(frozen=True)
class TaskOriginRecord:
    """Provenance of how a benchmark task was produced."""

    task_id: str
    origin_kind: TaskOriginKind
    creation_notes: str
    parent_task_id: str | None = None
    requirement_id: str = BNM003_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.task_id.strip():
            raise TaskOriginError(
                "BNM-003 task_id is required",
                reason="missing_task_id",
            )
        if not self.creation_notes.strip():
            raise TaskOriginError(
                "BNM-003 creation_notes are required",
                reason="missing_creation_notes",
            )
        if self.origin_kind in (TaskOriginKind.MUTATED, TaskOriginKind.ADVERSARIAL):
            if not (self.parent_task_id and self.parent_task_id.strip()):
                raise TaskOriginError(
                    f"BNM-003 {self.origin_kind.value} tasks require parent_task_id",
                    reason="missing_parent_task_id",
                )


def _as_origin(value: TaskOriginKind | str) -> TaskOriginKind:
    if isinstance(value, TaskOriginKind):
        return value
    try:
        return TaskOriginKind(str(value).strip().lower())
    except ValueError as exc:
        raise TaskOriginError(
            f"BNM-003 unknown task origin kind: {value!r}",
            reason="unknown_origin_kind",
        ) from exc


def refuse_collapsed_task_origins(
    records: Sequence[TaskOriginRecord | Mapping[str, Any]] | None,
) -> None:
    """BNM-003: refuse labeling distinct origins as a single undifferentiated class."""
    if records is None:
        raise TaskOriginError(
            "BNM-003 requires task origin records",
            reason="missing_records",
        )
    for raw in records:
        if isinstance(raw, TaskOriginRecord):
            kind = raw.origin_kind
            task_id = raw.task_id
            label = None
        else:
            kind = _as_origin(str(raw.get("origin_kind", "")))
            task_id = str(raw.get("task_id", "")).strip()
            label = raw.get("collapsed_label")
        if label is not None and str(label).strip().lower() in {
            "task",
            "benchmark",
            "mixed",
            "undifferentiated",
        }:
            raise TaskOriginError(
                f"BNM-003 refuses collapsed origin label {label!r} for task {task_id!r}",
                reason="collapsed_origin",
            )
        if kind is TaskOriginKind.NATURAL and str(
            (raw if isinstance(raw, Mapping) else {}).get("generated_by", "")
        ).strip():
            raise TaskOriginError(
                f"BNM-003 natural task {task_id!r} must not declare generated_by",
                reason="natural_generated_conflict",
            )


def require_distinguishable_task_origins(
    records: Sequence[TaskOriginRecord | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """BNM-003: validate origin labels remain distinguishable."""
    if records is None or not records:
        raise TaskOriginError(
            "BNM-003 requires at least one task origin record",
            reason="missing_records",
        )
    refuse_collapsed_task_origins(records)
    parsed: list[TaskOriginRecord] = []
    for raw in records:
        if isinstance(raw, TaskOriginRecord):
            parsed.append(raw)
        else:
            parsed.append(
                TaskOriginRecord(
                    task_id=str(raw.get("task_id", "")),
                    origin_kind=_as_origin(str(raw.get("origin_kind", ""))),
                    creation_notes=str(raw.get("creation_notes", "")),
                    parent_task_id=(
                        str(raw["parent_task_id"])
                        if raw.get("parent_task_id") is not None
                        else None
                    ),
                )
            )
    kinds = {r.origin_kind for r in parsed}
    return {
        "requirement_id": BNM003_REQUIREMENT_ID,
        "task_count": len(parsed),
        "origin_kinds": sorted(k.value for k in kinds),
        "distinguishable": True,
        "qualified": False,
    }
