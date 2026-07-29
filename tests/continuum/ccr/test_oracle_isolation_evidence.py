"""Tests for the oracle-isolation evidence package writer (P11.4).

The wave-0 clear API (``verify_oracle_evidence_package``) is what verifies this
package, so the acceptance-shaped test calls that verifier directly on a
synthetic package produced with injected fake runners (no container runtime).
One live-gated test exercises the real CLI end-to-end when a runtime exists.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.ccr.sandbox import detect_runtime
from vulcan_continuum.qualification.oracle_clear import verify_oracle_evidence_package
from vulcan_continuum.qualification.readiness import QualificationReadinessError

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT_PATH = _REPO_ROOT / "scripts" / "run_sandboxed_oracle_evidence.py"

_SPEC = importlib.util.spec_from_file_location("run_sandboxed_oracle_evidence", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)

produce_oracle_isolation_evidence = _MODULE.produce_oracle_isolation_evidence
OracleRunRecord = _MODULE.OracleRunRecord
main = _MODULE.main

_CREATED_AT = datetime(2026, 7, 29, 17, 28, 15, tzinfo=timezone.utc)
_REPO_COMMIT = "abc1234"

_FAKE_ARGV = (
    "docker", "run", "--rm", "--network", "none",
    "--read-only", "--security-opt", "no-new-privileges",
    "--cap-drop", "ALL", "--cap-add", "DAC_OVERRIDE",
    "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
    "--workdir", "/workspace",
    "-e", "PYTHONDONTWRITEBYTECODE=1",
    "-e", "PYTHONPATH=src",
    "-v", "/host/ws:/workspace:rw",
    "-v", "/host/fixture:/fixture:ro",
    "vulcan-ccr-oracle:1",
    "python", "/fixture/oracle.py", "/workspace",
)
_FAKE_MOUNTS = (("/host/ws", "/workspace", "rw"), ("/host/fixture", "/fixture", "ro"))


def _fake_oracle_runner(fixture_root: Path, workspace: Path) -> OracleRunRecord:
    return OracleRunRecord(
        kind="oracle",
        argv=_FAKE_ARGV,
        mount_table=_FAKE_MOUNTS,
        exit_code=1,
        stdout='{"oracle_passed": false}',
        stderr="",
        runtime="docker",
        passed=False,
        isolation="container",
    )


def _fake_holdout_runner(fixture_root: Path, workspace: Path) -> OracleRunRecord:
    return OracleRunRecord(
        kind="holdout",
        argv=_FAKE_ARGV,
        mount_table=_FAKE_MOUNTS,
        exit_code=1,
        stdout="1 failed",
        stderr="",
        runtime="docker",
        passed=False,
        isolation="container",
        hidden_tests_digest="deadbeef" * 8,
    )


def _produce(out_root: Path, *, created_at: datetime = _CREATED_AT) -> Path:
    return produce_oracle_isolation_evidence(
        out_root,
        created_at=created_at,
        oracle_runner=_fake_oracle_runner,
        holdout_runner=_fake_holdout_runner,
        workspace_root=out_root / "wsroot",
        runtime_name="docker",
        runtime_version="26.0.2",
        image_id="sha256:abc",
        repo_commit=_REPO_COMMIT,
    )


def test_synthetic_run_passes_verifier(tmp_path: Path) -> None:
    package = _produce(tmp_path / "out")
    report = verify_oracle_evidence_package(package)
    assert report["all_file_digests_verified"] is True
    assert report["qualified_claim"] is False
    assert report["blocker_id"] == "stub_oracle_only"
    assert report["file_count"] == 4


def test_suffix_contract_filenames(tmp_path: Path) -> None:
    package = _produce(tmp_path / "out")
    assert (package / "blockers" / "stub_oracle_only" / "boundary.json").is_file()
    assert (
        package / "blockers" / "stub_oracle_only" / "oracle_artifacts" / "oracle_execution.log"
    ).is_file()
    assert (
        package / "blockers" / "stub_oracle_only" / "oracle_artifacts" / "verdict.json"
    ).is_file()
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    paths = {entry["path"] for entry in manifest["files"]}
    assert any(p.endswith("boundary.json") for p in paths)
    assert any(p.endswith("oracle_execution.log") for p in paths)
    assert any(p.endswith("verdict.json") for p in paths)
    gate = manifest["clear_api_evidence"]
    assert gate["outside_boundary_digest"] == hashlib.sha256(
        (package / "blockers" / "stub_oracle_only" / "boundary.json").read_bytes()
    ).hexdigest()
    assert gate["execution_log_digest"] == hashlib.sha256(
        (package / "blockers" / "stub_oracle_only" / "oracle_artifacts" / "oracle_execution.log").read_bytes()
    ).hexdigest()
    assert gate["verdict_digest"] == hashlib.sha256(
        (package / "blockers" / "stub_oracle_only" / "oracle_artifacts" / "verdict.json").read_bytes()
    ).hexdigest()


def test_manifest_schema_blocker_claim_exact(tmp_path: Path) -> None:
    package = _produce(tmp_path / "out")
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "vulcan.qualification_evidence.v1"
    assert manifest["blocker_id"] == "stub_oracle_only"
    assert manifest["qualified_claim"] is False
    assert manifest["requirement_ids"] == ["RPR-005", "RPR-008"]
    assert manifest["clear_api_evidence"]["independent_oracle_attested"] is True
    assert manifest["blocker_status"]["stub_oracle_only"] == "evidence_recorded"
    assert manifest["repo_commit"] == _REPO_COMMIT


def test_preflight_runtime_none_exits_2(tmp_path: Path) -> None:
    rc = main(
        ["--out", str(tmp_path / "out"), "--created-at", "2026-07-29T17:28:15Z"],
        runtime_probe=lambda: None,
    )
    assert rc == 2


def test_digest_tamper_in_verdict_raises(tmp_path: Path) -> None:
    package = _produce(tmp_path / "out")
    verdict_path = package / "blockers" / "stub_oracle_only" / "oracle_artifacts" / "verdict.json"
    data = bytearray(verdict_path.read_bytes())
    data[0] ^= 1
    verdict_path.write_bytes(bytes(data))
    with pytest.raises(QualificationReadinessError):
        verify_oracle_evidence_package(package)


def test_missing_independent_oracle_attested_raises(tmp_path: Path) -> None:
    package = _produce(tmp_path / "out")
    manifest_path = package / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    del manifest["clear_api_evidence"]["independent_oracle_attested"]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(QualificationReadinessError):
        verify_oracle_evidence_package(package)


def test_created_at_determinism(tmp_path: Path) -> None:
    a = _produce(tmp_path / "a")
    b = _produce(tmp_path / "b")
    assert a.name == b.name == "20260729T172815Z-oracle_isolation_v1"
    assert (a / "MANIFEST.json").read_bytes() == (b / "MANIFEST.json").read_bytes()
    assert (a / "blockers" / "stub_oracle_only" / "boundary.json").read_bytes() == (
        b / "blockers" / "stub_oracle_only" / "boundary.json").read_bytes()


@pytest.mark.skipif(detect_runtime() is None, reason="container runtime absent")
def test_live_end_to_end_cli_verifies(tmp_path: Path) -> None:
    out = tmp_path / "out"
    proc = subprocess.run(
        [
            sys.executable, str(_SCRIPT_PATH),
            "--out", str(out),
            "--created-at", "2026-07-29T17:28:15Z",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"script failed:\nstdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(proc.stdout)
    assert report["all_file_digests_verified"] is True
    package = out / "20260729T172815Z-oracle_isolation_v1"
    assert package.is_dir()
    live_report = verify_oracle_evidence_package(package)
    assert live_report["all_file_digests_verified"] is True

