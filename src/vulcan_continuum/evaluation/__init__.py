"""Evaluation and statistics fail-closed stubs (EVL-001/003/005+)."""

from __future__ import annotations

from vulcan_continuum.evaluation.controls import (
    EVL006_REQUIREMENT_ID,
    ControlArm,
    ControlPlanError,
    PrimaryStudyControls,
    refuse_missing_meaningful_controls,
    require_primary_study_controls,
)
from vulcan_continuum.evaluation.fixture_independence import (
    EVL005_REQUIREMENT_ID,
    FixtureIndependenceError,
    FixtureTrialRecord,
    count_independent_trials,
    refuse_deterministic_fixture_repeats_as_independent,
)
from vulcan_continuum.evaluation.preregistration import (
    EVL001_REQUIREMENT_ID,
    ExperimentPreregistration,
    PreregistrationError,
    assert_preregistered_before_outcome_inspection,
    refuse_outcome_inspection_before_preregistration,
    require_preregistration,
)
from vulcan_continuum.evaluation.safety_bounds import (
    EVL009_REQUIREMENT_ID,
    RareSafetyBound,
    RareSafetyError,
    refuse_zero_risk_summary,
    require_conservative_rare_safety_bound,
)
from vulcan_continuum.evaluation.sampling import (
    EVL003_REQUIREMENT_ID,
    SamplingDesign,
    SamplingDesignError,
    refuse_implicit_independence,
    require_explicit_sampling_design,
)

__all__ = [
    "EVL001_REQUIREMENT_ID",
    "EVL003_REQUIREMENT_ID",
    "EVL005_REQUIREMENT_ID",
    "EVL006_REQUIREMENT_ID",
    "EVL009_REQUIREMENT_ID",
    "ControlArm",
    "ControlPlanError",
    "ExperimentPreregistration",
    "FixtureIndependenceError",
    "FixtureTrialRecord",
    "PrimaryStudyControls",
    "PreregistrationError",
    "RareSafetyBound",
    "RareSafetyError",
    "SamplingDesign",
    "SamplingDesignError",
    "assert_preregistered_before_outcome_inspection",
    "count_independent_trials",
    "refuse_deterministic_fixture_repeats_as_independent",
    "refuse_implicit_independence",
    "refuse_missing_meaningful_controls",
    "refuse_outcome_inspection_before_preregistration",
    "refuse_zero_risk_summary",
    "require_conservative_rare_safety_bound",
    "require_explicit_sampling_design",
    "require_preregistration",
    "require_primary_study_controls",
]
