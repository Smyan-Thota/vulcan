"""Observability requirement policy (EVD-011).

Raw chain-of-thought MUST NOT be a required observability dependency.
Policy and completeness APIs refuse requiring CoT; trials may pass completeness
without raw chain-of-thought capture.
"""

from __future__ import annotations

from enum import Enum
from typing import Sequence

from pydantic import BaseModel, Field, field_validator, model_validator

from vulcan_continuum.evidence.completeness import CompletenessReport, score_evidence_completeness

EVD011_REQUIREMENT_ID = "EVD-011"

RAW_CHAIN_OF_THOUGHT_DEPENDENCY = "raw_chain_of_thought"
CHAIN_OF_THOUGHT_ARTIFACT = "chain_of_thought.raw"
CHAIN_OF_THOUGHT_EVENT = "model.chain_of_thought.raw"


class ObservabilityDependencyKind(str, Enum):
    """Kinds of observability inputs that may be declared required."""

    EVENT_TYPE = "event_type"
    ARTIFACT = "artifact"
    TELEMETRY_STREAM = "telemetry_stream"


class ObservabilityPolicyError(ValueError):
    """Raised when an observability policy violates EVD-011 or related gates."""


class ObservabilityRequirement(BaseModel):
    """One declared observability dependency."""

    kind: ObservabilityDependencyKind
    name: str
    optional: bool = False

    @field_validator("name")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("observability requirement name must be non-empty")
        return value.strip()


class ObservabilityRequirementPolicy(BaseModel):
    """Declared observability dependencies for a trial or report surface (EVD-011)."""

    policy_id: str
    requirements: list[ObservabilityRequirement] = Field(default_factory=list)
    forbidden_required_names: list[str] = Field(
        default_factory=lambda: [
            RAW_CHAIN_OF_THOUGHT_DEPENDENCY,
            CHAIN_OF_THOUGHT_ARTIFACT,
            CHAIN_OF_THOUGHT_EVENT,
        ]
    )
    requirement_id: str = EVD011_REQUIREMENT_ID

    @field_validator("policy_id")
    @classmethod
    def _policy_id_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("policy_id is required")
        return value.strip()

    @model_validator(mode="after")
    def _refuse_required_chain_of_thought(self) -> ObservabilityRequirementPolicy:
        refuse_required_chain_of_thought(self)
        return self


def refuse_required_chain_of_thought(policy: ObservabilityRequirementPolicy) -> None:
    """Fail closed when raw CoT is declared a required observability dependency."""
    forbidden = {name.strip().lower() for name in policy.forbidden_required_names if name}
    for req in policy.requirements:
        if req.optional:
            continue
        normalized = req.name.strip().lower()
        if normalized in forbidden:
            raise ObservabilityPolicyError(
                f"EVD-011 refuses required observability dependency {req.name!r}; "
                "raw chain-of-thought must not be required"
            )
        if "chain_of_thought" in normalized and "raw" in normalized:
            raise ObservabilityPolicyError(
                f"EVD-011 refuses required raw chain-of-thought dependency "
                f"{req.name!r}"
            )


def validate_observability_policy(policy: ObservabilityRequirementPolicy) -> None:
    """Validate policy invariants including EVD-011 non-requirement of CoT."""
    refuse_required_chain_of_thought(policy)


def completeness_checklist_from_policy(
    policy: ObservabilityRequirementPolicy,
) -> tuple[list[str], list[str]]:
    """Split policy into required event types and artifacts (excludes optional)."""
    validate_observability_policy(policy)
    events: list[str] = []
    artifacts: list[str] = []
    for req in policy.requirements:
        if req.optional:
            continue
        if req.kind is ObservabilityDependencyKind.EVENT_TYPE:
            events.append(req.name)
        elif req.kind is ObservabilityDependencyKind.ARTIFACT:
            artifacts.append(req.name)
        elif req.kind is ObservabilityDependencyKind.TELEMETRY_STREAM:
            # Streams are tracked as artifact keys for checklist scoring.
            artifacts.append(req.name)
        else:
            raise ObservabilityPolicyError(
                f"unsupported observability dependency kind: {req.kind!r}"
            )
    return events, artifacts


def score_policy_completeness(
    policy: ObservabilityRequirementPolicy,
    *,
    present_event_types: Sequence[str],
    present_artifacts: Sequence[str] | None = None,
    total_event_count: int | None = None,
) -> CompletenessReport:
    """Score completeness against policy without requiring raw CoT (EVD-011)."""
    required_events, required_artifacts = completeness_checklist_from_policy(policy)
    return score_evidence_completeness(
        required_event_types=required_events,
        present_event_types=present_event_types,
        required_artifacts=required_artifacts,
        present_artifacts=present_artifacts,
        total_event_count=total_event_count,
    )


def default_executable_policy_without_cot(*, policy_id: str = "executable-default") -> ObservabilityRequirementPolicy:
    """Baseline policy that passes completeness without raw chain-of-thought."""
    return ObservabilityRequirementPolicy(
        policy_id=policy_id,
        requirements=[
            ObservabilityRequirement(
                kind=ObservabilityDependencyKind.EVENT_TYPE,
                name="trial.registered",
            ),
            ObservabilityRequirement(
                kind=ObservabilityDependencyKind.EVENT_TYPE,
                name="trial.running",
            ),
        ],
    )


def _looks_like_required_raw_cot(name: str) -> bool:
    normalized = name.strip().lower()
    if not normalized:
        return False
    forbidden = {
        RAW_CHAIN_OF_THOUGHT_DEPENDENCY,
        CHAIN_OF_THOUGHT_ARTIFACT,
        CHAIN_OF_THOUGHT_EVENT,
    }
    if normalized in forbidden:
        return True
    return "chain_of_thought" in normalized and "raw" in normalized


def refuse_completeness_requiring_chain_of_thought(
    *,
    required_event_types: Sequence[str] | None = None,
    required_artifacts: Sequence[str] | None = None,
) -> None:
    """Fail closed when completeness scoring is configured to demand raw CoT (EVD-011)."""
    for item in list(required_event_types or []) + list(required_artifacts or []):
        if _looks_like_required_raw_cot(str(item)):
            raise ObservabilityPolicyError(
                f"EVD-011 refuses completeness scoring that requires raw "
                f"chain-of-thought ({item!r})"
            )


def assert_seal_observability_policy(
    policy: ObservabilityRequirementPolicy | None,
    *,
    completeness_required_event_types: Sequence[str] | None = None,
    completeness_required_artifacts: Sequence[str] | None = None,
) -> list[str]:
    """Seal-time observability gate: refuse CoT-required policy/completeness.

    Returns audit strings for a pass event. Raises ObservabilityPolicyError on fail.
    """
    audit = ["evd011_seal_gate", "raw_cot_not_required"]
    if policy is not None:
        validate_observability_policy(policy)
        audit.append(f"policy_id={policy.policy_id}")
    refuse_completeness_requiring_chain_of_thought(
        required_event_types=completeness_required_event_types,
        required_artifacts=completeness_required_artifacts,
    )
    if completeness_required_event_types or completeness_required_artifacts:
        audit.append("completeness_checklist_cot_clean")
    return audit
