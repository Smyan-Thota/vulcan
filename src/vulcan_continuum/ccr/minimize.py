"""CSR ddmin patch minimizer (P8.2).

Shrink an accepted single-patch repair proposal to the minimal hunk set that
still passes all four CSR acceptance gates. Minimality is evidence the repair
is causal rather than a shotgun overwrite: classic delta-debugging over
``difflib`` hunk runs, re-validated through :func:`repair_engine.attempt_repair`
(the only owner of the gates; the holdout oracle is never touched directly).

Context: src/vulcan_continuum/ccr/minimize.py — CSR patch minimizer.
"""

from __future__ import annotations

import difflib
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.attribution import CausalAttributionRecord
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import RepairPatch, RepairProposal
from vulcan_continuum.ccr.replayer import replay_tape


class Hunk(BaseModel):
    """One contiguous non-equal difflib run between the failed-final file and
    the proposed file. Carries the opcode tag, the line ranges it spans in the
    old (``i1:i2``) and new (``j1:j2``) files, and the new lines it inserts."""

    model_config = ConfigDict(frozen=True)

    tag: str
    i1: int
    i2: int
    j1: int
    j2: int
    new_run: tuple[str, ...]


class MinimizationResult(BaseModel):
    """Outcome of one ddmin minimization run."""

    model_config = ConfigDict(frozen=True)

    original_hunks: int
    kept_hunks: int
    trials: int
    minimized: RepairProposal


def split_hunks(old: str, new: str) -> list[Hunk]:
    """Split the old->new edit into contiguous non-equal hunk runs.

    Lines are split with ``keepends=True`` so :func:`apply_hunks` reassembles
    exact bytes. Each non-``equal`` opcode run from
    :class:`difflib.SequenceMatcher` is one hunk.
    """
    old_lines = old.splitlines(keepends=True)
    new_lines = new.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    hunks: list[Hunk] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        hunks.append(
            Hunk(
                tag=tag,
                i1=i1,
                i2=i2,
                j1=j1,
                j2=j2,
                new_run=tuple(new_lines[j1:j2]),
            )
        )
    return hunks


def apply_hunks(
    old: str, hunks: Sequence[Hunk], selected: Sequence[bool]
) -> str:
    """Rebuild file content from *old* by applying only the selected hunks.

    A deselected hunk contributes its original old lines (the change is removed);
    a selected hunk contributes its new lines. Equal runs between hunks are
    copied from *old* unchanged, so the result is byte-identical to *new* when
    every hunk is selected.
    """
    old_lines = old.splitlines(keepends=True)
    result: list[str] = []
    cursor = 0
    for hunk, keep in zip(hunks, selected):
        result.extend(old_lines[cursor:hunk.i1])
        cursor = hunk.i2
        if keep:
            result.extend(hunk.new_run)
        else:
            result.extend(old_lines[hunk.i1:hunk.i2])
    result.extend(old_lines[cursor:])
    return "".join(result)


def _partition(indices: list[int], groups: int) -> list[list[int]]:
    """Partition *indices* into *groups* contiguous subsets as evenly as
    possible. Empty subsets are dropped (they have no complement to test)."""
    n = len(indices)
    if groups > n:
        groups = n
    base, rem = divmod(n, groups)
    subsets: list[list[int]] = []
    start = 0
    for i in range(groups):
        size = base + (1 if i < rem else 0)
        subsets.append(indices[start : start + size])
        start += size
    return [s for s in subsets if s]


def minimize_proposal(
    bundle_dir: Path,
    proposal: RepairProposal,
    attribution: CausalAttributionRecord,
    work_root: Path,
    *,
    fixture_root: Path,
    max_trials: int = 32,
) -> MinimizationResult:
    """Minimize an accepted single-patch proposal to its causal hunk set.

    Only single-patch proposals are minimized in v1; multi-patch proposals are
    returned unchanged (``kept == original``, no trials spent). The "old" content
    a patch replaces is the file as it sits in the FAILED final workspace,
    obtained by replaying the tape once. Classic ddmin then walks hunk
    complements at granularity 2, re-validating each candidate through
    :func:`repair_engine.attempt_repair` (which owns all four gates). Every
    ``attempt_repair`` call is counted in ``trials``, including the initial
    full-proposal validation. The search is deterministic: fixed iteration
    order, no randomness.
    """
    work_root = Path(work_root)
    work_root.mkdir(parents=True, exist_ok=True)

    # v1 minimizes single-patch proposals only.
    if len(proposal.patches) != 1:
        return MinimizationResult(
            original_hunks=0,
            kept_hunks=0,
            trials=0,
            minimized=proposal,
        )

    patch = proposal.patches[0]

    # old = the file content in the FAILED final workspace (what the patch
    # replaces); obtain via replay_tape once.
    tape, store = load_tape_from_bundle(bundle_dir)
    old_replay_dir = work_root / "old_replay"
    replay_tape(tape, store, old_replay_dir)
    old = (old_replay_dir / "ws" / patch.file_relpath).read_text(encoding="utf-8")

    hunks = split_hunks(old, patch.new_content)
    original_hunks = len(hunks)
    selected = [True] * original_hunks
    trials = 0

    def run_trial(candidate: RepairProposal) -> bool:
        nonlocal trials
        outcome = attempt_repair(
            bundle_dir,
            candidate,
            attribution,
            work_root / f"trial_{trials}",
            fixture_root=fixture_root,
        )
        trials += 1
        return outcome.accepted

    # Guard: never minimize a non-accepted proposal into acceptance. Validate
    # the original first; if it is not accepted, return it unchanged.
    if not run_trial(proposal):
        return MinimizationResult(
            original_hunks=original_hunks,
            kept_hunks=original_hunks,
            trials=trials,
            minimized=proposal,
        )

    # Classic ddmin over hunk complements.
    n = original_hunks
    granularity = 2
    while n > 1 and trials < max_trials:
        kept_indices = [i for i, keep in enumerate(selected) if keep]
        subsets = _partition(kept_indices, granularity)
        reduced = False
        for subset in subsets:
            if trials >= max_trials:
                break
            candidate_selected = list(selected)
            for idx in subset:
                candidate_selected[idx] = False
            candidate_content = apply_hunks(old, hunks, candidate_selected)
            candidate = RepairProposal(
                tape_digest=proposal.tape_digest,
                blamed_step=proposal.blamed_step,
                proposer_id=proposal.proposer_id,
                rationale=proposal.rationale,
                patches=(
                    RepairPatch(
                        file_relpath=patch.file_relpath,
                        new_content=candidate_content,
                    ),
                ),
            )
            if run_trial(candidate):
                selected = candidate_selected
                n = sum(1 for keep in selected if keep)
                granularity = 2
                reduced = True
                break
        if not reduced:
            if granularity < n:
                granularity = min(granularity * 2, n)
            else:
                break

    kept_hunks = sum(1 for keep in selected if keep)

    if kept_hunks == original_hunks:
        minimized = proposal
    else:
        minimized_content = apply_hunks(old, hunks, selected)
        minimized = RepairProposal(
            tape_digest=proposal.tape_digest,
            blamed_step=proposal.blamed_step,
            proposer_id=proposal.proposer_id,
            rationale=(
                f"{proposal.rationale} "
                f"(minimized: kept {kept_hunks}/{original_hunks} hunks)"
            ),
            patches=(
                RepairPatch(
                    file_relpath=patch.file_relpath,
                    new_content=minimized_content,
                ),
            ),
        )

    return MinimizationResult(
        original_hunks=original_hunks,
        kept_hunks=kept_hunks,
        trials=trials,
        minimized=minimized,
    )
