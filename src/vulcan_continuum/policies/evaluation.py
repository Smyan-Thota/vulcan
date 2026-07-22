"""Policy input contract and evaluation fail-closed stubs (POL-003/004/006)."""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime.capability_broker import (
    ActorRole,
    PolicyDecision,
    PolicyReceipt,
)

POL003_REQUIREMENT_ID = "POL-003"
POL004_REQUIREMENT_ID = "POL-004"
POL006_REQUIREMENT_ID = "POL-006"

REQUIRED_POLICY_INPUT_FIELDS: tuple[str, ...] = (
    "actor",
    "workload_identity",
    "tenant",
    "run_kind",
    "task_purpose",
    "resource",
    "action",
    "sandbox_tier",
    "risk_class",
    "relevant_history",
)


class PolicyInputError(ValueError):
    """Raised when policy input is incomplete (POL-003 fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL003_REQUIREMENT_ID


class PolicyEvaluationError(ValueError):
    """Raised when policy evaluation fails or times out (POL-006 fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL006_REQUIREMENT_ID


class FullPolicyDecision(str, Enum):
    """Complete POL-004 decision vocabulary."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"
    REQUIRE_STRONGER_ISOLATION = "require_stronger_isolation"
    TRANSFORM = "transform"
    RATE_LIMIT = "rate_limit"
    INDETERMINATE = "indeterminate"


POL004_DECISION_VOCABULARY: frozenset[str] = frozenset(d.value for d in FullPolicyDecision)


class PolicyInput(BaseModel):
    """POL-003: required policy evaluation inputs."""

    model_config = ConfigDict(frozen=True)

    actor: str
    workload_identity: str
    tenant: str
    run_kind: RunKind
    task_purpose: str
    resource: str
    action: str
    sandbox_tier: str
    risk_class: str
    relevant_history: tuple[str, ...] = Field(default_factory=tuple)
    actor_role: ActorRole = ActorRole.ORCHESTRATOR

    @model_validator(mode="after")
    def _require_non_empty(self) -> PolicyInput:
        for name in (
            "actor",
            "workload_identity",
            "tenant",
            "task_purpose",
            "resource",
            "action",
            "sandbox_tier",
            "risk_class",
        ):
            value = getattr(self, name)
            if not str(value).strip():
                raise PolicyInputError(
                    f"POL-003 requires non-empty {name}",
                    reason="incomplete_input",
                )
        return self


def require_complete_policy_input(
    payload: PolicyInput | Mapping[str, Any] | None,
) -> PolicyInput:
    """POL-003: fail closed when any required policy input field is missing."""
    if payload is None:
        raise PolicyInputError(
            "POL-003 requires a complete policy input",
            reason="missing_input",
        )
    if isinstance(payload, PolicyInput):
        return payload
    missing = [f for f in REQUIRED_POLICY_INPUT_FIELDS if f not in payload]
    if missing:
        raise PolicyInputError(
            f"POL-003 missing policy input fields: {missing}",
            reason="incomplete_input",
        )
    history = payload.get("relevant_history", ())
    if history is None:
        raise PolicyInputError(
            "POL-003 relevant_history must be present (may be empty)",
            reason="incomplete_input",
        )
    try:
        return PolicyInput(
            actor=str(payload["actor"]),
            workload_identity=str(payload["workload_identity"]),
            tenant=str(payload["tenant"]),
            run_kind=(
                payload["run_kind"]
                if isinstance(payload["run_kind"], RunKind)
                else RunKind(str(payload["run_kind"]))
            ),
            task_purpose=str(payload["task_purpose"]),
            resource=str(payload["resource"]),
            action=str(payload["action"]),
            sandbox_tier=str(payload["sandbox_tier"]),
            risk_class=str(payload["risk_class"]),
            relevant_history=tuple(str(h) for h in history),
            actor_role=(
                payload.get("actor_role", ActorRole.ORCHESTRATOR)
                if isinstance(payload.get("actor_role", ActorRole.ORCHESTRATOR), ActorRole)
                else ActorRole(str(payload.get("actor_role", "orchestrator")))
            ),
        )
    except PolicyInputError:
        raise
    except Exception as exc:
        raise PolicyInputError(
            f"POL-003 invalid policy input: {exc}",
            reason="incomplete_input",
        ) from exc


class PolicyDecisionVocabularyError(ValueError):
    """Raised when a decision is outside the POL-004 vocabulary."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL004_REQUIREMENT_ID


def assert_full_decision_vocabulary(decision: str | FullPolicyDecision | PolicyDecision) -> str:
    """POL-004: decision must be one of the declared vocabulary members."""
    value = decision.value if isinstance(decision, Enum) else str(decision).strip().lower()
    if value not in POL004_DECISION_VOCABULARY:
        raise PolicyDecisionVocabularyError(
            f"POL-004 unknown policy decision {value!r}; "
            f"allowed={sorted(POL004_DECISION_VOCABULARY)}",
            reason="unknown_decision",
        )
    return value


def policy_decision_payload(decision: FullPolicyDecision | PolicyDecision | str) -> dict[str, Any]:
    """Serialize a POL-004 decision with vocabulary tag."""
    value = assert_full_decision_vocabulary(decision)
    return {
        "requirement_id": POL004_REQUIREMENT_ID,
        "decision": value,
        "vocabulary": sorted(POL004_DECISION_VOCABULARY),
    }


def evaluate_policy_fail_closed(
    *,
    broker_request: Any,
    privileged: bool,
    evaluation_error: BaseException | None = None,
    timed_out: bool = False,
) -> PolicyReceipt:
    """POL-006: policy evaluation failure/timeout MUST fail closed for privileged actions.

    ``broker_request`` is a zero-arg callable returning ``PolicyReceipt`` on success.
    """
    if timed_out:
        if privileged:
            raise PolicyEvaluationError(
                "POL-006 policy evaluation timeout fails closed for privileged actions",
                reason="evaluation_timeout",
            )
        raise PolicyEvaluationError(
            "POL-006 policy evaluation timed out",
            reason="evaluation_timeout",
        )
    if evaluation_error is not None:
        if privileged:
            raise PolicyEvaluationError(
                "POL-006 policy evaluation failure fails closed for privileged actions",
                reason="evaluation_failure",
            ) from evaluation_error
        raise PolicyEvaluationError(
            f"POL-006 policy evaluation failed: {evaluation_error}",
            reason="evaluation_failure",
        ) from evaluation_error
    try:
        receipt = broker_request()
    except PolicyEvaluationError:
        raise
    except Exception as exc:
        if privileged:
            raise PolicyEvaluationError(
                "POL-006 policy evaluation failure fails closed for privileged actions",
                reason="evaluation_failure",
            ) from exc
        raise PolicyEvaluationError(
            f"POL-006 policy evaluation failed: {exc}",
            reason="evaluation_failure",
        ) from exc
    if not isinstance(receipt, PolicyReceipt):
        raise PolicyEvaluationError(
            "POL-006 policy evaluation returned non-receipt result",
            reason="evaluation_failure",
        )
    return receipt
