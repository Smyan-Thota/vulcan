#!/usr/bin/env python3
"""Build a reviewable chaos dossier (P16.1).

Wraps a fresh CCR chaos campaign and a fresh CSR heal campaign into one
dossier directory an external chaos operator can independently inspect. The
dossier carries the campaigns' own summary JSON, the heal e-process verdict,
a per-drill bundle-digest list (digests only, not the bundles, so the dossier
stays small), a METHODOLOGY.md describing operators / seeds / oracle properties
/ the four repair gates / exact re-run commands, and a DOSSIER_MANIFEST.json
that walks every dossier file's sha256 (excluding itself).

The dossier does NOT clear ``no_chaos_drills``. It is review material. The
companion ``scripts/package_chaos_acceptance.py`` validates an operator's
signed acceptance of a dossier into an evidence package.

Usage::

    uv run python scripts/make_chaos_dossier.py --out /tmp/ccr-dossier --n-chaos 60 --n-heal 6 --seed 20260729

Context: scripts/make_chaos_dossier.py -- chaos dossier builder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from vulcan_continuum.ccr.campaign import CampaignSummary, run_campaign
from vulcan_continuum.ccr.heal_campaign import HealSummary, run_heal_campaign
from vulcan_continuum.ccr.tape import CcrError

DOSSIER_SCHEMA = "vulcan.chaos_dossier.v1"
DOSSIER_SUFFIX = "chaos-dossier"

DEFAULT_N_CHAOS = 60
DEFAULT_N_HEAL = 6
DEFAULT_SEED = 20260729

ChaosRunner = Callable[..., CampaignSummary]
HealRunner = Callable[..., HealSummary]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_created_at(value: str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc).replace(microsecond=0)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        raise ValueError("--created-at must include a timezone (use a trailing 'Z')")
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def _repo_commit_for(start: Path) -> str:
    candidate = start.resolve()
    for parent in [candidate, *candidate.parents]:
        if (parent / ".git").exists():
            result = subprocess.run(
                ["git", "-C", str(parent), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
                shell=False,
            )
            if result.returncode == 0:
                return result.stdout.strip()
    return "unknown"


def _bundle_manifest_digest(bundle_dir: Path) -> str | None:
    """sha256 of a sealed bundle's manifest.json, or None if not a bundle dir."""
    manifest = bundle_dir / "manifest.json"
    if manifest.is_file():
        return sha256_file(manifest)
    return None


def _collect_bundle_digests(
    chaos_root: Path,
    heal_root: Path,
    *,
    n_chaos: int,
    n_heal: int,
    dossier: Path,
) -> list[dict[str, Any]]:
    """Per-drill bundle digests (digests only, not the bundle bytes)."""
    entries: list[dict[str, Any]] = []
    for i in range(n_chaos):
        drill_name = f"drill_{i:03d}"
        bundle_dir = chaos_root / drill_name
        digest = _bundle_manifest_digest(bundle_dir)
        if digest is None:
            continue
        rel = bundle_dir.resolve().relative_to(dossier.resolve())
        entries.append(
            {
                "campaign": "chaos",
                "drill": i,
                "bundle_path": str(rel),
                "manifest_digest": digest,
            }
        )
    for i in range(n_heal):
        drill_name = f"drill_{i:03d}"
        bundle_dir = heal_root / drill_name / "bundle"
        digest = _bundle_manifest_digest(bundle_dir)
        if digest is None:
            continue
        rel = bundle_dir.resolve().relative_to(dossier.resolve())
        entries.append(
            {
                "campaign": "heal",
                "drill": i,
                "bundle_path": str(rel),
                "manifest_digest": digest,
            }
        )
    return entries


