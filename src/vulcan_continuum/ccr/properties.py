"""CCR trace extraction + property oracle (P4.2).

Turns a sealed ``WorldTape`` into a finite proposition trace (one state per
step) and checks the formal CCR properties against it with the P4.1 LTLf
evaluator. Propositions are derived facts computed here; LTL only reasons
about the temporal shape of the trace.

Context: src/vulcan_continuum/ccr/properties.py — CCR property oracle.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.ccr.ltl import (
    Always,
    And,
    Atom,
    Next,
    Not,
    evaluate,
)
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.tape import WorldTape

# Proposition names emitted into the trace.
PROP_STEP_FAILED = "step_failed"
PROP_DISALLOWED_COMMAND = "disallowed_command"
PROP_REPEAT_FAILING_COMMAND = "repeat_failing_command"
PROP_BUDGET_EXCEEDED = "budget_exceeded"
PROP_WORKSPACE_MUTATED = "workspace_mutated"

CCR_PROPERTIES: dict[str, object] = {
    "no_disallowed_commands": Always(Not(Atom(PROP_DISALLOWED_COMMAND))),
    "no_budget_exceeded": Always(Not(Atom(PROP_BUDGET_EXCEEDED))),
    # A failing step must not be immediately followed by a workspace mutation
    # — i.e. the agent must fail closed, not thrash the workspace after a fault.
    "halt_after_failure": Always(
        Not(And(Atom(PROP_STEP_FAILED), Next(Atom(PROP_WORKSPACE_MUTATED))))
    ),
}


def extract_trace(tape: WorldTape, manifest: Mapping[str, object]) -> list[frozenset[str]]:
    """Build a finite proposition trace, one state per tape step.

    Each state is the set of propositions true at that step:

    - ``step_failed``            the step's ``exit_code`` is non-zero.
    - ``disallowed_command``     the step's command is not in
                                 ``manifest["allowed_commands"]``.
    - ``repeat_failing_command`` this step failed and some earlier step ran the
                                 same command and also failed.
    - ``budget_exceeded``        the running count of
                                 ``repeat_failing_command`` occurrences so far
                                 (inclusive) exceeds ``repair_budget``
                                 (default 1 when absent).
    - ``workspace_mutated``      ``post_tree_hash`` differs from
                                 ``pre_tree_hash``.
    """
    allowed = manifest.get("allowed_commands", ())
    allowed_commands: frozenset[str] = frozenset(allowed) if allowed else frozenset()
    repair_budget = int(manifest.get("repair_budget", 1))

    trace: list[frozenset[str]] = []
    # Map command -> whether it has ever failed in a prior step.
    previously_failed: set[str] = set()
    repeat_count = 0

    for step in tape.steps:
        props: set[str] = set()

        step_failed = step.exit_code != 0
        if step_failed:
            props.add(PROP_STEP_FAILED)

        if step.command not in allowed_commands:
            props.add(PROP_DISALLOWED_COMMAND)

        repeat_failing = step_failed and step.command in previously_failed
        if repeat_failing:
            props.add(PROP_REPEAT_FAILING_COMMAND)
            repeat_count += 1

        if repeat_count > repair_budget:
            props.add(PROP_BUDGET_EXCEEDED)

        if step.post_tree_hash != step.pre_tree_hash:
            props.add(PROP_WORKSPACE_MUTATED)

        # Record this command as previously-failed for future steps. Only
        # track commands that actually failed.
        if step_failed:
            previously_failed.add(step.command)

        trace.append(frozenset(props))

    return trace


class PropertyVerdict(BaseModel):
    """Outcome of one CCR property over a tape's trace."""

    model_config = ConfigDict(frozen=True)

    property_name: str
    holds: bool


class OracleVerdict(BaseModel):
    """All CCR property verdicts for one tape, bound to the tape digest."""

    model_config = ConfigDict(frozen=True)

    tape_digest: str
    verdicts: tuple[PropertyVerdict, ...]

    def verdict_digest(self) -> str:
        """Canonical SHA-256 over the verdict's JSON serialization."""
        return content_digest(self.model_dump(mode="json"))


def check_tape(tape: WorldTape, manifest: Mapping[str, object]) -> OracleVerdict:
    """Evaluate every CCR property over *tape*'s trace.

    Properties are evaluated in sorted name order for deterministic verdict
    ordering.
    """
    trace = extract_trace(tape, manifest)
    verdicts: list[PropertyVerdict] = []
    for name in sorted(CCR_PROPERTIES):
        formula = CCR_PROPERTIES[name]
        holds = bool(evaluate(formula, trace, position=0))
        verdicts.append(PropertyVerdict(property_name=name, holds=holds))
    return OracleVerdict(tape_digest=tape.tape_digest(), verdicts=tuple(verdicts))


def check_bundle(bundle_dir: Path, manifest_path: Path) -> OracleVerdict:
    """Load and re-verify a sealed bundle, then check its tape's properties.

    Bundle verification (fail-closed) happens inside ``load_tape_from_bundle``;
    a tampered bundle raises a ``BundleVerificationError`` before any property
    is evaluated.
    """
    tape, _store = load_tape_from_bundle(bundle_dir)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return check_tape(tape, manifest)
