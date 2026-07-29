#!/usr/bin/env python3
"""P14.2: wrap two validated human-reviewer label submissions plus the
preregistered scorer's agreement report into a qualification evidence
package -- the machine half of the human-reviewer gate.

This is the evidence *recording* path, not a clear path. The package never
clears a readiness blocker; it records that two independent human reviewers
submitted labels and that the preregistered scorer ran on them.

Validation is reused from P14.1 (``scripts/validate_reviewer_submission.py``)
via importlib -- the importable ``_validate`` and ``_packet_dir_digest``
helpers are called in-process, never shelled out and never re-implemented.
Scoring reuses ``vulcan_continuum.evaluation.score_reviewer_submissions``.

The human-reviewer gate has no ``blocker_id`` in
``vulcan_continuum/qualification/readiness.py`` (the six classic blockers do
not include it). Per the P14.2 spec, the gate identifier is taken from the
D-005 materials (``planning/execution/STATUS.md``: "Human reviewer labels")
as ``human_reviewer_labels`` and mapped explicitly in the manifest note.

CLI::

    python scripts/package_reviewer_evidence.py \
        --packet-dir P \
        --submission REVIEWER_ID=PATH --submission REVIEWER_ID=PATH \
        --out PATH [--created-at ISO]

Exactly two ``--submission`` arguments are required. Output is written under
``<out>/<UTC>-reviewer_labels_v1/``. Existing packages are never overwritten.

Exit codes:
    0  package written and self-verified clean
    1  validation, independence, scoring, or self-verification failure

Context: scripts/package_reviewer_evidence.py -- reviewer evidence packager.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vulcan_continuum.evaluation import score_reviewer_submissions
from vulcan_continuum.evaluation.reviewer_agreement import (
    EVL_W0_REQUIREMENT_ID,
    ReviewerAgreementError,
)

SCHEMA = "vulcan.qualification_evidence.v1"
PACKAGE_SUFFIX = "reviewer_labels_v1"
NOTE = (
    "Evidence package only. Does not clear readiness blockers by itself. "
    "blocker_id 'human_reviewer_labels' maps to the D-005 human-reviewer gate "
    "(Gate W0 / experiment EXP-W0-CLAIM-TAXONOMY-001); this gate has no entry "
    "in qualification_blockers() in readiness.py and is recorded here by "
    "explicit manifest note per the P14.2 spec."
)
BLOCKER_ID = "human_reviewer_labels"
REQUIREMENT_IDS = [EVL_W0_REQUIREMENT_ID]

# blocker_status: the six classic blockers verbatim from the reference
# (artifacts/qualification-evidence/20260729T172815Z-csr_formal_v1/MANIFEST.json)
# plus this package's blocker set to "evidence_recorded".
_REFERENCE_BLOCKER_STATUS = {
    "live_provider_keys_absent": "not_started",
    "stub_oracle_only": "evidence_recorded",
    "no_chaos_drills": "not_started",
    "formal_model_not_model_checked": "evidence_recorded",
    "no_independent_reproduction": "not_started",
    "evidence_completeness_ungated": "not_started",
}

_HERE = Path(__file__).resolve().parent
_VALIDATOR_PATH = _HERE / "validate_reviewer_submission.py"


def _load_validator_module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "validate_reviewer_submission", _VALIDATOR_PATH
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load validator module: {_VALIDATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_VALIDATOR = _load_validator_module()
_validate_submission = _VALIDATOR._validate
_packet_dir_digest = _VALIDATOR._packet_dir_digest


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
    candidate = Path(start).resolve()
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


def _parse_submission_arg(value: str) -> tuple[str, Path]:
    reviewer_id, separator, path = value.partition("=")
    if not separator or not reviewer_id.strip() or not path.strip():
        raise argparse.ArgumentTypeError(
            "--submission must use REVIEWER_ID=PATH with non-empty id and path"
        )
    return reviewer_id.strip(), Path(path)


def _build_readme(
    *,
    reviewer_ids: tuple[str, str],
    agreement_failed: bool,
    packet_dir_digest: str,
) -> str:
    rid_a, rid_b = reviewer_ids
    status_line = (
        "The preregistered scorer reported exact agreement at or above the "
        "registered minimum (exact_agreement_rate >= 1.0)."
        if not agreement_failed
        else "The preregistered scorer reported agreement BELOW the registered "
        "minimum (exact_agreement_rate < 1.0); disagreements are retained in "
        "the agreement report. The package is written honestly with "
        "agreement_failed=true and the CLI exits 1 so automation notices."
    )
    return (
        "# Qualification evidence package: human reviewer labels\n\n"
        "This package records TWO independent human-reviewer label submissions "
        f"for the W0 claim-taxonomy experiment, plus the preregistered scorer's "
        f"agreement report. Reviewer identities are pseudonymous ids "
        f"(`{rid_a}`, `{rid_b}`); no real reviewer names or contacts are stored.\n\n"
        f"{status_line}\n\n"
        "Qualification remains gated. This package does NOT clear any readiness "
        "blocker: the wave-0 clear API remains fail-closed, and the "
        "human-reviewer gate has no `blocker_id` in `readiness.py` (it is "
        "recorded here by explicit manifest note as `human_reviewer_labels`). "
        "The packet directory is anchored by its digest "
        f"`{packet_dir_digest}` (sha256 over the newline-joined sorted per-file "
        "sha256 digests of the packet dir's `*.packet.json` files, per P14.1).\n\n"
        "Both reviewer submissions were re-validated through P14.1's intake "
        "validator before packaging. Reviewer identities are pseudonymous ids.\n"
    )


def _digest_walk(package: Path) -> dict[str, Any]:
    """Re-walk the package MANIFEST and verify every listed file digest.

    Returns a report dict. ``all_file_digests_verified`` is True only if every
    listed file exists and its recomputed sha256 matches the manifest entry.
    """
    manifest_path = package / "MANIFEST.json"
    report: dict[str, Any] = {
        "package_root": str(package),
        "manifest_path": str(manifest_path),
        "all_file_digests_verified": False,
        "file_count": 0,
        "mismatches": [],
    }
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        report["error"] = "manifest_unreadable"
        return report
    listed = manifest.get("files")
    if not isinstance(listed, list):
        report["error"] = "manifest_files_not_list"
        return report
    report["file_count"] = len(listed)
    mismatches: list[str] = []
    for item in listed:
        if not isinstance(item, dict):
            mismatches.append("non_object_file_entry")
            continue
        relative = str(item.get("path", "")).strip()
        expected = str(item.get("sha256", "")).strip().lower()
        path = package / relative
        if not path.is_file():
            mismatches.append(f"missing:{relative}")
            continue
        actual = _sha256_file(path)
        if len(expected) != 64 or actual != expected:
            mismatches.append(f"digest_mismatch:{relative}")
    report["mismatches"] = mismatches
    report["all_file_digests_verified"] = len(mismatches) == 0
    return report


def package_reviewer_evidence(
    out_root: Path,
    *,
    packet_dir: Path,
    submissions: tuple[tuple[str, Path], tuple[str, Path]],
    created_at: datetime,
) -> tuple[Path, int]:
    """Validate, score, and write the reviewer evidence package.

    Returns ``(package_path, exit_code)``. ``exit_code`` is 0 on a clean
    self-verify, 1 when validation, independence, scoring, or self-verification
    fails. Nothing is written on validation or independence failure; a package
    IS written on scoring failure (with ``agreement_failed=true``) before the
    process exits 1.
    """
    out_root = Path(out_root)
    (rid_a, path_a), (rid_b, path_b) = submissions

    # Step a: re-validate BOTH submissions via P14.1's imported validator.
    reasons: list[str] = []
    packet_count = 0
    for rid, path in submissions:
        sub_reasons, count = _validate_submission(packet_dir, rid, path)
        if count > packet_count:
            packet_count = count
        for reason in sub_reasons:
            if reason not in reasons:
                reasons.append(reason)
    if reasons:
        sys.stderr.write(
            json.dumps({"valid": False, "reasons": reasons}, sort_keys=True) + "\n"
        )
        return Path(), 1

    # Step b: independence floor -- refuse equal reviewer ids.
    if rid_a == rid_b:
        sys.stderr.write(
            json.dumps(
                {"valid": False, "reasons": ["duplicate_reviewer_id"]},
                sort_keys=True,
            )
            + "\n"
        )
        return Path(), 1

    # Step c: run the preregistered scorer at its own default minimum (1.0).
    label_files = {rid_a: path_a, rid_b: path_b}
    agreement_failed = False
    agreement_report: dict[str, Any]
    try:
        report = score_reviewer_submissions(packet_dir, label_files)
        agreement_report = report.to_dict()
    except ReviewerAgreementError as exc:
        agreement_failed = True
        # Record honestly: re-run below the threshold to capture the real
        # agreement rates so the package records outcomes, not just an error.
        try:
            base_report = score_reviewer_submissions(
                packet_dir, label_files, minimum_exact_rate=0.0
            )
            agreement_report = base_report.to_dict()
        except ReviewerAgreementError as exc2:
            agreement_report = {
                "schema": "vulcan_continuum.reviewer_agreement.v1",
                "agreement_failed": True,
                "error_reason": str(exc2),
                "error_reason_code": exc2.reason,
            }
        agreement_report = dict(agreement_report)
        agreement_report["agreement_failed"] = True
        agreement_report["failure_reason"] = str(exc)
        agreement_report["failure_reason_code"] = exc.reason

    # Step d: write the package.
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    package = out_root / f"{stamp}-{PACKAGE_SUFFIX}"
    if package.exists():
        sys.stderr.write(
            json.dumps(
                {"valid": False, "reasons": ["package_exists"]},
                sort_keys=True,
            )
            + "\n"
        )
        return Path(), 1
    package.mkdir(parents=True)

    p_digest = _packet_dir_digest(packet_dir)
    packet_digest_payload = {
        "schema": "vulcan_continuum.reviewer_packet_digest.v1",
        "packet_dir_digest": p_digest,
        "packet_count": packet_count,
        "rule": "sha256 over newline-joined sorted per-file sha256 digests of *.packet.json",
    }
    (package / "packet_digest.json").write_text(
        json.dumps(packet_digest_payload, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )

    # Copies of both submissions, named by reviewer id.
    sub_a_name = f"{rid_a}.labels.json"
    sub_b_name = f"{rid_b}.labels.json"
    (package / sub_a_name).write_bytes(Path(path_a).read_bytes())
    (package / sub_b_name).write_bytes(Path(path_b).read_bytes())

    (package / "agreement_report.json").write_text(
        json.dumps(agreement_report, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )

    readme_text = _build_readme(
        reviewer_ids=(rid_a, rid_b),
        agreement_failed=agreement_failed,
        packet_dir_digest=p_digest,
    )
    (package / "README.md").write_text(readme_text, encoding="utf-8")

    agreement_digest = _sha256_file(package / "agreement_report.json")

    files = [
        {
            "path": sub_a_name,
            "sha256": _sha256_file(package / sub_a_name),
            "role": "reviewer_submission",
            "reviewer_id": rid_a,
        },
        {
            "path": sub_b_name,
            "sha256": _sha256_file(package / sub_b_name),
            "role": "reviewer_submission",
            "reviewer_id": rid_b,
        },
        {
            "path": "agreement_report.json",
            "sha256": agreement_digest,
            "role": "agreement_report",
        },
        {
            "path": "packet_digest.json",
            "sha256": _sha256_file(package / "packet_digest.json"),
            "role": "packet_digest",
        },
        {
            "path": "README.md",
            "sha256": _sha256_file(package / "README.md"),
            "role": "package_readme",
        },
    ]

    blocker_status = dict(_REFERENCE_BLOCKER_STATUS)
    blocker_status[BLOCKER_ID] = "evidence_recorded"

    clear_api_evidence = {
        "two_reviewer_labels_attested": True,
        "agreement_report_digest": agreement_digest,
        "packet_dir_digest": p_digest,
    }

    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": _repo_commit_for(out_root),
        "qualified_claim": False,
        "note": NOTE,
        "blocker_id": BLOCKER_ID,
        "requirement_ids": list(REQUIREMENT_IDS),
        "clear_api_evidence": clear_api_evidence,
        "files": files,
        "blocker_status": blocker_status,
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    # Step e: self-verify via digest walk.
    walk = _digest_walk(package)
    sys.stdout.write(json.dumps(walk, sort_keys=True) + "\n")
    if not walk.get("all_file_digests_verified"):
        return package, 1
    if agreement_failed:
        return package, 1
    return package, 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet-dir", type=Path, required=True)
    parser.add_argument(
        "--submission",
        action="append",
        required=True,
        metavar="REVIEWER_ID=PATH",
        type=_parse_submission_arg,
        help="one reviewer's label file, as REVIEWER_ID=PATH (exactly 2 required)",
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--created-at",
        default=None,
        help="Deterministic created_at timestamp, e.g. 2026-07-29T00:00:00Z.",
    )
    args = parser.parse_args(argv)

    if args.submission is None or len(args.submission) != 2:
        sys.stderr.write(
            json.dumps(
                {"valid": False, "reasons": ["submission_count_not_two"]},
                sort_keys=True,
            )
            + "\n"
        )
        return 1

    created_at = _parse_created_at(args.created_at)
    package, exit_code = package_reviewer_evidence(
        args.out,
        packet_dir=args.packet_dir,
        submissions=(args.submission[0], args.submission[1]),
        created_at=created_at,
    )
    if exit_code == 0 and package:
        sys.stdout.write(str(package) + "\n")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
