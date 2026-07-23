"""Formal-model toolchain probe and fail-closed package tests."""

from __future__ import annotations

import hashlib
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    ModelCheckRegistry,
    ModelCheckRunRecord,
    QualificationReadinessError,
    clear_formal_model_with_evidence,
    verify_formal_model_evidence_package,
)

_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "run_formal_model_probe.py"
_SPEC = importlib.util.spec_from_file_location("run_formal_model_probe", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
create_package = _MODULE.create_package


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_formal_probe_verifies_structure_without_claiming_a_check(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "formal")
    report = verify_formal_model_evidence_package(package)
    assert report["all_file_digests_verified"] is True
    assert report["toolchain_ready"] is False


def test_formal_probe_rejects_tampered_model(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "formal")
    model = package / "blockers" / "formal_model_not_model_checked" / "model" / "lifecycle_models.tla"
    model.write_text(model.read_text(encoding="utf-8") + "\n\\* tamper\n", encoding="utf-8")
    with pytest.raises(QualificationReadinessError, match="digest mismatch"):
        verify_formal_model_evidence_package(package)


def test_verified_probe_still_cannot_clear_formal_blocker(tmp_path: Path) -> None:
    package = create_package(Path(__file__).resolve().parents[2], tmp_path / "formal")
    blocker = package / "blockers" / "formal_model_not_model_checked"
    model = blocker / "model" / "lifecycle_models.tla"
    tool_probe = blocker / "tool_probe.json"
    counterexamples = blocker / "counterexample_bundle.json"
    registry = ModelCheckRegistry(
        _runs=[
            ModelCheckRunRecord(
                run_id="model-run-1",
                tool="tlc",
                model_artifact="lifecycle_models.tla",
                recorded_at=datetime.now(timezone.utc),
                tool_version="unknown",
                counterexample_linked=True,
            )
        ]
    )
    with pytest.raises(QualificationReadinessError, match="formal_toolchain_not_ready"):
        clear_formal_model_with_evidence(
            registry,
            evidence={
                "package_root": str(package),
                "tool_log_digest": _sha256(tool_probe),
                "model_checker_attested": True,
                "counterexample_bundle_digest": _sha256(counterexamples),
            },
        )
