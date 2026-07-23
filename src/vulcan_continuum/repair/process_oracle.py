"""Subprocess-backed independent oracle boundary (RPR-005/RPR-008).

This is an execution primitive, not a sandbox. It requires the caller to
place the oracle outside the worker writable root and records that boundary
declaration. Strong isolation and host-level enforcement remain separate
qualification requirements.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from vulcan_continuum.repair.plan import RepairPlan
from vulcan_continuum.repair.verification import (
    IndependentOracleVerdict,
    OracleExecutionStatus,
)


class ProcessOracleError(ValueError):
    """Raised when the process-oracle boundary is invalid before execution."""


@dataclass(frozen=True)
class ProcessOracleExecution:
    """Recorded process execution metadata and artifact paths."""

    plan_id: str
    oracle_id: str
    return_code: int | None
    timed_out: bool
    boundary_attested: bool
    command_digest: str
    execution_log: Path
    verdict_file: Path
    verdict_digest: str
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "plan_id": self.plan_id,
            "oracle_id": self.oracle_id,
            "return_code": self.return_code,
            "timed_out": self.timed_out,
            "boundary_attested": self.boundary_attested,
            "command_digest": self.command_digest,
            "execution_log": str(self.execution_log),
            "verdict_file": str(self.verdict_file),
            "verdict_digest": self.verdict_digest,
            "notes": list(self.notes),
        }


@dataclass
class ProcessIndependentOracle:
    """Execute a declared oracle process with shell interpretation disabled.

    The oracle must print one JSON object to stdout with a boolean ``passed``
    field. The process is run with an explicit argv, isolated working
    directory, bounded timeout, and caller-supplied environment. No parent
    environment is inherited unless explicitly copied into ``environment``.
    """

    oracle_id: str
    command: tuple[str, ...]
    oracle_cwd: Path
    worker_writable_root: Path
    artifact_dir: Path
    timeout_seconds: float = 30.0
    environment: Mapping[str, str] = field(default_factory=dict)
    _last_execution: ProcessOracleExecution | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not self.oracle_id.strip():
            raise ProcessOracleError("oracle_id is required")
        if not self.command or any(not str(part).strip() for part in self.command):
            raise ProcessOracleError("command must be a non-empty argv")
        executable = Path(self.command[0])
        if not executable.is_absolute():
            raise ProcessOracleError(
                "oracle command executable must be absolute; PATH lookup is refused"
            )
        if self.timeout_seconds <= 0:
            raise ProcessOracleError("timeout_seconds must be positive")
        worker_root = self.worker_writable_root.resolve()
        oracle_cwd = self.oracle_cwd.resolve()
        artifact_dir = self.artifact_dir.resolve()
        if _is_within(oracle_cwd, worker_root):
            raise ProcessOracleError(
                "oracle_cwd must be outside worker_writable_root",
            )
        if _is_within(executable, worker_root):
            raise ProcessOracleError(
                "oracle executable must be outside worker_writable_root",
            )
        if _is_within(artifact_dir, worker_root):
            raise ProcessOracleError(
                "oracle artifact_dir must be outside worker_writable_root",
            )
        if not oracle_cwd.is_dir():
            raise ProcessOracleError(f"oracle_cwd does not exist: {oracle_cwd}")

    @property
    def last_execution(self) -> ProcessOracleExecution | None:
        return self._last_execution

    def verify_after_intervention(
        self,
        *,
        plan: RepairPlan,
        intervention_applied: bool,
    ) -> IndependentOracleVerdict:
        """Run the oracle and return an executed verdict or explicit failure."""
        if not intervention_applied:
            return IndependentOracleVerdict(
                plan_id=plan.plan_id,
                execution_status=OracleExecutionStatus.NOT_EXECUTED,
                passed=False,
                oracle_id=self.oracle_id,
                notes=("intervention not applied; process oracle refused",),
            )

        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        command_payload = {
            "argv": list(self.command),
            "cwd": str(self.oracle_cwd),
            "environment_keys": sorted(self.environment),
            "worker_writable_root": str(self.worker_writable_root.resolve()),
            "boundary_attested": True,
        }
        command_bytes = json.dumps(
            command_payload, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        command_digest = hashlib.sha256(command_bytes).hexdigest()
        (self.artifact_dir / "command.json").write_bytes(command_bytes + b"\n")

        stdout = ""
        stderr = ""
        return_code: int | None = None
        timed_out = False
        notes: list[str] = [
            "process executed outside declared worker writable root",
            "shell=False; executable and cwd are explicit",
            "boundary declaration is not a substitute for OS sandbox qualification",
        ]
        try:
            completed = subprocess.run(
                list(self.command),
                cwd=self.oracle_cwd,
                env=dict(self.environment),
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
                shell=False,
            )
            return_code = completed.returncode
            stdout = completed.stdout
            stderr = completed.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = _as_text(exc.stdout)
            stderr = _as_text(exc.stderr)
            notes.append("oracle process timed out")
        except OSError as exc:
            notes.append(f"oracle process failed to start: {type(exc).__name__}")

        log_text = (
            "[vulcan-process-oracle]\n"
            f"plan_id={plan.plan_id}\n"
            f"oracle_id={self.oracle_id}\n"
            f"return_code={return_code}\n"
            f"timed_out={timed_out}\n"
            "--- stdout ---\n"
            f"{stdout}\n"
            "--- stderr ---\n"
            f"{stderr}\n"
        )
        log_path = self.artifact_dir / "oracle_execution.log"
        log_path.write_text(log_text, encoding="utf-8")

        passed = False
        verdict_oracle_id = self.oracle_id
        try:
            raw = json.loads(stdout)
            if not isinstance(raw, dict) or not isinstance(raw.get("passed"), bool):
                raise ValueError("oracle stdout must be JSON object with boolean passed")
            passed = bool(raw["passed"])
            verdict_oracle_id = str(raw.get("oracle_id") or self.oracle_id).strip()
            if verdict_oracle_id != self.oracle_id:
                raise ValueError("oracle_id in verdict does not match configured oracle")
            if return_code != 0 or timed_out:
                passed = False
                notes.append("oracle returned a verdict but process completion was not successful")
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            notes.append(f"invalid oracle verdict: {exc}")

        verdict_payload = {
            "schema": "vulcan_continuum.process_oracle_verdict.v1",
            "plan_id": plan.plan_id,
            "oracle_id": self.oracle_id,
            "execution_status": OracleExecutionStatus.EXECUTED.value,
            "passed": passed,
            "return_code": return_code,
            "timed_out": timed_out,
            "command_digest": command_digest,
            "execution_log_sha256": _sha256_file(log_path),
            "boundary_attested": True,
            "notes": notes,
        }
        verdict_path = self.artifact_dir / "verdict.json"
        verdict_path.write_text(
            json.dumps(verdict_payload, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        verdict_digest = _sha256_file(verdict_path)
        execution = ProcessOracleExecution(
            plan_id=plan.plan_id,
            oracle_id=self.oracle_id,
            return_code=return_code,
            timed_out=timed_out,
            boundary_attested=True,
            command_digest=command_digest,
            execution_log=log_path,
            verdict_file=verdict_path,
            verdict_digest=verdict_digest,
            notes=tuple(notes),
        )
        self._last_execution = execution
        return IndependentOracleVerdict(
            plan_id=plan.plan_id,
            execution_status=OracleExecutionStatus.EXECUTED,
            passed=passed,
            oracle_id=self.oracle_id,
            notes=tuple(notes) + (f"verdict_digest={verdict_digest}",),
        )


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

