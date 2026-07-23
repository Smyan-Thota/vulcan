"""Assurance-case linkage (FOR-005)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production

FOR005_REQUIREMENT_ID = "FOR-005"

REQUIRED_ASSURANCE_LINKS: frozenset[str] = frozenset(
    {
        "hazards",
        "claims",
        "arguments",
        "evidence",
        "residual_risk",
        "owners",
    }
)


class AssuranceCaseError(ValueError):
    """Raised when assurance-case linkage fails (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = FOR005_REQUIREMENT_ID


@dataclass(frozen=True)
class AssuranceCase:
    """FOR-005: assurance case linking hazards through evidence to residual risk."""

    case_id: str
    hazards: tuple[str, ...]
    claims: tuple[str, ...]
    arguments: tuple[str, ...]
    evidence: tuple[str, ...]
    residual_risk: tuple[str, ...]
    owners: tuple[str, ...]
    requirement_id: str = FOR005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.case_id.strip():
            raise AssuranceCaseError(
                "FOR-005 case_id is required",
                reason="missing_case_id",
            )
        for field_name in REQUIRED_ASSURANCE_LINKS:
            values = getattr(self, field_name)
            if not values or not any(str(v).strip() for v in values):
                raise AssuranceCaseError(
                    f"FOR-005 assurance case missing required link: {field_name}",
                    reason=f"missing_{field_name}",
                )


def require_assurance_case_linkage(
    case: AssuranceCase | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """FOR-005: require hazards→claims→arguments→evidence→residual risk→owners."""
    if case is None:
        raise AssuranceCaseError(
            "FOR-005 requires an assurance case",
            reason="missing_case",
        )
    parsed = (
        case
        if isinstance(case, AssuranceCase)
        else AssuranceCase(
            case_id=str(case.get("case_id", "")),
            hazards=tuple(str(x) for x in (case.get("hazards") or ())),
            claims=tuple(str(x) for x in (case.get("claims") or ())),
            arguments=tuple(str(x) for x in (case.get("arguments") or ())),
            evidence=tuple(str(x) for x in (case.get("evidence") or ())),
            residual_risk=tuple(str(x) for x in (case.get("residual_risk") or ())),
            owners=tuple(str(x) for x in (case.get("owners") or ())),
        )
    )
    present = {
        name
        for name in REQUIRED_ASSURANCE_LINKS
        if getattr(parsed, name) and any(str(v).strip() for v in getattr(parsed, name))
    }
    missing = sorted(REQUIRED_ASSURANCE_LINKS - present)
    if missing:
        raise AssuranceCaseError(
            f"FOR-005 missing assurance links: {missing}",
            reason="incomplete_linkage",
        )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": FOR005_REQUIREMENT_ID,
            "case_id": parsed.case_id,
            "links_present": sorted(present),
            "qualified": False,
        }
    )
