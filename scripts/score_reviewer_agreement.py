#!/usr/bin/env python3
"""Score independent W0 reviewer submissions after human collection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vulcan_continuum.evaluation import score_reviewer_submissions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet-dir", type=Path, required=True)
    parser.add_argument(
        "--labels",
        action="append",
        required=True,
        metavar="REVIEWER_ID=PATH",
        help="one JSON array of labels per independent reviewer",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--minimum-exact-rate", type=float, default=1.0)
    args = parser.parse_args()
    label_files: dict[str, Path] = {}
    for value in args.labels:
        reviewer_id, separator, path = value.partition("=")
        if not separator or not reviewer_id.strip() or not path.strip():
            parser.error("--labels must use REVIEWER_ID=PATH")
        if reviewer_id in label_files:
            parser.error(f"duplicate reviewer ID: {reviewer_id}")
        label_files[reviewer_id] = Path(path)
    report = score_reviewer_submissions(
        args.packet_dir,
        label_files,
        minimum_exact_rate=args.minimum_exact_rate,
    )
    output = args.output or args.packet_dir / "agreement_report.json"
    output.write_text(json.dumps(report.to_dict(), sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(output)
    print(f"exact_agreement_rate={report.exact_agreement_rate:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
