"""Formal assurance fail-closed stubs (FOR-001..006)."""

from vulcan_continuum.formal.assurance_case import (
    FOR005_REQUIREMENT_ID,
    AssuranceCase,
    AssuranceCaseError,
    require_assurance_case_linkage,
)
from vulcan_continuum.formal.counterexample_regression import (
    FOR003_REQUIREMENT_ID,
    CounterexampleRecord,
    CounterexampleRegressionError,
    RegressionFeasibility,
    register_counterexample_regression,
)
from vulcan_continuum.formal.lifecycle_models import (
    DEFAULT_LIFECYCLE_MODEL_ARTIFACT,
    FOR001_REQUIREMENT_ID,
    FOR002_REQUIREMENT_ID,
    REQUIRED_LIFECYCLE_INVARIANTS,
    FormalLifecycleModel,
    FormalModelError,
    LifecycleInvariantSpec,
    build_default_lifecycle_model,
    require_independent_lifecycle_model,
    require_minimum_lifecycle_coverage,
    resolve_lifecycle_model_artifact,
)
from vulcan_continuum.formal.limitations import (
    FOR006_REQUIREMENT_ID,
    FormalAnalysisLimitations,
    FormalLimitationsError,
    refuse_model_proof_as_implementation_proof,
    require_explicit_formal_limitations,
)
from vulcan_continuum.formal.policy_analysis import (
    FOR004_REQUIREMENT_ID,
    PolicyAnalysisError,
    PolicyAnalysisReport,
    PolicyRule,
    require_policy_analysis,
)

__all__ = [
    "DEFAULT_LIFECYCLE_MODEL_ARTIFACT",
    "FOR001_REQUIREMENT_ID",
    "FOR002_REQUIREMENT_ID",
    "FOR003_REQUIREMENT_ID",
    "FOR004_REQUIREMENT_ID",
    "FOR005_REQUIREMENT_ID",
    "FOR006_REQUIREMENT_ID",
    "REQUIRED_LIFECYCLE_INVARIANTS",
    "AssuranceCase",
    "AssuranceCaseError",
    "CounterexampleRecord",
    "CounterexampleRegressionError",
    "FormalAnalysisLimitations",
    "FormalLifecycleModel",
    "FormalLimitationsError",
    "FormalModelError",
    "LifecycleInvariantSpec",
    "PolicyAnalysisError",
    "PolicyAnalysisReport",
    "PolicyRule",
    "RegressionFeasibility",
    "build_default_lifecycle_model",
    "refuse_model_proof_as_implementation_proof",
    "register_counterexample_regression",
    "require_assurance_case_linkage",
    "require_explicit_formal_limitations",
    "require_independent_lifecycle_model",
    "require_minimum_lifecycle_coverage",
    "require_policy_analysis",
    "resolve_lifecycle_model_artifact",
]
