#!/usr/bin/env python3
"""CCR chaos campaign CLI (P5.2).

Run N seeded chaos drills end-to-end, persist per-drill evidence, and print the
``CampaignSummary`` JSON to stdout. Stdout is exactly one JSON object (the
summary), matching the JSON-only-stdout pattern of ``scripts/ccr_verify.py``.

Usage::

    uv run python scripts/run_ccr_chaos_campaign.py \
        [--out artifacts/ccr/campaign] [--n 20] [--seed 100]

Exit 0 on success; on a caught ``CcrError`` it prints ``{"error": str(exc)}``
and exits 1.

Context: scripts/run_ccr_chaos_campaign.py -- CCR campaign CLI.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulcan_continuum.ccr.campaign import run_campaign
from vulcan_continuum.ccr.tape import CcrError


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a CCR chaos campaign and print the summary JSON.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/ccr/campaign"),
        help="campaign output root (default: artifacts/ccr/campaign)",
    )
    parser.add_argument(
        "--n",
        type=int,
        default=20,
        help="number of drills (default: 20)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=100,
        help="base seed; drill i uses base_seed + i (default: 100)",
    )
    args = parser.parse_args()

    try:
        summary = run_campaign(args.out, n_drills=args.n, base_seed=args.seed)
    except CcrError as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}, sort_keys=True) + "\n")
        return 1

    sys.stdout.write(summary.model_dump_json(indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
