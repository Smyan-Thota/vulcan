"""Local chaos-drill evidence package tests."""

from __future__ import annotations

import hashlib
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    ChaosDrillRecord,
    ChaosDrillRegistry,
    QualificationReadinessError,
    clear_no_chaos_drills_with_evidence,
    verify_chaos_evidence_package,
)

_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "run_chaos_drill_trial.py"
_SPEC = importlib.util.spec_from_file_location("run_chaos_drill_trial", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
create_package = _MODULE.create_package


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_chaos_trial_verifies_objectives_and_tamper_probe(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "chaos")
    report = verify_chaos_evidence_package(package)
    assert report["all_file_digests_verified"] is True
    assert report["objectives_met"] is True


def test_chaos_package_rejects_tampered_results(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "chaos")
    results = package / "blockers" / "no_chaos_drills" / "drill_results.json"
    results.write_text(results.read_text(encoding="utf-8").replace('"unauthorized_effects": false', '"unauthorized_effects": true'), encoding="utf-8")
    with pytest.raises(QualificationReadinessError, match="digest mismatch"):
        verify_chaos_evidence_package(package)


def test_verified_chaos_package_still_cannot_clear_wave0(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "chaos")
    blocker = package / "blockers" / "no_chaos_drills"
    receipt_payload = __import__("json").loads((blocker / "policy_receipts.json").read_text(encoding="utf-8"))
    receipt_ids = [receipt["input_digest"] for receipt in receipt_payload["receipts"]]
    registry = ChaosDrillRegistry(
        _drills=[
            ChaosDrillRecord(
                drill_id="drill-1",
                scenario="local-chaos",
                recorded_at=datetime.now(timezone.utc),
                policy_receipt_ids=tuple(receipt_ids),
                objectives_met=True,
            )
        ]
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear"):
        clear_no_chaos_drills_with_evidence(
            registry,
            evidence={
                "package_root": str(package),
                "policy_receipt_ids": receipt_ids,
                "ops_acceptance_attested": True,
                "independent_verifier_digest": _sha256(blocker / "independent_verifier_report.json"),
            },
        )
