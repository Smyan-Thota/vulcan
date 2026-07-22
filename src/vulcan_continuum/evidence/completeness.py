"""Evidence completeness scoring against declared checklists (EVD-010).

Completeness is the fraction of required checklist items that are satisfied.
Total event count MUST NOT be used as a completeness score.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from enum import Enum

from pydantic import BaseModel, Field, field_validator

from vulcan_continuum.evidence.capture_gap import CaptureGap


class CompletenessGapKind(str, Enum):
    MISSING_EVENT_TYPE = "missing_event_type"
    MISSING_ARTIFACT = "missing_artifact"
    CAPTURE_GAP = "capture_gap"


class CompletenessGap(BaseModel):
    """One unsatisfied checklist item."""

    kind: CompletenessGapKind
    item: str
    detail: str


class CompletenessReport(BaseModel):
    """Checklist-relative completeness; independent of total event volume."""

    score: float
    required_count: int
    satisfied_count: int
    gaps: list[CompletenessGap] = Field(default_factory=list)
    present_event_types: list[str] = Field(default_factory=list)
    total_event_count: int = 0

    @field_validator("score")
    @classmethod
    def _unit_interval(cls, value: float) -> float:
        if value < 0.0 or value > 1.0:
            raise ValueError("score must be in [0.0, 1.0]")
        return value


# Capture states that mean required evidence is not actually available.
_INCOMPLETE_GAPS = frozenset(
    {
        CaptureGap.UNAVAILABLE,
        CaptureGap.NOT_CAPTURED,
    }
)


def score_evidence_completeness(
    *,
    required_event_types: Sequence[str],
    present_event_types: Iterable[str],
    required_artifacts: Sequence[str] | None = None,
    present_artifacts: Iterable[str] | None = None,
    capture_gaps: Mapping[str, CaptureGap] | None = None,
    total_event_count: int | None = None,
) -> CompletenessReport:
    """Score completeness against a required evidence checklist.

    Parameters
    ----------
    required_event_types:
        Declared event types that must appear at least once.
    present_event_types:
        Event types observed in the evidence log (duplicates ignored).
    required_artifacts:
        Optional artifact path/key checklist.
    present_artifacts:
        Artifact keys actually present.
    capture_gaps:
        Declared capture-gap map; ``unavailable`` / ``not_captured`` on a
        required artifact counts as a gap even if the key is listed.
    total_event_count:
        Optional diagnostic count. Never used to compute ``score``.
    """
    required_events = [_require_nonempty(item, "event type") for item in required_event_types]
    required_arts = [
        _require_nonempty(item, "artifact") for item in (required_artifacts or [])
    ]
    observed = [t for t in present_event_types if t]
    present_types = sorted(set(observed))
    present_type_set = set(present_types)
    present_art_set = {a for a in (present_artifacts or []) if a}
    gaps_map = dict(capture_gaps or {})

    gaps: list[CompletenessGap] = []
    satisfied = 0
    required_count = len(required_events) + len(required_arts)

    for event_type in required_events:
        if event_type in present_type_set:
            satisfied += 1
        else:
            gaps.append(
                CompletenessGap(
                    kind=CompletenessGapKind.MISSING_EVENT_TYPE,
                    item=event_type,
                    detail=f"required event type {event_type!r} not present",
                )
            )

    for artifact in required_arts:
        gap = gaps_map.get(artifact)
        if gap in _INCOMPLETE_GAPS:
            gaps.append(
                CompletenessGap(
                    kind=CompletenessGapKind.CAPTURE_GAP,
                    item=artifact,
                    detail=(
                        f"required artifact {artifact!r} declared "
                        f"capture_gap={gap.value}"
                    ),
                )
            )
            continue
        if artifact in present_art_set:
            satisfied += 1
        else:
            gaps.append(
                CompletenessGap(
                    kind=CompletenessGapKind.MISSING_ARTIFACT,
                    item=artifact,
                    detail=f"required artifact {artifact!r} not present",
                )
            )

    if required_count == 0:
        score = 1.0
    else:
        score = satisfied / required_count

    # total_event_count is diagnostic only — never used in score.
    event_count = total_event_count if total_event_count is not None else len(observed)

    return CompletenessReport(
        score=score,
        required_count=required_count,
        satisfied_count=satisfied,
        gaps=gaps,
        present_event_types=present_types,
        total_event_count=event_count,
    )


def _require_nonempty(value: str, label: str) -> str:
    if not value or not value.strip():
        raise ValueError(f"required {label} must be non-empty")
    return value.strip()
