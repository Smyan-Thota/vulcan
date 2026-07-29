"""Tests for the proposer protocol and the recorded-LLM proposer (P8.3).

One sabotage chaos bundle (SABOTAGE_STEP at step 1, blamed on step 1) is
built and attributed once per module. The recorded proposer replays a fixed
GLM-4.7-style chat completion carrying the F3 fix in exactly one
`` ```repair `` fenced block; the end-to-end test feeds its proposal to
``attempt_repair`` and all four acceptance gates must pass. The remaining
tests pin the abstention discipline — a confused LLM response is ``None``,
never a crash — and the prompt builder's contract: tape evidence, footprint,
and visible test go in; the sealed acceptance gates are never named.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.proposers.protocol import (
    RepairProposer,
    RevertProposer,
    build_repair_prompt,
)
from vulcan_continuum.ccr.proposers.recorded_llm import (
    RECORDED_LLM_PROPOSER_ID,
    RecordedLlmProposer,
)
from vulcan_continuum.ccr.proposers.revert import REVERT_PROPOSER_ID
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import RepairPatch

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_RECORDING = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "recorded"
    / "csr_llm_repair_f3.json"
)
_VISIBLE_TEST_PATH = _F3_ROOT / "repo" / "tests" / "test_counter.py"

_F3_REPAIR_BLOCK = (
    "```repair path=src/counter.py\n"
    "def increment(value: int) -> int:\n"
    "    return value + 1\n"
    "\n"
    "```"
)

_TAPE_SUMMARY = (
    "step 0: python -c \"open('note_a.txt','w').write('a')\" -> exit 0\n"
    "step 1: python -c \"open('src/counter.py','w').write(<buggy body>)\" -> exit 0\n"
    "step 2: PYTHONPATH=src python -m pytest -q tests/test_counter.py -> exit 1"
)


def _write_recording(tmp_path: Path, content: str) -> Path:
    """Write one OpenAI-compatible chat completion carrying *content*."""
    recording = {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 1785230400,
        "model": "glm-4.7",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }
    path = tmp_path / "recording.json"
    path.write_text(json.dumps(recording), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def manifest() -> dict[str, object]:
    """The real F3 fixture manifest (allowlist: src/counter.py, tests/...)."""
    return json.loads((_F3_ROOT / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sabotage_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The ONE sabotage bundle for this module: SABOTAGE_STEP at step 1."""
    bundle_dir = tmp_path_factory.mktemp("sabotage_bundle")
    build_chaos_run(
        "f3",
        bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP,
        target_step=1,
        seed=0,
    )
    return bundle_dir


@pytest.fixture(scope="module")
def sabotage_tape_digest(sabotage_bundle: Path) -> str:
    tape, _store = load_tape_from_bundle(sabotage_bundle)
    return tape.tape_digest()


