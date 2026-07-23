#!/usr/bin/env python3
"""Prepare blinded W0 reviewer packets; no labels are inferred or emitted."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from vulcan_continuum.evaluation import write_reviewer_packets


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--vignette-dir", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=20260723)
    parser.add_argument("--reviewer", action="append", dest="reviewers", default=None)
    args = parser.parse_args()
    timestamp = datetime.now(timezone.utc).replace(microsecond=0)
    output = args.output or (
        Path(__file__).resolve().parents[1]
        / "artifacts"
        / "continuum"
        / "w0_review_packets"
        / timestamp.strftime("%Y%m%dT%H%M%SZ")
    )
    packet_dir = write_reviewer_packets(
        output,
        vignette_dir=args.vignette_dir,
        reviewer_ids=tuple(args.reviewers or ("reviewer-a", "reviewer-b")),
        randomization_seed=args.seed,
        generated_at=timestamp,
    )
    print(packet_dir)
    print("No reviewer labels were generated; collect independent submissions before scoring.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
