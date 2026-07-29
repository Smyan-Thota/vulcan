"""Conformance: the CSR repair TLA+ spec vs. the real repair engine (P12.1).

The spec formal/csr_repair.tla carries CONFORMANCE comment lines that state
what the engine does. This module parses those values out of the spec text and
drives the REAL engine through three scenarios (a correct repair, a gate
failure, and the abstain path) and asserts the engine's observed behavior
matches the parsed conformance values. If the spec and the engine disagree,
these tests fail — that is their job.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import RepairPatch, RepairProposal

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SPEC_PATH = _REPO_ROOT / "formal" / "csr_repair.tla"

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_OVERFIT_COUNTER = "def increment(value: int) -> int:\n    return 4\n"
_GATE_ORDER = ["footprint", "counterfactual", "visible_oracle", "holdout_oracle"]

_CONFORMANCE_RE = re.compile(r"CONFORMANCE:\s*([A-Za-z_]+)=([^\s]+)")


def _parse_conformance() -> dict[str, str]:
    text = _SPEC_PATH.read_text(encoding="utf-8")
    return {key: value for key, value in _CONFORMANCE_RE.findall(text)}


def _proposal(
    tape_digest: str,
    *,
    blamed_step: int = 1,
    content: str = _CORRECTED_COUNTER,
    path: str = "src/counter.py",
) -> RepairProposal:
    return RepairProposal(
        tape_digest=tape_digest,
        blamed_step=blamed_step,
        proposer_id="test_conformance_v1",
        rationale="restore the correct counter body",
        patches=(RepairPatch(file_relpath=path, new_content=content),),
    )


@pytest.fixture(scope="module")
def sabotage_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    bundle_dir = tmp_path_factory.mktemp("conformance_sabotage_bundle")
    build_chaos_run(
        "f3",
        bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP,
        target_step=1,
        seed=0,
    )
    return bundle_dir


@pytest.fixture(scope="module")
def tape_digest(sabotage_bundle: Path) -> str:
    tape, _store = load_tape_from_bundle(sabotage_bundle)
    return tape.tape_digest()


@pytest.fixture(scope="module")
def attribution(
    sabotage_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    record = attribute_by_drop(
        sabotage_bundle,
        tmp_path_factory.mktemp("conformance_attribution_work"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    return record


def test_conformance_keys_present() -> None:
    """The spec must carry the four CONFORMANCE keys the test pins against."""
    values = _parse_conformance()
    assert set(values) == {
        "gates_all_always_evaluated",
        "abstain_path",
        "binding_failure",
        "gate_order",
    }, f"unexpected conformance keys: {set(values)}"


def test_accepted_scenario_conforms(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    """A correct repair is accepted with all four gates evaluated and TRUE."""
    conf = _parse_conformance()

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    # gates_all_always_evaluated=true: every gate has a recorded entry.
    assert conf["gates_all_always_evaluated"] == "true"
    assert [gate.gate for gate in outcome.gates] == _GATE_ORDER
    assert len(outcome.gates) == 4
    assert [gate.passed for gate in outcome.gates] == [True, True, True, True]
    assert outcome.accepted is True

    # gate_order: the engine's recorded order matches the spec's declared order.
    assert conf["gate_order"] == "footprint_counterfactual_visible_holdout"
    assert [gate.gate for gate in outcome.gates] == [
        "footprint",
        "counterfactual",
        "visible_oracle",
        "holdout_oracle",
    ]


def test_gate_failure_conforms(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    """An overfit fix fails only the holdout gate, yet all four are evaluated."""
    conf = _parse_conformance()

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest, content=_OVERFIT_COUNTER),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    # gates_all_always_evaluated=true: a later gate is still recorded even
    # though the holdout gate fails — the engine never short-circuits.
    assert conf["gates_all_always_evaluated"] == "true"
    assert [gate.gate for gate in outcome.gates] == _GATE_ORDER
    assert len(outcome.gates) == 4
    assert [gate.passed for gate in outcome.gates] == [True, True, True, False]
    assert outcome.accepted is False
    failed = [gate.gate for gate in outcome.gates if not gate.passed]
    assert failed == ["holdout_oracle"]


def test_abstain_path_conforms(
    sabotage_bundle: Path, tape_digest: str, tmp_path: Path
) -> None:
    """An abstaining attribution fails all four gates without evaluation."""
    conf = _parse_conformance()
    assert conf["abstain_path"] == "all_gates_false_rejected"

    abstained = CausalAttributionRecord(
        tape_digest=tape_digest, blamed_step=None, outcomes=()
    )

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest),
        abstained,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.gate for gate in outcome.gates] == _GATE_ORDER
    assert [gate.passed for gate in outcome.gates] == [False, False, False, False]
    assert all(gate.detail == "attribution abstained" for gate in outcome.gates)
    assert outcome.repaired_tree_hash is None


def test_binding_failure_conforms(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    """A binding failure fails the footprint gate but later gates still run."""
    conf = _parse_conformance()
    assert conf["binding_failure"] == "later_gates_still_evaluated"

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal("0" * 64),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.gate for gate in outcome.gates] == _GATE_ORDER
    assert len(outcome.gates) == 4
    # footprint fails on the bad tape digest; the later three gates are still
    # evaluated honestly against the recorded run.
    assert outcome.gates[0].passed is False
    assert "tape_digest" in outcome.gates[0].detail
    assert "evaluated against the recorded run" in outcome.gates[1].detail
