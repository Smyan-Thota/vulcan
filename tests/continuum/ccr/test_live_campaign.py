"""Tests for the CSR live-LLM heal campaign and live-keys evidence (P13.1).

Covers: proposer fallback (live abstains -> revert; live returns -> live id used),
the no-key CLI path (exit 3, nothing written), the evidence package (MANIFEST
digest walk-verify, clear_api_evidence keys, secret_broker_attested=false), a
KEY-LEAK guard that recursively scans every evidence file for a fake key string,
base-url host-only scrubbing, boolean provider-presence values, and that the
default heal campaign populates proposer_id on its rows.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.ccr.heal_campaign import HealRow, HealSummary, run_heal_campaign
from vulcan_continuum.ccr.live_campaign import (
    write_live_keys_evidence,
    run_live_heal_campaign,
)
from vulcan_continuum.ccr.proposers.revert import propose_revert
from vulcan_continuum.ccr.eprocess import EProcessVerdict

REPO_ROOT = Path(__file__).resolve().parents[3]

_KEY_ENV_ORDER = ("CSR_LLM_API_KEY", "GLM_API_KEY", "KIMI_API_KEY")
_PRESENCE_ENV_VARS = (
    "CSR_LLM_API_KEY",
    "GLM_API_KEY",
    "KIMI_API_KEY",
    "CSR_LLM_BASE_URL",
    "CSR_LLM_MODEL",
)


class _FakeLiveProposer:
    """Test fake standing in for LiveLlmProposer.

    abstain=True -> returns None (simulates live abstention).
    abstain=False -> delegates to the real revert proposer but re-tags the
    proposal with this fake's proposer_id, so the row records the live id.
    """

    def __init__(self, *, proposer_id: str, abstain: bool) -> None:
        self.proposer_id = proposer_id
        self._abstain = abstain

    def propose(
        self,
        bundle_dir: Path,
        attribution,
        work_dir: Path,
        *,
        manifest: Mapping[str, object],
    ):
        if self._abstain:
            return None
        proposal = propose_revert(bundle_dir, attribution, work_dir, manifest=manifest)
        if proposal is None:
            return None
        return proposal.model_copy(update={"proposer_id": self.proposer_id})


def _run_campaign_with_chain(
    tmp_path: Path, *, proposers, n_drills: int = 6, base_seed: int = 7
) -> HealSummary:
    """Run run_heal_campaign with a custom proposer chain (reuses the machinery)."""
    return run_heal_campaign(
        tmp_path / "heal",
        n_drills=n_drills,
        base_seed=base_seed,
        proposers=proposers,
    )


def _sabotage_rows(summary: HealSummary) -> list[HealRow]:
    return [r for r in summary.rows if r.operator == "sabotage_step"]


# --------------------------------------------------------------------------- #
# 1. Proposer fallback: live abstains -> revert fallback heals with revert id.
# --------------------------------------------------------------------------- #


def test_fallback_to_revert_when_live_abstains(tmp_path: Path) -> None:
    fake_live = _FakeLiveProposer(proposer_id="fake_live_v1", abstain=True)
    from vulcan_continuum.ccr.proposers.protocol import RevertProposer

    summary = _run_campaign_with_chain(tmp_path, proposers=[fake_live, RevertProposer()])
    sabotage = _sabotage_rows(summary)
    assert len(sabotage) == 2
    for row in sabotage:
        assert row.proposed is True
        assert row.accepted is True
        assert row.proposer_id == "revert_v1"


# --------------------------------------------------------------------------- #
# 2. Proposer fallback: live returns a valid proposal -> live id is recorded.
# --------------------------------------------------------------------------- #


def test_live_proposer_used_when_it_returns_a_proposal(tmp_path: Path) -> None:
    fake_live = _FakeLiveProposer(proposer_id="fake_live_v1", abstain=False)
    from vulcan_continuum.ccr.proposers.protocol import RevertProposer

    summary = _run_campaign_with_chain(tmp_path, proposers=[fake_live, RevertProposer()])
    sabotage = _sabotage_rows(summary)
    assert len(sabotage) == 2
    for row in sabotage:
        assert row.proposed is True
        assert row.accepted is True
        assert row.proposer_id == "fake_live_v1"


# --------------------------------------------------------------------------- #
# 3. No-key CLI path: exit 3, out dir does not exist, nothing written.
# --------------------------------------------------------------------------- #


def test_no_key_cli_exits_3_and_writes_nothing(tmp_path: Path) -> None:
    out_dir = tmp_path / "live_heal_out"
    env = {k: v for k, v in os.environ.items()}
    for var in _KEY_ENV_ORDER:
        env.pop(var, None)
    env.pop("CSR_LLM_BASE_URL", None)
    env.pop("CSR_LLM_MODEL", None)

    proc = subprocess.run(
        [
            "uv",
            "run",
            "python",
            "scripts/run_live_heal_campaign.py",
            "--out",
            str(out_dir),
            "--n",
            "3",
            "--seed",
            "7",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        shell=False,
    )
    assert proc.returncode == 3, (
        f"expected exit 3, got {proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    payload = json.loads(proc.stdout)
    assert payload == {"error": "no live key env var set"}
    assert not out_dir.exists(), "CLI must write nothing when no key env var is set"


# --------------------------------------------------------------------------- #
# 4. Evidence writer: synthetic summary -> MANIFEST digests walk-verify.
# --------------------------------------------------------------------------- #


def _synthetic_summary() -> HealSummary:
    rows = (
        HealRow(
            drill=0,
            seed=7,
            operator="sabotage_step",
            target_step=1,
            blamed_step=1,
            proposed=True,
            accepted=True,
            kept_hunks=1,
            gates={"footprint": True},
            repair_bundle_dir="drill_000/repair_bundle",
            source_verified=True,
            proposer_id="live_llm_v1",
        ),
        HealRow(
            drill=1,
            seed=8,
            operator="garbage_command",
            target_step=2,
            blamed_step=None,
            proposed=False,
            accepted=False,
            kept_hunks=None,
            gates={},
            repair_bundle_dir=None,
            source_verified=True,
            proposer_id=None,
        ),
    )
    verdict = EProcessVerdict(
        n=1,
        successes=1,
        p0=0.5,
        p1=0.9,
        delta=0.05,
        final_e=1.8,
        max_e=1.8,
        certified=False,
        crossing_n=None,
    )
    return HealSummary(
        rows=rows,
        sabotage_drills=1,
        sabotage_healed=1,
        eprocess=verdict,
    )


def test_evidence_manifest_digests_walk_verify(tmp_path: Path) -> None:
    summary = _synthetic_summary()
    created = datetime(2026, 7, 29, 9, 48, 0, tzinfo=timezone.utc)
    package = write_live_keys_evidence(
        summary,
        tmp_path / "qualification-evidence",
        model="glm-4.7",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        created_at=created,
    )
    assert package.name == "20260729T094800Z-live_keys_v1"

    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "vulcan.qualification_evidence.v1"
    assert manifest["blocker_id"] == "live_provider_keys_absent"
    assert manifest["qualified_claim"] is False
    for entry in manifest["files"]:
        rel = entry["path"]
        actual = hashlib.sha256((package / rel).read_bytes()).hexdigest()
        assert actual == entry["sha256"]
    # clear_api_evidence digests match the named files.
    gate = manifest["clear_api_evidence"]
    smoke_digest = hashlib.sha256(
        (package / "live_smoke.json").read_bytes()
    ).hexdigest()
    presence_digest = hashlib.sha256(
        (package / "provider_presence.json").read_bytes()
    ).hexdigest()
    assert gate["live_smoke_digest"] == smoke_digest
    assert gate["provider_presence_digest"] == presence_digest
    assert gate["secret_broker_attested"] is False


# --------------------------------------------------------------------------- #
# 5. clear_api_evidence keys present and secret_broker_attested false.
# --------------------------------------------------------------------------- #


def test_clear_api_evidence_keys_present(tmp_path: Path) -> None:
    summary = _synthetic_summary()
    package = write_live_keys_evidence(
        summary,
        tmp_path / "qualification-evidence",
        model="glm-4.7",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        created_at=datetime(2026, 7, 29, 9, 48, 0, tzinfo=timezone.utc),
    )
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    gate = manifest["clear_api_evidence"]
    assert set(gate.keys()) == {
        "live_smoke_digest",
        "provider_presence_digest",
        "secret_broker_attested",
    }
    assert gate["secret_broker_attested"] is False


# --------------------------------------------------------------------------- #
# 6. KEY-LEAK guard: a fake key in env appears in NO evidence file.
# --------------------------------------------------------------------------- #


def test_no_key_material_leaks_into_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_key = "sk-test-DEADBEEF"
    for var in _KEY_ENV_ORDER:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("CSR_LLM_API_KEY", fake_key)
    monkeypatch.setenv("CSR_LLM_BASE_URL", f"https://example.com/v1?token={fake_key}")
    monkeypatch.setenv("CSR_LLM_MODEL", "glm-4.7")

    summary = _synthetic_summary()
    package = write_live_keys_evidence(
        summary,
        tmp_path / "qualification-evidence",
        model="glm-4.7",
        base_url=os.environ["CSR_LLM_BASE_URL"],
        created_at=datetime(2026, 7, 29, 9, 48, 0, tzinfo=timezone.utc),
    )

    for path in sorted(package.rglob("*")):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert fake_key not in text, (
                f"fake key leaked into evidence file {path.relative_to(package)}"
            )


# --------------------------------------------------------------------------- #
# 7. base-url host-only: scheme://netloc only, no token or user:pass.
# --------------------------------------------------------------------------- #


def test_base_url_host_only(tmp_path: Path) -> None:
    summary = _synthetic_summary()
    package = write_live_keys_evidence(
        summary,
        tmp_path / "qualification-evidence",
        model="glm-4.7",
        base_url="https://user:pass@example.com:8080/v1/chat?token=x",
        created_at=datetime(2026, 7, 29, 9, 48, 0, tzinfo=timezone.utc),
    )
    smoke = json.loads((package / "live_smoke.json").read_text(encoding="utf-8"))
    assert smoke["base_url_host"] == "https://example.com:8080"
    smoke_text = (package / "live_smoke.json").read_text(encoding="utf-8")
    assert "token" not in smoke_text
    assert "user:pass" not in smoke_text


# --------------------------------------------------------------------------- #
# 8. provider_presence values are booleans, never strings.
# --------------------------------------------------------------------------- #


def test_provider_presence_values_are_booleans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in _PRESENCE_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("CSR_LLM_API_KEY", "present")

    summary = _synthetic_summary()
    package = write_live_keys_evidence(
        summary,
        tmp_path / "qualification-evidence",
        model="glm-4.7",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        created_at=datetime(2026, 7, 29, 9, 48, 0, tzinfo=timezone.utc),
    )
    presence = json.loads(
        (package / "provider_presence.json").read_text(encoding="utf-8")
    )
    assert set(presence["env_vars"].keys()) == set(_PRESENCE_ENV_VARS)
    for value in presence["env_vars"].values():
        assert isinstance(value, bool)
    assert presence["env_vars"]["CSR_LLM_API_KEY"] is True
    assert presence["env_vars"]["GLM_API_KEY"] is False


# --------------------------------------------------------------------------- #
# 9. Default heal campaign populates proposer_id on its rows (revert id).
# --------------------------------------------------------------------------- #


def test_default_campaign_populates_revert_proposer_id(
    tmp_path: Path,
) -> None:
    out_root = tmp_path / "default_heal"
    summary = run_heal_campaign(out_root, n_drills=6, base_seed=7)
    sabotage = _sabotage_rows(summary)
    assert len(sabotage) == 2
    for row in sabotage:
        assert row.proposer_id == "revert_v1"
    abstained = [r for r in summary.rows if r.operator != "sabotage_step"]
    for row in abstained:
        assert row.proposer_id is None


# --------------------------------------------------------------------------- #
# 10. run_live_heal_campaign wires the live-first chain (abstains to revert
#     when no key is resolvable, so sabotage rows still heal via revert).
# --------------------------------------------------------------------------- #


def test_run_live_heal_campaign_falls_back_to_revert_without_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in _KEY_ENV_ORDER:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv("CSR_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("CSR_LLM_MODEL", raising=False)

    summary = run_live_heal_campaign(
        tmp_path / "live_heal", n_drills=6, base_seed=7
    )
    sabotage = _sabotage_rows(summary)
    assert len(sabotage) == 2
    for row in sabotage:
        assert row.accepted is True
        # No key -> LiveLlmProposer abstains -> RevertProposer wins.
        assert row.proposer_id == "revert_v1"
