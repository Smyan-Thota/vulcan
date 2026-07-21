"""Integration tests for exact, counterfactual, and semantic replay."""

from __future__ import annotations

from repair_harness.policy import PolicyGate
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import validate_repair_plan
from repair_harness.replay.counterfactual import replay_counterfactual
from repair_harness.replay.exact import RecordedResponse, replay_exact
from repair_harness.replay.semantic import SemanticReplayAvailability, SemanticReplayConfig, replay_semantic
from repair_harness.schema import FailureClass, ReplayFidelity
from repair_harness.workspace import WorkspaceFactory

from helpers_repair import make_failure_report, make_manifest, write_minimal_repo


def test_exact_replay_substitutes_recorded_responses() -> None:
    recorded = [
        RecordedResponse(
            stage="baseline",
            sequence_no=0,
            tool_name="read_file",
            arguments={"path": "src/count.py"},
            result={"content": "def count(n): return n\n"},
        ),
        RecordedResponse(
            stage="baseline",
            sequence_no=1,
            tool_name="write_file",
            arguments={"path": "src/count.py", "content": "fixed"},
            result={"ok": True},
        ),
    ]
    result = replay_exact(recorded, stage="baseline")
    assert result.fidelity == ReplayFidelity.EXACT
    assert result.substituted == 2
    assert result.responses[0]["content"].startswith("def count")


def test_counterfactual_replay_applies_repair_on_fresh_snapshot(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F3)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F3)
    workspace = factory.create_repair_workspace()
    plan = build_repair_recipe(report, manifest, workspace, policy)
    validated = validate_repair_plan(plan, report, manifest, policy, workspace)

    def stage_runner(ws, stage: str) -> dict:
        return {"stage": stage, "tree_hash": ws.tree_hash}

    result = replay_counterfactual(
        factory,
        validated,
        manifest,
        policy,
        stage="verify",
        stage_runner=stage_runner,
        run_verification=False,
    )
    assert result.fidelity == ReplayFidelity.SAME_CONTRACT
    assert result.baseline_tree_hash == factory.baseline.tree_hash
    assert result.repaired_tree_hash != result.baseline_tree_hash
    factory.baseline.assert_unchanged()


def test_semantic_replay_with_recorded_fixture() -> None:
    fixture_data = [{"tool": "read_file", "result": {"ok": True}}]
    result = replay_semantic(
        stage="baseline",
        config=SemanticReplayConfig(provider="fake", model="fake-0"),
        recorded_fixture=fixture_data,
    )
    assert result.availability == SemanticReplayAvailability.AVAILABLE
    assert result.fidelity == ReplayFidelity.SAME_CONTRACT


def test_semantic_replay_live_blocked_without_credentials() -> None:
    result = replay_semantic(
        stage="baseline",
        config=SemanticReplayConfig(provider="composer", model="composer-2.5"),
        live_credentials_present=False,
    )
    assert result.availability == SemanticReplayAvailability.BLOCKED_NO_CREDENTIALS
    assert result.fidelity == ReplayFidelity.NON_REPRODUCIBLE
