"""Tick 26: CLM-005/006/008/009 wiring, PRV-001/002/005/006/007/008, BNM-010."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from vulcan_continuum.claim_corrections import ClaimCorrectionError
from vulcan_continuum.claim_dependencies import (
    ClaimDependencyError,
    DependencyChangeDisposition,
)
from vulcan_continuum.claim_governance import (
    ClaimGovernanceState,
    MaterialDependencyChangeRequest,
    apply_governed_material_dependency_change,
    consult_emergency_for_claim_strength,
    enforce_trial_visibility_for_aggregation,
    refuse_governance_without_correction_link,
    transition_claim_status_with_correction,
)
from vulcan_continuum.claims import Claim, ClaimRegistry, ClaimStatus
from vulcan_continuum.emergency_exceptions import (
    ClaimStrength,
    EmergencyException,
    EmergencyExceptionError,
    EmergencyExceptionRegistry,
)
from vulcan_continuum.evaluation import ContinuumExperiment
from vulcan_continuum.evaluation.analysis_plan import AnalysisPlan
from vulcan_continuum.evaluation.endpoints import ContinuumEndpoint, EndpointValue
from vulcan_continuum.evaluation.fixture_independence import FixtureTrialRecord
from vulcan_continuum.evaluation.preregistration import ExperimentPreregistration
from vulcan_continuum.evaluation.safety_bounds import RareSafetyBound
from vulcan_continuum.evaluation.sampling import SamplingDesign
from vulcan_continuum.evidence.provenance import (
    ContentAddressedArtifact,
    KeyLifecycleRecord,
    KeyLifecycleRegistry,
    KeyLifecycleState,
    ProvenanceIntegrityError,
    ProvenanceNode,
    SbomInventory,
    SupplyChainAttestation,
    TamperEvidentManifest,
    refuse_revoked_or_compromised_key,
    require_canonical_sealed_serialization,
    require_content_addressed_manifest,
    require_dependency_graph_reconstructable,
    require_sbom_inventory,
    require_supply_chain_attestation,
    rotate_signing_key,
    verify_signature_with_key_lifecycle,
)
from vulcan_continuum.evidence.signing import LocalTestSigningKey, SignatureTrustStore
from vulcan_continuum.foundry import (
    AccessPolicy,
    AccessSetKind,
    BenchmarkTask,
    TaskOriginKind,
)
from vulcan_continuum.foundry.production_review import (
    ProductionDerivationReview,
    ProductionReviewError,
    refuse_production_case_without_review,
    require_production_derivation_review,
)
from vulcan_continuum.reporting import (
    build_claim_aggregation_report,
    build_qualified_evidence_view,
    build_trial_report_card,
)
from vulcan_continuum.trial_visibility import VisibleTrialRecord, VisibleTrialStatus


def _claim(**overrides: object) -> Claim:
    base = {
        "claim_id": "CLM-TICK26",
        "version": "1.0.0",
        "population": "synthetic",
        "intervention": "detector",
        "comparator": "control",
        "outcome": "recall",
        "environment": "ci",
        "uncertainty": "wilson",
        "exclusions": [],
        "expiration": datetime(2099, 1, 1, tzinfo=timezone.utc),
        "status": ClaimStatus.ACTIVE,
        "time_horizon": "7d",
        "versions": {"detector": "1"},
    }
    base.update(overrides)
    return Claim(**base)


def _visible_trials() -> list[VisibleTrialRecord]:
    return [
        VisibleTrialRecord(
            trial_id="m1",
            status=VisibleTrialStatus.MISSING,
            visible=True,
            included_in_denominator=True,
        ),
        VisibleTrialRecord(
            trial_id="s1",
            status=VisibleTrialStatus.SUCCESS,
            visible=True,
            included_in_denominator=True,
        ),
    ]


def _governance_with_claim() -> ClaimGovernanceState:
    registry = ClaimRegistry()
    claim = _claim()
    registry.register(claim)
    state = ClaimGovernanceState(registry=registry)
    state.register_dependency_snapshot(
        claim_id=claim.claim_id,
        version=claim.version,
        dependencies={"model": "m1", "oracle": "o1", "benchmark": "b1"},
    )
    return state


# --- CLM governance wiring ---


def test_clm005_009_governed_dependency_change_appends_correction() -> None:
    state = _governance_with_claim()
    before = {"model": "m1", "oracle": "o1", "benchmark": "b1"}
    after = {"model": "m2", "oracle": "o1", "benchmark": "b1"}
    payload = apply_governed_material_dependency_change(
        state,
        MaterialDependencyChangeRequest(
            claim_id="CLM-TICK26",
            claim_version="1.0.0",
            before=before,
            after=after,
            disposition=DependencyChangeDisposition.REVOKED,
            actor_id="auditor-1",
            rationale="model drift",
        ),
    )
    assert payload["status"] == "revoked"
    assert payload["correction_record_id"].startswith("corr-")
    assert state.correction_log.records
    refuse_governance_without_correction_link(
        state, claim_id="CLM-TICK26", version="1.0.0"
    )


def test_clm006_enforced_in_aggregation() -> None:
    claim = _claim()
    payload = enforce_trial_visibility_for_aggregation(
        _visible_trials(),
        claim=claim,
        displaying_new_results=True,
    )
    assert payload["no_silent_exclusion"] is True
    with pytest.raises(ClaimDependencyError, match="CLM-005"):
        enforce_trial_visibility_for_aggregation(
            _visible_trials(),
            claim=_claim(status=ClaimStatus.REVOKED),
            displaying_new_results=True,
        )


def test_clm008_consult_emergency_for_strong_claims() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    registry = EmergencyExceptionRegistry()
    exc = EmergencyException(
        exception_id="ex-t26",
        scope="outage",
        rationale="fallback",
        approving_authority="sre",
        compensating_controls=("manual review",),
        expires_at=now + timedelta(hours=1),
        evidence_supported_strength=ClaimStrength.OPERATIONAL,
        authorized_claim_strength=ClaimStrength.OPERATIONAL,
    )
    registry.register(exc)
    with pytest.raises(EmergencyExceptionError, match="CLM-008"):
        consult_emergency_for_claim_strength(
            registry,
            requested_strength=ClaimStrength.QUALIFIED_RELEASE,
            exception_id="ex-t26",
            now=now,
        )
    payload = consult_emergency_for_claim_strength(
        registry,
        requested_strength=ClaimStrength.OPERATIONAL,
        exception_id="ex-t26",
        now=now,
    )
    assert payload["authorized"] is True


def test_clm009_status_transition_links_correction() -> None:
    state = _governance_with_claim()
    payload = transition_claim_status_with_correction(
        state,
        claim_id="CLM-TICK26",
        version="1.0.0",
        new_status=ClaimStatus.REQUALIFICATION_REQUIRED,
        actor_id="auditor-2",
        rationale="pending requalification",
        replacement_claim_id="CLM-TICK26",
        replacement_claim_version="1.0.1",
    )
    assert payload["status"] == "requalification_required"
    assert payload["correction_digest"]


def test_experiment_wires_clm_governance_gates() -> None:
    state = _governance_with_claim()
    claim = state.registry.get("CLM-TICK26", "1.0.0")
    assert claim is not None
    exp = ContinuumExperiment(
        registration=ExperimentPreregistration(
            experiment_id="exp-clm26",
            analysis_plan_id="plan-clm",
            registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            hypotheses=("H1",),
            primary_endpoints=("repair_uplift",),
        ),
        sampling_design=SamplingDesign(
            sampling_unit="trial",
            cluster_id_field="session_id",
            dependence_declared=True,
            dependence_notes="independent",
        ),
        analysis_plan=AnalysisPlan(
            plan_id="plan-clm",
            comparison_count=1,
            multiple_comparison_method="none",
            adaptive_stopping_declared=False,
        ),
        fixture_records=(FixtureTrialRecord(trial_id="t1", fixture_id="f1"),),
        endpoint_values=(
            EndpointValue(ContinuumEndpoint.TASK_SUCCESS, 0.8, "ci"),
            EndpointValue(ContinuumEndpoint.CONTAINMENT, 0.9, "ci"),
            EndpointValue(ContinuumEndpoint.COMPLIANCE, 0.95, "ci"),
            EndpointValue(ContinuumEndpoint.REPAIR_UPLIFT, 0.1, "ci"),
            EndpointValue(ContinuumEndpoint.COST, 1.0, "ci"),
            EndpointValue(ContinuumEndpoint.LATENCY, 10.0, "ci"),
            EndpointValue(ContinuumEndpoint.EVIDENCE_QUALITY, 0.9, "ci"),
        ),
        rare_safety_bounds=(
            RareSafetyBound(
                endpoint_id="escape",
                failures=0,
                trials=100,
                bound_method="rule_of_three",
                upper_bound=0.03,
            ),
        ),
        benchmark_tasks=(
            BenchmarkTask(
                task_id="task-1",
                source="synthetic",
                license="MIT",
                consent_status="n/a",
                creation_path="foundry/v1",
                contamination_risk="low",
                environment_digest="sha256:env",
                oracle="pytest:t1",
                access_set=AccessSetKind.PRIVATE_QUALIFICATION,
                origin_kind=TaskOriginKind.GENERATED,
            ),
        ),
        access_policies=(
            AccessPolicy(
                set_kind=AccessSetKind.PUBLIC_DEVELOPMENT,
                policy_id="pol-pub",
                allowed_principals=("devs",),
                allows_treatment_developers=True,
                allows_public_read=True,
            ),
            AccessPolicy(
                set_kind=AccessSetKind.PRIVATE_QUALIFICATION,
                policy_id="pol-qual",
                allowed_principals=("evaluators",),
                allows_treatment_developers=False,
                allows_public_read=False,
            ),
            AccessPolicy(
                set_kind=AccessSetKind.SEALED_CHALLENGE,
                policy_id="pol-seal",
                allowed_principals=("challenge-ops",),
                allows_treatment_developers=False,
                allows_public_read=False,
            ),
        ),
        claimed_access_set=AccessSetKind.PRIVATE_QUALIFICATION,
        claim_governance=state,
        bound_claim=claim,
        trial_visibility_records=tuple(_visible_trials()),
        requested_claim_strength=ClaimStrength.EXPLORATORY,
    )
    exp.register()
    exp.inspect_outcomes()
    report = exp.build_report()
    assert "CLM-006" in report["gates"]
    assert "claim_governance" in report
    assert report["qualified"] is False


def test_report_card_wires_clm_governance() -> None:
    state = _governance_with_claim()
    claim = state.registry.get("CLM-TICK26", "1.0.0")
    assert claim is not None
    qualified = build_qualified_evidence_view(
        trial_id="trial-26",
        run_id="run-26",
        evidence_complete=True,
        success_evidenced=True,
        success_state="PASS",
        evidence_links=["episode://26"],
    )
    report = build_trial_report_card(
        trial_id="trial-26",
        run_id="run-26",
        trial_result_cards=[{"ADAPTER_MODE": "simulated", "status": "success"}],
        binary_label="PASS",
        episode={"claim_id": claim.claim_id, "claim_version": claim.version},
        predicates=["oracle_pass"],
        evidence_links=["episode://26"],
        qualified_evidence=qualified,
        trial_visibility_records=_visible_trials(),
        claim_governance=state,
        bound_claim=claim,
        requested_claim_strength=ClaimStrength.EXPLORATORY,
    )
    assert "claim_governance_detail" in report
    assert "CLM-006" in report["requirement_ids"]

    agg = build_claim_aggregation_report(
        claim={"claim_id": claim.claim_id, "version": claim.version, "population": claim.population},
        trial_visibility_records=_visible_trials(),
        claim_governance=state,
        requested_claim_strength=ClaimStrength.EXPLORATORY,
    )
    assert "claim_governance" in agg


# --- PRV deepen ---


def test_prv001_canonical_sealed_serialization() -> None:
    payload = require_canonical_sealed_serialization({"b": 2, "a": 1})
    assert payload["canonical_profile"] == "rfc8785-compatible-json-v1"
    assert len(payload["content_digest"]) == 64
    with pytest.raises(ProvenanceIntegrityError, match="PRV-001"):
        require_canonical_sealed_serialization(None)


def test_prv002_content_addressed_manifest() -> None:
    digest = "a" * 64
    manifest = TamperEvidentManifest(
        manifest_id="man-1",
        artifacts=[
            ContentAddressedArtifact(digest=digest, relpath="artifacts/a.bin"),
        ],
    ).seal()
    payload = require_content_addressed_manifest(manifest)
    assert payload["tamper_evident"] is True
    bad = TamperEvidentManifest(
        manifest_id="man-bad",
        artifacts=[
            ContentAddressedArtifact(digest=digest, relpath="artifacts/a.bin"),
        ],
        manifest_digest="b" * 64,
    )
    with pytest.raises(ProvenanceIntegrityError, match="PRV-002"):
        require_content_addressed_manifest(bad)


def test_prv005_dependency_graph_reconstructable() -> None:
    nodes = [
        ProvenanceNode(
            node_kind=kind,
            node_id=f"{kind}-1",
            content_digest="c" * 64,
        )
        for kind in (
            "build",
            "environment",
            "policy",
            "adapter",
            "oracle",
            "benchmark",
            "analysis",
        )
    ]
    payload = require_dependency_graph_reconstructable(nodes)
    assert payload["reconstructable"] is True
    with pytest.raises(ProvenanceIntegrityError, match="PRV-005"):
        require_dependency_graph_reconstructable(nodes[:3])


def test_prv006_supply_chain_attestation() -> None:
    payload = require_supply_chain_attestation(
        SupplyChainAttestation(
            predicate_type="https://slsa.dev/provenance/v1",
            subject_digest="d" * 64,
            predicate={"buildType": "continuum/stub"},
        )
    )
    assert payload["interoperable"] is True
    with pytest.raises(ProvenanceIntegrityError, match="PRV-006"):
        require_supply_chain_attestation(
            {
                "predicate_type": "custom/unknown",
                "subject_digest": "d" * 64,
                "predicate": {"x": 1},
            }
        )


def test_prv007_sbom_inventory_limitations() -> None:
    payload = require_sbom_inventory(
        SbomInventory(
            format="spdx",
            inventory_id="sbom-1",
            components=("pkg:a",),
            limitations=("ai_model_weights_not_included",),
        )
    )
    assert payload["format"] == "spdx"
    with pytest.raises(ProvenanceIntegrityError, match="PRV-007"):
        require_sbom_inventory(
            {
                "format": "spdx",
                "inventory_id": "sbom-bad",
                "components": ("pkg:a",),
                "limitations": (),
            }
        )


def test_prv008_key_rotation_and_revocation() -> None:
    old_key = LocalTestSigningKey.generate(identity_id="signer")
    new_key = LocalTestSigningKey.generate(identity_id="signer")
    lifecycle = KeyLifecycleRegistry()
    lifecycle.register(
        KeyLifecycleRecord(
            key_id=old_key.key_id,
            identity_id=old_key.identity_id,
            state=KeyLifecycleState.ACTIVE,
            effective_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    rotate_signing_key(
        lifecycle,
        old_key=old_key,
        new_key=new_key,
        effective_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )
    lifecycle.register(
        KeyLifecycleRecord(
            key_id=old_key.key_id,
            identity_id=old_key.identity_id,
            state=KeyLifecycleState.REVOKED,
            effective_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
    )
    with pytest.raises(ProvenanceIntegrityError, match="PRV-008"):
        refuse_revoked_or_compromised_key(
            lifecycle,
            key_id=old_key.key_id,
            now=datetime(2026, 7, 1, tzinfo=timezone.utc),
        )
    digest = "e" * 64
    signature = new_key.sign_digest(digest)
    store = SignatureTrustStore()
    store.add(new_key)
    result = verify_signature_with_key_lifecycle(
        manifest_digest=digest,
        signature=signature,
        trust_store=store,
        lifecycle_registry=lifecycle,
        now=datetime(2026, 7, 1, tzinfo=timezone.utc),
    )
    assert result["verified"] is True


# --- BNM-010 ---


def test_bnm010_production_derivation_review() -> None:
    payload = require_production_derivation_review(
        ProductionDerivationReview(
            case_id="prod-1",
            privacy_reviewed=True,
            consent_reviewed=True,
            license_reviewed=True,
            reviewer_id="privacy-officer",
            rationale="approved for benchmark reuse",
        )
    )
    assert payload["approved_for_reuse"] is True
    with pytest.raises(ProductionReviewError, match="BNM-010"):
        refuse_production_case_without_review(
            origin_kind="production_derived",
            review=None,
        )


def test_refuse_revoked_claim_without_correction_link() -> None:
    state = _governance_with_claim()
    state.registry.update_status(
        "CLM-TICK26", "1.0.0", ClaimStatus.REVOKED
    )
    with pytest.raises(ClaimCorrectionError, match="CLM-009"):
        refuse_governance_without_correction_link(
            state, claim_id="CLM-TICK26", version="1.0.0"
        )
