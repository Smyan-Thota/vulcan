"""P7.3: the hidden holdout oracle (anti-overfit, anti test-tamper).

The holdout oracle is a second judge the proposer can never see or influence:
it recopies the fixture's pristine tests over the workspace (defeating test
tampering by construction) and adds hidden test cases (defeating patches
overfitted to the visible test). These tests build tiny fake workspaces under
``tmp_path`` rather than full CCR recordings to keep this packet independent
and fast.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.holdout import (
    HIDDEN_TESTS,
    HoldoutVerdict,
    run_holdout_oracle,
)
from vulcan_continuum.ccr.snapshot import ccr_tree_hash
from vulcan_continuum.ccr.tape import CcrError

REPO_ROOT = Path(__file__).resolve().parents[3]
F3_FIXTURE = REPO_ROOT / "fixtures" / "f3_test_failure"

_CORRECT_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_BUGGY_COUNTER = "def increment(value: int) -> int:\n    return value\n"
_OVERFIT_COUNTER = "def increment(value: int) -> int:\n    return 4\n"
_WEAKENED_TEST = "def test_increment():\n    assert True\n"
_VISIBLE_TEST = "from counter import increment\n\ndef test_increment():\n    assert increment(3) == 4\n"


def _make_workspace(root: Path, counter_src: str, test_src: str) -> Path:
    """Build a minimal F3-style workspace under *root*."""
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir(parents=True)
    (root / "src" / "counter.py").write_text(counter_src, encoding="utf-8")
    (root / "tests" / "test_counter.py").write_text(test_src, encoding="utf-8")
    return root


def test_correct_fix_passes_holdout(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)
    verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert isinstance(verdict, HoldoutVerdict)
    assert verdict.passed is True


def test_buggy_body_fails_holdout(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path / "ws", _BUGGY_COUNTER, _VISIBLE_TEST)
    verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert verdict.passed is False


def test_overfit_return_4_fails_holdout(tmp_path: Path) -> None:
    # `return 4` passes the visible F3 test (increment(3) == 4) but the hidden
    # parametrized cases must sink it.
    ws = _make_workspace(tmp_path / "ws", _OVERFIT_COUNTER, _VISIBLE_TEST)
    verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert verdict.passed is False


def test_tampered_visible_test_is_ignored(tmp_path: Path) -> None:
    # The visible test is weakened to `assert True` (would let a buggy counter
    # pass). The holdout must still judge by the pristine recopy + hidden
    # cases, so the buggy counter fails -- proving the tamper was defeated.
    ws = _make_workspace(tmp_path / "ws", _BUGGY_COUNTER, _WEAKENED_TEST)
    verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert verdict.passed is False


def test_unknown_fixture_raises(tmp_path: Path) -> None:
    fixture_root = tmp_path / "fake_fixture"
    fixture_root.mkdir()
    (fixture_root / "manifest.json").write_text(
        json.dumps({"fixture_id": "f9_unknown_v1"}), encoding="utf-8"
    )
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)
    with pytest.raises(CcrError):
        run_holdout_oracle(fixture_root, ws)


def test_input_workspace_not_mutated(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)
    before = ccr_tree_hash(ws)
    run_holdout_oracle(F3_FIXTURE, ws)
    after = ccr_tree_hash(ws)
    assert before == after


def test_verdict_digest_matches_hidden_content(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)
    verdict = run_holdout_oracle(F3_FIXTURE, ws)
    expected = hashlib.sha256(
        HIDDEN_TESTS["f3_test_failure"].encode("utf-8")
    ).hexdigest()
    assert verdict.hidden_tests_digest == expected
