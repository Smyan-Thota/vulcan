"""Repair plan validation against schema, policy, and workspace preconditions."""

from __future__ import annotations

import re
from dataclasses import dataclass

from repair_harness.policy import FailClosedError, PolicyGate, PolicyViolation
from repair_harness.schema import (
    FailureReport,
    FixtureManifest,
    RepairPlan,
    RepairPrecondition,
    RepairStrategy,
)
from repair_harness.workspace import WorkspaceSecurityError, WorkspaceSnapshot, canonicalize_path


class RepairValidationError(Exception):
    """Raised when a repair plan fails validation."""


_DIFF_FILE_RE = re.compile(r"^\+\+\+ b/(?P<path>.+)$")
_DIFF_LINES_RE = re.compile(r"^@@")


@dataclass(frozen=True)
class ValidatedRepair:
    plan: RepairPlan
    failure_report: FailureReport


def _count_diff_lines_changed(diff: str) -> int:
    changed = 0
    for line in diff.splitlines():
        if line.startswith(("+++", "---", "@@", "diff ", "index ", "---")):
            continue
        if line.startswith("+") or line.startswith("-"):
            changed += 1
    return changed


def _extract_diff_paths(diff: str) -> set[str]:
    paths: set[str] = set()
    for line in diff.splitlines():
        match = _DIFF_FILE_RE.match(line)
        if match:
            paths.add(match.group("path"))
    return paths


def _validate_preconditions(
    preconditions: list[RepairPrecondition],
    workspace: WorkspaceSnapshot,
) -> None:
    for precondition in preconditions:
        if precondition.workspace_tree_hash is not None:
            current = workspace.tree_hash
            if current != precondition.workspace_tree_hash:
                msg = (
                    "workspace tree hash precondition mismatch: "
                    f"expected {precondition.workspace_tree_hash}, got {current}"
                )
                raise RepairValidationError(msg)
        if precondition.path is not None and precondition.sha256 is not None:
            try:
                canonicalize_path(workspace.root, precondition.path)
                actual = workspace.file_digest(precondition.path)
            except (WorkspaceSecurityError, FileNotFoundError) as exc:
                msg = f"precondition path invalid: {precondition.path!r}"
                raise RepairValidationError(msg) from exc
            if actual != precondition.sha256:
                msg = (
                    f"precondition sha256 mismatch for {precondition.path!r}: "
                    f"expected {precondition.sha256}, got {actual}"
                )
                raise RepairValidationError(msg)


def validate_repair_plan(
    plan: RepairPlan,
    failure_report: FailureReport,
    manifest: FixtureManifest,
    policy: PolicyGate,
    workspace: WorkspaceSnapshot,
    *,
    evidence_span_ids: set[str] | None = None,
) -> ValidatedRepair:
    """Validate *plan* against schema, policy, and workspace state."""
    if plan.failure_report_id != failure_report.failure_report_id:
        msg = (
            "repair plan failure_report_id does not match failure report: "
            f"{plan.failure_report_id} != {failure_report.failure_report_id}"
        )
        raise RepairValidationError(msg)

    try:
        policy.assert_failure_repairable(failure_report)
    except FailClosedError as exc:
        raise RepairValidationError(str(exc)) from exc

    if evidence_span_ids is not None:
        missing = set(failure_report.evidence_span_ids) - evidence_span_ids
        if missing:
            msg = f"evidence span ids not found in episode: {sorted(missing)}"
            raise RepairValidationError(msg)

    if failure_report.earliest_divergent_span_id not in failure_report.evidence_span_ids:
        msg = "earliest_divergent_span_id missing from evidence_span_ids"
        raise RepairValidationError(msg)

    _validate_preconditions(plan.preconditions, workspace)

    for path in plan.allowed_paths:
        try:
            canonicalize_path(workspace.root, path)
        except WorkspaceSecurityError as exc:
            raise RepairValidationError(str(exc)) from exc
        try:
            policy.check_path(path)
        except PolicyViolation as exc:
            raise RepairValidationError(str(exc)) from exc

    if plan.strategy == RepairStrategy.PATCH:
        if not plan.diff:
            msg = "patch strategy requires a diff"
            raise RepairValidationError(msg)
        diff_paths = _extract_diff_paths(plan.diff)
        if not diff_paths:
            msg = "patch diff contains no target paths"
            raise RepairValidationError(msg)
        extra = diff_paths - set(plan.allowed_paths)
        if extra:
            msg = f"diff targets paths outside allowed_paths: {sorted(extra)}"
            raise RepairValidationError(msg)
        lines_changed = _count_diff_lines_changed(plan.diff)
        if lines_changed > plan.max_lines_changed:
            msg = (
                f"patch exceeds max_lines_changed: {lines_changed} > {plan.max_lines_changed}"
            )
            raise RepairValidationError(msg)

    try:
        policy.check_commands(plan.verification)
    except PolicyViolation as exc:
        raise RepairValidationError(str(exc)) from exc

    if plan.attempt_budget > manifest.repair_budget:
        msg = (
            f"attempt_budget {plan.attempt_budget} exceeds fixture repair_budget "
            f"{manifest.repair_budget}"
        )
        raise RepairValidationError(msg)

    return ValidatedRepair(plan=plan, failure_report=failure_report)
