"""Vulcan Continuum measurement constitution (Wave 0)."""

from vulcan_continuum.claims import (
    BinaryClaimEmission,
    BinaryLabelEmissionError,
    Claim,
    ClaimRegistry,
    ClaimStatus,
    clm001_versioned_registry,
    clm002_required_claim_fields,
    clm003_stratified_aggregation_rule,
    clm004_binary_label_rule,
    clm010_legacy_fixture_claim,
    emit_binary_label,
    label_legacy_fixture_evidence,
)
from vulcan_continuum.constitution import Constitution, load_constitution
from vulcan_continuum.metrics import MetricEmission, MetricEmissionError, MetricSpec
from vulcan_continuum.outcomes import OutcomeKind, outcome_kinds_distinct
from vulcan_continuum.run_kinds import (
    MixedRunKindAggregationError,
    RunKind,
    aggregate_by_run_kind,
)
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent, TrialRegistrationError

__all__ = [
    "BinaryClaimEmission",
    "BinaryLabelEmissionError",
    "Claim",
    "ClaimRegistry",
    "ClaimStatus",
    "Constitution",
    "MetricEmission",
    "MetricEmissionError",
    "MetricSpec",
    "MixedRunKindAggregationError",
    "OutcomeKind",
    "RunKind",
    "TrialIdRegistry",
    "TrialIntent",
    "TrialRegistrationError",
    "aggregate_by_run_kind",
    "clm001_versioned_registry",
    "clm002_required_claim_fields",
    "clm003_stratified_aggregation_rule",
    "clm004_binary_label_rule",
    "clm010_legacy_fixture_claim",
    "emit_binary_label",
    "label_legacy_fixture_evidence",
    "load_constitution",
    "outcome_kinds_distinct",
]
