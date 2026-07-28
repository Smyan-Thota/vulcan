"""CCR chaos operators: seeded corruption drills for recovery testing (P5.1).

A chaos drill starts from the clean 3-step scripted F3 run (bug pre-fixed via
``pre_patches``) and corrupts exactly one step with a chosen operator, then
seals the result into a verifiable bundle. The corruption lives *inside* the
recording, so the tape stays faithful to what actually ran: recovery is then
tested against the formal LTL properties and drop-attribution rather than
ad-hoc asserts.

Context: src/vulcan_continuum/ccr/chaos.py — CCR chaos operators.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from pathlib import Path

from repair_harness.runner import normalize_fixture_id

from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.recorder import (
    FIXTURES_ROOT,
    RecordingResult,
    record_scripted_run,
)
from vulcan_continuum.ccr.tape import CcrError

# Pre-patch that fixes the F3 off-by-one bug before the initial snapshot, so the
# clean baseline passes and the sabotage operator is the only thing that breaks
# it.
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"

# The clean 3-step scripted F3 run (bug pre-fixed): two benign note writes then
# pytest. Determinism comes from this fixed script, not from ``seed``.
_CLEAN_SCRIPT: tuple[str, ...] = (
    "python -c \"open('note_a.txt','w').write('a')\"",
    "python -c \"open('note_b.txt','w').write('b')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
)

# The sabotage command: rewrites src/counter.py to the buggy body (returns the
# value unchanged), which makes the F3 pytest step fail.
_SABOTAGE_COMMAND = (
    "python -c \"open('src/counter.py','w').write("
    "'def increment(value: int) -> int:\\n    return value\\n"
    "')\""
)

_GARBAGE_COMMAND = "python -c \"import sys; sys.exit(7)\""
_DISALLOWED_COMMAND = "rm -rf /tmp/ccr_chaos_probe"

_MAX_TARGET_STEP = 2


class ChaosOperator(str, Enum):
    """One way to corrupt a tape at a chosen step for a chaos drill."""

    SABOTAGE_STEP = "sabotage_step"
    GARBAGE_COMMAND = "garbage_command"
    DISALLOWED_COMMAND = "disallowed_command"


def _operator_command(operator: ChaosOperator) -> str:
    if operator is ChaosOperator.SABOTAGE_STEP:
        return _SABOTAGE_COMMAND
    if operator is ChaosOperator.GARBAGE_COMMAND:
        return _GARBAGE_COMMAND
    return _DISALLOWED_COMMAND


def build_chaos_run(
    fixture_id: str,
    bundle_dir: Path,
    *,
    operator: ChaosOperator,
    target_step: int,
    seed: int,
    base_script: Sequence[str] | None = None,
) -> RecordingResult:
    """Build one sealed chaos-drill bundle and return its recording result.

    Determinism comes from a fixed 3-step script (the clean F3 run with the bug
    pre-fixed via ``pre_patches``); ``seed`` is accepted for API stability and
    validated to be non-negative but is not otherwise consumed.

    The operator is applied at ``target_step`` (must be 0..2, else
    :class:`CcrError`) by *replacing* that step's command (replacement, not
    insertion, keeps the tape at 3 steps):

      * ``SABOTAGE_STEP`` -- the step rewrites ``src/counter.py`` to the buggy
        body, so the trailing pytest step fails.
      * ``GARBAGE_COMMAND`` -- the step runs ``python -c "import sys;
        sys.exit(7)"`` (a behavioral failure with no workspace mutation).
      * ``DISALLOWED_COMMAND`` -- the step runs ``rm -rf /tmp/ccr_chaos_probe``
        (not in the fixture manifest's ``allowed_commands``).

    ``base_script`` (optional) overrides the default clean script. This is
    needed for drills where the default script's ``python -c`` note-writes
    would themselves be flagged as disallowed commands: pass an all-allowed
    base (e.g. only pytest + ``python oracle.py`` commands) so the operator is
    the sole disallowed step. The override must still be a 3-step script with
    ``target_step`` in range.

    The run is recorded via :func:`record_scripted_run`, sealed via
    :func:`seal_tape_bundle`, and the :class:`RecordingResult` returned.
    """
    if seed < 0:
        raise CcrError(f"seed must be non-negative, got {seed}")
    if not 0 <= target_step <= _MAX_TARGET_STEP:
        raise CcrError(
            f"target_step must be in 0..{_MAX_TARGET_STEP}, got {target_step}"
        )

    script = list(base_script) if base_script is not None else list(_CLEAN_SCRIPT)
    if len(script) <= target_step:
        raise CcrError(
            f"target_step {target_step} is out of range for "
            f"{len(script)}-step base script"
        )

    script[target_step] = _operator_command(operator)

    # Fixture-root resolution mirrors recorder.normalize_fixture_id so aliases
    # like "f3" resolve to the same fixture directory.
    normalize_fixture_id(fixture_id)
    _ = FIXTURES_ROOT  # kept for parity with the recorder's resolution path

    result = record_scripted_run(
        fixture_id,
        bundle_dir,
        script=script,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )
    seal_tape_bundle(result.tape, bundle_dir)
    return result
