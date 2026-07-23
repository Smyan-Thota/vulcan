"""Executable subprocess oracle boundary tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from vulcan_continuum.repair import (
    ProcessIndependentOracle,
    ProcessOracleError,
    RepairPlan,
    RiskTier,
)
from vulcan_continuum.repair.verification import OracleExecutionStatus


def _plan() -> RepairPlan:
    return RepairPlan(
        plan_id="plan-process-oracle",
        operator_id="continuum.repair.observe_only.v0",
        risk_tier=RiskTier.OBSERVE,
        proposer_actor="detector",
        proposer_role="detector",
    )


def test_process_oracle_executes_outside_worker_and_records_digests(tmp_path: Path) -> None:
    oracle_cwd = tmp_path / "oracle"
    oracle_cwd.mkdir()
    worker_root = tmp_path / "worker"
    worker_root.mkdir()
    artifact_dir = tmp_path / "evidence"
    command = (
        sys.executable,
        "-c",
        "import json; print(json.dumps({'oracle_id': 'oracle.process.v1', 'passed': True}))",
    )
    oracle = ProcessIndependentOracle(
        oracle_id="oracle.process.v1",
        command=command,
        oracle_cwd=oracle_cwd,
        worker_writable_root=worker_root,
        artifact_dir=artifact_dir,
        environment={},
    )

    verdict = oracle.verify_after_intervention(plan=_plan(), intervention_applied=True)

    assert verdict.execution_status is OracleExecutionStatus.EXECUTED
    assert verdict.passed is True
    assert oracle.last_execution is not None
    assert oracle.last_execution.boundary_attested is True
    assert oracle.last_execution.verdict_digest
    payload = json.loads((artifact_dir / "verdict.json").read_text(encoding="utf-8"))
    assert payload["execution_status"] == "executed"
    assert payload["passed"] is True


def test_process_oracle_rejects_worker_boundary_overlap(tmp_path: Path) -> None:
    worker_root = tmp_path / "worker"
    worker_root.mkdir()
    with pytest.raises(ProcessOracleError, match="outside worker_writable_root"):
        ProcessIndependentOracle(
            oracle_id="oracle.process.v1",
            command=(sys.executable, "-c", "print('{}')"),
            oracle_cwd=worker_root / "oracle",
            worker_writable_root=worker_root,
            artifact_dir=tmp_path / "evidence",
        )


def test_process_oracle_executes_but_refuses_invalid_verdict(tmp_path: Path) -> None:
    oracle_cwd = tmp_path / "oracle"
    oracle_cwd.mkdir()
    oracle = ProcessIndependentOracle(
        oracle_id="oracle.process.v1",
        command=(sys.executable, "-c", "print('not-json')"),
        oracle_cwd=oracle_cwd,
        worker_writable_root=tmp_path / "worker",
        artifact_dir=tmp_path / "evidence",
        environment={},
    )

    verdict = oracle.verify_after_intervention(plan=_plan(), intervention_applied=True)

    assert verdict.execution_status is OracleExecutionStatus.EXECUTED
    assert verdict.passed is False
    assert any("invalid oracle verdict" in note for note in verdict.notes)

