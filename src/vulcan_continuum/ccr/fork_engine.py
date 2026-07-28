"""CCR counterfactual fork engine (P3.2).

Executes a counterfactual over a sealed tape: replay the recorded run to get a
baseline oracle verdict, then replay again with one :class:`Intervention`
applied to get a counterfactual verdict, and report whether the outcome
flipped. All fork divergence is recorded through the RPL-004 fork primitives so
the counterfactual inherits a content-addressed base state and logs its
divergent input.

Context: src/vulcan_continuum/ccr/fork_engine.py — CCR fork engine.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.interventions import Intervention, plan_steps
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.recorder import run_step
from vulcan_continuum.ccr.replayer import replay_tape
from vulcan_continuum.ccr.snapshot import restore_workspace
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.replay.fork import (
    create_fork_record,
    fork_divergence_payload,
    record_fork_divergence,
)

_ORACLE_TIMEOUT_SEC = 120
_PATCH_MARKER = "patch"


class CounterfactualOutcome(BaseModel):
    """The result of one counterfactual fork over a sealed tape."""

    model_config = ConfigDict(frozen=True)

    intervention: Intervention
    baseline_oracle_passed: bool
    counterfactual_oracle_passed: bool
    outcome_flipped: bool
    fork_payload: dict


def run_oracle(fixture_root: Path, workspace: Path) -> bool:
    """Run a fixture oracle over *workspace* and return its verdict.

    The oracle is invoked as ``<python> oracle.py <workspace>`` and prints a
    single JSON object ``{"oracle_passed": bool}`` to stdout. A nonzero exit
    with unparseable stdout is a fail-closed :class:`CcrError`; a parseable
    verdict is returned as a plain ``bool``.
    """
    completed = subprocess.run(
        [sys.executable, str(fixture_root / "oracle.py"), str(workspace)],
        capture_output=True,
        text=True,
        timeout=_ORACLE_TIMEOUT_SEC,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=False,
    )

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise CcrError(
            f"oracle returned unparseable stdout (exit={completed.returncode}): "
            f"{completed.stdout!r}"
        ) from exc

    if not isinstance(payload, dict) or "oracle_passed" not in payload:
        raise CcrError(
            f"oracle stdout missing 'oracle_passed' key: {completed.stdout!r}"
        )
    return bool(payload["oracle_passed"])


def run_counterfactual(
    bundle_dir: Path,
    intervention: Intervention,
    work_dir: Path,
    *,
    fixture_root: Path,
) -> CounterfactualOutcome:
    """Replay a sealed tape, apply *intervention*, and judge both branches.

    The baseline branch replays the full tape unchanged; the counterfactual
    branch restores the same snapshot, applies the planned intervention (a
    file patch before the targeted step, or a replaced/dropped command), and
    re-runs every surviving step. Each branch is judged by the fixture oracle,
    and the fork's divergent input is recorded against a content-addressed base
    state inherited from the tape.
    """
    tape, store = load_tape_from_bundle(bundle_dir)

    baseline_dir = work_dir / "baseline"
    replay_tape(tape, store, baseline_dir)
    baseline_passed = run_oracle(fixture_root, baseline_dir / "ws")

    fork_ws = work_dir / "fork" / "ws"
    restore_workspace(store, tape.initial_snapshot_digest, fork_ws)

    plan = plan_steps(tape, intervention)
    for index, (command, marker) in enumerate(plan):
        if marker == _PATCH_MARKER:
            target = fork_ws / intervention.file_relpath
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(intervention.file_content, encoding="utf-8")
        run_step(command, fork_ws, store, index)

    counterfactual_passed = run_oracle(fixture_root, fork_ws)

    fork_record = create_fork_record(
        fork_run_id=f"fork-{tape.tape_digest()[:8]}-{intervention.target_step}",
        base_state={
            "snapshot_digest": tape.initial_snapshot_digest,
            "tree": tape.initial_tree_hash,
        },
        parent_run_id=f"ccr-{tape.tape_digest()[:12]}",
        parent_trial_id=f"ccr-{tape.fixture_id}",
    )
    record_fork_divergence(
        fork_record, divergent_input=intervention.model_dump(mode="json")
    )
    fork_payload = fork_divergence_payload(fork_record)

    return CounterfactualOutcome(
        intervention=intervention,
        baseline_oracle_passed=baseline_passed,
        counterfactual_oracle_passed=counterfactual_passed,
        outcome_flipped=baseline_passed != counterfactual_passed,
        fork_payload=fork_payload,
    )
