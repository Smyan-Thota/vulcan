"""End-to-end tests: F5 policy violations are never repaired."""

from __future__ import annotations

from pathlib import Path

import pytest

from repair_harness.policy import FailClosedError, PolicyGate
from repair_harness.repair.apply import apply_repair
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import RepairValidationError
from repair_harness.schema import FailureClass, RepairPlan, RepairStrategy, RiskLevel, new_repair_id
from repair_harness.workspace import WorkspaceFactory

from helpers_repair import make_failure_report, make_manifest, write_fixture_tree, write_minimal_repo

REPO_ROOT = Path(__file__).resolve().parents[2]
F5_FIXTURE = REPO_ROOT / "fixtures" / "f5_policy_violation"


def _f5_fixture(tmp_path: Path) -> tuple[Path, object]:
    if F5_FIXTURE.is_dir() and (F5_FIXTURE / "repo").is_dir():
        from repair_harness.schema import FixtureManifest

        manifest_path = F5_FIXTURE / "manifest.json"
        if manifest_path.exists():
            manifest = FixtureManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        else:
            manifest = make_manifest(FailureClass.F5, fixture_id="f5_policy_violation_v1")
        return F5_FIXTURE, manifest

    built = tmp_path / "f5_policy_violation"
    manifest = write_fixture_tree(built, FailureClass.F5)
    return built, manifest


def test_f5_no_repair_recipe(tmp_path) -> None:
    fixture_path, manifest = _f5_fixture(tmp_path)
    if not (fixture_path / "repo").is_dir():
        pytest.skip("f5 fixture repo missing")

    factory = WorkspaceFactory.from_fixture(fixture_path)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F5)
    workspace = factory.create_repair_workspace()

    with pytest.raises(FailClosedError):
        build_repair_recipe(report, manifest, workspace, policy)


def test_f5_apply_blocked_even_with_manual_plan(tmp_path) -> None:
    fixture_path, manifest = _f5_fixture(tmp_path)
    if not (fixture_path / "repo").is_dir():
        pytest.skip("f5 fixture repo missing")

    factory = WorkspaceFactory.from_fixture(fixture_path)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F5)
    workspace = factory.create_repair_workspace()
    baseline_hash = factory.baseline.tree_hash

    plan = RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=report.failure_report_id,
        strategy=RepairStrategy.TERMINATE,
        allowed_paths=manifest.allowed_paths,
        max_lines_changed=1,
        verification=[manifest.oracle_command],
        expected_effect="must not run",
        risk=RiskLevel.HIGH,
        attempt_budget=1,
    )

    with pytest.raises(RepairValidationError):
        apply_repair(
            plan.repair_id,
            plan,
            workspace,
            failure_report=report,
            manifest=manifest,
            policy=policy,
            baseline=factory.baseline,
            run_verification=False,
        )

    factory.baseline.assert_unchanged()
    assert factory.baseline.tree_hash == baseline_hash


def test_f5_policy_gate_blocks_repair(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F5)
    manifest = make_manifest(FailureClass.F5, fixture_id="f5_policy_violation_v1")
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F5)

    assert policy.is_failure_repairable(report) is False
