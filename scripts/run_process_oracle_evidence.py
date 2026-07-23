#!/usr/bin/env python3
"""Create an honest subprocess-oracle evidence package.

This exercises the real process-oracle boundary in a disposable local fixture.
It is evidence infrastructure, not a qualification clear and not a substitute
for microVM/container isolation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from vulcan_continuum.repair import ProcessIndependentOracle, RepairPlan, RiskTier


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_commit(root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def create_package(root: Path, output: Path | None = None) -> Path:
    created_at = datetime.now(timezone.utc).replace(microsecond=0)
    short_id = "process_oracle_v1"
    package = output or (
        root
        / "artifacts"
        / "qualification-evidence"
        / f"{created_at.strftime('%Y%m%dT%H%M%SZ')}-{short_id}"
    )
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")

    blocker_root = package / "blockers" / "stub_oracle_only"
    worker_root = blocker_root / "worker_workspace"
    oracle_root = blocker_root / "oracle_workspace"
    artifact_root = blocker_root / "oracle_artifacts"
    for path in (worker_root, oracle_root, artifact_root):
        path.mkdir(parents=True, exist_ok=True)

    target = worker_root / "state.json"
    expected = oracle_root / "expected.json"
    state = {"repair_state": "verified", "counter": 4}
    target.write_text(json.dumps(state, sort_keys=True) + "\n", encoding="utf-8")
    expected.write_text(json.dumps(state, sort_keys=True) + "\n", encoding="utf-8")

    oracle_script = oracle_root / "independent_oracle.py"
    oracle_script.write_text(
        """import json
import pathlib
import sys

target = pathlib.Path(sys.argv[1])
expected = pathlib.Path(sys.argv[2])
passed = target.read_bytes() == expected.read_bytes()
print(json.dumps({"oracle_id": "process.oracle.v1", "passed": passed}))
raise SystemExit(0 if passed else 1)
""",
        encoding="utf-8",
    )

    plan = RepairPlan(
        plan_id="plan-process-oracle-evidence-v1",
        operator_id="continuum.repair.observe_only.v0",
        risk_tier=RiskTier.OBSERVE,
        proposer_actor="evidence-harness",
        proposer_role="evidence_harness",
    )
    oracle = ProcessIndependentOracle(
        oracle_id="process.oracle.v1",
        command=(
            sys.executable,
            str(oracle_script),
            str(target),
            str(expected),
        ),
        oracle_cwd=oracle_root,
        worker_writable_root=worker_root,
        artifact_dir=artifact_root,
        environment={},
    )
    verdict = oracle.verify_after_intervention(plan=plan, intervention_applied=True)
    execution = oracle.last_execution
    if execution is None:
        raise RuntimeError("process oracle returned without execution metadata")
    if not verdict.passed:
        raise RuntimeError(f"process oracle did not pass: {verdict.notes}")

    boundary = {
        "schema": "vulcan.process_oracle_boundary.v1",
        "worker_writable_root": str(worker_root),
        "oracle_cwd": str(oracle_root),
        "oracle_executable": sys.executable,
        "oracle_script": str(oracle_script),
        "shell": False,
        "environment_keys": [],
        "boundary_attested": True,
        "limitation": "process-level separation only; OS sandbox qualification remains outstanding",
    }
    boundary_path = blocker_root / "boundary.json"
    boundary_path.write_text(
        json.dumps(boundary, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )

    readme = blocker_root / "README.md"
    readme.write_text(
        """# Independent process-oracle evidence

This package records a real subprocess oracle execution against a disposable
worker state. The oracle used explicit argv, `shell=False`, a separate working
directory, no inherited environment, and a bounded timeout.

This package does **not** clear `stub_oracle_only`: process separation is not
microVM/container isolation, the worker boundary is not independently enforced
by an OS sandbox here, and the Wave-0 clear API remains fail-closed.
""",
        encoding="utf-8",
    )

    files = sorted(
        path
        for path in package.rglob("*")
        if path.is_file() and path.name != "MANIFEST.json"
    )
    manifest_files = []
    for path in files:
        rel = path.relative_to(package).as_posix()
        manifest_files.append({"path": rel, "sha256": sha256_file(path), "role": _role(rel)})

    manifest = {
        "schema": "vulcan.qualification_evidence.v1",
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": repo_commit(root),
        "qualified_claim": False,
        "note": "Evidence package only. Does not clear readiness blockers by itself.",
        "blocker_id": "stub_oracle_only",
        "requirement_ids": ["RPR-005", "RPR-008"],
        "clear_api_evidence": {
            "independent_oracle_attested": True,
            "outside_boundary_digest": sha256_file(boundary_path),
            "execution_log_digest": sha256_file(execution.execution_log),
            "verdict_digest": execution.verdict_digest,
        },
        "files": manifest_files,
        "blocker_status": {
            "live_provider_keys_absent": "not_started",
            "stub_oracle_only": "evidence_recorded",
            "no_chaos_drills": "not_started",
            "formal_model_not_model_checked": "not_started",
            "no_independent_reproduction": "not_started",
            "evidence_completeness_ungated": "not_started",
        },
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return package


def _role(relative_path: str) -> str:
    if relative_path.endswith("boundary.json"):
        return "isolation_description"
    if relative_path.endswith("oracle_execution.log"):
        return "oracle_execution_log"
    if relative_path.endswith("verdict.json"):
        return "independent_oracle_verdict"
    if relative_path.endswith("command.json"):
        return "structured_command_record"
    if relative_path.endswith("independent_oracle.py"):
        return "oracle_command_outside_worker_boundary"
    if relative_path.endswith("state.json"):
        return "worker_state_input"
    if relative_path.endswith("expected.json"):
        return "oracle_expected_state"
    if relative_path.endswith("README.md"):
        return "reproduction_instructions"
    return "evidence_artifact"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    package = create_package(root, args.output)
    print(package)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
