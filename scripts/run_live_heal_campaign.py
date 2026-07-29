#!/usr/bin/env python3
"""CCR live-LLM heal campaign CLI (P13.1).

Run N seeded chaos drills through the live-LLM-first / revert-fallback heal
loop and print the ``HealSummary`` JSON plus the live-keys evidence dir path to
stdout. Stdout is exactly one JSON object. If no live provider key env var is
set, it prints one line ``{"error": "no live key env var set"}`` and exits 3 —
and writes nothing to disk.

Usage::

    uv run python scripts/run_live_heal_campaign.py \\
        --out artifacts/ccr/live_heal --n 18 --seed 300

Exit 0 on success; exit 3 when no key env var is set; exit 1 on a caught
``CcrError`` (fail closed, house CLI style).

Context: scripts/run_live_heal_campaign.py -- live heal campaign CLI.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from vulcan_continuum.ccr.live_campaign import (
    run_live_heal_campaign,
    write_live_keys_evidence,
)
from vulcan_continuum.ccr.proposers.live_llm import _resolve_credentials
from vulcan_continuum.ccr.tape import CcrError

_KEY_ENV_ORDER = ("CSR_LLM_API_KEY", "GLM_API_KEY", "KIMI_API_KEY")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run a CSR live-LLM heal campaign (live first, revert fallback) and "
            "print the summary JSON plus the live-keys evidence dir path."
        ),
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="campaign output root (e.g. artifacts/ccr/live_heal)",
    )
    parser.add_argument(
        "--n",
        type=int,
        default=18,
        help="number of drills (default: 18)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=300,
        help="base seed; drill i uses base_seed + i (default: 300)",
    )
    args = parser.parse_args()

    if not any(os.environ.get(var) for var in _KEY_ENV_ORDER):
        sys.stdout.write(json.dumps({"error": "no live key env var set"}) + "\n")
        return 3

    try:
        summary = run_live_heal_campaign(
            args.out, n_drills=args.n, base_seed=args.seed
        )
    except CcrError as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}, sort_keys=True) + "\n")
        return 1

    # A key env var is set, so resolution cannot return None here.
    credentials = _resolve_credentials(None, None, None)
    assert credentials is not None  # pragma: no cover - guarded by the env check above
    _key, base_url, model = credentials

    repo_root = Path(__file__).resolve().parents[1]
    evidence_dir = write_live_keys_evidence(
        summary,
        repo_root / "artifacts" / "qualification-evidence",
        model=model,
        base_url=base_url,
    )

    payload = json.loads(summary.model_dump_json())
    payload["evidence_dir"] = str(evidence_dir)
    sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
