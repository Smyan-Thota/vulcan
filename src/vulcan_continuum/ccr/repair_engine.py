"""CSR repair engine: four acceptance gates over one proposal (P7.4).

The heart of Certified Self-Repair. ``attempt_repair`` takes a sealed failed
bundle, a causal attribution record, and a repair proposal, then runs ALL
FOUR acceptance gates — footprint, counterfactual, visible oracle, holdout
oracle — in that fixed order, never short-circuited and never reordered, and
returns a content-addressed :class:`RepairOutcome` carrying every verdict. A
repair is accepted iff all four gates pass.

Iron rules honored here: ``validate_proposal`` (P7.1) is called first and its
:class:`CcrError` propagates — an invalid proposal is not even an outcome —
and the hidden holdout oracle is only ever run, never exposed to a proposer.

Multi-patch counterfactual extension: an ``Intervention`` carries exactly ONE
file, but a proposal may carry up to three patches. Single-patch proposals go
through :func:`fork_engine.run_counterfactual` directly; multi-patch
proposals use a small local re-implementation of its restore/plan/execute
loop (:func:`_run_multi_patch_counterfactual`) that writes ALL patch files
before the target step. ``fork_engine`` itself is left untouched per the
P7.4 lease.

Context: src/vulcan_continuum/ccr/repair_engine.py — CSR repair engine.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.ccr.attribution import CausalAttributionRecord
from vulcan_continuum.ccr.fork_engine import run_counterfactual, run_oracle
from vulcan_continuum.ccr.holdout import run_holdout_oracle
from vulcan_continuum.ccr.interventions import Intervention, plan_steps
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.recorder import run_step
from vulcan_continuum.ccr.repair_types import (
    RepairPatch,
    RepairProposal,
    validate_proposal,
)
from vulcan_continuum.ccr.replayer import replay_tape
from vulcan_continuum.ccr.snapshot import (
    ccr_tree_hash,
    clean_workspace,
    restore_workspace,
)
from vulcan_continuum.ccr.state import step_footprint
from vulcan_continuum.ccr.tape import WorldTape
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore

CSR_RECORD_SCHEMA = "vulcan_continuum.ccr.repair_record.v1"

GateName = Literal["footprint", "counterfactual", "visible_oracle", "holdout_oracle"]
_GATE_ORDER: tuple[GateName, ...] = (
    "footprint",
    "counterfactual",
    "visible_oracle",
    "holdout_oracle",
)

_ABSTAINED_DETAIL = "attribution abstained"
_BINDING_NOTE = "evaluated against the recorded run despite proposal binding failure"
_PATCH_MARKER = "patch"


class GateResult(BaseModel):
    """One acceptance gate's verdict, with a short evidence note."""

    model_config = ConfigDict(frozen=True)

    gate: GateName
    passed: bool
    detail: str = ""


class RepairOutcome(BaseModel):
    """The accept/reject verdict for one repair proposal, with every gate's evidence."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = CSR_RECORD_SCHEMA
    tape_digest: str
    attribution_digest: str
    proposal: RepairProposal
    gates: tuple[GateResult, ...]
    accepted: bool
    repaired_tree_hash: str | None = None

    def outcome_digest(self) -> str:
        """Canonical SHA-256 over this outcome's JSON serialization."""
        return content_digest(self.model_dump(mode="json"))


def _apply_patches(workspace: Path, patches: tuple[RepairPatch, ...]) -> None:
    """Write every patch's ``new_content`` into *workspace*, creating parents."""
    for patch in patches:
        target = workspace / patch.file_relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(patch.new_content, encoding="utf-8")


def _run_multi_patch_counterfactual(
    tape: WorldTape,
    store: ContinuumArtifactStore,
    patches: tuple[RepairPatch, ...],
    target_step: int,
    work_dir: Path,
    fixture_root: Path,
) -> bool:
    """Multi-patch extension of :func:`fork_engine.run_counterfactual`'s fork branch.

    Mirrors the fork loop shape — restore the initial snapshot, plan with the
    first patch as the shaping intervention, write ALL patch files at the
    patch marker, re-run every step, judge with the fixture oracle. The
    baseline replay and fork-record bookkeeping are not reproduced here: the
    gate only consumes the counterfactual oracle verdict.
    """
    first = patches[0]
    intervention = Intervention(
        target_step=target_step,
        kind="patch_file_before_step",
        file_relpath=first.file_relpath,
        file_content=first.new_content,
    )
    fork_ws = work_dir / "fork" / "ws"
    restore_workspace(store, tape.initial_snapshot_digest, fork_ws)

    plan = plan_steps(tape, intervention)
    for index, (command, marker) in enumerate(plan):
        if marker == _PATCH_MARKER:
            _apply_patches(fork_ws, patches)
        run_step(command, fork_ws, store, index)

    return run_oracle(fixture_root, fork_ws)


