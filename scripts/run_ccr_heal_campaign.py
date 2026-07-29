#!/usr/bin/env python3
"""CCR self-healing campaign CLI (P9.3).

Run N seeded chaos drills end-to-end through the full self-healing loop —
attribute, propose (revert), four gates, minimize, seal repair bundle, e-process
certification of the healing rate — and print the ``HealSummary`` JSON to stdout.
Stdout is exactly one JSON object (the summary), matching the JSON-only-stdout
pattern of ``scripts/run_ccr_chaos_campaign.py``.

Usage::

    uv run python scripts/run_ccr_heal_campaign.py \
        --out artifacts/ccr/heal --n 18 --seed 300

Exit 0 on success; on a caught ``CcrError`` it prints ``{"error": str(exc)}`` and
exits 1 (fail closed, house CLI style).

Context: scripts/run_ccr_heal_campaign.py -- CSR heal campaign CLI.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulcan_continuum.ccr.heal_campaign import run_heal_campaign
from vulcan_continuum.ccr.tape import CcrError


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a CSR self-healing campaign and print the summary JSON.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="campaign output root (e.g. artifacts/ccr/heal)",
    )
    parser.add_argument(
        "--n",
        type=int,
        default=18,
        help="number of drills (default: 18; 18 = 6 sabotage, 6 accepted repairs certify)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=300,
        help="base seed; drill i uses base_seed + i (default: 300)",
    )
    args = parser.parse_args()

    try:
        summary = run_heal_campaign(args.out, n_drills=args.n, base_seed=args.seed)
    except CcrError as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}, sort_keys=True) + "\n")
        return 1

    sys.stdout.write(summary.model_dump_json(indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
