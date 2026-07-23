"""Digest-verified evidence-completeness package tests."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    EvidenceGateAttempt,
    EvidenceGateRegistry,
    QualificationReadinessError,
    clear_evidence_completeness_with_evidence,
    verify_evidence_completeness_package,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_package(root: Path) -> Path:
    package = root / "evidence-package"
    blocker = package / "blockers" / "evidence_completeness_ungated"
    (blocker / "bundle").mkdir(parents=True)
    (blocker / "bundle" / "manifest.json").write_text(
        '{"manifest_digest":"' + "a" * 64 + '"}\n', encoding="utf-8"
    )
    (blocker / "disconnected_verifier_report.json").write_text(
        '{"verified":true}\n', encoding="utf-8"
    )
    (blocker / "tamper_probe.json").write_text(
        '{"tampered_bundle_rejected":true}\n', encoding="utf-8"
    )
    (blocker / "README.md").write_text("qualified_claim=false\n", encoding="utf-8")

    files = []
    for path in sorted(p for p in package.rglob("*") if p.is_file()):
        relative = path.relative_to(package).as_posix()
        files.append({"path": relative, "sha256": _sha256(path), "role": "fixture"})
    outer = {
        "schema": "vulcan.qualification_evidence.v1",
        "blocker_id": "evidence_completeness_ungated",
        "qualified_claim": False,
        "clear_api_evidence": {
            "release_evidence_attested": True,
            "disconnected_verifier_attested": True,
            "tamper_rejection_attested": True,
            "sealed_bundle_digest": _sha256(blocker / "bundle" / "manifest.json"),
            "disconnected_verifier_digest": _sha256(blocker / "disconnected_verifier_report.json"),
            "tamper_probe_digest": _sha256(blocker / "tamper_probe.json"),
        },
        "completeness": {"score": 1.0, "required_count": 1, "satisfied_count": 1},
        "files": files,
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(outer, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return package


def test_evidence_package_verifies_all_digests(tmp_path: Path) -> None:
    package = _make_package(tmp_path)
    report = verify_evidence_completeness_package(package)
    assert report["all_file_digests_verified"] is True
    assert report["completeness_score"] == 1.0


def test_evidence_package_rejects_tampered_file(tmp_path: Path) -> None:
    package = _make_package(tmp_path)
    target = package / "blockers" / "evidence_completeness_ungated" / "tamper_probe.json"
    target.write_text('{"tampered_bundle_rejected":false}\n', encoding="utf-8")
    with pytest.raises(QualificationReadinessError, match="digest mismatch"):
        verify_evidence_completeness_package(package)


def test_verified_evidence_package_still_cannot_clear_wave0(
    tmp_path: Path,
) -> None:
    package = _make_package(tmp_path)
    blocker = package / "blockers" / "evidence_completeness_ungated"
    sealed = blocker / "bundle" / "manifest.json"
    verifier = blocker / "disconnected_verifier_report.json"
    registry = EvidenceGateRegistry(
        _attempts=[
            EvidenceGateAttempt(
                attempt_id="attempt-1",
                suite_id="evidence-bundle-v1",
                recorded_at=datetime.now(timezone.utc),
                sealed_bundle_digest=_sha256(sealed),
                disconnected_verifier_digest=_sha256(verifier),
                release_gate_passed=True,
            )
        ]
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear"):
        clear_evidence_completeness_with_evidence(
            registry,
            evidence={
                "package_root": str(package),
                "release_evidence_attested": True,
                "sealed_bundle_digest": _sha256(sealed),
                "disconnected_verifier_digest": _sha256(verifier),
            },
        )
