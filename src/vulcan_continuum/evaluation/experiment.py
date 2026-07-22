"""Continuum release experiment runner wiring EVL gates (tick 24)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Sequence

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


class ContinuumExperimentError(ValueError):
    """Raised when a release experiment violates evaluation invariants."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


@dataclass
class ContinuumExperiment:
    """Release-level experiment stub requiring EVL gates before reporting."""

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
    _outcomes_inspected: bool = field(default=False, repr=False)
    _registered_gates: dict[str, Any] = field(default_factory=dict, repr=False)

    def register(self) -> dict[str, Any]:
        """Validate preregistration and sampling before any outcome inspection."""
        reg = require_preregistration(self.registration)
        sampling = require_explicit_sampling_design(self.sampling_design)
        plan = require_declared_analysis_plan(self.analysis_plan)
        if self.primary_study:
            controls = require_primary_study_controls(self.controls)
        else:
            controls = {"requirement_id": EVL006_REQUIREMENT_ID, "skipped": True}
        self._registered_gates = {
            EVL001_REQUIREMENT_ID: assert_preregistered_before_outcome_inspection(
                reg,
                inspecting_outcomes=False,
            ),
            EVL003_REQUIREMENT_ID: sampling,
            EVL008_REQUIREMENT_ID: plan,
            EVL006_REQUIREMENT_ID: controls,
        }
        return {
            "experiment_id": reg.experiment_id,
            "registered": True,
            "gates": list(self._registered_gates.keys()),
        }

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
        """Assemble a release report after all EVL gates pass (fail closed)."""
        self._require_outcomes_inspected()
        report: dict[str, Any] = {
            "experiment_id": self.registration.experiment_id,
            "gates": {},
        }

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

        report["qualified"] = False
        report["status"] = "implemented_unqualified"
        return report

    def _require_outcomes_inspected(self) -> None:
        if not self._outcomes_inspected:
            raise ContinuumExperimentError(
                "EVL-001 requires outcome inspection after preregistration gate",
                reason="outcomes_not_inspected",
                requirement_id=EVL001_REQUIREMENT_ID,
            )


def run_continuum_experiment(experiment: ContinuumExperiment) -> dict[str, Any]:
    """Register, inspect outcomes, and build a gated release report."""
    registration = experiment.register()
    experiment.inspect_outcomes()
    report = experiment.build_report()
    return {
        "registration": registration,
        "report": report,
    }
