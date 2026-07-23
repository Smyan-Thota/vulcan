"""Sealed-challenge reproduction evidence tests."""

from __future__ import annotations

import hashlib
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    QualificationReadinessError,
    ReproductionAttempt,
    ReproductionRegistry,
    clear_independent_reproduction_with_evidence,
    verify_reproduction_evidence_package,
)

_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "run_reproduction_trial.py"
_SPEC = importlib.util.spec_from_file_location("run_reproduction_trial", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
create_package = _MODULE.create_package


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_reproduction_trial_verifies_sealed_fixture_and_tamper_probe(
    tmp_path: Path,
) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "reproduction")
    report = verify_reproduction_evidence_package(package)
    assert report["all_file_digests_verified"] is True
    assert report["reproduction_passed"] is True
    probe = package / "blockers" / "no_independent_reproduction" / "tamper_probe.json"
    assert '"tampered_challenge_rejected": true' in probe.read_text(encoding="utf-8")


def test_reproduction_package_rejects_tamper(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "reproduction")
    fixture = package / "blockers" / "no_independent_reproduction" / "challenge" / "fixture.json"
    fixture.write_text(fixture.read_text(encoding="utf-8").replace("7", "8", 1), encoding="utf-8")
    with pytest.raises(QualificationReadinessError, match="digest mismatch"):
        verify_reproduction_evidence_package(package)


def test_verified_reproduction_package_still_cannot_clear_wave0(
    tmp_path: Path,
) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "reproduction")
    blocker = package / "blockers" / "no_independent_reproduction"
    fixture = blocker / "challenge" / "fixture.json"
    policy = blocker / "access_policy.json"
    lab_report = blocker / "independent_lab_report.json"
    registry = ReproductionRegistry(
        _attempts=[
            ReproductionAttempt(
                attempt_id="attempt-1",
                challenge_id="sealed-sum-v1",
                recorded_at=datetime.now(timezone.utc),
                access_policy_id="policy-v1",
                sealed_fixture_digest=_sha256(fixture),
                independent_lab_id="lab-disconnected-fixture-v1",
                reproduction_passed=True,
            )
        ]
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear"):
        clear_independent_reproduction_with_evidence(
            registry,
            evidence={
                "package_root": str(package),
                "sealed_challenge_attested": True,
                "independent_lab_digest": _sha256(lab_report),
                "access_policy_digest": _sha256(policy),
            },
        )
