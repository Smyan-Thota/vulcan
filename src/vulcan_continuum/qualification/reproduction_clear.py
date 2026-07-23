"""Independent-reproduction clear gate (wave-0 fail-closed).

Recording stub sealed-challenge / reproduction attempts is allowed for
observability, but recordings alone MUST NOT clear
``no_independent_reproduction``. Clearing requires the explicit
evidence-backed API — which refuses incomplete / stub evidence in wave-0.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from vulcan_continuum.qualification.readiness import (
    QualificationBlocker,
    QualificationReadinessError,
    qualification_blockers,
)

INDEPENDENT_REPRODUCTION_BLOCKER_ID = "no_independent_reproduction"
REPRODUCTION_PACKAGE_SCHEMA = "vulcan.qualification_evidence.v1"


def verify_reproduction_evidence_package(package_root: Path | str) -> dict[str, Any]:
    """Verify a sealed-challenge package without clearing the reproduction gate."""
    root = Path(package_root)
    manifest_path = root / "MANIFEST.json"

    def refuse(message: str, reason: str) -> None:
        raise QualificationReadinessError(
            message,
            reason=reason,
            blockers=qualification_blockers(),
        )

    if not manifest_path.is_file():
        refuse("reproduction evidence manifest not found", "reproduction_manifest_missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise QualificationReadinessError(
            "reproduction evidence manifest is corrupt or unreadable",
            reason="reproduction_manifest_corrupt",
            blockers=qualification_blockers(),
        ) from exc
    if not isinstance(manifest, dict):
        refuse("reproduction evidence manifest must be an object", "reproduction_manifest_invalid")
    if manifest.get("schema") != REPRODUCTION_PACKAGE_SCHEMA:
        refuse("unsupported reproduction evidence manifest schema", "reproduction_manifest_schema")
    if manifest.get("blocker_id") != INDEPENDENT_REPRODUCTION_BLOCKER_ID:
        refuse("reproduction evidence package is for the wrong blocker", "reproduction_blocker_mismatch")
    if manifest.get("qualified_claim") is not False:
        refuse("reproduction package must explicitly carry qualified_claim=false", "reproduction_claim_inflation")
    listed = manifest.get("files")
    if not isinstance(listed, list) or not listed:
        refuse("reproduction evidence manifest must list files", "reproduction_files_missing")

    root_resolved = root.resolve()
    actual: dict[str, str] = {}
    for item in listed:
        if not isinstance(item, dict):
            refuse("reproduction file entry must be an object", "reproduction_file_invalid")
        relative = str(item.get("path", "")).strip()
        expected = str(item.get("sha256", "")).strip().lower()
        path = root / relative
        if (
            not relative
            or relative.startswith("/")
            or ".." in Path(relative).parts
            or path.is_symlink()
            or not path.resolve().is_relative_to(root_resolved)
            or not path.is_file()
        ):
            refuse(f"invalid or missing reproduction evidence file: {relative!r}", "reproduction_path_invalid")
        if relative in actual:
            refuse(f"duplicate reproduction evidence file: {relative}", "reproduction_file_duplicate")
        digest = _sha256_file(path)
        if len(expected) != 64 or digest != expected:
            refuse(f"reproduction evidence digest mismatch: {relative}", "reproduction_digest_mismatch")
        actual[relative] = digest

    gate = manifest.get("clear_api_evidence")
    if not isinstance(gate, dict):
        refuse("reproduction package lacks clear_api_evidence", "reproduction_attestation_missing")
    for key in ("sealed_challenge_attested", "independent_lab_attested", "tamper_rejection_attested"):
        if gate.get(key) is not True:
            refuse(f"reproduction package lacks {key}=true", "reproduction_attestation_missing")
    for key, suffix in (
        ("sealed_fixture_digest", "challenge/fixture.json"),
        ("independent_lab_digest", "independent_lab_report.json"),
        ("access_policy_digest", "access_policy.json"),
        ("tamper_probe_digest", "tamper_probe.json"),
    ):
        expected = str(gate.get(key, "")).strip().lower()
        if not expected or expected not in [digest for path, digest in actual.items() if path.endswith(suffix)]:
            refuse(f"reproduction clear_api_evidence mismatch: {key}", "reproduction_reference_invalid")
    verdict = manifest.get("reproduction_verdict")
    if not isinstance(verdict, dict) or verdict.get("passed") is not True:
        refuse("reproduction package verdict is not passed", "reproduction_not_passed")
    return {
        "package_root": str(root),
        "manifest_path": str(manifest_path),
        "file_count": len(actual),
        "all_file_digests_verified": True,
        "qualified_claim": False,
        "blocker_id": INDEPENDENT_REPRODUCTION_BLOCKER_ID,
        "reproduction_passed": True,
        "note": "sealed-challenge integrity verified; readiness remains blocked until independent lab provenance is production-qualified",
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class ReproductionAttempt:
    """One recorded independent reproduction / sealed-challenge attempt."""

    attempt_id: str
    challenge_id: str
    recorded_at: datetime
    access_policy_id: str = ""
    sealed_fixture_digest: str = ""
    independent_lab_id: str = ""
    reproduction_passed: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.attempt_id.strip():
            raise ValueError("reproduction attempt_id is required")
        if not self.challenge_id.strip():
            raise ValueError("reproduction challenge_id is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("reproduction recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "challenge_id": self.challenge_id,
            "recorded_at": self.recorded_at.isoformat(),
            "access_policy_id": self.access_policy_id,
            "sealed_fixture_digest": self.sealed_fixture_digest,
            "independent_lab_id": self.independent_lab_id,
            "reproduction_passed": self.reproduction_passed,
            "notes": self.notes,
        }


@dataclass
class ReproductionRegistry:
    """In-memory registry of reproduction attempts (does not clear blockers)."""

    _attempts: list[ReproductionAttempt] = field(default_factory=list)

    def record(self, attempt: ReproductionAttempt) -> ReproductionAttempt:
        """Record an attempt. Does not clear ``no_independent_reproduction``."""
        self._attempts.append(attempt)
        return attempt

    def attempts(self) -> tuple[ReproductionAttempt, ...]:
        return tuple(self._attempts)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._attempts),
            "attempt_ids": [a.attempt_id for a in self._attempts],
            "clears_independent_reproduction_blocker": False,
            "blocker_id": INDEPENDENT_REPRODUCTION_BLOCKER_ID,
            "note": (
                "recordings alone do not clear no_independent_reproduction; "
                "use clear_independent_reproduction_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_reproduction_recordings(
    registry: ReproductionRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop the reproduction blocker."""
    _ = registry.attempts()
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == INDEPENDENT_REPRODUCTION_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "no_independent_reproduction blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="reproduction_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_independent_reproduction_with_evidence(
    registry: ReproductionRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``no_independent_reproduction``.

    Wave-0 stub: refuses unless evidence is complete. Registry recordings alone
    are never sufficient. Does not fake-clear blockers.
    """
    evidence = dict(evidence or {})
    attempts = registry.attempts()
    sealed_attested = bool(evidence.get("sealed_challenge_attested"))
    lab_digest = str(evidence.get("independent_lab_digest", "")).strip()
    policy_digest = str(evidence.get("access_policy_digest", "")).strip()
    incomplete_reasons: list[str] = []
    package_root = str(evidence.get("package_root", "")).strip()
    if package_root:
        try:
            package_report = verify_reproduction_evidence_package(package_root)
            if not package_report["all_file_digests_verified"]:
                incomplete_reasons.append("reproduction_package_not_verified")
        except QualificationReadinessError as exc:
            incomplete_reasons.append(f"reproduction_package_invalid:{exc.reason}")
    if not attempts:
        incomplete_reasons.append("no_reproduction_attempts_recorded")
    if not sealed_attested:
        incomplete_reasons.append("sealed_challenge_not_attested")
    if not lab_digest:
        incomplete_reasons.append("missing_independent_lab_digest")
    if not policy_digest:
        incomplete_reasons.append("missing_access_policy_digest")
    incomplete = [
        a.attempt_id
        for a in attempts
        if (
            not a.access_policy_id.strip()
            or not a.sealed_fixture_digest.strip()
            or not a.independent_lab_id.strip()
            or not a.reproduction_passed
        )
    ]
    if incomplete:
        incomplete_reasons.append(
            f"incomplete_reproduction_attempts:{','.join(incomplete)}"
        )

    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear no_independent_reproduction without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="reproduction_evidence_incomplete",
        blockers=blockers,
    )


def record_stub_reproduction_attempt(
    registry: ReproductionRegistry,
    *,
    attempt_id: str,
    challenge_id: str = "sealed-challenge-stub",
    access_policy_id: str = "",
    sealed_fixture_digest: str = "",
    independent_lab_id: str = "",
    reproduction_passed: bool = False,
) -> ReproductionAttempt:
    """Helper to record a stub reproduction attempt (does not clear blockers)."""
    return registry.record(
        ReproductionAttempt(
            attempt_id=attempt_id,
            challenge_id=challenge_id,
            recorded_at=datetime.now(timezone.utc),
            access_policy_id=access_policy_id,
            sealed_fixture_digest=sealed_fixture_digest,
            independent_lab_id=independent_lab_id,
            reproduction_passed=reproduction_passed,
        )
    )
