#!/usr/bin/env python3
"""Produce the ``stub_oracle_only`` evidence package from a REAL container-mode
oracle run, then verify it with ``verify_oracle_evidence_package``.

The package shape mirrors the reference stub-oracle package
``20260723T080239Z-process_oracle_v1`` and the csr_formal reference for top-level
manifest key order. The wave-0 clear API (``verify_oracle_evidence_package``) is
what verifies this package; the script exits 0 only if
``all_file_digests_verified`` is true.

Context: scripts/run_sandboxed_oracle_evidence.py -- P11.4 oracle-isolation evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from vulcan_continuum.ccr.fork_engine import run_oracle_detailed
from vulcan_continuum.ccr.holdout import run_holdout_oracle
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle, seal_tape_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, record_fixture_run
from vulcan_continuum.ccr.sandbox import (
    SandboxResult,
    SandboxSpec,
    detect_runtime,
    run_sandboxed,
)
from vulcan_continuum.ccr.snapshot import restore_workspace
from vulcan_continuum.qualification.oracle_clear import verify_oracle_evidence_package

BLOCKER_ID = "stub_oracle_only"
BLOCKER_DIR_NAME = "stub_oracle_only"
SCHEMA = "vulcan.qualification_evidence.v1"
PACKAGE_SUFFIX = "oracle_isolation_v1"
ORACLE_IMAGE = "vulcan-ccr-oracle:1"
NOTE = "Evidence package only. Does not clear readiness blockers by itself."
REQUIREMENT_IDS = ["RPR-005", "RPR-008"]
REFERENCE_PACKAGE_DIR = "20260723T080239Z-process_oracle_v1"

# The five hardening tokens enforced by run_sandboxed (P11.3) and cited in the
# boundary description. Each is asserted to appear in the captured argv.
HARDENING_TOKENS = [
    "read_only_rootfs",
    "no_new_privileges",
    "cap_drop_all",
    "cap_add_dac_override",
    "tmpfs_tmp_bounded",
]

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"


@dataclass(frozen=True)
class OracleRunRecord:
    """One captured oracle/holdout run: the SandboxResult plus the parsed verdict."""

    kind: str
    argv: tuple[str, ...]
    mount_table: tuple[tuple[str, str, str], ...]
    exit_code: int
    stdout: str
    stderr: str
    runtime: str
    passed: bool
    isolation: str
    hidden_tests_digest: str = ""


@dataclass
class _SandboxCapture:
    result: SandboxResult | None = None
    spec: SandboxSpec | None = None


def _install_capture(module: Any) -> tuple[Callable[..., SandboxResult], _SandboxCapture]:
    """Wrap ``module.run_sandboxed`` so the caller can observe the SandboxResult/spec."""
    original = module.run_sandboxed
    capture = _SandboxCapture()

    def wrapper(spec: SandboxSpec, *, runtime: str | None = None) -> SandboxResult:
        res = original(spec, runtime=runtime)
        capture.result = res
        capture.spec = spec
        return res

    module.run_sandboxed = wrapper
    return original, capture


def _mount_table_from_argv(argv: tuple[str, ...]) -> tuple[tuple[str, str, str], ...]:
    """Parse ``-v src:dst[:mode]`` entries out of a hardened argv into a mount table."""
    mounts: list[tuple[str, str, str]] = []
    for i, token in enumerate(argv):
        if token == "-v" and i + 1 < len(argv):
            spec = argv[i + 1]
            parts = spec.split(":")
            if len(parts) == 2:
                src, dst = parts
                mounts.append((src, dst, "rw"))
            elif len(parts) >= 3:
                src, dst, mode = parts[0], parts[1], parts[2]
                mounts.append((src, dst, mode))
    return tuple(mounts)


def _assert_hardening(argv: tuple[str, ...]) -> None:
    """Fail closed if the hardened argv does not carry every hardening token."""
    expected = {
        "read_only_rootfs": ("--read-only",),
        "no_new_privileges": ("no-new-privileges",),
        "cap_drop_all": ("--cap-drop", "ALL"),
        "cap_add_dac_override": ("--cap-add", "DAC_OVERRIDE"),
        "tmpfs_tmp_bounded": ("--tmpfs",),
    }
    for label, needles in expected.items():
        for needle in needles:
            if needle not in argv:
                raise RuntimeError(
                    f"hardened argv missing {label} token {needle!r}: {list(argv)}"
                )


def real_oracle_runner(fixture_root: Path, workspace: Path) -> OracleRunRecord:
    """Run the real F3 oracle in container mode, capturing the SandboxResult.

    ``run_oracle_detailed`` does not return the SandboxResult, so a capture shim
    is installed around ``fork_engine.run_sandboxed`` for the call only.
    Container mode is forced by monkeypatching ``_isolation_mode`` for the call
    only; ``os.environ`` of this process is never mutated.
    """
    import vulcan_continuum.ccr.fork_engine as fe

    original_sandbox, capture = _install_capture(fe)
    original_iso = fe._isolation_mode
    fe._isolation_mode = lambda: "container"
    try:
        run = run_oracle_detailed(fixture_root, workspace)
    finally:
        fe.run_sandboxed = original_sandbox
        fe._isolation_mode = original_iso
    if capture.result is None or capture.spec is None:
        raise RuntimeError("oracle did not invoke run_sandboxed (not container mode?)")
    _assert_hardening(capture.result.argv)
    return OracleRunRecord(
        kind="oracle",
        argv=capture.result.argv,
        mount_table=_mount_table_from_argv(capture.result.argv),
        exit_code=capture.result.exit_code,
        stdout=capture.result.stdout,
        stderr=capture.result.stderr,
        runtime=capture.result.runtime,
        passed=run.passed,
        isolation=run.isolation,
    )


def real_holdout_runner(fixture_root: Path, workspace: Path) -> OracleRunRecord:
    """Run the real hidden holdout oracle in container mode, capturing the SandboxResult."""
    import vulcan_continuum.ccr.holdout as ho

    original_sandbox, capture = _install_capture(ho)
    original_iso = ho._isolation_mode
    ho._isolation_mode = lambda: "container"
    try:
        verdict = run_holdout_oracle(fixture_root, workspace)
    finally:
        ho.run_sandboxed = original_sandbox
        ho._isolation_mode = original_iso
    if capture.result is None or capture.spec is None:
        raise RuntimeError("holdout did not invoke run_sandboxed (not container mode?)")
    _assert_hardening(capture.result.argv)
    return OracleRunRecord(
        kind="holdout",
        argv=capture.result.argv,
        mount_table=_mount_table_from_argv(capture.result.argv),
        exit_code=capture.result.exit_code,
        stdout=capture.result.stdout,
        stderr=capture.result.stderr,
        runtime=capture.result.runtime,
        passed=verdict.passed,
        isolation=verdict.isolation,
        hidden_tests_digest=verdict.hidden_tests_digest,
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _repo_commit_for(out_root: Path) -> str:
    candidate = Path(out_root).resolve()
    for parent in [candidate, *candidate.parents]:
        if (parent / ".git").exists():
            result = subprocess.run(
                ["git", "-C", str(parent), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
                shell=False,
            )
            if result.returncode == 0:
                return result.stdout.strip()
    return "unknown"


def _runtime_version(runtime: str) -> str:
    """``<runtime> version --format json`` if available, else ``<runtime> --version``."""
    try:
        result = subprocess.run(
            [runtime, "version", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=10.0,
            check=False,
            shell=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            try:
                payload = json.loads(result.stdout)
                return str(
                    payload.get("Version") or payload.get("version") or result.stdout.strip()
                )
            except json.JSONDecodeError:
                return result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    result = subprocess.run(
        [runtime, "--version"],
        capture_output=True,
        text=True,
        timeout=10.0,
        check=False,
        shell=False,
    )
    return (result.stdout or result.stderr).strip() or "unknown"


def _image_id(runtime: str) -> str:
    result = subprocess.run(
        [runtime, "image", "inspect", ORACLE_IMAGE, "--format", "{{.Id}}"],
        capture_output=True,
        text=True,
        timeout=10.0,
        check=False,
        shell=False,
    )
    return result.stdout.strip() or "unknown"


def _prepare_f3_workspace(workspace_root: Path) -> Path:
    """Prepare an F3 buggy workspace the way ``test_fork_engine.py`` does.

    Records a sealed tape of the F3 fixture run, loads it, and restores the
    initial snapshot into a fresh repo-local workspace dir (colima-mountable).
    Returns the restored workspace path.
    """
    workspace_root.mkdir(parents=True, exist_ok=True)
    bundle_dir = workspace_root / "bundle"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir, ignore_errors=True)
    result = record_fixture_run("f3", bundle_dir)
    seal_tape_bundle(result.tape, bundle_dir)
    tape, store = load_tape_from_bundle(bundle_dir)
    ws = workspace_root / "ws"
    if ws.exists():
        shutil.rmtree(ws, ignore_errors=True)
    ws.mkdir(parents=True)
    restore_workspace(store, tape.initial_snapshot_digest, ws)
    return ws


def _write_execution_log(
    path: Path,
    oracle: OracleRunRecord,
    holdout: OracleRunRecord,
) -> None:
    lines: list[str] = ["[oracle-isolation-evidence] container-mode transcript", ""]
    for record in (oracle, holdout):
        lines.append(f"=== {record.kind} run ===")
        lines.append(f"runtime: {record.runtime}")
        lines.append(f"isolation: {record.isolation}")
        lines.append(f"argv: {list(record.argv)}")
        lines.append(f"exit_code: {record.exit_code}")
        lines.append(f"verdict_passed: {record.passed}")
        if record.hidden_tests_digest:
            lines.append(f"hidden_tests_digest: {record.hidden_tests_digest}")
        lines.append("--- stdout ---")
        lines.append(record.stdout)
        lines.append("--- stderr ---")
        lines.append(record.stderr)
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_boundary(
    path: Path,
    *,
    runtime: str,
    runtime_version: str,
    argv: tuple[str, ...],
    mount_table: tuple[tuple[str, str, str], ...],
    image_id: str,
) -> None:
    boundary = {
        "schema": "vulcan.oracle_isolation_boundary.v1",
        "isolation": "container",
        "runtime": runtime,
        "runtime_version": runtime_version,
        "image": ORACLE_IMAGE,
        "image_id": image_id,
        "network": "none",
        "hardened_argv": list(argv),
        "mount_table": [
            {"source": src, "destination": dst, "mode": mode}
            for src, dst, mode in mount_table
        ],
        "hardening_tokens": list(HARDENING_TOKENS),
    }
    path.write_text(json.dumps(boundary, indent=2) + "\n", encoding="utf-8")


def _write_verdict(
    path: Path,
    *,
    oracle: OracleRunRecord,
    holdout: OracleRunRecord,
    fixture_id: str,
    timestamp: str,
) -> None:
    verdict = {
        "schema": "vulcan.oracle_isolation_verdict.v1",
        "fixture_id": fixture_id,
        "timestamp": timestamp,
        "oracles": [
            {
                "kind": oracle.kind,
                "passed": oracle.passed,
                "isolation": oracle.isolation,
                "exit_code": oracle.exit_code,
            },
            {
                "kind": holdout.kind,
                "passed": holdout.passed,
                "isolation": holdout.isolation,
                "exit_code": holdout.exit_code,
                "hidden_tests_digest": holdout.hidden_tests_digest,
            },
        ],
    }
    path.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")


def _write_readme(path: Path, *, runtime: str, image_id: str) -> None:
    path.write_text(
        "# Oracle isolation evidence (container mode)\n\n"
        "This package records a real container-mode run of the F3 fixture oracle "
        "and hidden holdout oracle through the CCR sandbox chokepoint "
        "(``run_sandboxed`` in ``src/vulcan_continuum/ccr/sandbox.py``). The runs "
        f"used the ``{ORACLE_IMAGE}`` image (id ``{image_id}``) under the "
        f"``{runtime}`` runtime with ``--network none``, a read-only rootfs, "
        "``--cap-drop ALL`` plus ``--cap-add DAC_OVERRIDE``, "
        "``--security-opt no-new-privileges``, and a bounded ``/tmp`` tmpfs.\n\n"
        "This package does **not** clear ``stub_oracle_only``: the wave-0 clear API "
        "remains fail-closed. ``verify_oracle_evidence_package`` verifies the "
        "package's integrity without changing readiness state.\n",
        encoding="utf-8",
    )


def produce_oracle_isolation_evidence(
    out_root: Path,
    *,
    created_at: datetime,
    oracle_runner: Callable[[Path, Path], OracleRunRecord],
    holdout_runner: Callable[[Path, Path], OracleRunRecord],
    workspace_root: Path,
    runtime_name: str,
    runtime_version: str,
    image_id: str,
    repo_commit: str,
    fixture_root: Path = _F3_ROOT,
) -> Path:
    """Run both oracles (injected) and write the evidence package. Return its path.

    All Docker-dependent inputs (runners, runtime name/version, image id) are
    injected so unit tests drive this with fakes and no container runtime.
    """
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    package = out_root / f"{stamp}-{PACKAGE_SUFFIX}"
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")
    package.mkdir(parents=True)

    blocker_root = package / "blockers" / BLOCKER_DIR_NAME
    artifact_root = blocker_root / "oracle_artifacts"
    blocker_root.mkdir(parents=True)

    ws = _prepare_f3_workspace(workspace_root)
    fixture_id = "f3_test_failure_v1"

    oracle = oracle_runner(fixture_root, ws)
    holdout = holdout_runner(fixture_root, ws)
    if oracle.isolation != "container" or holdout.isolation != "container":
        raise RuntimeError(
            "oracle runs did not execute in container mode "
            f"(oracle={oracle.isolation}, holdout={holdout.isolation})"
        )

    timestamp = created_at.isoformat().replace("+00:00", "Z")

    boundary_path = blocker_root / "boundary.json"
    _write_boundary(
        boundary_path,
        runtime=runtime_name,
        runtime_version=runtime_version,
        argv=oracle.argv,
        mount_table=oracle.mount_table,
        image_id=image_id,
    )

    execution_log_path = artifact_root / "oracle_execution.log"
    artifact_root.mkdir(parents=True, exist_ok=True)
    _write_execution_log(execution_log_path, oracle, holdout)

    verdict_path = artifact_root / "verdict.json"
    _write_verdict(
        verdict_path,
        oracle=oracle,
        holdout=holdout,
        fixture_id=fixture_id,
        timestamp=timestamp,
    )

    readme_path = package / "README.md"
    _write_readme(readme_path, runtime=runtime_name, image_id=image_id)

    boundary_rel = f"blockers/{BLOCKER_DIR_NAME}/boundary.json"
    log_rel = f"blockers/{BLOCKER_DIR_NAME}/oracle_artifacts/oracle_execution.log"
    verdict_rel = f"blockers/{BLOCKER_DIR_NAME}/oracle_artifacts/verdict.json"

    files = [
        {"path": "README.md", "sha256": sha256_file(readme_path), "role": "package_readme"},
        {
            "path": boundary_rel,
            "sha256": sha256_file(boundary_path),
            "role": "oracle_boundary",
        },
        {
            "path": log_rel,
            "sha256": sha256_file(execution_log_path),
            "role": "oracle_execution_log",
        },
        {
            "path": verdict_rel,
            "sha256": sha256_file(verdict_path),
            "role": "oracle_verdict",
        },
    ]

    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": timestamp,
        "repo_commit": repo_commit,
        "qualified_claim": False,
        "note": NOTE,
        "blocker_id": BLOCKER_ID,
        "requirement_ids": list(REQUIREMENT_IDS),
        "clear_api_evidence": {
            "independent_oracle_attested": True,
            "outside_boundary_digest": sha256_file(boundary_path),
            "execution_log_digest": sha256_file(execution_log_path),
            "verdict_digest": sha256_file(verdict_path),
        },
        "files": files,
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
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return package


def _parse_created_at(value: str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc).replace(microsecond=0)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        raise ValueError("--created-at must include a timezone (use a trailing 'Z')")
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def _emit_error(message: str) -> None:
    print(json.dumps({"error": message}))


def main(
    argv: list[str] | None = None,
    *,
    runtime_probe: Callable[[], str | None] | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/qualification-evidence"),
        help="Output root directory (default: artifacts/qualification-evidence).",
    )
    parser.add_argument(
        "--created-at",
        default=None,
        help="Deterministic created_at timestamp, e.g. 2026-07-29T17:28:15Z.",
    )
    args = parser.parse_args(argv)

    probe = runtime_probe if runtime_probe is not None else detect_runtime
    runtime = probe()
    if runtime is None:
        _emit_error("no container runtime available (docker/podman)")
        return 2

    repo_root = Path(__file__).resolve().parents[1]
    workspace_root = repo_root / ".ccr-basetemp" / "oracle_isolation_evidence"
    if workspace_root.exists():
        shutil.rmtree(workspace_root, ignore_errors=True)
    workspace_root.mkdir(parents=True)

    created_at = _parse_created_at(args.created_at)
    package = produce_oracle_isolation_evidence(
        args.out,
        created_at=created_at,
        oracle_runner=real_oracle_runner,
        holdout_runner=real_holdout_runner,
        workspace_root=workspace_root,
        runtime_name=runtime,
        runtime_version=_runtime_version(runtime),
        image_id=_image_id(runtime),
        repo_commit=_repo_commit_for(args.out),
    )

    report = verify_oracle_evidence_package(package)
    print(json.dumps(report, indent=2))
    return 0 if report.get("all_file_digests_verified") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())