def _counterfactual_verdict(
    bundle_dir: Path,
    tape: WorldTape,
    store: ContinuumArtifactStore,
    proposal: RepairProposal,
    blamed_step: int,
    work_dir: Path,
    fixture_root: Path,
) -> tuple[bool, str]:
    """Run the counterfactual gate: "had the fix landed right after the faulty
    step, the run would have passed." Returns the verdict plus an evidence note."""
    patches = proposal.patches
    if blamed_step < len(tape.steps) - 1:
        target_step = blamed_step + 1
        if len(patches) == 1:
            patch = patches[0]
            intervention = Intervention(
                target_step=target_step,
                kind="patch_file_before_step",
                file_relpath=patch.file_relpath,
                file_content=patch.new_content,
            )
            outcome = run_counterfactual(
                bundle_dir,
                intervention,
                work_dir / "counterfactual",
                fixture_root=fixture_root,
            )
            passed = outcome.counterfactual_oracle_passed
        else:
            passed = _run_multi_patch_counterfactual(
                tape,
                store,
                patches,
                target_step,
                work_dir / "counterfactual",
                fixture_root,
            )
        verdict = "passed" if passed else "failed"
        return passed, (
            f"counterfactual oracle {verdict} with the fix landing before "
            f"step {target_step}"
        )

    # Degenerate case: the blamed step is the tape's last, so no later step
    # exists to patch before — repair the fully replayed final workspace.
    replay_tape(tape, store, work_dir / "counterfactual")
    final_ws = work_dir / "counterfactual" / "ws"
    _apply_patches(final_ws, patches)
    passed = run_oracle(fixture_root, final_ws)
    verdict = "passed" if passed else "failed"
    return passed, (
        f"degenerate counterfactual (blamed step {blamed_step} is last): "
        f"oracle {verdict} on the repaired final workspace"
    )


