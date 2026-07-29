#!/usr/bin/env python3
"""One-shot human-readable readiness report (P17.1).

Pure presentation over ``vulcan_continuum.qualification.completeness_gate``.
Scans an evidence tree, prints a fixed-width scoreboard table (one row per
classic blocker: id, status, newest package dir name or "-", package count),
then a single verdict JSON line (``complete``, ``per_blocker``,
``unknown_blocker_ids``). Exits 0 iff every classic blocker has recorded
evidence, else 1.

Usage::

    uv run python scripts/readiness_report.py [--root PATH]

Default root is ``artifacts/qualification-evidence``. This script never edits
the evidence tree and never prints secrets.

Context: scripts/readiness_report.py — readiness scoreboard report.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulcan_continuum.qualification.completeness_gate import (
    PackageReport,
    completeness_verdict,
    scan_evidence_packages,
)
from vulcan_continuum.qualification.readiness import qualification_blockers

DEFAULT_ROOT = "artifacts/qualification-evidence"


def _newest_package_name(packages: list[PackageReport]) -> str:
    if not packages:
        return "-"
    newest = max(
        packages,
        key=lambda p: (p.created_at or "", Path(p.path).name),
    )
    return Path(newest.path).name


def render_table(
    classic_ids: tuple[str, ...],
    scan_packages: tuple[PackageReport, ...],
    per_blocker: dict[str, str],
) -> str:
    header = ("blocker_id", "status", "newest_package", "count")
    rows: list[tuple[str, str, str, str]] = []
    for blocker_id in classic_ids:
        packages = [p for p in scan_packages if p.blocker_id == blocker_id]
        rows.append(
            (
                blocker_id,
                per_blocker[blocker_id],
                _newest_package_name(packages),
                str(len(packages)),
            )
        )
    all_rows = [header] + rows
    widths = [max(len(str(r[i])) for r in all_rows) for i in range(len(header))]
    lines = []
    for r in all_rows:
        lines.append(
            "  ".join(str(r[i]).ljust(widths[i]) for i in range(len(header)))
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print a readiness completeness scoreboard and verdict."
    )
    parser.add_argument("--root", default=DEFAULT_ROOT)
    args = parser.parse_args(argv)

    root = Path(args.root)
    scan = scan_evidence_packages(root)
    verdict = completeness_verdict(scan)
    classic_ids = tuple(b.blocker_id for b in qualification_blockers())

    table = render_table(classic_ids, scan.packages, verdict.per_blocker)
    print(table)
    print(
        json.dumps(
            {
                "complete": verdict.complete,
                "per_blocker": verdict.per_blocker,
                "unknown_blocker_ids": list(verdict.unknown_blocker_ids),
            },
            sort_keys=True,
        )
    )
    return 0 if verdict.complete else 1


if __name__ == "__main__":
    sys.exit(main())
