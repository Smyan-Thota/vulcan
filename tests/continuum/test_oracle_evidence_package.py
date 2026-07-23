"""Digest verification tests for process-oracle evidence packages."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    OracleExecutionAttempt,
    OracleExecutionRegistry,
    QualificationReadinessError,
    clear_stub_oracle_with_evidence,
    verify_oracle_evidence_package,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _package(tmp_path: Path) -> Path:
    root = tmp_path / "package"
    blocker = root / "blockers" / "stub_oracle_only"
    blocker.mkdir(parents=True)
    files = {
        "boundary.json": b'{"boundary_attested":true}\n',
        "oracle_execution.log": b"executed\n",
        "verdict.json": b'{"execution_status":"executed","passed":true}\n',
        "README.md": b"Evidence only; not qualified.\n",
    }
    for name, payload in files.items():
        (blocker / name).write_bytes(payload)
    entries = [
        {
            "path": f"blockers/stub_oracle_only/{name}",
            "sha256": _sha256(blocker / name),
            "role": "test",
        }
        for name in sorted(files)
    ]
    manifest = {
        "schema": "vulcan.qualification_evidence.v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "repo_commit": "test",
        "qualified_claim": False,
        "blocker_id": "stub_oracle_only",
        "clear_api_evidence": {
            "independent_oracle_attested": True,
            "outside_boundary_digest": _sha256(blocker / "boundary.json"),
            "execution_log_digest": _sha256(blocker / "oracle_execution.log"),
            "verdict_digest": _sha256(blocker / "verdict.json"),
        },
        "files": entries,
    }
    (root / "MANIFEST.json").write_text(
        json.dumps(manifest, sort_keys=True), encoding="utf-8"
    )
    return root


def test_oracle_evidence_package_verifies_all_digests(tmp_path: Path) -> None:
    report = verify_oracle_evidence_package(_package(tmp_path))
    assert report["all_file_digests_verified"] is True
    assert report["qualified_claim"] is False
    assert report["file_count"] == 4


def test_oracle_evidence_package_rejects_tampering(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / "blockers" / "stub_oracle_only" / "oracle_execution.log").write_text(
        "tampered\n", encoding="utf-8"
    )
    with pytest.raises(QualificationReadinessError, match="digest mismatch"):
        verify_oracle_evidence_package(root)


def test_verified_package_still_does_not_clear_wave0_blocker(tmp_path: Path) -> None:
    root = _package(tmp_path)
    verdict_digest = _sha256(root / "blockers" / "stub_oracle_only" / "verdict.json")
    registry = OracleExecutionRegistry()
    registry.record(
        OracleExecutionAttempt(
            attempt_id="attempt-1",
            oracle_id="oracle.process.v1",
            recorded_at=datetime.now(timezone.utc),
            execution_status="executed",
            outside_worker_boundary=True,
            verdict_digest=verdict_digest,
        )
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear"):
        clear_stub_oracle_with_evidence(
            registry,
            evidence={
                "package_root": str(root),
                "independent_oracle_attested": True,
                "outside_boundary_digest": _sha256(
                    root / "blockers" / "stub_oracle_only" / "boundary.json"
                ),
                "execution_log_digest": _sha256(
                    root / "blockers" / "stub_oracle_only" / "oracle_execution.log"
                ),
            },
        )

