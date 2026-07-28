#!/usr/bin/env python3
"""CCR LTL oracle as an independent OS process (P4.3).

Runs the property oracle against a sealed CCR proof bundle from the command
line. The oracle process sees only the bundle directory and the fixture
manifest path -- it shares no in-memory state with the recording or judging
process, so the judged system cannot influence its judge (oracle-independence).

Usage::

    uv run python scripts/ccr_ltl_oracle.py <bundle_dir> \
        --fixture-manifest <path>

``check_bundle`` re-verifies the sealed bundle fail-closed before any property
is evaluated, so a tampered bundle never produces a verdict.

Stdout is exactly one JSON object. On success::

    {"tape_digest": str,
     "verdicts": [{"property_name": str, "holds": bool}, ...],
     "verdict_digest": str}

On a tampered or unreadable bundle, a missing/unreadable manifest, or a
malformed manifest::

    {"error": str}

Exit 0 iff every property holds; exit 1 otherwise or on any caught failure.
Diagnostics go to stderr; stdout is only JSON.

Context: scripts/ccr_ltl_oracle.py -- independent CCR LTL oracle process.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulcan_continuum.ccr.properties import check_bundle
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import BundleVerificationError


def _emit_error(message: str) -> int:
    sys.stdout.write(json.dumps({"error": message}, sort_keys=True) + "\n")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the CCR LTL property oracle over a sealed bundle.",
    )
    parser.add_argument(
        "bundle_dir", type=Path, help="sealed bundle directory to judge"
    )
    parser.add_argument(
        "--fixture-manifest",
        type=Path,
        required=True,
        dest="fixture_manifest",
        help="path to the fixture manifest JSON supplying allowed_commands etc.",
    )
    args = parser.parse_args()

    bundle_dir: Path = args.bundle_dir
    manifest_path: Path = args.fixture_manifest

    try:
        verdict = check_bundle(bundle_dir, manifest_path)
    except (BundleVerificationError, CcrError) as exc:
        return _emit_error(str(exc))
    except FileNotFoundError as exc:
        return _emit_error(f"manifest not found: {exc}")
    except OSError as exc:
        return _emit_error(f"cannot read manifest: {exc}")
    except json.JSONDecodeError as exc:
        return _emit_error(f"manifest is not valid JSON: {exc}")

    payload = {
        "tape_digest": verdict.tape_digest,
        "verdicts": [
            {"property_name": v.property_name, "holds": bool(v.holds)}
            for v in verdict.verdicts
        ],
        "verdict_digest": verdict.verdict_digest(),
    }
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")

    if all(v.holds for v in verdict.verdicts):
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
