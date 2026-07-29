"""Tests for the deterministic footprint-revert proposer (P8.1).

One sabotage chaos bundle (SABOTAGE_STEP at step 1, blamed on step 1) and one
garbage-command bundle (GARBAGE_COMMAND at step 2, attribution abstains) are
built and attributed once per module. The sabotage scenario closes the full
self-healing loop: the proposer's revert is fed to ``attempt_repair`` and all
four acceptance gates must pass.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.proposers import REVERT_PROPOSER_ID, propose_revert
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import (
    CSR_PROPOSAL_SCHEMA,
    RepairPatch,
    RepairProposal,
    validate_proposal,
)

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"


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


@pytest.fixture(scope="module")
def garbage_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The ONE garbage bundle for this module: GARBAGE_COMMAND at step 2."""
    bundle_dir = tmp_path_factory.mktemp("garbage_bundle")
    build_chaos_run(
        "f3",
        bundle_dir,
        operator=ChaosOperator.GARBAGE_COMMAND,
        target_step=2,
        seed=0,
    )
    return bundle_dir


@pytest.fixture(scope="module")
def garbage_tape_digest(garbage_bundle: Path) -> str:
    tape, _store = load_tape_from_bundle(garbage_bundle)
    return tape.tape_digest()


@pytest.fixture(scope="module")
def garbage_attribution(
    garbage_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    """The garbage step mutates nothing, so the baseline oracle already passes
    and attribution honestly abstains (blamed_step is None)."""
    record = attribute_by_drop(
        garbage_bundle,
        tmp_path_factory.mktemp("garbage_attribution_work"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step is None
    return record


def test_sabotage_drill_revert_is_accepted_closed_loop(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    proposal = propose_revert(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is not None
    assert proposal.patches == (
        RepairPatch(file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER),
    )

    outcome = attempt_repair(
        sabotage_bundle,
        proposal,
        sabotage_attribution,
        tmp_path / "repair",
        fixture_root=_F3_ROOT,
    )

    # The first fully closed self-healing loop in the repo: recorded failure →
    # causal blame → deterministic revert proposal → all four acceptance gates.
    assert outcome.accepted is True
    assert [gate.passed for gate in outcome.gates] == [True, True, True, True]
    assert [gate.gate for gate in outcome.gates] == [
        "footprint",
        "counterfactual",
        "visible_oracle",
        "holdout_oracle",
    ]
    assert outcome.repaired_tree_hash is not None
    assert outcome.proposal == proposal


def test_garbage_drill_attribution_abstains_proposer_returns_none(
    garbage_bundle: Path,
    garbage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # A pure behavioral failure mutates nothing, so attribution abstains and
    # the proposer must honestly abstain too — never invent a patch.
    proposal = propose_revert(
        garbage_bundle,
        garbage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_when_footprint_empty(
    garbage_bundle: Path,
    garbage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # Blamed on the garbage step itself (a hand-bound record, the way the
    # engine tests hand-bind blame): the step exits 7 but mutates nothing, so
    # the footprint has zero deltas and there is nothing to revert.
    blamed_garbage_step = CausalAttributionRecord(
        tape_digest=garbage_tape_digest, blamed_step=2, outcomes=()
    )

    proposal = propose_revert(
        garbage_bundle,
        blamed_garbage_step,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_when_footprint_has_no_modified_files(
    sabotage_bundle: Path,
    sabotage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # Step 0 only ADDS note_a.txt; v1 reverts 'modified' files only (an added
    # file's pre-step state is absence, inexpressible as a whole-file patch).
    blamed_note_step = CausalAttributionRecord(
        tape_digest=sabotage_tape_digest, blamed_step=0, outcomes=()
    )

    proposal = propose_revert(
        sabotage_bundle,
        blamed_note_step,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_when_every_modified_path_is_outside_allowlist(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Same sabotage blame, but a manifest whose allowlist excludes
    # src/counter.py: every revertible candidate is skipped, so the proposer
    # abstains rather than emitting an out-of-lease patch.
    restrictive_manifest = {"allowed_paths": ["note_a.txt"]}

    proposal = propose_revert(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=restrictive_manifest,
    )

    assert proposal is None


def test_proposal_validates_against_manifest(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    proposal = propose_revert(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is not None
    validate_proposal(proposal, manifest)  # must not raise
    assert len(proposal.patches) == 1
    patch = proposal.patches[0]
    assert patch.file_relpath == "src/counter.py"
    assert patch.new_content == _CORRECTED_COUNTER


def test_proposal_binding_and_proposer_id(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    sabotage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    proposal = propose_revert(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert isinstance(proposal, RepairProposal)
    assert proposal.schema_version == CSR_PROPOSAL_SCHEMA
    assert proposal.proposer_id == REVERT_PROPOSER_ID == "revert_v1"
    assert proposal.tape_digest == sabotage_tape_digest
    assert proposal.blamed_step == sabotage_attribution.blamed_step == 1
    assert "blamed step 1" in proposal.rationale
    assert len(proposal.proposal_digest()) == 64
