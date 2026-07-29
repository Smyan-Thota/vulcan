"""Completeness scoreboard gate (P17.1) — which blockers have digest-verified evidence.

This is the machine gate the Qualification Endgame converges on. It walks an
evidence tree of qualification-evidence packages, re-verifies every listed
file digest, and reports which of the six classic readiness blockers have at
least one valid (digest-verified) evidence package. It measures evidence
*presence*; it never decides qualification — ``qualified`` is always False.

The gate is intentionally narrower than
``vulcan_continuum.qualification.evidence_clear.verify_evidence_completeness_package``:
it checks the manifest schema, the ``blocker_id``, and a digest-walk of every
listed file. It does not enforce ``clear_api_evidence`` attestation triples or a
completeness score. Bad packages are reported, never raised on.

Context: src/vulcan_continuum/qualification/completeness_gate.py — completeness scoreboard gate.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.qualification.evidence_clear import EVIDENCE_PACKAGE_SCHEMA
from vulcan_continuum.qualification.readiness import qualification_blockers

_CLASSIC_BLOCKER_IDS: tuple[str, ...] = tuple(
    b.blocker_id for b in qualification_blockers()
)

_BLOCKER_STATUS_NO_EVIDENCE = "no_evidence"
_BLOCKER_STATUS_EVIDENCE_INVALID = "evidence_invalid"
_BLOCKER_STATUS_EVIDENCE_RECORDED = "evidence_recorded"


class PackageReport(BaseModel):
    """One evidence package as the gate sees it."""

    model_config = ConfigDict(frozen=True)

    path: str
    blocker_id: str
    created_at: str
    valid: bool
    reason: str
    file_count: int


class ScanResult(BaseModel):
    """Result of scanning an evidence tree."""

    model_config = ConfigDict(frozen=True)

    packages: tuple[PackageReport, ...]
    unknown_blocker_ids: tuple[str, ...]


class CompletenessVerdict(BaseModel):
    """Per-blocker evidence-presence verdict. Never qualifies."""

    model_config = ConfigDict(frozen=True)

    per_blocker: dict[str, str]
    unknown_blocker_ids: tuple[str, ...]
    complete: bool
    qualified: Literal[False] = False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inspect_package(pkg_dir: Path, manifest_path: Path) -> PackageReport:
    """Inspect one package; never raise — return an invalid report on any failure."""
    path_str = str(pkg_dir)

    def report(
        *,
        blocker_id: str = "",
        created_at: str = "",
        valid: bool,
        reason: str,
        file_count: int = 0,
    ) -> PackageReport:
        return PackageReport(
            path=path_str,
            blocker_id=blocker_id,
            created_at=created_at,
            valid=valid,
            reason=reason,
            file_count=file_count,
        )

    try:
        raw = manifest_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return report(valid=False, reason="manifest_unreadable")

    try:
        manifest = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return report(valid=False, reason="manifest_malformed_json")
    if not isinstance(manifest, dict):
        return report(valid=False, reason="manifest_not_object")

    blocker_id_raw = manifest.get("blocker_id")
    blocker_id = blocker_id_raw if isinstance(blocker_id_raw, str) else ""
    created_at_raw = manifest.get("created_at", "")
    created_at = created_at_raw if isinstance(created_at_raw, str) else ""

    if manifest.get("schema") != EVIDENCE_PACKAGE_SCHEMA:
        return report(
            blocker_id=blocker_id,
            created_at=created_at,
            valid=False,
            reason="manifest_schema_unsupported",
        )
    if not blocker_id or not blocker_id.strip():
        return report(
            created_at=created_at,
            valid=False,
            reason="blocker_id_missing",
        )

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return report(
            blocker_id=blocker_id,
            created_at=created_at,
            valid=False,
            reason="files_missing",
        )

    root_resolved = pkg_dir.resolve()
    seen: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason="file_entry_not_object",
                file_count=len(files),
            )
        rel = item.get("path")
        expected = item.get("sha256")
        if not isinstance(rel, str) or not rel.strip():
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason="file_path_missing",
                file_count=len(files),
            )
        if not isinstance(expected, str):
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason="file_digest_missing",
                file_count=len(files),
            )
        expected = expected.strip().lower()
        path_parts = Path(rel).parts
        if rel.startswith("/") or ".." in path_parts:
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason=f"file_path_invalid:{rel}",
                file_count=len(files),
            )
        if rel in seen:
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason=f"file_duplicate:{rel}",
                file_count=len(files),
            )
        seen.add(rel)
        file_path = pkg_dir / rel
        if not file_path.is_file():
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason=f"file_missing:{rel}",
                file_count=len(files),
            )
        resolved = file_path.resolve()
        if not resolved.is_relative_to(root_resolved):
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason=f"file_path_escapes_root:{rel}",
                file_count=len(files),
            )
        actual = _sha256_file(file_path)
        if len(expected) != 64 or actual != expected:
            return report(
                blocker_id=blocker_id,
                created_at=created_at,
                valid=False,
                reason=f"digest_mismatch:{rel}",
                file_count=len(files),
            )

    return report(
        blocker_id=blocker_id,
        created_at=created_at,
        valid=True,
        reason="",
        file_count=len(files),
    )


def scan_evidence_packages(root: Path) -> ScanResult:
    """Walk ``<root>/*/MANIFEST.json`` and report each package's validity.

    A missing root yields an empty result (never an error). Bad packages are
    reported as invalid; the scan never raises on them. A package whose
    ``blocker_id`` is not one of the six classic ids is still valid when its
    digests walk, and its id is collected into ``unknown_blocker_ids``.
    """
    root_path = Path(root)
    if not root_path.is_dir():
        return ScanResult(packages=(), unknown_blocker_ids=())

    classic = set(_CLASSIC_BLOCKER_IDS)
    reports: list[PackageReport] = []
    unknown: set[str] = set()
    for child in sorted(root_path.iterdir()):
        if not child.is_dir():
            continue
        manifest_path = child / "MANIFEST.json"
        if not manifest_path.is_file():
            continue
        pkg_report = _inspect_package(child, manifest_path)
        reports.append(pkg_report)
        if (
            pkg_report.valid
            and pkg_report.blocker_id
            and pkg_report.blocker_id not in classic
        ):
            unknown.add(pkg_report.blocker_id)

    reports.sort(key=lambda r: r.path)
    return ScanResult(
        packages=tuple(reports),
        unknown_blocker_ids=tuple(sorted(unknown)),
    )


def completeness_verdict(scan: ScanResult) -> CompletenessVerdict:
    """Map each classic blocker to an evidence-presence status.

    For each classic id: any valid package ⇒ ``evidence_recorded``; only invalid
    packages ⇒ ``evidence_invalid``; no packages ⇒ ``no_evidence``. ``complete``
    requires all six at ``evidence_recorded``. ``qualified`` is always False.
    """
    per_blocker: dict[str, str] = {}
    for blocker_id in _CLASSIC_BLOCKER_IDS:
        packages = [p for p in scan.packages if p.blocker_id == blocker_id]
        if not packages:
            per_blocker[blocker_id] = _BLOCKER_STATUS_NO_EVIDENCE
        elif any(p.valid for p in packages):
            per_blocker[blocker_id] = _BLOCKER_STATUS_EVIDENCE_RECORDED
        else:
            per_blocker[blocker_id] = _BLOCKER_STATUS_EVIDENCE_INVALID
    complete = all(
        status == _BLOCKER_STATUS_EVIDENCE_RECORDED
        for status in per_blocker.values()
    )
    return CompletenessVerdict(
        per_blocker=per_blocker,
        unknown_blocker_ids=scan.unknown_blocker_ids,
        complete=complete,
        qualified=False,
    )
