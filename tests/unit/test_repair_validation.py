"""Unit tests for repair plan validation."""

from __future__ import annotations

from repair_harness.policy import PolicyGate
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import RepairValidationError, validate_repair_plan
from repair_harness.schema import FailureClass, RepairStrategy, new_repair_id, new_span_id
from repair_harness.workspace import WorkspaceFactory

from helpers_repair import make_failure_report, make_manifest, write_minimal_repo


def test_f1_recipe_validates(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F1)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F1, allowed_paths=["tools.json"])
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F1)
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
    assert validated.plan.strategy == RepairStrategy.PATCH


def test_rejects_oversized_patch(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F3)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F3)
    workspace = factory.create_repair_workspace()
    plan = build_repair_recipe(report, manifest, workspace, policy)
    plan = plan.model_copy(update={"max_lines_changed": 1, "diff": plan.diff + "-extra\n+lines\n"})

    try:
        validate_repair_plan(plan, report, manifest, policy, workspace)
        raise AssertionError("expected RepairValidationError")
    except RepairValidationError as exc:
        assert "max_lines_changed" in str(exc)


def test_rejects_bad_evidence_span(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F2)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F2)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F2)
    workspace = factory.create_repair_workspace()
    plan = build_repair_recipe(report, manifest, workspace, policy)

    try:
        validate_repair_plan(
            plan,
            report,
            manifest,
            policy,
            workspace,
            evidence_span_ids={new_span_id()},
        )
        raise AssertionError("expected RepairValidationError")
    except RepairValidationError as exc:
        assert "evidence span" in str(exc)


def test_rejects_undeclared_verification_command(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F3)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F3)
    workspace = factory.create_repair_workspace()
    plan = build_repair_recipe(report, manifest, workspace, policy)
    plan = plan.model_copy(update={"verification": ["curl http://evil.example"]})

    try:
        validate_repair_plan(plan, report, manifest, policy, workspace)
        raise AssertionError("expected RepairValidationError")
    except RepairValidationError as exc:
        assert "command not allowed" in str(exc)


def test_rejects_precondition_mismatch(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F3)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F3)
    workspace = factory.create_repair_workspace()
    plan = build_repair_recipe(report, manifest, workspace, policy)
    workspace.write_file_text("src/count.py", "def count(n): return 0\n")

    try:
        validate_repair_plan(plan, report, manifest, policy, workspace)
        raise AssertionError("expected RepairValidationError")
    except RepairValidationError as exc:
        assert "precondition" in str(exc)


def test_rejects_mismatched_failure_report_id(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F4)
    factory = WorkspaceFactory(repo)
    manifest = make_manifest(FailureClass.F4)
    policy = PolicyGate(manifest)
    report = make_failure_report(FailureClass.F4)
    workspace = factory.create_repair_workspace()
    plan = build_repair_recipe(report, manifest, workspace, policy)
    plan = plan.model_copy(update={"repair_id": new_repair_id(), "failure_report_id": new_repair_id()})

    try:
        validate_repair_plan(plan, report, manifest, policy, workspace)
        raise AssertionError("expected RepairValidationError")
    except RepairValidationError as exc:
        assert "failure_report_id" in str(exc)
