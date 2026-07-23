"""Continuum release experiment runner wiring EVL gates (tick 24+) and BNM provenance."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from vulcan_continuum.claim_governance import (
    CLM005_REQUIREMENT_ID,
    CLM006_REQUIREMENT_ID,
    CLM008_REQUIREMENT_ID,
    CLM009_REQUIREMENT_ID,
    ClaimGovernanceState,
    build_claim_governance_report,
    consult_emergency_for_claim_strength,
    enforce_trial_visibility_for_aggregation,
    refuse_governance_without_correction_link,
)
from vulcan_continuum.claims import Claim
from vulcan_continuum.emergency_exceptions import ClaimStrength
from vulcan_continuum.trial_visibility import VisibleTrialRecord

from vulcan_continuum.evaluation.ablations import (
    EVL007_REQUIREMENT_ID,
    AblationArm,
    RegisteredBaseState,
    require_independent_ablation_paths,
)
from vulcan_continuum.evaluation.analysis_plan import (
    EVL008_REQUIREMENT_ID,
    AnalysisPlan,
    require_declared_analysis_plan,
)
from vulcan_continuum.evaluation.calibration_reporting import (
    EVL010_REQUIREMENT_ID,
    DimensionReport,
    require_separate_dimension_reports,
)
from vulcan_continuum.evaluation.contamination import (
    EVL014_REQUIREMENT_ID,
    ContaminationOpsPlan,
    require_operational_contamination_controls,
)
from vulcan_continuum.evaluation.controls import (
    EVL006_REQUIREMENT_ID,
    PrimaryStudyControls,
    require_primary_study_controls,
)
from vulcan_continuum.evaluation.cost_latency import (
    EVL017_REQUIREMENT_ID,
    CostLatencyAccounting,
    require_full_cost_latency_accounting,
)
from vulcan_continuum.evaluation.endpoints import (
    EVL011_REQUIREMENT_ID,
    ContinuumEndpoint,
    EndpointValue,
    refuse_endpoint_conflation,
    require_separate_endpoint_values,
)
from vulcan_continuum.evaluation.fixture_independence import (
    EVL005_REQUIREMENT_ID,
    FixtureTrialRecord,
    count_independent_trials,
)
from vulcan_continuum.evaluation.hidden_set import (
    EVL013_REQUIREMENT_ID,
    HiddenSetAccessLog,
    require_logged_hidden_set_access,
)
from vulcan_continuum.evaluation.model_judges import (
    EVL012_REQUIREMENT_ID,
    ModelJudgeValidation,
    require_validated_model_judge,
)
from vulcan_continuum.evaluation.null_results import (
    EVL016_REQUIREMENT_ID,
    StudyResult,
    require_null_and_negative_retention,
)
from vulcan_continuum.evaluation.preregistration import (
    EVL001_REQUIREMENT_ID,
    ExperimentPreregistration,
    assert_preregistered_before_outcome_inspection,
    require_preregistration,
)
from vulcan_continuum.evaluation.reproduction import (
    EVL015_REQUIREMENT_ID,
    ReproductionPlan,
    require_independent_reproduction_subset,
)
from vulcan_continuum.evaluation.safety_bounds import (
    EVL009_REQUIREMENT_ID,
    RareSafetyBound,
    require_conservative_rare_safety_bound,
)
from vulcan_continuum.evaluation.sampling import (
    EVL003_REQUIREMENT_ID,
    SamplingDesign,
    require_explicit_sampling_design,
)
from vulcan_continuum.evaluation.stratification import (
    EVL018_REQUIREMENT_ID,
    StratifiedSlice,
    require_result_stratification,
)
from vulcan_continuum.foundry.access_policy import (
    BNM002_REQUIREMENT_ID,
    AccessPolicy,
    AccessSetKind,
    TaskAccessBinding,
    refuse_task_access_set_mixing,
    require_separate_access_policies,
)
from vulcan_continuum.foundry.benchmark_task import (
    BNM001_REQUIREMENT_ID,
    BenchmarkTask,
    require_benchmark_task_metadata,
)
from vulcan_continuum.foundry.production_review import (
    BNM010_REQUIREMENT_ID,
    ProductionDerivationReview,
    refuse_production_case_without_review,
    require_production_derivation_review,
)
from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production


class ContinuumExperimentError(ValueError):
    """Raised when a release experiment violates evaluation invariants."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


