"""CSR proposer protocol and the shared repair-prompt builder (P8.3).

:class:`RepairProposer` is the one structural interface every repair proposer
satisfies — deterministic or LLM-shaped — so the pipeline (sealed bundle +
causal attribution → proposal → ``attempt_repair``) treats them uniformly.
:func:`build_repair_prompt` is the single template LLM proposer prompts are
built from: it shows the model only what a proposer may see (the tape
evidence, the files the blamed step touched, and the visible test) and
states the one-block output contract. The sealed acceptance machinery is
never named in the template; a test pins that invariant.

:class:`RevertProposer` is a thin class adapter over the deterministic
:func:`~vulcan_continuum.ccr.proposers.revert.propose_revert` function so the
P8.1 proposer conforms to the same protocol without touching its module.

Context: src/vulcan_continuum/ccr/proposers/protocol.py — CSR proposer protocol.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from vulcan_continuum.ccr.attribution import CausalAttributionRecord
from vulcan_continuum.ccr.proposers.revert import REVERT_PROPOSER_ID, propose_revert
from vulcan_continuum.ccr.repair_types import RepairProposal


@runtime_checkable
class RepairProposer(Protocol):
    """The interface every CSR repair proposer satisfies.

    ``propose`` returns a :class:`RepairProposal` bound to the bundle's real
    tape digest and the attribution's blamed step, or ``None`` as an honest
    abstention — a proposer that cannot ground a patch in the blame never
    guesses one.
    """

    proposer_id: str

    def propose(
        self,
        bundle_dir: Path,
        attribution: CausalAttributionRecord,
        work_dir: Path,
        *,
        manifest: Mapping[str, object],
    ) -> RepairProposal | None: ...


class RevertProposer:
    """Class adapter making the deterministic revert proposer a RepairProposer."""

    proposer_id: str = REVERT_PROPOSER_ID

    def propose(
        self,
        bundle_dir: Path,
        attribution: CausalAttributionRecord,
        work_dir: Path,
        *,
        manifest: Mapping[str, object],
    ) -> RepairProposal | None:
        """Delegate to :func:`propose_revert` unchanged."""
        return propose_revert(bundle_dir, attribution, work_dir, manifest=manifest)


def build_repair_prompt(
    tape_summary: str,
    footprint: Sequence[str],
    visible_test_content: str,
) -> str:
    """Build the one prompt every LLM repair proposer is fed.

    The template carries the tape evidence, the blamed step's footprint file
    list, and the visible test content, then states the output contract:
    exactly one `` ```repair `` fenced block holding the full replacement
    file content, no explanations outside the block. It deliberately names
    only what a proposer may see.
    """
    footprint_lines = "\n".join(f"- {path}" for path in footprint) or "- (none)"
    return (
        "You are a repair proposer for a recorded agent run.\n"
        "\n"
        "The run was recorded as a deterministic replay tape, and one recorded "
        "step was causally blamed for the failure. Propose the minimal repair "
        "that makes the run pass.\n"
        "\n"
        "## Tape evidence\n"
        f"{tape_summary}\n"
        "\n"
        "## Files touched by the blamed step\n"
        f"{footprint_lines}\n"
        "\n"
        "## Visible test (the repaired run must pass this)\n"
        f"{visible_test_content}\n"
        "\n"
        "## Output contract\n"
        "Reply with exactly one fenced block and nothing else:\n"
        "```repair path=<relative/file/path>\n"
        "<full replacement file content>\n"
        "```\n"
        "The path must be one of the blamed step's files, written with POSIX "
        "separators. The block must carry the complete replacement file "
        "content, not a diff. No explanations outside the block.\n"
    )
