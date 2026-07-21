"""End-to-end tests: F1–F4 repair in isolation with graceful fixture skip."""

from __future__ import annotations

from pathlib import Path

import pytest

from repair_harness.policy import PolicyGate
from repair_harness.repair.apply import apply_repair
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import validate_repair_plan
from repair_harness.replay.counterfactual import replay_counterfactual
from repair_harness.schema import FailureClass
from repair_harness.workspace import WorkspaceFactory, compute_tree_hash

from helpers_repair import (
    make_failure_report,
    make_manifest,
    write_fixture_tree,
    write_minimal_repo,
)

FIXTURE_IDS = {
    FailureClass.F1: "f1_tool_contract",
    FailureClass.F2: "f2_state_drift",
    FailureClass.F3: "f3_test_failure",
    FailureClass.F4: "f4_no_progress",
}

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_ROOT = REPO_ROOT / "fixtures"


def _fixture_path(fixture_id: str) -> Path:
    return FIXTURES_ROOT / fixture_id


def _repo_ready_for_repair(fixture_path: Path, failure_class: FailureClass) -> bool:
    """True when the checked-in fixture repo matches repair recipe expectations."""
    repo = fixture_path / "repo"
    if not repo.is_dir():
        return False
    match failure_class:
        case FailureClass.F1:
            tools = repo / "tools.json"
            return tools.is_file() and "invalid_arg" in tools.read_text(encoding="utf-8")
        case FailureClass.F2:
            manifest = repo / "manifest.json"
            return manifest.is_file() and '"stale": true' in manifest.read_text(
                encoding="utf-8"
            ).replace(" ", "")
        case FailureClass.F3:
            count = repo / "src" / "count.py"
            return count.is_file() and "n - 1" in count.read_text(encoding="utf-8")
        case FailureClass.F4:
            return True
        case _:
            return False


def _load_or_build_fixture(failure_class: FailureClass, tmp_path: Path) -> tuple[Path, object]:
    fixture_id = FIXTURE_IDS[failure_class]
    fixture_path = _fixture_path(fixture_id)
    if fixture_path.is_dir() and _repo_ready_for_repair(fixture_path, failure_class):
        from repair_harness.schema import FixtureManifest

        manifest_path = fixture_path / "manifest.json"
        if manifest_path.exists():
            manifest = FixtureManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        else:
            manifest = make_manifest(failure_class, fixture_id=f"{fixture_id}_v1")
        return fixture_path, manifest

    built = tmp_path / fixture_id
    manifest = write_fixture_tree(built, failure_class)
    return built, manifest


@pytest.mark.parametrize("failure_class", [FailureClass.F1, FailureClass.F2, FailureClass.F3, FailureClass.F4])
def test_repair_validate_apply_counterfactual(tmp_path, failure_class: FailureClass) -> None:
    fixture_path, manifest = _load_or_build_fixture(failure_class, tmp_path)
    if not (fixture_path / "repo").is_dir():
        pytest.skip(f"fixture repo missing: {fixture_path}")

    factory = WorkspaceFactory.from_fixture(fixture_path)
    baseline_hash = factory.baseline.tree_hash
    policy = PolicyGate(manifest)
    report = make_failure_report(failure_class)
    workspace = factory.create_repair_workspace()

    plan = build_repair_recipe(report, manifest, workspace, policy)
    validated = validate_repair_plan(
        plan,
        report,
        manifest,
        policy,
        workspace,
        evidence_span_ids=set(report.evidence_span_ids),
    )

    result = replay_counterfactual(
        factory,
        validated,
        manifest,
        policy,
        stage="oracle",
        run_verification=False,
    )

    factory.baseline.assert_unchanged()
    assert factory.baseline.tree_hash == baseline_hash

    if failure_class in (FailureClass.F1, FailureClass.F3):
        assert result.repaired_tree_hash != result.baseline_tree_hash
    if failure_class == FailureClass.F4:
        assert result.apply_result is not None
        assert result.apply_result.terminated is True


def test_f3_patch_applies_in_fresh_workspace(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F3)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F3)
    workspace = factory.create_repair_workspace()
    before = compute_tree_hash(workspace.root)

    plan = build_repair_recipe(report, manifest, workspace, policy)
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
    after = compute_tree_hash(workspace.root)
    assert after != before
    factory.baseline.assert_unchanged()
