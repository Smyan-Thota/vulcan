"""CCR causal attribution by drop-interventions (P3.3).

Blinded blame: given only a sealed (possibly corrupted) multi-step tape, find
the recorded step that caused the failure by dropping each step in order and
observing which drop flips the fixture oracle from failing to passing. The
first flip-to-pass wins (a flip to passing is what "cause" means here); if no
single-step drop flips the outcome, the record honestly abstains with
``blamed_step is None``.

Context: src/vulcan_continuum/ccr/attribution.py — CCR causal attribution.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.ccr.fork_engine import CounterfactualOutcome, run_counterfactual, run_oracle
from vulcan_continuum.ccr.interventions import Intervention
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.replayer import replay_tape

_ATTRIBUTION_SCHEMA = "vulcan_continuum.ccr.attribution.v1"


class CausalAttributionRecord(BaseModel):
    """The blinded blame verdict for one sealed tape."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = _ATTRIBUTION_SCHEMA
    tape_digest: str
    blamed_step: int | None = None
    outcomes: tuple[CounterfactualOutcome, ...] = ()

    def record_digest(self) -> str:
        """Canonical SHA-256 over this record's JSON serialization."""
        return content_digest(self.model_dump(mode="json"))


def attribute_by_drop(
    bundle_dir: Path,
    work_dir: Path,
    *,
    fixture_root: Path,
) -> CausalAttributionRecord:
    """Find the single recorded step whose drop flips the oracle to passing.

    Loads and re-verifies the sealed tape, replays the full tape once to judge
    the baseline oracle, and short-circuits with an honest abstention
    (``blamed_step is None``, ``outcomes == ()``) when the baseline already
    passes. Otherwise, for each step ``k`` in order, runs a ``drop_step``
    counterfactual into its own ``work_dir/drop_{k}`` directory (distinct dirs
    avoid restore collisions) and collects every outcome. ``blamed_step`` is
    the first ``k`` whose outcome both flipped and landed on a passing oracle;
    ``None`` if no step qualifies.
    """
    tape, store = load_tape_from_bundle(bundle_dir)
    tape_digest = tape.tape_digest()

    baseline_dir = work_dir / "baseline"
    replay_tape(tape, store, baseline_dir)
    baseline_passed = run_oracle(fixture_root, baseline_dir / "ws")

    if baseline_passed:
        return CausalAttributionRecord(
            tape_digest=tape_digest, blamed_step=None, outcomes=()
        )

    outcomes: list[CounterfactualOutcome] = []
    blamed_step: int | None = None
    for k in range(len(tape.steps)):
        intervention = Intervention(target_step=k, kind="drop_step")
        outcome = run_counterfactual(
            bundle_dir,
            intervention,
            work_dir / f"drop_{k}",
            fixture_root=fixture_root,
        )
        outcomes.append(outcome)
        if (
            blamed_step is None
            and outcome.outcome_flipped
            and outcome.counterfactual_oracle_passed
        ):
            blamed_step = k

    return CausalAttributionRecord(
        tape_digest=tape_digest,
        blamed_step=blamed_step,
        outcomes=tuple(outcomes),
    )
