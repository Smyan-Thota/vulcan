"""Policy promotion gate: historical + adversarial testing (POL-009)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Sequence

POL009_REQUIREMENT_ID = "POL-009"


class PolicyPromotionError(ValueError):
    """Raised when policy promotion preconditions fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL009_REQUIREMENT_ID


class PromotionTestKind(str, Enum):
    """Kinds of pre-promotion policy regression tests."""

    HISTORICAL = "historical"
    ADVERSARIAL = "adversarial"


@dataclass
class PolicyPromotionGate:
    """POL-009: policy changes require historical + adversarial tests before promotion."""

    policy_version: str
    candidate_version: str
    historical_results: list[dict[str, Any]] = field(default_factory=list)
    adversarial_results: list[dict[str, Any]] = field(default_factory=list)
    audit: list[str] = field(default_factory=list)
    requirement_id: str = POL009_REQUIREMENT_ID


def record_promotion_test(
    gate: PolicyPromotionGate,
    *,
    kind: PromotionTestKind | str,
    test_id: str,
    passed: bool,
    notes: Sequence[str] = (),
) -> dict[str, Any]:
    """Record one historical or adversarial policy regression test result."""
    if not test_id.strip():
        raise PolicyPromotionError("test_id is required", reason="missing_test_id")
    kind_val = kind.value if isinstance(kind, PromotionTestKind) else str(kind).strip().lower()
    if kind_val not in {k.value for k in PromotionTestKind}:
        raise PolicyPromotionError(
            f"POL-009 unknown test kind {kind_val!r}",
            reason="unknown_test_kind",
        )
    entry = {
        "test_id": test_id.strip(),
        "kind": kind_val,
        "passed": passed,
        "notes": [str(n) for n in notes],
    }
    if kind_val == PromotionTestKind.HISTORICAL.value:
        gate.historical_results.append(entry)
    else:
        gate.adversarial_results.append(entry)
    gate.audit.append(f"pol009_recorded:{kind_val}:{test_id}:{passed}")
    return entry


def require_promotion_tests_before_adoption(
    gate: PolicyPromotionGate | None,
    *,
    min_historical: int = 1,
    min_adversarial: int = 1,
) -> dict[str, Any]:
    """POL-009: fail closed unless historical + adversarial tests passed."""
    if gate is None:
        raise PolicyPromotionError(
            "POL-009 requires a promotion gate with test results",
            reason="missing_gate",
        )
    if not gate.candidate_version.strip():
        raise PolicyPromotionError(
            "candidate_version is required",
            reason="missing_candidate",
        )
    hist_passed = [r for r in gate.historical_results if r.get("passed")]
    adv_passed = [r for r in gate.adversarial_results if r.get("passed")]
    if len(hist_passed) < min_historical:
        raise PolicyPromotionError(
            f"POL-009 requires >= {min_historical} passed historical tests "
            f"(got {len(hist_passed)})",
            reason="insufficient_historical",
        )
    if len(adv_passed) < min_adversarial:
        raise PolicyPromotionError(
            f"POL-009 requires >= {min_adversarial} passed adversarial tests "
            f"(got {len(adv_passed)})",
            reason="insufficient_adversarial",
        )
    failed = [
        r["test_id"]
        for r in gate.historical_results + gate.adversarial_results
        if not r.get("passed")
    ]
    if failed:
        raise PolicyPromotionError(
            f"POL-009 refuses promotion with failed tests: {failed}",
            reason="failed_tests",
        )
    return {
        "requirement_id": POL009_REQUIREMENT_ID,
        "policy_version": gate.policy_version,
        "candidate_version": gate.candidate_version,
        "historical_passed": len(hist_passed),
        "adversarial_passed": len(adv_passed),
        "audit": list(gate.audit),
    }
