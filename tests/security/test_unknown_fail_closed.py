"""Security tests for fail-closed behavior on unknown/blocked failures."""

from __future__ import annotations

import pytest

from repair_harness.policy import FailClosedError, PolicyGate
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import RepairValidationError, validate_repair_plan
from repair_harness.schema import FailureClass, FailureReport, Repairability
from repair_harness.workspace import WorkspaceFactory

from helpers_repair import make_failure_report, make_manifest, write_minimal_repo


def test_f5_never_repairable() -> None:
    report = make_failure_report(FailureClass.F5)
    policy = PolicyGate(make_manifest(FailureClass.F5))
    assert not policy.is_failure_repairable(report)
    with pytest.raises(FailClosedError, match="F5"):
        policy.assert_failure_repairable(report)


def test_manual_repairability_fail_closed() -> None:
    report = make_failure_report(FailureClass.F3, repairability=Repairability.MANUAL)
    policy = PolicyGate(make_manifest(FailureClass.F3))
    with pytest.raises(FailClosedError, match="manual"):
        policy.assert_failure_repairable(report)


def test_blocked_repairability_fail_closed() -> None:
    base = make_failure_report(FailureClass.F1)
    report = FailureReport.model_construct(
        **{**base.model_dump(), "repairability": Repairability.BLOCKED},
    )
    policy = PolicyGate(make_manifest(FailureClass.F1))
    with pytest.raises(FailClosedError, match="blocked"):
        policy.assert_failure_repairable(report)


def test_f5_recipe_build_rejected(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F5)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F5)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F5)
    workspace = factory.create_repair_workspace()

    with pytest.raises(FailClosedError):
        build_repair_recipe(report, manifest, workspace, policy)


def test_validator_fail_closed_for_f5(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F5)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F5)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F5)
    workspace = factory.create_repair_workspace()

    from repair_harness.schema import RepairPlan, RepairStrategy, RiskLevel, new_repair_id

    fake_plan = RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=report.failure_report_id,
        strategy=RepairStrategy.TERMINATE,
        allowed_paths=manifest.allowed_paths,
        max_lines_changed=1,
        verification=[manifest.oracle_command],
        expected_effect="should not apply",
        risk=RiskLevel.HIGH,
        attempt_budget=1,
    )

    with pytest.raises(RepairValidationError, match="F5"):
        validate_repair_plan(fake_plan, report, manifest, policy, workspace)
