"""EVD-011 raw chain-of-thought non-requirement policy."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.evidence import (
    CHAIN_OF_THOUGHT_EVENT,
    ObservabilityDependencyKind,
    ObservabilityPolicyError,
    ObservabilityRequirement,
    ObservabilityRequirementPolicy,
    default_executable_policy_without_cot,
    score_policy_completeness,
)


def test_refuse_required_raw_chain_of_thought() -> None:
    with pytest.raises(ValidationError, match="EVD-011"):
        ObservabilityRequirementPolicy(
            policy_id="bad-cot",
            requirements=[
                ObservabilityRequirement(
                    kind=ObservabilityDependencyKind.EVENT_TYPE,
                    name=CHAIN_OF_THOUGHT_EVENT,
                ),
            ],
        )


def test_completeness_passes_without_chain_of_thought() -> None:
    policy = default_executable_policy_without_cot()
    report = score_policy_completeness(
        policy,
        present_event_types=["trial.registered", "trial.running"],
    )
    assert report.score == 1.0
    assert report.satisfied_count == report.required_count
    assert not any("chain_of_thought" in gap.item for gap in report.gaps)


def test_optional_cot_does_not_block_policy() -> None:
    policy = ObservabilityRequirementPolicy(
        policy_id="optional-cot",
        requirements=[
            ObservabilityRequirement(
                kind=ObservabilityDependencyKind.EVENT_TYPE,
                name="trial.registered",
            ),
            ObservabilityRequirement(
                kind=ObservabilityDependencyKind.EVENT_TYPE,
                name=CHAIN_OF_THOUGHT_EVENT,
                optional=True,
            ),
        ],
    )
    report = score_policy_completeness(
        policy,
        present_event_types=["trial.registered"],
    )
    assert report.score == 1.0
