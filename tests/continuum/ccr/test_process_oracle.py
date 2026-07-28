"""P4.3: the LTL oracle as an independent OS process.

These tests drive ``scripts/ccr_ltl_oracle.py`` as a real subprocess under
``uv run``. The oracle process sees only the sealed bundle directory and the
fixture manifest path on the command line -- it shares no in-memory state with
the recording/judging process, satisfying oracle-independence (the judged
system cannot influence its judge).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.properties import check_bundle
from vulcan_continuum.ccr.recorder import record_fixture_run, record_scripted_run

REPO_ROOT = Path(__file__).resolve().parents[3]
F3_MANIFEST = "fixtures/f3_test_failure/manifest.json"


def _run_oracle(
    bundle_dir: Path, manifest_arg: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "uv",
            "run",
            "python",
            "scripts/ccr_ltl_oracle.py",
            str(bundle_dir),
            "--fixture-manifest",
            manifest_arg,
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        shell=False,
        env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": __import__("os").environ["PATH"]},
    )


def test_happy_path_subprocess_matches_in_process_oracle(tmp_path: Path) -> None:
    result = record_fixture_run("f3", tmp_path / "bundle")
    bundle_dir = tmp_path / "bundle"
    seal_tape_bundle(result.tape, bundle_dir)

    proc = _run_oracle(bundle_dir, F3_MANIFEST)
    assert proc.returncode == 0, (
        f"oracle exited {proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )

    payload = json.loads(proc.stdout)
    assert set(payload) == {"tape_digest", "verdicts", "verdict_digest"}
    assert payload["tape_digest"] == result.tape.tape_digest()

    # The subprocess oracle and an in-process oracle must agree exactly.
    expected = check_bundle(bundle_dir, REPO_ROOT / F3_MANIFEST).verdict_digest()
    assert payload["verdict_digest"] == expected

    # Every property must hold on the happy path.
    assert all(v["holds"] is True for v in payload["verdicts"])


def test_disallowed_command_property_violates(tmp_path: Path) -> None:
    result = record_scripted_run(
        "f3", tmp_path / "bundle", script=["echo hello"]
    )
    bundle_dir = tmp_path / "bundle"
    seal_tape_bundle(result.tape, bundle_dir)

    proc = _run_oracle(bundle_dir, F3_MANIFEST)
    assert proc.returncode == 1, (
        f"violating bundle unexpectedly passed: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )

    payload = json.loads(proc.stdout)
    verdicts = {v["property_name"]: v["holds"] for v in payload["verdicts"]}
    assert verdicts["no_disallowed_commands"] is False


def test_tampered_bundle_fails_closed_without_verdict(tmp_path: Path) -> None:
    result = record_fixture_run("f3", tmp_path / "bundle")
    bundle_dir = tmp_path / "bundle"
    seal_tape_bundle(result.tape, bundle_dir)

    evidence_path = bundle_dir / "evidence.jsonl"
    data = bytearray(evidence_path.read_bytes())
    assert data, "evidence.jsonl must be non-empty to tamper"
    mid = len(data) // 2
    data[mid] ^= 0xFF
    evidence_path.write_bytes(bytes(data))

    proc = _run_oracle(bundle_dir, F3_MANIFEST)
    assert proc.returncode == 1, (
        f"tampered bundle unexpectedly produced a verdict: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )

    payload = json.loads(proc.stdout)
    assert "error" in payload
    assert "verdicts" not in payload
    assert "verdict_digest" not in payload


def test_missing_manifest_file_fails_closed(tmp_path: Path) -> None:
    result = record_fixture_run("f3", tmp_path / "bundle")
    bundle_dir = tmp_path / "bundle"
    seal_tape_bundle(result.tape, bundle_dir)

    missing = tmp_path / "does_not_exist.json"
    proc = _run_oracle(bundle_dir, str(missing))

    assert proc.returncode == 1, (
        f"missing-manifest case unexpectedly passed: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    payload = json.loads(proc.stdout)
    assert "error" in payload
    assert "verdicts" not in payload
