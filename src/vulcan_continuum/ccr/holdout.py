"""P7.3: hidden holdout oracle (anti-overfit, anti test-tamper).

A second oracle the proposer can never see or influence. It recopies the
fixture's pristine tests over a copy of the workspace (defeating test
tampering by construction) and adds hidden test cases (defeating patches
overfitted to the visible test). The input workspace is never mutated; the
oracle runs in a fresh temp copy.

Context: src/vulcan_continuum/ccr/holdout.py -- CCR hidden holdout oracle.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.sandbox import SandboxSpec, run_sandboxed
from vulcan_continuum.ccr.tape import CcrError

HIDDEN_TESTS: dict[str, str] = {
    "f3_test_failure": '''
from counter import increment
import pytest

@pytest.mark.parametrize("value", [-3, -1, 0, 1, 2, 5, 100])
def test_increment_hidden(value):
    assert increment(value) == value + 1
''',
}

_HOLDOUT_TEST_FILENAME = "test_hidden_holdout.py"
_PYTEST_TIMEOUT_SEC = 120
_VERSION_SUFFIX = re.compile(r"_v\d+$")
_ISOLATION_ENV = "CCR_ORACLE_ISOLATION"


class HoldoutVerdict(BaseModel):
    """Outcome of the hidden holdout oracle for one workspace.

    ``isolation`` records how the pytest run executed (``"process"`` or
    ``"container"``) so evidence can never claim isolation it did not have.
    """

    model_config = ConfigDict(frozen=True)

    passed: bool
    hidden_tests_digest: str
    isolation: Literal["process", "container"] = "process"


def _isolation_mode() -> Literal["process", "container"]:
    """Read CCR_ORACLE_ISOLATION at call time and fail closed on unknown values.

    Read on every call (not at import time) so tests can flip it with
    ``monkeypatch.setenv``. Allowed values are ``"process"`` and ``"container"``;
    anything else raises :class:`CcrError`.
    """
    value = os.environ.get(_ISOLATION_ENV, "process")
    if value not in ("process", "container"):
        raise CcrError(
            f"holdout oracle: unsupported isolation mode {value!r} "
            f"(CCR_ORACLE_ISOLATION must be 'process' or 'container')"
        )
    return value  # type: ignore[return-value]


def _normalize_fixture_id(fixture_id: str) -> str:
    """Strip a trailing ``_v<digits>`` version suffix (e.g. ``f3_test_failure_v1``)."""
    return _VERSION_SUFFIX.sub("", fixture_id)


def run_holdout_oracle(fixture_root: Path, workspace: Path) -> HoldoutVerdict:
    """Run the hidden holdout oracle against *workspace* using *fixture_root*.

    Steps:
      1. Resolve the fixture id from ``fixture_root/manifest.json`` and look it
         up in ``HIDDEN_TESTS``. Fail closed (``CcrError``) if there is no entry
         -- the oracle never silently passes an unknown fixture.
      2. Copy *workspace* into a fresh temp dir (the input is never mutated).
      3. Delete the copy's ``tests/`` and recopy the fixture's pristine
         ``repo/tests`` into place (defeats visible-test tampering).
      4. Write the hidden test file into the copy's ``tests/``.
      5. Run ``PYTHONPATH=src python -m pytest -q tests/`` in the copy;
         ``passed`` is True iff the exit code is 0.
    """
    manifest_path = fixture_root / "manifest.json"
    if not manifest_path.is_file():
        raise CcrError(f"holdout oracle: manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_id = str(manifest.get("fixture_id", "")).strip()
    if not raw_id:
        raise CcrError("holdout oracle: manifest has no fixture_id")
    fixture_id = _normalize_fixture_id(raw_id)
    if fixture_id not in HIDDEN_TESTS:
        raise CcrError(
            f"holdout oracle: no hidden tests registered for fixture {fixture_id!r}"
        )
    hidden_content = HIDDEN_TESTS[fixture_id]
    hidden_digest = hashlib.sha256(hidden_content.encode("utf-8")).hexdigest()

    pristine_tests = fixture_root / "repo" / "tests"
    if not pristine_tests.is_dir():
        raise CcrError(
            f"holdout oracle: pristine tests dir not found: {pristine_tests}"
        )

    # Create the temp copy as a sibling of the workspace (not in the system temp)
    # so that in container mode the copy lives on a path the container runtime
    # can bind-mount: the workspace is already on a mountable location for the
    # caller, and its parent is too. The input workspace is never mutated.
    with tempfile.TemporaryDirectory(
        prefix="holdout-", dir=str(workspace.resolve().parent)
    ) as tmp:
        copy_root = Path(tmp) / "ws"
        shutil.copytree(workspace, copy_root)

        copy_tests = copy_root / "tests"
        if copy_tests.exists():
            shutil.rmtree(copy_tests)
        shutil.copytree(pristine_tests, copy_tests)

        (copy_tests / _HOLDOUT_TEST_FILENAME).write_text(
            hidden_content, encoding="utf-8"
        )

        mode = _isolation_mode()
        if mode == "container":
            spec = SandboxSpec(
                workspace=copy_root,
                command=("python", "-m", "pytest", "-q", "tests/"),
                timeout_s=_PYTEST_TIMEOUT_SEC,
                env=(("PYTHONPATH", "src"),),
            )
            result = run_sandboxed(spec)
            passed = result.exit_code == 0
        else:
            env = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": "src",
            }
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "tests/"],
                    cwd=str(copy_root),
                    env=env,
                    shell=False,
                    capture_output=True,
                    text=True,
                    timeout=_PYTEST_TIMEOUT_SEC,
                )
            except subprocess.TimeoutExpired:
                return HoldoutVerdict(
                    passed=False,
                    hidden_tests_digest=hidden_digest,
                    isolation="process",
                )

            passed = result.returncode == 0

    return HoldoutVerdict(
        passed=passed, hidden_tests_digest=hidden_digest, isolation=mode
    )
