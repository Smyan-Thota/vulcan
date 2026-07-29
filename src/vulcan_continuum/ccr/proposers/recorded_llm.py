"""CSR recorded-LLM proposer (P8.3).

An LLM-shaped proposer that runs fully offline: instead of calling a model,
it replays one recorded OpenAI-compatible chat completion from disk and
parses the assistant message for exactly one `` ```repair `` fenced block.
That makes the full pipeline (bundle → attribution → proposal →
``attempt_repair``) end-to-end testable with no keys and no network, and a
live adapter is a drop-in behind the same
:class:`~vulcan_continuum.ccr.proposers.protocol.RepairProposer` protocol.

Abstention discipline — a confused LLM response is an abstention, never a
crash. ``propose`` returns ``None`` when the attribution abstains, when the
recording is unreadable or not a chat completion, when the message carries
zero or multiple repair blocks, when the block path is missing,
hard-forbidden, or fails the :class:`RepairPatch` validator, or when the
parsed path falls outside the blamed step's footprint (the same rejection
the engine's footprint gate would apply, saved a wasted cycle).

Context: src/vulcan_continuum/ccr/proposers/recorded_llm.py — recorded-LLM proposer.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from vulcan_continuum.ccr.attribution import CausalAttributionRecord
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.repair_types import (
    FORBIDDEN_PATH_PARTS,
    RepairPatch,
    RepairProposal,
)
from vulcan_continuum.ccr.state import step_footprint

RECORDED_LLM_PROPOSER_ID = "recorded_llm_v1"

# Strict one-block grammar: an opening ```repair fence whose info string is
# exactly path=<relpath>, then the raw replacement content up to the closing
# fence. Anything looser (missing path, extra repair blocks) fails to match
# exactly once and the proposer abstains.
_REPAIR_BLOCK_RE = re.compile(
    r"```repair path=(?P<path>[^\s`]+)\n(?P<content>.*?)```",
    re.DOTALL,
)


def parse_repair_completion(content: str) -> tuple[str, str] | None:
    """Extract the single repair block's ``(path, content)``, or ``None``.

    The shared strict one-block grammar every LLM-shaped proposer uses to parse
    an assistant message: an opening ```` ```repair ```` fence whose info string
    is exactly ``path=<relpath>``, then the raw replacement content up to the
    closing fence. Zero or multiple blocks are both rejections. The newline
    ahead of the closing fence is a separator, not file content, so one
    trailing newline is stripped from the capture.
    """
    matches = list(_REPAIR_BLOCK_RE.finditer(content))
    if len(matches) != 1:
        return None
    block_content = matches[0].group("content")
    if block_content.endswith("\n"):
        block_content = block_content[:-1]
    return matches[0].group("path"), block_content


def _parse_repair_block(message: str) -> tuple[str, str] | None:
    """Internal alias preserving the original private entry point."""
    return parse_repair_completion(message)


def _load_message_content(recording_path: Path) -> str | None:
    """Read ``choices[0].message.content`` from a chat completion recording.

    An unreadable file, malformed JSON, a non-completion shape, or a
    non-string content all yield ``None`` — the proposer cannot tell a broken
    recording from a confused model, and both are abstentions.
    """
    try:
        recording = json.loads(recording_path.read_text(encoding="utf-8"))
        content = recording["choices"][0]["message"]["content"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    if not isinstance(content, str):
        return None
    return content


class RecordedLlmProposer:
    """Replay one recorded chat completion as a repair proposal, offline."""

    proposer_id: str = RECORDED_LLM_PROPOSER_ID

    def __init__(self, recording_path: Path) -> None:
        self._recording_path = Path(recording_path)

    def propose(
        self,
        bundle_dir: Path,
        attribution: CausalAttributionRecord,
        work_dir: Path,
        *,
        manifest: Mapping[str, object],
    ) -> RepairProposal | None:
        """Parse the recorded completion into a bound proposal, or abstain.

        Never raises on a confused LLM response: every load, parse, or
        validation failure is an honest ``None``. The manifest allowlist is
        enforced fail-closed downstream by ``attempt_repair`` via
        ``validate_proposal``; this proposer only adds the cheaper footprint
        rejection itself so an out-of-blame patch never reaches the engine.
        """
        if attribution.blamed_step is None:
            return None
        blamed_step = attribution.blamed_step

        content = _load_message_content(self._recording_path)
        if content is None:
            return None

        parsed = _parse_repair_block(content)
        if parsed is None:
            return None
        relpath, new_content = parsed

        if any(part in FORBIDDEN_PATH_PARTS for part in Path(relpath).parts):
            return None

        try:
            patch = RepairPatch(file_relpath=relpath, new_content=new_content)
        except ValidationError:
            return None

        tape, store = load_tape_from_bundle(bundle_dir)
        footprint = step_footprint(tape, store, work_dir / "footprint", step=blamed_step)
        footprint_paths = {delta.file_relpath for delta in footprint}
        if patch.file_relpath not in footprint_paths:
            return None

        return RepairProposal(
            tape_digest=tape.tape_digest(),
            blamed_step=blamed_step,
            proposer_id=self.proposer_id,
            rationale=(
                f"recorded LLM completion proposes replacing "
                f"{patch.file_relpath} to repair blamed step {blamed_step}"
            ),
            patches=(patch,),
        )