@pytest.fixture(scope="module")
def sabotage_attribution(
    sabotage_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    """Drop-attribution over the sabotage bundle, computed once; blames step 1."""
    record = attribute_by_drop(
        sabotage_bundle,
        tmp_path_factory.mktemp("sabotage_attribution_work"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    return record


def test_recorded_proposal_is_accepted_closed_loop(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    sabotage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    proposer = RecordedLlmProposer(_RECORDING)
    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is not None
    assert proposal.patches == (
        RepairPatch(file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER),
    )
    assert proposal.tape_digest == sabotage_tape_digest
    assert proposal.blamed_step == sabotage_attribution.blamed_step == 1
    assert proposal.proposer_id == RECORDED_LLM_PROPOSER_ID == "recorded_llm_v1"

    outcome = attempt_repair(
        sabotage_bundle,
        proposal,
        sabotage_attribution,
        tmp_path / "repair",
        fixture_root=_F3_ROOT,
    )

    # The first LLM-shaped self-healing loop in the repo, run fully offline
    # from a recording: recorded failure → causal blame → recorded-LLM
    # proposal → all four acceptance gates.
    assert outcome.accepted is True
    assert [gate.gate for gate in outcome.gates] == [
        "footprint",
        "counterfactual",
        "visible_oracle",
        "holdout_oracle",
    ]
    assert [gate.passed for gate in outcome.gates] == [True, True, True, True]
    assert outcome.repaired_tree_hash is not None
    assert outcome.proposal == proposal


def test_abstains_when_attribution_abstains(
    sabotage_bundle: Path,
    sabotage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # No blame means nothing to repair against: abstain without even reading
    # the recording.
    abstained = CausalAttributionRecord(tape_digest=sabotage_tape_digest)
    proposer = RecordedLlmProposer(_RECORDING)

    proposal = proposer.propose(
        sabotage_bundle,
        abstained,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_on_zero_repair_blocks(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    recording = _write_recording(
        tmp_path, "I could not determine a safe repair from this tape."
    )
    proposer = RecordedLlmProposer(recording)

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_on_two_repair_blocks(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    recording = _write_recording(
        tmp_path, f"{_F3_REPAIR_BLOCK}\n\nor maybe:\n\n{_F3_REPAIR_BLOCK}"
    )
    proposer = RecordedLlmProposer(recording)

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_on_forbidden_path(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # A repair block aimed at the test suite itself is an abstention, not a
    # proposal: tests are hard-forbidden for every proposer.
    block = "```repair path=tests/test_counter.py\nfrom counter import increment\n\n\n```"
    recording = _write_recording(tmp_path, block)
    proposer = RecordedLlmProposer(recording)

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_on_path_failing_patch_validation(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # Backslash separators fail the RepairPatch validator; the proposer
    # converts that into an abstention instead of raising.
    block = "```repair path=src\\counter.py\ndef increment(value: int) -> int:\n    return value + 1\n\n```"
    recording = _write_recording(tmp_path, block)
    proposer = RecordedLlmProposer(recording)

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_on_path_outside_blamed_footprint(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # note_a.txt is a real run file, but the blamed step 1 only touched
    # src/counter.py — proposing outside the blame is an abstention (the same
    # rejection the engine's footprint gate would apply).
    block = "```repair path=note_a.txt\na\n\n```"
    recording = _write_recording(tmp_path, block)
    proposer = RecordedLlmProposer(recording)

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_on_malformed_or_noncompletion_recording(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{ not a chat completion", encoding="utf-8")
    wrong_shape = tmp_path / "wrong_shape.json"
    wrong_shape.write_text(json.dumps({"result": "nope"}), encoding="utf-8")

    for recording in (malformed, wrong_shape):
        proposer = RecordedLlmProposer(recording)
        proposal = proposer.propose(
            sabotage_bundle,
            sabotage_attribution,
            tmp_path / f"propose_{recording.stem}",
            manifest=manifest,
        )
        assert proposal is None


def test_prompt_contains_tape_footprint_and_visible_test() -> None:
    visible = _VISIBLE_TEST_PATH.read_text(encoding="utf-8")
    prompt = build_repair_prompt(_TAPE_SUMMARY, ["src/counter.py"], visible)

    assert "recorded agent run" in prompt
    assert _TAPE_SUMMARY in prompt
    assert "src/counter.py" in prompt
    assert visible in prompt
    assert "assert increment(3) == 4" in prompt
    # The one-block output contract.
    assert "```repair path=" in prompt
    assert "exactly one fenced block" in prompt


def test_prompt_never_names_the_sealed_gate_vocabulary() -> None:
    # Iron rule: the acceptance machinery is never exposed to any proposer,
    # so the words must appear in neither the built prompt nor the builder's
    # own source (docstring and template included).
    visible = _VISIBLE_TEST_PATH.read_text(encoding="utf-8")
    prompt = build_repair_prompt(_TAPE_SUMMARY, ["src/counter.py"], visible)
    assert "holdout" not in prompt.lower()
    assert "hidden" not in prompt.lower()

    source = inspect.getsource(build_repair_prompt)
    assert "holdout" not in source.lower()
    assert "hidden" not in source.lower()


def test_both_proposers_conform_to_the_repair_proposer_protocol() -> None:
    revert: RepairProposer = RevertProposer()
    recorded: RepairProposer = RecordedLlmProposer(_RECORDING)

    assert isinstance(revert, RepairProposer)
    assert isinstance(recorded, RepairProposer)
    assert revert.proposer_id == REVERT_PROPOSER_ID == "revert_v1"
    assert recorded.proposer_id == RECORDED_LLM_PROPOSER_ID == "recorded_llm_v1"
