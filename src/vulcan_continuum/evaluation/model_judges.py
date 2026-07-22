"""Model-based judge validation against oracles (EVL-012)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

EVL012_REQUIREMENT_ID = "EVL-012"


class ModelJudgeError(ValueError):
    """Raised when model-judge validation invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL012_REQUIREMENT_ID


class OracleKind(str, Enum):
    """Executable or expert oracle kinds accepted by EVL-012."""

    EXECUTABLE = "executable"
    EXPERT = "expert"


@dataclass(frozen=True)
class ModelJudgeValidation:
    """Validation record for a model-based judge."""

    judge_id: str
    oracle_kind: OracleKind
    prompt_injection_tested: bool
    bias_tested: bool
    leakage_tested: bool
    self_preference_tested: bool
    oracle_agreement_rate: float | None = None
    requirement_id: str = EVL012_REQUIREMENT_ID


REQUIRED_JUDGE_TESTS: frozenset[str] = frozenset(
    {
        "prompt_injection_tested",
        "bias_tested",
        "leakage_tested",
        "self_preference_tested",
    }
)


def require_validated_model_judge(
    validation: ModelJudgeValidation | None,
) -> dict[str, Any]:
    """EVL-012: judges MUST be validated and tested for known failure modes."""
    if validation is None:
        raise ModelJudgeError(
            "EVL-012 requires model-judge validation",
            reason="missing_validation",
        )
    if not validation.judge_id.strip():
        raise ModelJudgeError(
            "EVL-012 judge_id is required",
            reason="missing_judge_id",
        )
    if validation.oracle_kind not in (OracleKind.EXECUTABLE, OracleKind.EXPERT):
        raise ModelJudgeError(
            "EVL-012 oracle_kind must be executable or expert",
            reason="invalid_oracle_kind",
        )
    untested = [
        name
        for name in REQUIRED_JUDGE_TESTS
        if not getattr(validation, name)
    ]
    if untested:
        raise ModelJudgeError(
            "EVL-012 model judge missing required tests: " + ", ".join(untested),
            reason="incomplete_judge_tests",
        )
    if validation.oracle_agreement_rate is None:
        raise ModelJudgeError(
            "EVL-012 oracle_agreement_rate is required",
            reason="missing_oracle_agreement",
        )
    if not 0 <= validation.oracle_agreement_rate <= 1:
        raise ModelJudgeError(
            "EVL-012 oracle_agreement_rate must be in [0, 1]",
            reason="invalid_oracle_agreement",
        )
    return {
        "requirement_id": EVL012_REQUIREMENT_ID,
        "judge_id": validation.judge_id,
        "oracle_kind": validation.oracle_kind.value,
        "oracle_agreement_rate": validation.oracle_agreement_rate,
        "validated": True,
    }


def refuse_unvalidated_model_judge(
    *,
    judge_used: bool,
    validated: bool,
) -> None:
    """EVL-012: fail closed when an unvalidated judge influences outcomes."""
    if judge_used and not validated:
        raise ModelJudgeError(
            "EVL-012 refuses unvalidated model-based judge",
            reason="unvalidated_judge",
        )