def _build_methodology(
    *,
    n_chaos: int,
    n_heal: int,
    seed: int,
    created_at: datetime,
    repo_commit: str,
) -> str:
    return (
        f"# Chaos dossier methodology\n\n"
        f"Built at {created_at.isoformat().replace('+00:00', 'Z')} from repo commit "
        f"`{repo_commit}`. This dossier records two fresh campaigns; it does NOT "
        f"clear the `no_chaos_drills` readiness blocker. An external chaos operator "
        f"inspects this dossier independently and (separately) signs an acceptance "
        f"statement that `scripts/package_chaos_acceptance.py` validates.\n\n"
        f"## Campaigns\n\n"
        f"- Chaos campaign: `{n_chaos}` drills, base seed `{seed}`. Drill `i` uses "
        f"seed `base_seed + i`; the chaos operator round-robins over "
        f"`[SABOTAGE_STEP, GARBAGE_COMMAND, DISALLOWED_COMMAND]` by `i % 3`; the "
        f"target step is `seed % 3`.\n"
        f"- Heal campaign: `{n_heal}` drills, base seed `{seed}`. Drill generation "
        f"mirrors the chaos campaign exactly (same seed / operator / target_step "
        f"rules) so the heal drills correspond to the chaos drills.\n\n"
        f"## Operators\n\n"
        f"- `SABOTAGE_STEP`: corrupts one build step's command so the build fails; "
        f"the injected step is by construction the failure cause.\n"
        f"- `GARBAGE_COMMAND`: replaces a step command with garbage that does not "
        f"break the oracle; attribution honestly blames nothing.\n"
        f"- `DISALLOWED_COMMAND`: injects a command outside the manifest "
        f"allowlist; attribution honestly blames nothing when it does not break "
        f"the build.\n\n"
        f"## Oracle properties checked\n\n"
        f"The chaos campaign's property oracle checks each sealed bundle against "
        f"the F3 fixture manifest. The properties recorded per drill are the "
        f"oracle verdicts (see each drill's bundle). The heal campaign additionally "
        f"runs four repair acceptance gates per drill.\n\n"
        f"## The four repair gates\n\n"
        f"Each heal drill's proposed repair must pass all four gates, in fixed "
        f"order, to be accepted:\n\n"
        f"1. `footprint` — the proposed change's footprint stays within the blamed "
        f"step's allowlist.\n"
        f"2. `counterfactual` — reverting only the proposed hunks restores the "
        f"oracle (the counterfactual holds).\n"
        f"3. `visible_oracle` — the repair passes the visible oracle after the "
        f"change.\n"
        f"4. `holdout_oracle` — the repair passes the held-out oracle (no "
        f"overfitting to the visible set).\n\n"
        f"## e-process certification\n\n"
        f"The heal campaign walks an anytime-valid test-martingale e-process over "
        f"the sabotage drills' `accepted` flags (p0=0.5, p1=0.9, delta=0.05). "
        f"`certified` is True iff the running maximum e-value reached `1/delta` at "
        f"some prefix (Ville's inequality gives anytime validity). The verdict is "
        f"written to `eprocess.json`.\n\n"
        f"## Re-run independently\n\n"
        f"From the repository root, with `uv`:\n\n"
        f"```bash\n"
        f"uv run python scripts/run_ccr_chaos_campaign.py --out <chaos-out> "
        f"--n {n_chaos} --seed {seed}\n"
        f"uv run python scripts/run_ccr_heal_campaign.py --out <heal-out> "
        f"--n {n_heal} --seed {seed}\n"
        f"```\n\n"
        f"Each campaign writes `summary.json` and per-drill sealed bundles under "
        f"its own out root. This dossier's `bundles/chaos/` and `bundles/heal/` "
        f"hold those exact campaign outputs for reference; `bundle_digests.json` "
        f"lists each per-drill bundle's `manifest.json` sha256 so a reviewer can "
        f"audit them without opening every bundle.\n"
    )


