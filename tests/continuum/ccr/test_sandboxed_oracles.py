"""P11.2: route both CCR oracles through the sandbox when explicitly enabled.

These tests pin the mode selector (``CCR_ORACLE_ISOLATION``), the SandboxSpec
shape each oracle builds in container mode, the fail-closed contract for bad
env values and missing runtimes, and the rule that the verdict's ``isolation``
label always reflects the mode actually used. Every container-mode test
monkeypatches ``run_sandboxed`` in the calling module's namespace -- no test
requires Docker or Podman to be installed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.fork_engine import (
    OracleRun,
    run_oracle,
    run_oracle_detailed,
)
from vulcan_continuum.ccr.holdout import (
    HIDDEN_TESTS,
    HoldoutVerdict,
    run_holdout_oracle,
)
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle, seal_tape_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, record_fixture_run
from vulcan_continuum.ccr.sandbox import SandboxResult, SandboxSpec
from vulcan_continuum.ccr.tape import CcrError

REPO_ROOT = Path(__file__).resolve().parents[3]
F3_FIXTURE = FIXTURES_ROOT / "f3_test_failure"

_CORRECT_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_BUGGY_COUNTER = "def increment(value: int) -> int:\n    return value\n"
_VISIBLE_TEST = (
    "from counter import increment\n\n"
    "def test_increment():\n    assert increment(3) == 4\n"
)


def _record_and_seal(tmp_path: Path) -> Path:
    result = record_fixture_run("f3", tmp_path / "bundle")
    seal_tape_bundle(result.tape, tmp_path / "bundle")
    return tmp_path / "bundle"


def _make_workspace(root: Path, counter_src: str, test_src: str) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir(parents=True)
    (root / "src" / "counter.py").write_text(counter_src, encoding="utf-8")
    (root / "tests" / "test_counter.py").write_text(test_src, encoding="utf-8")
    return root


# --- process mode ---------------------------------------------------------


def test_process_mode_run_oracle_detailed_matches_run_oracle(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("CCR_ORACLE_ISOLATION", raising=False)
    bundle = _record_and_seal(tmp_path)
    tape, store = load_tape_from_bundle(bundle)
    from vulcan_continuum.ccr.snapshot import restore_workspace

    ws = tmp_path / "baseline" / "ws"
    restore_workspace(store, tape.initial_snapshot_digest, ws)

    detailed = run_oracle_detailed(F3_FIXTURE, ws)
    assert isinstance(detailed, OracleRun)
    assert detailed.isolation == "process"
    assert detailed.passed is False
    assert run_oracle(F3_FIXTURE, ws) is detailed.passed


def test_process_mode_is_default_when_env_unset(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("CCR_ORACLE_ISOLATION", raising=False)
    bundle = _record_and_seal(tmp_path)
    tape, store = load_tape_from_bundle(bundle)
    from vulcan_continuum.ccr.snapshot import restore_workspace

    ws = tmp_path / "baseline" / "ws"
    restore_workspace(store, tape.initial_snapshot_digest, ws)

    assert run_oracle_detailed(F3_FIXTURE, ws).isolation == "process"


# --- container mode: fork_engine ------------------------------------------


def test_container_mode_run_oracle_builds_correct_spec(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = tmp_path / "ws"
    ws.mkdir()

    captured: dict = {}

    def fake_run_sandboxed(spec: SandboxSpec, *, runtime=None) -> SandboxResult:
        captured["spec"] = spec
        return SandboxResult(
            exit_code=0,
            stdout=json.dumps({"oracle_passed": True}),
            stderr="",
            runtime="docker",
            argv=("docker", "run"),
        )

    monkeypatch.setattr(
        "vulcan_continuum.ccr.fork_engine.run_sandboxed", fake_run_sandboxed
    )

    detailed = run_oracle_detailed(F3_FIXTURE, ws)

    spec = captured["spec"]
    assert isinstance(spec, SandboxSpec)
    assert spec.workspace == ws
    assert spec.readonly_mounts == ((str(F3_FIXTURE), "/fixture"),)
    assert spec.command == ("python", "/fixture/oracle.py", "/workspace")
    assert spec.env == (("PYTHONPATH", "src"),)
    assert spec.image == "vulcan-ccr-oracle:1"
    assert detailed.isolation == "container"
    assert detailed.passed is True


def test_container_mode_run_oracle_wrapper_returns_passed_bool(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = tmp_path / "ws"
    ws.mkdir()

    def fake_run_sandboxed(spec: SandboxSpec, *, runtime=None) -> SandboxResult:
        return SandboxResult(
            exit_code=1,
            stdout=json.dumps({"oracle_passed": False}),
            stderr="",
            runtime="docker",
            argv=("docker", "run"),
        )

    monkeypatch.setattr(
        "vulcan_continuum.ccr.fork_engine.run_sandboxed", fake_run_sandboxed
    )

    # A False verdict must surface as False even though the container exit code
    # is nonzero -- the verdict comes from parsing stdout, not the exit code.
    assert run_oracle(F3_FIXTURE, ws) is False


def test_container_mode_run_oracle_unparseable_stdout_fails_closed(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = tmp_path / "ws"
    ws.mkdir()

    def fake_run_sandboxed(spec: SandboxSpec, *, runtime=None) -> SandboxResult:
        return SandboxResult(
            exit_code=1,
            stdout="not json at all",
            stderr="",
            runtime="docker",
            argv=("docker", "run"),
        )

    monkeypatch.setattr(
        "vulcan_continuum.ccr.fork_engine.run_sandboxed", fake_run_sandboxed
    )

    with pytest.raises(CcrError):
        run_oracle_detailed(F3_FIXTURE, ws)


# --- container mode: holdout ---------------------------------------------


def test_container_mode_holdout_runs_pytest_in_sandbox(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)

    captured: dict = {}

    def fake_run_sandboxed(spec: SandboxSpec, *, runtime=None) -> SandboxResult:
        captured["spec"] = spec
        # The temp-copy preparation ran on the host before this call; verify the
        # pristine recopy + hidden test are visible inside the container workspace.
        captured["checks"] = {
            "workspace_is_dir": spec.workspace.is_dir(),
            "hidden_test_present": (
                spec.workspace / "tests" / "test_hidden_holdout.py"
            ).is_file(),
            "pristine_test_present": (
                spec.workspace / "tests" / "test_counter.py"
            ).is_file(),
        }
        return SandboxResult(
            exit_code=0,
            stdout="",
            stderr="",
            runtime="docker",
            argv=("docker", "run"),
        )

    monkeypatch.setattr(
        "vulcan_continuum.ccr.holdout.run_sandboxed", fake_run_sandboxed
    )

    verdict = run_holdout_oracle(F3_FIXTURE, ws)

    spec = captured["spec"]
    assert spec.command == ("python", "-m", "pytest", "-q", "tests/")
    assert spec.env == (("PYTHONPATH", "src"),)
    assert spec.image == "vulcan-ccr-oracle:1"
    assert captured["checks"]["workspace_is_dir"] is True
    assert captured["checks"]["hidden_test_present"] is True
    assert captured["checks"]["pristine_test_present"] is True
    assert verdict.isolation == "container"
    assert verdict.passed is True


def test_container_mode_holdout_timeout_is_passed_false(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)

    def fake_run_sandboxed(spec: SandboxSpec, *, runtime=None) -> SandboxResult:
        return SandboxResult(
            exit_code=124,
            stdout="",
            stderr="sandbox: timeout after 120.0s",
            runtime="docker",
            argv=("docker", "run"),
        )

    monkeypatch.setattr(
        "vulcan_continuum.ccr.holdout.run_sandboxed", fake_run_sandboxed
    )

    verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert verdict.passed is False
    assert verdict.isolation == "container"


# --- bad env value: fail closed from both oracles -------------------------


def test_bad_env_value_fork_engine_raises(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "shell")
    ws = tmp_path / "ws"
    ws.mkdir()
    with pytest.raises(CcrError):
        run_oracle_detailed(F3_FIXTURE, ws)
    with pytest.raises(CcrError):
        run_oracle(F3_FIXTURE, ws)


def test_bad_env_value_holdout_raises(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "shell")
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)
    with pytest.raises(CcrError):
        run_holdout_oracle(F3_FIXTURE, ws)


# --- no runtime: CcrError propagates, no process fallback -----------------


def test_container_mode_no_runtime_fork_engine_propagates_ccr_error(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = tmp_path / "ws"
    ws.mkdir()
    # Force the real run_sandboxed down its no-runtime path: detect_runtime None
    # makes run_sandboxed raise CcrError, which must propagate (no fallback).
    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.detect_runtime", lambda: None)
    with pytest.raises(CcrError):
        run_oracle_detailed(F3_FIXTURE, ws)


def test_container_mode_no_runtime_holdout_propagates_ccr_error(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)
    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.detect_runtime", lambda: None)
    with pytest.raises(CcrError):
        run_holdout_oracle(F3_FIXTURE, ws)


# --- verdict defaults + host-computed digest ------------------------------


def test_holdout_verdict_default_isolation_is_process() -> None:
    verdict = HoldoutVerdict(passed=True, hidden_tests_digest="abc")
    assert verdict.isolation == "process"


def test_hidden_tests_digest_identical_in_both_modes(
    tmp_path: Path, monkeypatch
) -> None:
    expected = hashlib.sha256(
        HIDDEN_TESTS["f3_test_failure"].encode("utf-8")
    ).hexdigest()

    # Force process mode for the first half regardless of a globally-set
    # CCR_ORACLE_ISOLATION (e.g. when the suite is run under container env).
    monkeypatch.delenv("CCR_ORACLE_ISOLATION", raising=False)
    ws = _make_workspace(tmp_path / "ws", _CORRECT_COUNTER, _VISIBLE_TEST)

    # Process mode: real pytest runs on the host.
    process_verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert process_verdict.hidden_tests_digest == expected
    assert process_verdict.isolation == "process"

    # Container mode: pytest execution is sandboxed, but the digest is computed
    # on the host from HIDDEN_TESTS, so it must be identical.
    monkeypatch.setenv("CCR_ORACLE_ISOLATION", "container")

    def fake_run_sandboxed(spec: SandboxSpec, *, runtime=None) -> SandboxResult:
        return SandboxResult(
            exit_code=0,
            stdout="",
            stderr="",
            runtime="docker",
            argv=("docker", "run"),
        )

    monkeypatch.setattr(
        "vulcan_continuum.ccr.holdout.run_sandboxed", fake_run_sandboxed
    )

    container_verdict = run_holdout_oracle(F3_FIXTURE, ws)
    assert container_verdict.hidden_tests_digest == expected
    assert container_verdict.isolation == "container"
    assert container_verdict.hidden_tests_digest == process_verdict.hidden_tests_digest