def attempt_repair(
    bundle_dir: Path,
    proposal: RepairProposal,
    attribution: CausalAttributionRecord,
    work_dir: Path,
    *,
    fixture_root: Path,
) -> RepairOutcome:
    """Run all four CSR acceptance gates over *proposal* and return the outcome.

    *work_dir* is scratch space for replays and must not collide with other
    runs. Gates are evaluated in the fixed order footprint, counterfactual,
    visible_oracle, holdout_oracle; all four verdicts are recorded even when
    an earlier gate fails, and ``accepted`` is True iff every gate passed.
    ``repaired_tree_hash`` is the cache-safe tree hash of the repaired final
    workspace, computed only when accepted.

    Raises :class:`CcrError` (via ``validate_proposal``) when the proposal is
    structurally invalid — it never becomes an outcome. An abstaining
    attribution (``blamed_step is None``) is data, not an exception: every
    gate fails with detail "attribution abstained" and no gate is evaluated.
    When the abstaining record is bound to a different tape, the detail is
    extended with "; attribution record not bound to this tape".
    """
    manifest = json.loads(
        (fixture_root / "manifest.json").read_text(encoding="utf-8")
    )
    validate_proposal(proposal, manifest)

    tape, store = load_tape_from_bundle(bundle_dir)
    tape_digest = tape.tape_digest()
    attribution_digest = attribution.record_digest()

    if attribution.blamed_step is None:
        abstained_detail = _ABSTAINED_DETAIL
        if attribution.tape_digest != tape_digest:
            abstained_detail = (
                f"{_ABSTAINED_DETAIL}; attribution record not bound to this tape"
            )
        gates = tuple(
            GateResult(gate=name, passed=False, detail=abstained_detail)
            for name in _GATE_ORDER
        )
        return RepairOutcome(
            tape_digest=tape_digest,
            attribution_digest=attribution_digest,
            proposal=proposal,
            gates=gates,
            accepted=False,
            repaired_tree_hash=None,
        )

    blamed_step = attribution.blamed_step

    # Gate 1 — footprint (structural, no execution): the patched paths must
    # stay inside the blamed step's footprint, and both the proposal and the
    # attribution record must be bound to this tape and this blame.
    footprint = step_footprint(tape, store, work_dir / "footprint", step=blamed_step)
    footprint_paths = {delta.file_relpath for delta in footprint}
    patch_paths = {patch.file_relpath for patch in proposal.patches}
    failures: list[str] = []
    outside = sorted(patch_paths - footprint_paths)
    if outside:
        failures.append(
            f"patched paths {outside} outside blamed step {blamed_step} "
            f"footprint {sorted(footprint_paths)}"
        )
    if proposal.tape_digest != tape_digest:
        failures.append(
            "proposal tape_digest does not match the bundle tape digest "
            f"(proposal={proposal.tape_digest[:12]}, tape={tape_digest[:12]})"
        )
    if proposal.blamed_step != blamed_step:
        failures.append(
            f"proposal blamed_step {proposal.blamed_step} does not match "
            f"attribution blamed_step {blamed_step}"
        )
    if attribution.tape_digest != tape_digest:
        failures.append(
            "attribution tape_digest does not match the bundle tape digest "
            f"(attribution={attribution.tape_digest[:12]}, tape={tape_digest[:12]})"
        )
    binding_failed = (
        proposal.tape_digest != tape_digest
        or proposal.blamed_step != blamed_step
        or attribution.tape_digest != tape_digest
    )
    footprint_detail = (
        "; ".join(failures)
        if failures
        else f"patched paths {sorted(patch_paths)} within blamed step "
        f"{blamed_step} footprint {sorted(footprint_paths)}; binding ok"
    )
    gates: list[GateResult] = [
        GateResult(gate="footprint", passed=not failures, detail=footprint_detail)
    ]

    # Gate 2 — counterfactual: had the fix landed right after the faulty step,
    # the recorded run would have passed. Evaluated honestly against the
    # recorded run (the attribution's blame), even when the proposal's own
    # binding failed in gate 1.
    counterfactual_passed, counterfactual_detail = _counterfactual_verdict(
        bundle_dir,
        tape,
        store,
        proposal,
        blamed_step,
        work_dir,
        fixture_root,
    )
    if binding_failed:
        counterfactual_detail = f"{counterfactual_detail} ({_BINDING_NOTE})"
    gates.append(
        GateResult(
            gate="counterfactual",
            passed=counterfactual_passed,
            detail=counterfactual_detail,
        )
    )

    # Gates 3 and 4 judge the same repaired final workspace: replay the full
    # tape, apply every patch, then run the visible oracle and the hidden
    # holdout oracle (neither mutates the workspace).
    replay_tape(tape, store, work_dir / "final")
    final_ws = work_dir / "final" / "ws"
    _apply_patches(final_ws, proposal.patches)

    visible_passed = run_oracle(fixture_root, final_ws)
    visible_detail = (
        f"visible oracle {'passed' if visible_passed else 'failed'} on the "
        "repaired final workspace"
    )
    if binding_failed:
        visible_detail = f"{visible_detail} ({_BINDING_NOTE})"
    gates.append(
        GateResult(gate="visible_oracle", passed=visible_passed, detail=visible_detail)
    )

    holdout = run_holdout_oracle(fixture_root, final_ws)
    holdout_detail = (
        f"holdout oracle {'passed' if holdout.passed else 'failed'} "
        f"(hidden_tests_digest={holdout.hidden_tests_digest[:12]})"
    )
    if binding_failed:
        holdout_detail = f"{holdout_detail} ({_BINDING_NOTE})"
    gates.append(
        GateResult(gate="holdout_oracle", passed=holdout.passed, detail=holdout_detail)
    )

    accepted = all(gate.passed for gate in gates)
    repaired_tree_hash: str | None = None
    if accepted:
        clean_workspace(final_ws)
        repaired_tree_hash = ccr_tree_hash(final_ws)

    return RepairOutcome(
        tape_digest=tape_digest,
        attribution_digest=attribution_digest,
        proposal=proposal,
        gates=tuple(gates),
        accepted=accepted,
        repaired_tree_hash=repaired_tree_hash,
    )
