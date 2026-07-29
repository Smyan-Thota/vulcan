"""Tests for the CSR formal-evidence package writer (P12.2).

The wave-0 probe verifier (``verify_formal_model_evidence_package``) does not
accept the real-TLC package shape; the v1 clear policy (P18.1) verifies this
package. These tests therefore assert structural equality to the P4.4 reference
package plus a digest walk, not probe-verifier compatibility.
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

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT_PATH = _REPO_ROOT / "scripts" / "run_csr_formal_evidence.py"

_SPEC = importlib.util.spec_from_file_location("run_csr_formal_evidence", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

write_formal_evidence = _MODULE.write_formal_evidence
log_indicates_success = _MODULE.log_indicates_success

_SUCCESS_LOG = (
    "TLC2 Version 2.19 of 08 August 2024 (rev: 5a47802)\n"
    "Starting... (2026-07-29 10:00:00)\n"
    "Computing initial states...\n"
    "Finished computing initial states: 1 distinct state generated.\n"
    "Model checking completed. No error has been found.\n"
    "189 states generated, 189 distinct states found, 0 states left on queue.\n"
    "The depth of the complete state graph search is 7.\n"
    "Finished in 00s at (2026-07-29 10:00:00)\n"
).encode("utf-8")

_FAILURE_LOG = b"TLC2 Version 2.19\nError: invariant violated.\n"

_CREATED_AT = datetime(2026, 7, 28, 16, 5, 26, tzinfo=timezone.utc)


def _reference_manifest() -> dict:
    candidates = sorted((_REPO_ROOT / "artifacts" / "qualification-evidence").glob("*-ccr_formal_v1"))
    assert candidates, "reference ccr_formal_v1 package not found"
    ref_dir = candidates[0]
    return json.loads((ref_dir / "MANIFEST.json").read_text(encoding="utf-8"))


def _write_synthetic_package(out_root: Path, *, log_bytes: bytes = _SUCCESS_LOG, created_at: datetime = _CREATED_AT) -> Path:
    return write_formal_evidence(
        out_root,
        spec_path=_REPO_ROOT / "formal" / "csr_repair.tla",
        cfg_path=_REPO_ROOT / "formal" / "csr_repair.cfg",
        log_bytes=log_bytes,
        java_version_text='openjdk version "26.0.2"\n',
        jar_path=str(_REPO_ROOT / "formal" / "tools" / "tla2tools.jar"),
        created_at=created_at,
        java_path="/opt/homebrew/opt/openjdk/bin/java",
    )


def _digest_walk(package: Path) -> dict[str, str]:
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    actual: dict[str, str] = {}
    for entry in manifest["files"]:
        path = package / entry["path"]
        actual[entry["path"]] = hashlib.sha256(path.read_bytes()).hexdigest()
    return actual


def test_writer_happy_path_digest_walk_verifies(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    assert package.is_dir()
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    actual = _digest_walk(package)
    for entry in manifest["files"]:
        assert entry["sha256"] == actual[entry["path"]]
    gate = manifest["clear_api_evidence"]
    assert set(gate) == {"tool_log_digest", "model_checker_attested", "counterexample_bundle_digest"}
    assert gate["tool_log_digest"] == hashlib.sha256(_SUCCESS_LOG).hexdigest()
    assert gate["model_checker_attested"] is True
    assert gate["counterexample_bundle_digest"] == ""
    assert manifest["qualified_claim"] is False


def test_manifest_schema_and_blocker_id_exact(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "vulcan.qualification_evidence.v1"
    assert manifest["blocker_id"] == "formal_model_not_model_checked"


def test_log_without_success_marker_does_not_indicate_success() -> None:
    assert log_indicates_success(_SUCCESS_LOG) is True
    assert log_indicates_success(_FAILURE_LOG) is False
    assert log_indicates_success(b"some unrelated TLC output\n") is False


def test_file_roles_match_reference_vocabulary(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    ref = _reference_manifest()
    ref_roles = {entry["role"] for entry in ref["files"]}
    got_roles = {entry["role"] for entry in manifest["files"]}
    assert got_roles == ref_roles
    assert got_roles == {
        "package_readme",
        "tool_version_record",
        "model_checker_tool_log",
        "model_checked_spec",
        "model_checker_config",
    }


def test_readme_present_and_mentions_honest_limit(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    readme = (package / "README.md").read_text(encoding="utf-8")
    assert "Evidence alone does not clear the blocker" in readme
    assert "189 distinct states" in readme
    assert "depth of 7" in readme


def test_created_at_passthrough_is_deterministic(tmp_path: Path) -> None:
    a = _write_synthetic_package(tmp_path / "a")
    b = _write_synthetic_package(tmp_path / "b")
    assert a.name == b.name == "20260728T160526Z-csr_formal_v1"
    manifest_a = (a / "MANIFEST.json").read_bytes()
    manifest_b = (b / "MANIFEST.json").read_bytes()
    assert manifest_a == manifest_b


def test_manifest_structure_equals_reference_shape(tmp_path: Path) -> None:
    # wave-0 probe verifier does not accept real-TLC shape; v1 clear policy (P18.1) verifies this package.
    package = _write_synthetic_package(tmp_path)
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    ref = _reference_manifest()
    assert list(manifest.keys()) == list(ref.keys())
    assert set(manifest["clear_api_evidence"].keys()) == set(ref["clear_api_evidence"].keys())
    assert set(manifest["blocker_status"].keys()) == set(ref["blocker_status"].keys())
    assert manifest["blocker_status"]["formal_model_not_model_checked"] == "evidence_recorded"
    assert manifest["requirement_ids"] == ["FOR-001", "FOR-002", "FOR-006"]
    assert manifest["note"] == ref["note"]
    assert manifest["qualified_claim"] is False


def test_cli_preflight_bogus_java_exits_2(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT_PATH),
         "--out", str(tmp_path / "out"),
         "--java-path", "/nonexistent/bogus-java",
         "--jar-path", str(_REPO_ROOT / "formal" / "tools" / "tla2tools.jar")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    line = json.loads(proc.stdout.strip().splitlines()[-1])
    assert "error" in line
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_cli_preflight_bogus_jar_exits_2(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT_PATH),
         "--out", str(tmp_path / "out"),
         "--java-path", "/opt/homebrew/opt/openjdk/bin/java",
         "--jar-path", "/nonexistent/bogus.jar"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    line = json.loads(proc.stdout.strip().splitlines()[-1])
    assert "error" in line
