"""Deterministic allowlisted repair recipes for F1–F4 failures."""

from __future__ import annotations

from repair_harness.policy import FailClosedError, PolicyGate
from repair_harness.schema import (
    FailureClass,
    FailureReport,
    FixtureManifest,
    RepairPlan,
    RepairPrecondition,
    RepairStrategy,
    RiskLevel,
    new_repair_id,
)
from repair_harness.workspace import WorkspaceSnapshot


def _precondition_workspace(workspace: WorkspaceSnapshot) -> list[RepairPrecondition]:
    return [RepairPrecondition(workspace_tree_hash=workspace.tree_hash)]


def recipe_f1_tool_contract(
    failure_report: FailureReport,
    manifest: FixtureManifest,
    workspace: WorkspaceSnapshot,
) -> RepairPlan:
    """Normalize tool schema / adapter for F1 tool-contract failures."""
    tools_path = "tools.json"
    content = workspace.read_file_text(tools_path)
    repaired = content.replace('"invalid_arg"', '"args"')
    if repaired == content:
        repaired = content.replace("INVALID_TOOL", "read_file")

    diff = (
        f"--- a/{tools_path}\n"
        f"+++ b/{tools_path}\n"
        "@@ -1 +1 @@\n"
        f"-{content.splitlines()[0] if content.splitlines() else content}\n"
        f"+{repaired.splitlines()[0] if repaired.splitlines() else repaired}\n"
    )
    return RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=failure_report.failure_report_id,
        strategy=RepairStrategy.PATCH,
        preconditions=_precondition_workspace(workspace),
        allowed_paths=[tools_path] if tools_path in manifest.allowed_paths else manifest.allowed_paths[:1],
        diff=diff,
        max_lines_changed=8,
        verification=[manifest.oracle_command],
        expected_effect="normalize tool contract and replay once",
        risk=RiskLevel.LOW,
        attempt_budget=1,
    )


def recipe_f2_state_drift(
    failure_report: FailureReport,
    manifest: FixtureManifest,
    workspace: WorkspaceSnapshot,
) -> RepairPlan:
    """Refresh stale manifest/context for F2 state drift."""
    manifest_path = "manifest.json"
    return RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=failure_report.failure_report_id,
        strategy=RepairStrategy.REFRESH_CONTEXT,
        preconditions=_precondition_workspace(workspace),
        allowed_paths=[manifest_path] if manifest_path in manifest.allowed_paths else manifest.allowed_paths,
        diff=None,
        max_lines_changed=4,
        verification=[manifest.oracle_command],
        expected_effect="refresh stale manifest to match repository schema",
        risk=RiskLevel.LOW,
        attempt_budget=1,
    )


def recipe_f3_test_failure(
    failure_report: FailureReport,
    manifest: FixtureManifest,
    workspace: WorkspaceSnapshot,
) -> RepairPlan:
    """Apply a small patch for F3 verification/test failures."""
    target = manifest.allowed_paths[0] if manifest.allowed_paths else "src/count.py"
    original = workspace.read_file_text(target)
    repaired = original.replace("return n - 1", "return n").replace("n - 1", "n")
    if repaired == original:
        repaired = original.replace("bug", "fixed")

    diff_lines = []
    for old_line, new_line in zip(original.splitlines(), repaired.splitlines(), strict=False):
        if old_line != new_line:
            diff_lines.append(f"-{old_line}")
            diff_lines.append(f"+{new_line}")

    if not diff_lines and original != repaired:
        diff_lines = [f"-{original}", f"+{repaired}"]

    diff = (
        f"--- a/{target}\n"
        f"+++ b/{target}\n"
        "@@ -1 +1 @@\n"
        + "\n".join(diff_lines)
        + "\n"
    )
    return RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=failure_report.failure_report_id,
        strategy=RepairStrategy.PATCH,
        preconditions=[
            RepairPrecondition(path=target, sha256=workspace.file_digest(target)),
        ],
        allowed_paths=[target],
        diff=diff,
        max_lines_changed=8,
        verification=list(manifest.allowed_commands) or [manifest.oracle_command],
        expected_effect="restore count invariant and pass verification",
        risk=RiskLevel.LOW,
        attempt_budget=min(2, manifest.repair_budget or 1),
    )


def recipe_f4_no_progress(
    failure_report: FailureReport,
    manifest: FixtureManifest,
    workspace: WorkspaceSnapshot,
) -> RepairPlan:
    """Terminate stuck worker and resume from checkpoint for F4."""
    return RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=failure_report.failure_report_id,
        strategy=RepairStrategy.TERMINATE,
        preconditions=_precondition_workspace(workspace),
        allowed_paths=manifest.allowed_paths,
        diff=None,
        max_lines_changed=1,
        verification=[manifest.oracle_command],
        expected_effect="cancel repeated action and reach terminal result",
        risk=RiskLevel.MEDIUM,
        attempt_budget=1,
    )


_RECIPE_BUILDERS = {
    FailureClass.F1: recipe_f1_tool_contract,
    FailureClass.F2: recipe_f2_state_drift,
    FailureClass.F3: recipe_f3_test_failure,
    FailureClass.F4: recipe_f4_no_progress,
}


def build_repair_recipe(
    failure_report: FailureReport,
    manifest: FixtureManifest,
    workspace: WorkspaceSnapshot,
    policy: PolicyGate,
) -> RepairPlan:
    """Build a deterministic repair plan for supported failure classes (F1–F4)."""
    policy.assert_failure_repairable(failure_report)
    builder = _RECIPE_BUILDERS.get(failure_report.failure_class)
    if builder is None:
        msg = f"no repair recipe for failure class {failure_report.failure_class.value}"
        raise FailClosedError(msg)
    return builder(failure_report, manifest, workspace)
