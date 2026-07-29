"""P13.2: guard tests for the greenfield GitHub Actions workflows.

No new dependencies are introduced. ``pyyaml`` is not present in the dev
environment, so the workflows are validated with string/regex assertions over
their source text rather than parsed YAML.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOWS = _REPO_ROOT / ".github" / "workflows"
_CI = _WORKFLOWS / "ci.yml"
_NIGHTLY = _WORKFLOWS / "nightly-live.yml"

# A pinned ``uses:`` line must reference a full 40-char commit SHA, optionally
# followed by a ``# v...`` version comment.
_SHA_PIN = re.compile(r"^[ \t]*uses:[ \t]+[\w./-]+@[0-9a-f]{40}([ \t]+#.*)?$", re.MULTILINE)
_USES_LINE = re.compile(r"^[ \t]*uses:[ \t]+(\S+)", re.MULTILINE)
_SECRETS_REF = re.compile(r"secrets\.([A-Z][A-Z0-9_]*)")
_CSR_LLM_SECRETS = {"CSR_LLM_API_KEY", "CSR_LLM_BASE_URL", "CSR_LLM_MODEL"}


def _read(path: Path) -> str:
    assert path.is_file(), f"workflow missing: {path}"
    return path.read_text(encoding="utf-8")


def test_both_workflow_files_exist_with_required_keys() -> None:
    """Without pyyaml we assert the required top-level keys are present as text."""
    for path in (_CI, _NIGHTLY):
        text = _read(path)
        for key in ("name:", "on:", "jobs:", "runs-on:"):
            assert key in text, f"{path.name} missing key {key!r}"


def test_every_uses_line_is_sha_pinned() -> None:
    for path in (_CI, _NIGHTLY):
        text = _read(path)
        uses_lines = _USES_LINE.findall(text)
        assert uses_lines, f"{path.name} has no uses: lines"
        pins = _SHA_PIN.findall(text)
        # findall returns the capture group (the comment) per match; count matches instead
        matches = list(re.finditer(r"^[ \t]*uses:[ \t]+[\w./-]+@[0-9a-f]{40}([ \t]+#.*)?$", text, re.MULTILINE))
        assert len(matches) == len(uses_lines), (
            f"{path.name}: {len(uses_lines)} uses: lines but only {len(matches)} "
            "are pinned with a 40-char SHA"
        )


def test_no_pull_request_target_in_either_workflow() -> None:
    for path in (_CI, _NIGHTLY):
        assert "pull_request_target" not in _read(path), f"{path.name} uses pull_request_target"


def test_secrets_only_in_nightly_and_only_csr_llm_names() -> None:
    ci_text = _read(_CI)
    assert _SECRETS_REF.search(ci_text) is None, "ci.yml must not reference any secrets"
    nightly_text = _read(_NIGHTLY)
    refs = set(_SECRETS_REF.findall(nightly_text))
    assert refs, "nightly-live.yml must reference the three CSR_LLM secrets"
    assert refs <= _CSR_LLM_SECRETS, f"unexpected secret refs in nightly: {refs - _CSR_LLM_SECRETS}"
    assert refs == _CSR_LLM_SECRETS, f"nightly must map all three CSR_LLM secrets, got {refs}"


def test_ci_runs_suite_with_process_isolation() -> None:
    text = _read(_CI)
    assert "uv run pytest" in text, "ci.yml must run the test suite via uv"
    assert re.search(r"CCR_ORACLE_ISOLATION:\s*['\"]?process['\"]?", text), (
        "ci.yml must set CCR_ORACLE_ISOLATION=process for the test step"
    )


def test_nightly_has_exit3_guard_for_no_key() -> None:
    text = _read(_NIGHTLY)
    assert "run_live_heal_campaign.py" in text
    assert "--out artifacts/qualification-evidence" in text
    assert "--n 3" in text
    assert "--seed 20260729" in text
    # The guard treats exit 3 (no key) as success.
    assert re.search(r"-eq\s+3", text), "nightly must guard exit 3 (no key) as success"
    assert "notice" in text.lower(), "nightly must echo a notice on the no-key path"


def test_nightly_has_cron_schedule() -> None:
    text = _read(_NIGHTLY)
    assert "cron:" in text
    assert "17 9 * * *" in text, "nightly cron must be '17 9 * * *'"


def test_nightly_upload_artifact_ignores_missing_files() -> None:
    text = _read(_NIGHTLY)
    assert "actions/upload-artifact" in text
    assert re.search(r"if-no-files-found:\s*ignore", text), (
        "upload-artifact must set if-no-files-found: ignore"
    )
    assert "always()" in text, "upload-artifact step must run with if: always()"
    assert re.search(r"retention-days:\s*30", text), "retention-days must be 30"
    assert "artifacts/qualification-evidence" in text


def test_ci_concurrency_cancels_in_progress() -> None:
    text = _read(_CI)
    assert "concurrency:" in text
    assert "cancel-in-progress:" in text
    assert re.search(r"cancel-in-progress:\s*true", text)
    assert re.search(r"timeout-minutes:\s*20", text), "ci job must set timeout-minutes 20"
