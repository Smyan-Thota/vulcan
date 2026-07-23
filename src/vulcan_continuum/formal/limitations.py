"""Formal analysis limitations and proof scope (FOR-006)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production

FOR006_REQUIREMENT_ID = "FOR-006"


class FormalLimitationsError(ValueError):
    """Raised when formal limitations are missing or misrepresented (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = FOR006_REQUIREMENT_ID


_MODEL_PROOF_AS_IMPLEMENTATION_PATTERNS: tuple[str, ...] = (
    "proves the implementation",
    "proves all implementation",
    "proves implementation behavior",
    "proves implementation correctness",
    "implementation is proven",
    "formally verified implementation",
    "proof of all behavior",
    "proof of all implementation",
    "proof covers all implementation",
    "guarantees all runtime behavior",
    "complete correctness of the system",
)


@dataclass(frozen=True)
class FormalAnalysisLimitations:
    """FOR-006: explicit limitations and environmental assumptions."""

    model_id: str
    limitations: tuple[str, ...]
    environmental_assumptions: tuple[str, ...]
    proof_scope: str
    requirement_id: str = FOR006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.model_id.strip():
            raise FormalLimitationsError(
                "FOR-006 model_id is required",
                reason="missing_model_id",
            )
        if not self.limitations:
            raise FormalLimitationsError(
                "FOR-006 limitations MUST be explicit",
                reason="missing_limitations",
            )
        if not self.environmental_assumptions:
            raise FormalLimitationsError(
                "FOR-006 environmental_assumptions MUST be explicit",
                reason="missing_assumptions",
            )
        if not self.proof_scope.strip():
            raise FormalLimitationsError(
                "FOR-006 proof_scope is required",
                reason="missing_proof_scope",
            )
        scope_lower = self.proof_scope.lower()
        if "implementation" in scope_lower and "model" not in scope_lower:
            raise FormalLimitationsError(
                "FOR-006 proof_scope must not claim implementation without model bounds",
                reason="overbroad_proof_scope",
            )


def require_explicit_formal_limitations(
    limitations: FormalAnalysisLimitations | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """FOR-006: require explicit limitations and environmental assumptions."""
    if limitations is None:
        raise FormalLimitationsError(
            "FOR-006 requires formal analysis limitations",
            reason="missing_limitations",
        )
    parsed = (
        limitations
        if isinstance(limitations, FormalAnalysisLimitations)
        else FormalAnalysisLimitations(
            model_id=str(limitations.get("model_id", "")),
            limitations=tuple(str(x) for x in (limitations.get("limitations") or ())),
            environmental_assumptions=tuple(
                str(x) for x in (limitations.get("environmental_assumptions") or ())
            ),
            proof_scope=str(limitations.get("proof_scope", "")),
        )
    )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": FOR006_REQUIREMENT_ID,
            "model_id": parsed.model_id,
            "limitation_count": len(parsed.limitations),
            "assumption_count": len(parsed.environmental_assumptions),
            "proof_scope": parsed.proof_scope,
            "qualified": False,
        }
    )


def refuse_model_proof_as_implementation_proof(
    claim_text: str | Sequence[str] | None,
    *,
    model_id: str,
) -> dict[str, Any]:
    """FOR-006: refuse representing model proof as proof of all implementation behavior."""
    if not model_id.strip():
        raise FormalLimitationsError(
            "FOR-006 model_id is required for proof scope checks",
            reason="missing_model_id",
        )
    if claim_text is None:
        raise FormalLimitationsError(
            "FOR-006 requires claim text to validate",
            reason="missing_claim_text",
        )
    texts = [claim_text] if isinstance(claim_text, str) else list(claim_text)
    if not texts or not any(t.strip() for t in texts):
        raise FormalLimitationsError(
            "FOR-006 requires non-empty claim text",
            reason="empty_claim_text",
        )
    violations: list[str] = []
    for idx, text in enumerate(texts):
        lower = text.lower()
        for pattern in _MODEL_PROOF_AS_IMPLEMENTATION_PATTERNS:
            if pattern in lower:
                violations.append(
                    f"claim[{idx}] implies implementation proof via {pattern!r}"
                )
    if violations:
        raise FormalLimitationsError(
            "FOR-006 refuses model proof represented as implementation proof: "
            + "; ".join(violations),
            reason="model_proof_overclaim",
        )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": FOR006_REQUIREMENT_ID,
            "model_id": model_id,
            "claims_checked": len([t for t in texts if t.strip()]),
            "qualified": False,
        }
    )
