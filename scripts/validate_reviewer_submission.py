#!/usr/bin/env python3
"""P14.1: fail-closed intake validator for human reviewer label submissions.

A malformed or partial reviewer submission is rejected with explicit named
reasons BEFORE it can reach the scorer (``score_reviewer_submissions``).  All
failures are collected; the validator never stops at the first problem.

The on-disk packet layout, the label JSON shape, and the allowed value domains
are derived from ``vulcan_continuum.evaluation`` (``write_reviewer_packets``,
``verify_reviewer_packet_set``, ``AGREEMENT_FIELDS``, ``ALLOWED_REVIEW_LABELS``)
and are not re-implemented here.

CLI:
    python scripts/validate_reviewer_submission.py \
        --packet-dir P --submission REVIEWER_ID=PATH

The ``REVIEWER_ID=PATH`` convention matches ``scripts/score_reviewer_agreement.py``.

Output contract (deterministic, keys sorted):
    * Success: a receipt JSON object is written to stdout and the process exits
      0.  The receipt is a single line:
          {"packet_count": n, "packet_dir_digest": ..., "reviewer_id": ...,
           "submission_digest": ...}
      - ``packet_dir_digest`` is the sha256 over the newline-joined sorted
        per-file sha256 digests of the packet dir's ``*.packet.json`` files.
      - ``submission_digest`` is the sha256 of the submission file bytes.
    * Failure: ``{"valid": false, "reasons": [...]}`` is written to STDERR and
      the process exits 1.  Reasons are deduplicated and ordered by first
      occurrence.  (Success goes to stdout; failure goes to stderr.)

Pure stdlib plus ``vulcan_continuum.evaluation`` reusable helpers only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from vulcan_continuum.evaluation import (
    AGREEMENT_FIELDS,
    ALLOWED_REVIEW_LABELS,
    ReviewerPacketError,
    verify_reviewer_packet_set,
)

EXPECTED_LABEL_KEYS = ("reviewer_id", "vignette_id", *AGREEMENT_FIELDS)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _packet_dir_digest(packet_dir: Path) -> str:
    packet_files = sorted(packet_dir.glob("*.packet.json"))
    digests = sorted(_sha256_file(path) for path in packet_files)
    return hashlib.sha256("\n".join(digests).encode("utf-8")).hexdigest()


def _validate(
    packet_dir: Path,
    reviewer_id: str,
    submission_path: Path,
) -> tuple[list[str], int]:
    reasons: list[str] = []

    def add(reason: str) -> None:
        if reason not in reasons:
            reasons.append(reason)

    reviewer_id_norm = reviewer_id.strip()
    if not reviewer_id_norm:
        add("reviewer_id_empty")

    # Check 1: packet dir exists and contains the expected manifest/files.
    packet_count = 0
    expected_ids: tuple[str, ...] = ()
    try:
        result = verify_reviewer_packet_set(packet_dir)
        manifest = result["manifest"]
        packet_count = int(result["packet_count"])
        expected_ids = tuple(str(value).strip() for value in manifest.get("expected_vignette_ids", []))
    except ReviewerPacketError as exc:
        add(exc.reason)

    expected_set = set(expected_ids)

    # Check 2: submission file exists, parses as JSON, and is the array container
    # the scorer expects.
    raw = None
    if not submission_path.exists():
        add("submission_file_missing")
    else:
        try:
            raw = json.loads(submission_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            add("submission_corrupt")
    if raw is not None and not isinstance(raw, list):
        add("submission_not_array")

    # Checks 3-6: per-label and per-id invariants, collected across all entries.
    seen_ids: list[str] = []
    if isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                add("label_not_object")
                continue
            if set(entry.keys()) != set(EXPECTED_LABEL_KEYS):
                add("label_shape_invalid")
            declared = str(entry.get("reviewer_id", "")).strip()
            if reviewer_id_norm and declared != reviewer_id_norm:
                add("reviewer_id_mismatch")
            for field in AGREEMENT_FIELDS:
                value = str(entry.get(field, "")).strip()
                if value not in ALLOWED_REVIEW_LABELS[field]:
                    add("label_domain_invalid")
                    break
            seen_ids.append(str(entry.get("vignette_id", "")).strip())

        counts: dict[str, int] = {}
        for vid in seen_ids:
            counts[vid] = counts.get(vid, 0) + 1

        if expected_set:
            missing = expected_set - set(seen_ids)
            if missing:
                add("missing_packet_id")
            if any(vid in expected_set and count > 1 for vid, count in counts.items()):
                add("duplicate_packet_id")
            unknown = set(seen_ids) - expected_set
            if unknown:
                add("unknown_packet_id")

    return reasons, packet_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet-dir", type=Path, required=True)
    parser.add_argument(
        "--submission",
        required=True,
        metavar="REVIEWER_ID=PATH",
        help="one reviewer's label file, as REVIEWER_ID=PATH",
    )
    args = parser.parse_args()

    reviewer_id, separator, path = args.submission.partition("=")
    if not separator:
        print(json.dumps({"valid": False, "reasons": ["submission_arg_malformed"]}), file=sys.stderr)
        return 1

    submission_path = Path(path)
    reasons, packet_count = _validate(args.packet_dir, reviewer_id, submission_path)

    if reasons:
        print(json.dumps({"valid": False, "reasons": reasons}, sort_keys=True), file=sys.stderr)
        return 1

    receipt = {
        "reviewer_id": reviewer_id.strip(),
        "packet_count": packet_count,
        "packet_dir_digest": _packet_dir_digest(args.packet_dir),
        "submission_digest": hashlib.sha256(submission_path.read_bytes()).hexdigest(),
    }
    print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