def build_dossier(
    out_root: Path,
    *,
    n_chaos: int,
    n_heal: int,
    seed: int,
    created_at: datetime,
    chaos_runner: ChaosRunner = run_campaign,
    heal_runner: HealRunner = run_heal_campaign,
) -> Path:
    """Build a chaos dossier under ``out_root`` and return its directory path.

    ``chaos_runner`` / ``heal_runner`` are injectable for tests; they must match
    the signatures of :func:`run_campaign` / :func:`run_heal_campaign`.
    """
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    dossier = out_root / f"{stamp}-{DOSSIER_SUFFIX}"
    if dossier.exists():
        raise SystemExit(f"refusing to overwrite existing dossier: {dossier}")
    dossier.mkdir(parents=True)

    bundles_root = dossier / "bundles"
    chaos_root = bundles_root / "chaos"
    heal_root = bundles_root / "heal"

    chaos_summary = chaos_runner(chaos_root, n_drills=n_chaos, base_seed=seed)
    heal_summary = heal_runner(heal_root, n_drills=n_heal, base_seed=seed)

    # The campaigns write summary.json into their own roots; copy them to the
    # dossier top level under stable names.
    shutil.copy2(chaos_root / "summary.json", dossier / "chaos_summary.json")
    shutil.copy2(heal_root / "summary.json", dossier / "heal_summary.json")

    eprocess_obj = heal_summary.eprocess.model_dump(mode="json")
    (dossier / "eprocess.json").write_text(
        json.dumps(eprocess_obj, indent=2) + "\n", encoding="utf-8"
    )

    bundle_digests = _collect_bundle_digests(
        chaos_root, heal_root, n_chaos=n_chaos, n_heal=n_heal, dossier=dossier
    )
    (dossier / "bundle_digests.json").write_text(
        json.dumps(bundle_digests, indent=2) + "\n", encoding="utf-8"
    )

    repo_commit = _repo_commit_for(out_root)
    methodology = _build_methodology(
        n_chaos=n_chaos,
        n_heal=n_heal,
        seed=seed,
        created_at=created_at,
        repo_commit=repo_commit,
    )
    (dossier / "METHODOLOGY.md").write_text(methodology, encoding="utf-8")

    _write_dossier_manifest(dossier, created_at=created_at, repo_commit=repo_commit)

    return dossier


def _write_dossier_manifest(
    dossier: Path, *, created_at: datetime, repo_commit: str
) -> None:
    """Walk every file under the dossier (except DOSSIER_MANIFEST.json itself)."""
    manifest_path = dossier / "DOSSIER_MANIFEST.json"
    files: list[dict[str, str]] = []
    for path in sorted(dossier.rglob("*")):
        if not path.is_file():
            continue
        if path == manifest_path:
            continue
        rel = path.relative_to(dossier)
        # Normalize to forward slashes for cross-platform stability.
        rel_str = "/".join(rel.parts)
        files.append({"path": rel_str, "sha256": sha256_file(path)})
    manifest: dict[str, Any] = {
        "schema": DOSSIER_SCHEMA,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": repo_commit,
        "files": files,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a reviewable chaos dossier from fresh campaigns.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="dossier output root (the dossier is created under here)",
    )
    parser.add_argument(
        "--n-chaos",
        type=int,
        default=DEFAULT_N_CHAOS,
        help=f"number of chaos drills (default: {DEFAULT_N_CHAOS})",
    )
    parser.add_argument(
        "--n-heal",
        type=int,
        default=DEFAULT_N_HEAL,
        help=f"number of heal drills (default: {DEFAULT_N_HEAL})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"base seed; drill i uses base_seed + i (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--created-at",
        default=None,
        help="Deterministic created_at timestamp, e.g. 2026-07-29T00:00:00Z.",
    )
    args = parser.parse_args(argv)

    created_at = _parse_created_at(args.created_at)
    try:
        dossier = build_dossier(
            args.out,
            n_chaos=args.n_chaos,
            n_heal=args.n_heal,
            seed=args.seed,
            created_at=created_at,
        )
    except CcrError as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}, sort_keys=True) + "\n")
        return 1

    chaos_digest = json.loads((dossier / "chaos_summary.json").read_text())
    heal_digest = json.loads((dossier / "heal_summary.json").read_text())
    chaos_summary = CampaignSummary.model_validate(chaos_digest)
    heal_summary = HealSummary.model_validate(heal_digest)
    sys.stdout.write(
        json.dumps(
            {
                "dossier": str(dossier),
                "chaos_summary_digest": chaos_summary.summary_digest(),
                "heal_summary_digest": heal_summary.summary_digest(),
            },
            sort_keys=True,
        )
        + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
