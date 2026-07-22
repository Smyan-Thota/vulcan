"""Qualified evidence API for report generators (EVD-014).

Report generators MUST consume qualified evidence APIs and MUST NOT infer
missing success states. Incomplete evidence yields explicit gaps — never
invented PASS/SUCCESS.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, Field, field_validator

EVD014_REQUIREMENT_ID = "EVD-014"

_SUCCESSISH_LABELS: frozenset[str] = frozenset(
    {
        "PASS",
        "SUCCESS",
        "TASK_SUCCESS",
        "REPAIRED_SUCCESS",
        "OK",
        "SUCCEEDED",
    }
)


class QualifiedEvidenceError(ValueError):
    """Raised when a report would invent success from incomplete evidence (EVD-014)."""


class EvidenceQualificationStatus(str, Enum):
    """Qualification of an evidence view for reporting."""

    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    GAPPED = "gapped"
    INVALID = "invalid"


class QualifiedEvidenceView(BaseModel):
    """Machine-readable qualified evidence surface for report generators (EVD-014).

    Success states are only present when ``status`` is COMPLETE and
    ``success_evidenced`` is True. Callers must not invent PASS from gaps.
    """

    trial_id: str
    run_id: str
    status: EvidenceQualificationStatus
    success_evidenced: bool = False
    success_state: str | None = None
    gaps: list[str] = Field(default_factory=list)
    capture_gaps: dict[str, str] = Field(default_factory=dict)
    evidence_links: list[str] = Field(default_factory=list)
    requirement_id: str = EVD014_REQUIREMENT_ID
    audit: list[str] = Field(default_factory=list)

    @field_validator("trial_id", "run_id")
    @classmethod
    def _ids_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("trial_id and run_id are required")
        return value.strip()

    @property
    def is_reportable_success(self) -> bool:
        return (
            self.status is EvidenceQualificationStatus.COMPLETE
            and self.success_evidenced
            and self.success_state is not None
            and not self.gaps
        )


def build_qualified_evidence_view(
    *,
    trial_id: str,
    run_id: str,
    evidence_complete: bool,
    success_evidenced: bool = False,
    success_state: str | None = None,
    gaps: Sequence[str] | None = None,
    capture_gaps: Mapping[str, str] | None = None,
    evidence_links: Sequence[str] | None = None,
) -> QualifiedEvidenceView:
    """Build a qualified evidence view; refuse inventing success when incomplete."""
    gap_list = [g.strip() for g in (gaps or []) if g and str(g).strip()]
    cap = {str(k): str(v) for k, v in dict(capture_gaps or {}).items()}
    links = [str(x).strip() for x in (evidence_links or []) if str(x).strip()]

    if not evidence_complete or gap_list or cap:
        if success_evidenced or (
            success_state is not None
            and str(success_state).strip().upper() in _SUCCESSISH_LABELS
        ):
            raise QualifiedEvidenceError(
                "EVD-014 refuses inventing success on incomplete/gapped evidence; "
                "declare gaps without success_evidenced=True"
            )
        status = (
            EvidenceQualificationStatus.GAPPED
            if cap or gap_list
            else EvidenceQualificationStatus.INCOMPLETE
        )
        return QualifiedEvidenceView(
            trial_id=trial_id,
            run_id=run_id,
            status=status,
            success_evidenced=False,
            success_state=None,
            gaps=gap_list,
            capture_gaps=cap,
            evidence_links=links,
            audit=["evd014_incomplete_no_invented_success"],
        )

    if success_evidenced and (success_state is None or not str(success_state).strip()):
        raise QualifiedEvidenceError(
            "EVD-014 refuses success_evidenced without an explicit success_state"
        )

    return QualifiedEvidenceView(
        trial_id=trial_id,
        run_id=run_id,
        status=EvidenceQualificationStatus.COMPLETE,
        success_evidenced=bool(success_evidenced),
        success_state=str(success_state).strip() if success_state else None,
        gaps=[],
        capture_gaps={},
        evidence_links=links,
        audit=["evd014_qualified_complete"],
    )


def refuse_inferred_success_label(
    view: QualifiedEvidenceView | Mapping[str, Any],
    *,
    proposed_label: str,
) -> None:
    """Fail closed when a report would emit PASS/SUCCESS without qualified evidence."""
    label = proposed_label.strip().upper()
    if label not in _SUCCESSISH_LABELS:
        return

    if isinstance(view, QualifiedEvidenceView):
        if view.is_reportable_success:
            return
        raise QualifiedEvidenceError(
            f"EVD-014 refuses inferred {label!r}: qualified evidence status="
            f"{view.status.value!r} success_evidenced={view.success_evidenced} "
            f"gaps={view.gaps!r}"
        )

    status = str(view.get("status", "")).strip().lower()
    success_evidenced = bool(view.get("success_evidenced"))
    gaps = list(view.get("gaps") or [])
    if status == EvidenceQualificationStatus.COMPLETE.value and success_evidenced and not gaps:
        return
    raise QualifiedEvidenceError(
        f"EVD-014 refuses inferred {label!r} from unqualified evidence view "
        f"(status={status!r}, success_evidenced={success_evidenced}, gaps={gaps!r})"
    )


def require_qualified_evidence_for_report(
    view: QualifiedEvidenceView | None,
    *,
    proposed_label: str | None,
) -> None:
    """Report generators must consume a qualified view before success labels."""
    if proposed_label is None:
        return
    label = proposed_label.strip().upper()
    if label not in _SUCCESSISH_LABELS:
        return
    if view is None:
        raise QualifiedEvidenceError(
            "EVD-014 refuses success label without a QualifiedEvidenceView "
            "(report generators must consume qualified evidence APIs)"
        )
    refuse_inferred_success_label(view, proposed_label=proposed_label)
