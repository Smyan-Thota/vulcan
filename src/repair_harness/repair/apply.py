"""Apply validated repair plans in fresh isolated workspaces only."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass

from repair_harness.repair.validator import RepairValidationError, ValidatedRepair, validate_repair_plan
from repair_harness.schema import (
    FailureReport,
    FixtureManifest,
    RepairPlan,
    RepairStrategy,
)
from repair_harness.policy import PolicyGate
from repair_harness.workspace import WorkspaceMutationError, WorkspaceSnapshot, canonicalize_path


class RepairApplyError(Exception):
    """Raised when repair application fails."""


@dataclass(frozen=True)
class ApplyResult:
    repair_id: str
    workspace: WorkspaceSnapshot
    strategy: RepairStrategy
    lines_changed: int = 0
    verification_exit_codes: tuple[int, ...] = ()
    terminated: bool = False


_HUNK_RE = re.compile(r"^@@ -(?P<old_start>\d+)(?:,\d+)? \+(?P<new_start>\d+)(?:,\d+)? @@")


def _apply_unified_diff(workspace: WorkspaceSnapshot, diff: str, allowed_paths: set[str]) -> int:
    lines_changed = 0
    current_path: str | None = None
    file_lines: list[str] | None = None
    i = 0
    diff_lines = diff.splitlines()

    while i < len(diff_lines):
        line = diff_lines[i]
        if line.startswith("+++ b/"):
            if current_path is not None and file_lines is not None:
                path = canonicalize_path(workspace.root, current_path)
                path.write_text("\n".join(file_lines) + ("\n" if file_lines else ""), encoding="utf-8")
            current_path = line.removeprefix("+++ b/")
            if current_path not in allowed_paths:
                msg = f"diff path not allowed: {current_path}"
                raise RepairApplyError(msg)
            file_lines = workspace.read_file_text(current_path).splitlines()
            i += 1
            continue

        if line.startswith("@@") and file_lines is not None:
            match = _HUNK_RE.match(line)
            if not match:
                msg = f"invalid hunk header: {line}"
                raise RepairApplyError(msg)
            old_start = int(match.group("old_start")) - 1
            i += 1
            while i < len(diff_lines):
                hline = diff_lines[i]
                if hline.startswith("@@") or hline.startswith("+++ b/"):
                    break
                if hline.startswith("---") or hline.startswith("diff ") or hline.startswith("index "):
                    i += 1
                    continue
                if hline.startswith(" "):
                    old_start += 1
                    i += 1
                    continue
                if hline.startswith("-"):
                    if old_start >= len(file_lines):
                        msg = "diff removes beyond end of file"
                        raise RepairApplyError(msg)
                    file_lines.pop(old_start)
                    lines_changed += 1
                    i += 1
                    continue
                if hline.startswith("+"):
                    file_lines.insert(old_start, hline[1:])
                    old_start += 1
                    lines_changed += 1
                    i += 1
                    continue
                i += 1
            continue
        i += 1

    if current_path is not None and file_lines is not None:
        path = canonicalize_path(workspace.root, current_path)
        path.write_text("\n".join(file_lines) + ("\n" if file_lines else ""), encoding="utf-8")

    workspace.refresh_hash()
    return lines_changed


def _apply_refresh_context(workspace: WorkspaceSnapshot, allowed_paths: list[str]) -> int:
    manifest_path = "manifest.json"
    if manifest_path not in allowed_paths:
        return 0
    target = canonicalize_path(workspace.root, manifest_path)
    if not target.exists():
        return 0
    data = json.loads(target.read_text(encoding="utf-8"))
    data["stale"] = False
    data["schema_version"] = data.get("schema_version", "1.0")
    target.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    workspace.refresh_hash()
    return 1


def _run_verification(
    workspace: WorkspaceSnapshot,
    commands: list[str],
    policy: PolicyGate,
) -> tuple[int, ...]:
    exit_codes: list[int] = []
    for command in commands:
        policy.check_command(command)
        completed = subprocess.run(
            command,
            shell=True,
            cwd=workspace.root,
            capture_output=True,
            text=True,
            check=False,
        )
        exit_codes.append(completed.returncode)
    return tuple(exit_codes)


def apply_repair(
    repair_id: str,
    plan: RepairPlan,
    workspace: WorkspaceSnapshot,
    *,
    failure_report: FailureReport,
    manifest: FixtureManifest,
    policy: PolicyGate,
    baseline: WorkspaceSnapshot | None = None,
    evidence_span_ids: set[str] | None = None,
    run_verification: bool = True,
) -> ApplyResult:
    """Apply a validated repair in *workspace*; never mutates *baseline*."""
    if baseline is not None:
        baseline.assert_unchanged()

    if plan.repair_id != repair_id:
        msg = f"repair_id mismatch: expected {repair_id}, plan has {plan.repair_id}"
        raise RepairApplyError(msg)

    validated = validate_repair_plan(
        plan,
        failure_report,
        manifest,
        policy,
        workspace,
        evidence_span_ids=evidence_span_ids,
    )

    if baseline is not None:
        baseline.assert_unchanged()

    lines_changed = 0
    terminated = False

    match validated.plan.strategy:
        case RepairStrategy.PATCH:
            if not validated.plan.diff:
                msg = "patch strategy requires diff"
                raise RepairApplyError(msg)
            lines_changed = _apply_unified_diff(
                workspace,
                validated.plan.diff,
                set(validated.plan.allowed_paths),
            )
        case RepairStrategy.REFRESH_CONTEXT:
            lines_changed = _apply_refresh_context(workspace, validated.plan.allowed_paths)
        case RepairStrategy.RESUME_CHECKPOINT:
            checkpoint = workspace.root / ".checkpoint"
            if checkpoint.exists():
                for item in checkpoint.iterdir():
                    dest = workspace.root / item.name
                    if item.is_dir():
                        if dest.exists():
                            shutil.rmtree(dest)
                        shutil.copytree(item, dest)
                    else:
                        dest.write_bytes(item.read_bytes())
            workspace.refresh_hash()
        case RepairStrategy.TERMINATE:
            terminated = True
        case _ as unreachable:
            msg = f"unsupported repair strategy: {unreachable!r}"
            raise RepairApplyError(msg)

    verification_codes: tuple[int, ...] = ()
    if run_verification and validated.plan.verification:
        verification_codes = _run_verification(workspace, validated.plan.verification, policy)

    if baseline is not None:
        baseline.assert_unchanged()

    return ApplyResult(
        repair_id=repair_id,
        workspace=workspace,
        strategy=validated.plan.strategy,
        lines_changed=lines_changed,
        verification_exit_codes=verification_codes,
        terminated=terminated,
    )


def apply_validated_repair(
    validated: ValidatedRepair,
    workspace: WorkspaceSnapshot,
    manifest: FixtureManifest,
    policy: PolicyGate,
    *,
    baseline: WorkspaceSnapshot | None = None,
    run_verification: bool = True,
) -> ApplyResult:
    """Convenience wrapper for pre-validated repairs."""
    return apply_repair(
        validated.plan.repair_id,
        validated.plan,
        workspace,
        failure_report=validated.failure_report,
        manifest=manifest,
        policy=policy,
        baseline=baseline,
        run_verification=run_verification,
    )
