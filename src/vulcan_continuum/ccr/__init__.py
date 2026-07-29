"""Certified Causal Replay (CCR) public API.

Re-exports every public CCR name so callers can import from one place::

    from vulcan_continuum.ccr import WorldTape, certified_verify, run_campaign

The names are grouped below by the module that owns them. Private helpers
(underscore-prefixed) and module-internal aliases are intentionally not
re-exported.

Context: src/vulcan_continuum/ccr/__init__.py — CCR public API surface.
See docs/adr/0001-certified-causal-replay.md for the decision and CONTEXT.md
(repo root) for the vocabulary glossary.
"""

from __future__ import annotations

from vulcan_continuum.ccr.tape import (
    CCR_TAPE_SCHEMA,
    CcrError,
    TapeStep,
    WorldTape,
    normalize_output,
)
from vulcan_continuum.ccr.snapshot import (
    ccr_tree_hash,
    clean_workspace,
    restore_workspace,
    snapshot_workspace,
)
from vulcan_continuum.ccr.recorder import (
    FIXTURES_ROOT,
    RecordingResult,
    record_fixture_run,
    record_scripted_run,
    run_step,
)
from vulcan_continuum.ccr.replayer import (
    ReplayMismatch,
    replay_tape,
)
from vulcan_continuum.ccr.proof_bundle import (
    CCR_ATTRIBUTION_EVENT,
    CCR_SEALED_EVENT,
    CCR_STEP_EVENT,
    load_tape_from_bundle,
    seal_attribution_bundle,
    seal_tape_bundle,
)
from vulcan_continuum.ccr.ed25519_signing import (
    Ed25519SigningKey,
    Ed25519TrustStore,
)
from vulcan_continuum.ccr.certified_verify import (
    CertifiedVerificationResult,
    certified_verify,
)
from vulcan_continuum.ccr.interventions import (
    Intervention,
    InterventionKind,
    plan_steps,
)
from vulcan_continuum.ccr.fork_engine import (
    CounterfactualOutcome,
    run_counterfactual,
    run_oracle,
)
from vulcan_continuum.ccr.sandbox import (
    SandboxResult,
    SandboxSpec,
    detect_runtime,
    run_sandboxed,
)
from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.ltl import (
    Always,
    And,
    Atom,
    Eventually,
    Formula,
    Next,
    Not,
    Or,
    Until,
    evaluate,
)
from vulcan_continuum.ccr.properties import (
    CCR_PROPERTIES,
    OracleVerdict,
    PROP_BUDGET_EXCEEDED,
    PROP_DISALLOWED_COMMAND,
    PROP_REPEAT_FAILING_COMMAND,
    PROP_STEP_FAILED,
    PROP_WORKSPACE_MUTATED,
    PropertyVerdict,
    check_bundle,
    check_tape,
    extract_trace,
)
from vulcan_continuum.ccr.chaos import (
    ChaosOperator,
    build_chaos_run,
)
from vulcan_continuum.ccr.campaign import (
    CampaignSummary,
    DrillRow,
    run_campaign,
)
from vulcan_continuum.ccr.stats import (
    SequentialVerdict,
    anytime_radius,
    sequential_certify,
)
from vulcan_continuum.ccr.report import (
    render_report,
)

__all__ = [
    # tape
    "CCR_TAPE_SCHEMA",
    "CcrError",
    "TapeStep",
    "WorldTape",
    "normalize_output",
    # snapshot
    "ccr_tree_hash",
    "clean_workspace",
    "restore_workspace",
    "snapshot_workspace",
    # recorder
    "FIXTURES_ROOT",
    "RecordingResult",
    "record_fixture_run",
    "record_scripted_run",
    "run_step",
    # replayer
    "ReplayMismatch",
    "replay_tape",
    # proof_bundle
    "CCR_ATTRIBUTION_EVENT",
    "CCR_SEALED_EVENT",
    "CCR_STEP_EVENT",
    "load_tape_from_bundle",
    "seal_attribution_bundle",
    "seal_tape_bundle",
    # ed25519_signing
    "Ed25519SigningKey",
    "Ed25519TrustStore",
    # certified_verify
    "CertifiedVerificationResult",
    "certified_verify",
    # interventions
    "Intervention",
    "InterventionKind",
    "plan_steps",
    # fork_engine
    "CounterfactualOutcome",
    "run_counterfactual",
    "run_oracle",
    # sandbox
    "SandboxResult",
    "SandboxSpec",
    "detect_runtime",
    "run_sandboxed",
    # attribution
    "CausalAttributionRecord",
    "attribute_by_drop",
    # ltl
    "Always",
    "And",
    "Atom",
    "Eventually",
    "Formula",
    "Next",
    "Not",
    "Or",
    "Until",
    "evaluate",
    # properties
    "CCR_PROPERTIES",
    "OracleVerdict",
    "PROP_BUDGET_EXCEEDED",
    "PROP_DISALLOWED_COMMAND",
    "PROP_REPEAT_FAILING_COMMAND",
    "PROP_STEP_FAILED",
    "PROP_WORKSPACE_MUTATED",
    "PropertyVerdict",
    "check_bundle",
    "check_tape",
    "extract_trace",
    # chaos
    "ChaosOperator",
    "build_chaos_run",
    # campaign
    "CampaignSummary",
    "DrillRow",
    "run_campaign",
    # stats
    "SequentialVerdict",
    "anytime_radius",
    "sequential_certify",
    # report
    "render_report",
]