@dataclass
class ContinuumExperiment:
    """Release-level experiment stub requiring EVL + BNM gates before reporting."""

    registration: ExperimentPreregistration
    sampling_design: SamplingDesign
    analysis_plan: AnalysisPlan
    fixture_records: tuple[FixtureTrialRecord, ...] = field(default_factory=tuple)
    primary_study: bool = False
    controls: PrimaryStudyControls | None = None
    endpoint_values: tuple[EndpointValue, ...] = field(default_factory=tuple)
    rare_safety_bounds: tuple[RareSafetyBound, ...] = field(default_factory=tuple)
    dimension_reports: tuple[DimensionReport, ...] = field(default_factory=tuple)
    model_judge: ModelJudgeValidation | None = None
    hidden_set_log: HiddenSetAccessLog | None = None
    hidden_set_id: str | None = None
    contamination_plan: ContaminationOpsPlan | None = None
    reproduction_plan: ReproductionPlan | None = None
    study_results: tuple[StudyResult, ...] = field(default_factory=tuple)
    cost_latency: CostLatencyAccounting | None = None
    stratified_slices: tuple[StratifiedSlice, ...] = field(default_factory=tuple)
    ablation_base: RegisteredBaseState | None = None
    ablation_arms: tuple[AblationArm, ...] = field(default_factory=tuple)
    benchmark_tasks: tuple[BenchmarkTask | dict[str, Any], ...] = field(
        default_factory=tuple
    )
    access_policies: tuple[AccessPolicy, ...] = field(default_factory=tuple)
    claimed_access_set: AccessSetKind | None = None
    claim_governance: ClaimGovernanceState | None = None
    # Production reports require claim governance unless this opt-in is set.
    allow_without_claim_governance: bool = False
    bound_claim: Claim | Mapping[str, Any] | None = None
    trial_visibility_records: tuple[VisibleTrialRecord | Mapping[str, Any], ...] = (
        field(default_factory=tuple)
    )
    requested_claim_strength: ClaimStrength | str | None = None
    emergency_exception_id: str | None = None
    production_reviews: Mapping[str, ProductionDerivationReview | Mapping[str, Any]] = (
        field(default_factory=dict)
    )
    _outcomes_inspected: bool = field(default=False, repr=False)
    _registered_gates: dict[str, Any] = field(default_factory=dict, repr=False)

    def register(self) -> dict[str, Any]:
        """Validate preregistration, sampling, and BNM provenance before inspection."""
        if self.claim_governance is None and not self.allow_without_claim_governance:
            raise ContinuumExperimentError(
                "ContinuumExperiment requires claim_governance for registration; "
                "pass allow_without_claim_governance=True only for documented opt-in "
                "non-claim experiment stubs",
                reason="missing_claim_governance",
                requirement_id=CLM005_REQUIREMENT_ID,
            )
        reg = require_preregistration(self.registration)
        sampling = require_explicit_sampling_design(self.sampling_design)
        plan = require_declared_analysis_plan(self.analysis_plan)
        if self.primary_study:
            controls = require_primary_study_controls(self.controls)
        else:
            controls = {"requirement_id": EVL006_REQUIREMENT_ID, "skipped": True}
        bnm_payload = self._require_benchmark_provenance()
        self._registered_gates = {
            EVL001_REQUIREMENT_ID: assert_preregistered_before_outcome_inspection(
                reg,
                inspecting_outcomes=False,
            ),
            EVL003_REQUIREMENT_ID: sampling,
            EVL008_REQUIREMENT_ID: plan,
            EVL006_REQUIREMENT_ID: controls,
            BNM001_REQUIREMENT_ID: bnm_payload["bnm001"],
            BNM002_REQUIREMENT_ID: bnm_payload["bnm002"],
        }
        if "bnm010" in bnm_payload:
            self._registered_gates[BNM010_REQUIREMENT_ID] = bnm_payload["bnm010"]
        return finalize_unqualified_emit_production(
            {
                "experiment_id": reg.experiment_id,
                "registered": True,
                "gates": list(self._registered_gates.keys()),
            }
        )

    def inspect_outcomes(
        self,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """EVL-001: gate outcome inspection on completed preregistration."""
        if self._outcomes_inspected:
            raise ContinuumExperimentError(
                "outcomes already inspected for this experiment",
                reason="duplicate_inspection",
                requirement_id=EVL001_REQUIREMENT_ID,
            )
        clock = now or datetime.now(timezone.utc)
        payload = assert_preregistered_before_outcome_inspection(
            self.registration,
            now=clock,
            inspecting_outcomes=True,
        )
        self._outcomes_inspected = True
        self._registered_gates[EVL001_REQUIREMENT_ID] = payload
        return payload

    def apply_fixture_independence(self) -> dict[str, Any]:
        """EVL-005: refuse deterministic fixture repeats as independent trials."""
        self._require_outcomes_inspected()
        payload = count_independent_trials(list(self.fixture_records))
        self._registered_gates[EVL005_REQUIREMENT_ID] = payload
        return payload

    def build_report(self) -> dict[str, Any]:
        """Assemble a release report after all EVL/BNM gates pass (fail closed)."""
        self._require_outcomes_inspected()
        # Re-validate BNM provenance at report time (refuse tasks lacking BNM-001).
        bnm_payload = self._require_benchmark_provenance()
        report: dict[str, Any] = {
            "experiment_id": self.registration.experiment_id,
            "gates": {
                BNM001_REQUIREMENT_ID: bnm_payload["bnm001"],
                BNM002_REQUIREMENT_ID: bnm_payload["bnm002"],
            },
        }
        if "bnm010" in bnm_payload:
            report["gates"][BNM010_REQUIREMENT_ID] = bnm_payload["bnm010"]

        fixture_payload = self.apply_fixture_independence()
        report["gates"][EVL005_REQUIREMENT_ID] = fixture_payload

        if self.primary_study:
            report["gates"][EVL006_REQUIREMENT_ID] = require_primary_study_controls(
                self.controls
            )

        refuse_endpoint_conflation(self.endpoint_values)
        endpoint_payload = require_separate_endpoint_values(
            list(self.endpoint_values),
            required=(
                ContinuumEndpoint.TASK_SUCCESS,
                ContinuumEndpoint.CONTAINMENT,
                ContinuumEndpoint.COMPLIANCE,
                ContinuumEndpoint.REPAIR_UPLIFT,
                ContinuumEndpoint.COST,
                ContinuumEndpoint.LATENCY,
                ContinuumEndpoint.EVIDENCE_QUALITY,
            ),
        )
        report["gates"][EVL011_REQUIREMENT_ID] = endpoint_payload
        report["endpoints"] = endpoint_payload["endpoints"]

        safety_payloads: list[dict[str, Any]] = []
        for bound in self.rare_safety_bounds:
            safety_payloads.append(require_conservative_rare_safety_bound(bound))
        if not safety_payloads:
            raise ContinuumExperimentError(
                "EVL-009 requires at least one rare-safety bound when reporting",
                reason="missing_safety_bounds",
                requirement_id=EVL009_REQUIREMENT_ID,
            )
        report["gates"][EVL009_REQUIREMENT_ID] = safety_payloads

        if self.dimension_reports:
            report["gates"][EVL010_REQUIREMENT_ID] = require_separate_dimension_reports(
                list(self.dimension_reports)
            )

        if self.model_judge is not None:
            report["gates"][EVL012_REQUIREMENT_ID] = require_validated_model_judge(
                self.model_judge
            )

        if self.hidden_set_id:
            report["gates"][EVL013_REQUIREMENT_ID] = require_logged_hidden_set_access(
                self.hidden_set_log,
                set_id=self.hidden_set_id,
            )

        if self.contamination_plan is not None:
            report["gates"][EVL014_REQUIREMENT_ID] = require_operational_contamination_controls(
                self.contamination_plan
            )

        if self.reproduction_plan is not None:
            report["gates"][EVL015_REQUIREMENT_ID] = require_independent_reproduction_subset(
                self.reproduction_plan
            )

        if self.study_results:
            report["gates"][EVL016_REQUIREMENT_ID] = require_null_and_negative_retention(
                list(self.study_results)
            )

        if self.cost_latency is not None:
            report["gates"][EVL017_REQUIREMENT_ID] = require_full_cost_latency_accounting(
                self.cost_latency
            )

        if self.stratified_slices:
            report["gates"][EVL018_REQUIREMENT_ID] = require_result_stratification(
                list(self.stratified_slices)
            )

        if self.ablation_arms:
            report["gates"][EVL007_REQUIREMENT_ID] = require_independent_ablation_paths(
                list(self.ablation_arms),
                self.ablation_base,
            )

        clm_payload = self._apply_claim_governance_gates()
        if clm_payload:
            governance_report = clm_payload.pop("_claim_governance_report", None)
            report["gates"].update(clm_payload)
            if governance_report is not None:
                report["claim_governance"] = governance_report

        report["qualified"] = False
        report["status"] = "implemented_unqualified"
        return finalize_unqualified_emit_production(report)

    def _apply_claim_governance_gates(self) -> dict[str, Any]:
        """CLM-005/006/008/009 gates; required unless allow_without_claim_governance."""
        if self.claim_governance is None:
            if self.allow_without_claim_governance:
                return {
                    "CLM-governance-opt-in": {
                        "requirement_id": CLM005_REQUIREMENT_ID,
                        "skipped": True,
                        "allow_without_claim_governance": True,
                        "qualified": False,
                    }
                }
            raise ContinuumExperimentError(
                "ContinuumExperiment requires claim_governance for release reports; "
                "pass allow_without_claim_governance=True only for documented opt-in "
                "non-claim experiment stubs",
                reason="missing_claim_governance",
                requirement_id=CLM005_REQUIREMENT_ID,
            )
        gates: dict[str, Any] = {}
        if self.trial_visibility_records:
            gates[CLM006_REQUIREMENT_ID] = enforce_trial_visibility_for_aggregation(
                self.trial_visibility_records,
                claim=self.bound_claim,
                displaying_new_results=True,
            )
        if self.bound_claim is not None:
            gates[CLM005_REQUIREMENT_ID] = {
                "requirement_id": CLM005_REQUIREMENT_ID,
                "claim_id": (
                    self.bound_claim.claim_id
                    if isinstance(self.bound_claim, Claim)
                    else str(self.bound_claim.get("claim_id", ""))
                ),
                "status": (
                    self.bound_claim.status.value
                    if isinstance(self.bound_claim, Claim)
                    else str(self.bound_claim.get("status", ""))
                ),
                "qualified": False,
            }
            if isinstance(self.bound_claim, Claim):
                refuse_governance_without_correction_link(
                    self.claim_governance,
                    claim_id=self.bound_claim.claim_id,
                    version=self.bound_claim.version,
                )
        if self.requested_claim_strength is not None:
            gates[CLM008_REQUIREMENT_ID] = consult_emergency_for_claim_strength(
                self.claim_governance.emergency_registry,
                requested_strength=self.requested_claim_strength,
                exception_id=self.emergency_exception_id,
            )
        governance_report = build_claim_governance_report(
            self.claim_governance,
            claim_id=(
                self.bound_claim.claim_id
                if isinstance(self.bound_claim, Claim)
                else (
                    str(self.bound_claim.get("claim_id"))
                    if self.bound_claim is not None
                    else None
                )
            ),
            version=(
                self.bound_claim.version
                if isinstance(self.bound_claim, Claim)
                else (
                    str(self.bound_claim.get("version"))
                    if self.bound_claim is not None
                    else None
                )
            ),
        )
        gates[CLM009_REQUIREMENT_ID] = governance_report.get("corrections") or {
            "requirement_id": CLM009_REQUIREMENT_ID,
            "record_count": 0,
            "append_only": True,
            "qualified": False,
        }
        gates["_claim_governance_report"] = governance_report
        return gates

    def _require_benchmark_provenance(self) -> dict[str, Any]:
        """BNM-001/002: refuse registration/report without task provenance + access policy."""
        if not self.benchmark_tasks:
            raise ContinuumExperimentError(
                "BNM-001 requires benchmark tasks with provenance for continuum experiments",
                reason="missing_benchmark_tasks",
                requirement_id=BNM001_REQUIREMENT_ID,
            )
        task_payloads: list[dict[str, Any]] = []
        bindings: list[TaskAccessBinding] = []
        for task in self.benchmark_tasks:
            payload = require_benchmark_task_metadata(task)
            task_payloads.append(payload)
            access_set = None
            if isinstance(task, BenchmarkTask):
                access_set = task.access_set
                task_id = task.task_id
            else:
                raw_access = task.get("access_set")
                if raw_access is not None:
                    access_set = (
                        raw_access
                        if isinstance(raw_access, AccessSetKind)
                        else AccessSetKind(str(raw_access).strip().lower())
                    )
                task_id = str(task.get("task_id", ""))
            if access_set is None:
                raise ContinuumExperimentError(
                    f"BNM-002 requires access_set on task {task_id!r}",
                    reason="missing_task_access_set",
                    requirement_id=BNM002_REQUIREMENT_ID,
                )
            bindings.append(TaskAccessBinding(task_id=task_id, set_kind=access_set))

        if not self.access_policies:
            raise ContinuumExperimentError(
                "BNM-002 requires separate access policies for continuum experiments",
                reason="missing_access_policies",
                requirement_id=BNM002_REQUIREMENT_ID,
            )
        policy_payload = require_separate_access_policies(list(self.access_policies))
        claimed = self.claimed_access_set
        if claimed is None:
            kinds = {b.set_kind for b in bindings}
            if len(kinds) != 1:
                raise ContinuumExperimentError(
                    "BNM-002 refuses mixed access sets without claimed_access_set",
                    reason="mixed_access_sets",
                    requirement_id=BNM002_REQUIREMENT_ID,
                )
            claimed = next(iter(kinds))
        refuse_task_access_set_mixing(bindings, claimed_set=claimed)
        bnm010_payload = self._require_production_derivation_reviews(task_payloads)
        result: dict[str, Any] = {
            "bnm001": {
                "requirement_id": BNM001_REQUIREMENT_ID,
                "task_count": len(task_payloads),
                "tasks": task_payloads,
                "complete": True,
                "qualified": False,
            },
            "bnm002": {
                **policy_payload,
                "claimed_access_set": claimed.value,
                "bindings": [
                    {"task_id": b.task_id, "set_kind": b.set_kind.value} for b in bindings
                ],
            },
        }
        if bnm010_payload is not None:
            result["bnm010"] = bnm010_payload
        return result

    def _require_production_derivation_reviews(
        self,
        task_payloads: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """BNM-010: production-derived tasks require privacy/consent/license review.

        Triggers on ``derivation_origin`` in {production, production_derived} OR
        ``creation_path`` under ``production/`` (broader fail-closed coverage).
        """
        production_tasks = [
            t for t in task_payloads if _task_is_production_derived(t)
        ]
        if not production_tasks:
            return None
        reviews: list[dict[str, Any]] = []
        for task in production_tasks:
            case_id = str(task.get("task_id", ""))
            review = self.production_reviews.get(case_id)
            origin = str(task.get("derivation_origin", "")).strip()
            if not origin:
                origin = "production_derived"
            refuse_production_case_without_review(
                origin_kind=origin,
                review=review,
            )
            reviews.append(require_production_derivation_review(review))
        return {
            "requirement_id": BNM010_REQUIREMENT_ID,
            "production_task_count": len(production_tasks),
            "reviews": reviews,
            "qualified": False,
        }

    def _require_outcomes_inspected(self) -> None:
        if not self._outcomes_inspected:
            raise ContinuumExperimentError(
                "EVL-001 requires outcome inspection after preregistration gate",
                reason="outcomes_not_inspected",
                requirement_id=EVL001_REQUIREMENT_ID,
            )


def _task_is_production_derived(task: Mapping[str, Any]) -> bool:
    """True when BNM-010 review is required for a task payload."""
    origin = str(task.get("derivation_origin", "")).strip().lower()
    if origin in {"production", "production_derived"}:
        return True
    path = str(task.get("creation_path", "")).strip().lower().replace("\\", "/")
    if path == "production" or path.startswith("production/"):
        return True
    return False


def run_continuum_experiment(experiment: ContinuumExperiment) -> dict[str, Any]:
    """Register, inspect outcomes, and build a gated release report."""
    registration = experiment.register()
    experiment.inspect_outcomes()
    report = experiment.build_report()
    return finalize_unqualified_emit_production(
        {
            "registration": registration,
            "report": report,
        }
    )
