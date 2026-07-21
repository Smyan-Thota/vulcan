"""Counterfactual replay: apply repair on fresh snapshot and re-run stage."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from repair_harness.policy import PolicyGate
from repair_harness.repair.apply import ApplyResult, apply_repair
from repair_harness.repair.validator import ValidatedRepair
from repair_harness.schema import FixtureManifest, ReplayFidelity
from repair_harness.workspace import WorkspaceFactory, WorkspaceSnapshot


@dataclass
class CounterfactualReplayResult:
    fidelity: ReplayFidelity = ReplayFidelity.SAME_CONTRACT
    stage: str = ""
    apply_result: ApplyResult | None = None
    stage_output: dict[str, Any] = field(default_factory=dict)
    baseline_tree_hash: str = ""
    repaired_tree_hash: str = ""


def replay_counterfactual(
    factory: WorkspaceFactory,
    validated: ValidatedRepair,
    manifest: FixtureManifest,
    policy: PolicyGate,
    *,
    stage: str,
    stage_runner: Callable[[WorkspaceSnapshot, str], dict[str, Any]] | None = None,
    run_verification: bool = False,
) -> CounterfactualReplayResult:
    """Apply validated repair to a fresh snapshot and optionally re-run *stage*."""
    factory.baseline.assert_unchanged()
    baseline_hash = factory.baseline.tree_hash

    repair_workspace = factory.create_repair_workspace()
    apply_result = apply_repair(
        validated.plan.repair_id,
        validated.plan,
        repair_workspace,
        failure_report=validated.failure_report,
        manifest=manifest,
        policy=policy,
        baseline=factory.baseline,
        run_verification=run_verification,
    )

    stage_output: dict[str, Any] = {}
    if stage_runner is not None:
        stage_output = stage_runner(apply_result.workspace, stage)

    factory.baseline.assert_unchanged()

    return CounterfactualReplayResult(
        fidelity=ReplayFidelity.SAME_CONTRACT,
        stage=stage,
        apply_result=apply_result,
        stage_output=stage_output,
        baseline_tree_hash=baseline_hash,
        repaired_tree_hash=apply_result.workspace.tree_hash,
    )
