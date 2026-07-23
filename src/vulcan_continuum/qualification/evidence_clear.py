"""Evidence-completeness clear gate (wave-0 fail-closed).

Recording stub evidence-bundle / disconnected-verifier attempts is allowed for
observability, but recordings alone MUST NOT clear
``evidence_completeness_ungated``. Clearing requires the explicit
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

EVIDENCE_COMPLETENESS_BLOCKER_ID = "evidence_completeness_ungated"
EVIDENCE_PACKAGE_SCHEMA = "vulcan.qualification_evidence.v1"


def verify_evidence_completeness_package(package_root: Path | str) -> dict[str, Any]:
    """Verify a disconnected evidence-completeness package without clearing readiness.

    The verifier is intentionally independent of the registry.  It checks the
    outer manifest, every listed file digest, the sealed bundle manifest, the
    disconnected verifier report, and the tamper probe.  A verified package is
    durable evidence, not a qualification decision; the Wave-0 clear API still
    remains fail-closed until the production provenance and policy gates exist.
    """
    root = Path(package_root)
    manifest_path = root / "MANIFEST.json"

    def refuse(message: str, reason: str) -> None:
        raise QualificationReadinessError(
            message,
            reason=reason,
            blockers=qualification_blockers(),
        )

    if not manifest_path.is_file():
        refuse(
            f"evidence-completeness manifest not found: {manifest_path}",
            "evidence_manifest_missing",
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise QualificationReadinessError(
            f"evidence-completeness manifest unreadable: {manifest_path}",
            reason="evidence_manifest_corrupt",
            blockers=qualification_blockers(),
        ) from exc
    if not isinstance(manifest, dict):
        refuse("evidence-completeness manifest must be a JSON object", "evidence_manifest_invalid")
    if manifest.get("schema") != EVIDENCE_PACKAGE_SCHEMA:
        refuse("unsupported evidence-completeness manifest schema", "evidence_manifest_schema")
    if manifest.get("blocker_id") != EVIDENCE_COMPLETENESS_BLOCKER_ID:
        refuse("evidence package is for the wrong blocker", "evidence_manifest_blocker_mismatch")
    if manifest.get("qualified_claim") is not False:
        refuse(
            "evidence-completeness package must explicitly carry qualified_claim=false",
            "evidence_manifest_claim_inflation",
        )

    listed = manifest.get("files")
    if not isinstance(listed, list) or not listed:
        refuse("evidence-completeness manifest must list files", "evidence_manifest_files_missing")

    actual_digests: dict[str, str] = {}
    root_resolved = root.resolve()
    for item in listed:
        if not isinstance(item, dict):
            refuse("evidence-completeness manifest contains a non-object file entry", "evidence_manifest_file_invalid")
        relative = str(item.get("path", "")).strip()
        expected = str(item.get("sha256", "")).strip().lower()
        path_parts = Path(relative).parts
        if not relative or relative.startswith("/") or ".." in path_parts:
            refuse(f"invalid evidence-completeness relative path: {relative!r}", "evidence_manifest_path_invalid")
        path = root / relative
        resolved = path.resolve()
        if path.is_symlink() or not resolved.is_relative_to(root_resolved):
            refuse(
                f"evidence-completeness file escapes package root: {relative}",
                "evidence_manifest_path_invalid",
            )
        if relative in actual_digests:
            refuse(
                f"duplicate evidence-completeness file entry: {relative}",
                "evidence_manifest_file_duplicate",
            )
        if not path.is_file():
            refuse(f"evidence-completeness file missing: {relative}", "evidence_file_missing")
        digest = _sha256_file(path)
        if len(expected) != 64 or digest != expected:
            refuse(f"evidence-completeness digest mismatch: {relative}", "evidence_digest_mismatch")
        actual_digests[relative] = digest

    gate_evidence = manifest.get("clear_api_evidence")
    if not isinstance(gate_evidence, dict):
        refuse("evidence package lacks clear_api_evidence", "evidence_attestation_missing")
    for boolean_key in (
        "release_evidence_attested",
        "disconnected_verifier_attested",
        "tamper_rejection_attested",
    ):
        if gate_evidence.get(boolean_key) is not True:
            refuse(
                f"evidence package lacks {boolean_key}=true",
                "evidence_attestation_missing",
            )
    for evidence_key, suffix in (
        ("sealed_bundle_digest", "bundle/manifest.json"),
        ("disconnected_verifier_digest", "disconnected_verifier_report.json"),
        ("tamper_probe_digest", "tamper_probe.json"),
    ):
        expected = str(gate_evidence.get(evidence_key, "")).strip().lower()
        matching = [digest for path, digest in actual_digests.items() if path.endswith(suffix)]
        if not expected or expected not in matching:
            refuse(
                f"evidence clear_api_evidence mismatch: {evidence_key}",
                "evidence_clear_digest_reference_invalid",
            )

    completeness = manifest.get("completeness")
    try:
        completeness_score = float(completeness.get("score", -1)) if isinstance(completeness, dict) else -1.0
    except (TypeError, ValueError):
        completeness_score = -1.0
    if completeness_score != 1.0:
        refuse(
            "evidence package completeness score must be exactly 1.0",
            "evidence_completeness_incomplete",
        )
    return {
        "package_root": str(root),
        "manifest_path": str(manifest_path),
        "file_count": len(actual_digests),
        "all_file_digests_verified": True,
        "qualified_claim": False,
        "blocker_id": EVIDENCE_COMPLETENESS_BLOCKER_ID,
        "completeness_score": completeness_score,
        "note": "package integrity and completeness evidence verified; readiness remains blocked by Wave-0 clear policy",
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class EvidenceGateAttempt:
    """One recorded evidence-completeness / sealed-bundle gate attempt."""

    attempt_id: str
    suite_id: str
    recorded_at: datetime
    sealed_bundle_digest: str = ""
    disconnected_verifier_digest: str = ""
    release_gate_passed: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.attempt_id.strip():
            raise ValueError("evidence attempt_id is required")
        if not self.suite_id.strip():
            raise ValueError("evidence suite_id is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("evidence recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "suite_id": self.suite_id,
            "recorded_at": self.recorded_at.isoformat(),
            "sealed_bundle_digest": self.sealed_bundle_digest,
            "disconnected_verifier_digest": self.disconnected_verifier_digest,
            "release_gate_passed": self.release_gate_passed,
            "notes": self.notes,
        }


@dataclass
class EvidenceGateRegistry:
    """In-memory registry of evidence-gate attempts (does not clear blockers)."""

    _attempts: list[EvidenceGateAttempt] = field(default_factory=list)

    def record(self, attempt: EvidenceGateAttempt) -> EvidenceGateAttempt:
        """Record an attempt. Does not clear ``evidence_completeness_ungated``."""
        self._attempts.append(attempt)
        return attempt

    def attempts(self) -> tuple[EvidenceGateAttempt, ...]:
        return tuple(self._attempts)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._attempts),
            "attempt_ids": [a.attempt_id for a in self._attempts],
            "clears_evidence_completeness_blocker": False,
            "blocker_id": EVIDENCE_COMPLETENESS_BLOCKER_ID,
            "note": (
                "recordings alone do not clear evidence_completeness_ungated; "
                "use clear_evidence_completeness_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_evidence_recordings(
    registry: EvidenceGateRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop the evidence blocker."""
    _ = registry.attempts()
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == EVIDENCE_COMPLETENESS_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "evidence_completeness_ungated blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="evidence_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_evidence_completeness_with_evidence(
    registry: EvidenceGateRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``evidence_completeness_ungated``.

    Wave-0 stub: refuses unless evidence is complete. Registry recordings alone
    are never sufficient. Does not fake-clear blockers.
    """
    evidence = dict(evidence or {})
    attempts = registry.attempts()
    release_attested = bool(evidence.get("release_evidence_attested"))
    verifier_digest = str(evidence.get("disconnected_verifier_digest", "")).strip()
    sealed_digest = str(evidence.get("sealed_bundle_digest", "")).strip()
    incomplete_reasons: list[str] = []
    package_root = str(evidence.get("package_root", "")).strip()
    if package_root:
        try:
            package_report = verify_evidence_completeness_package(package_root)
            if not package_report["all_file_digests_verified"]:
                incomplete_reasons.append("evidence_package_not_verified")
        except QualificationReadinessError as exc:
            incomplete_reasons.append(f"evidence_package_invalid:{exc.reason}")
    if not attempts:
        incomplete_reasons.append("no_evidence_gate_attempts_recorded")
    if not release_attested:
        incomplete_reasons.append("release_evidence_not_attested")
    if not verifier_digest:
        incomplete_reasons.append("missing_disconnected_verifier_digest")
    if not sealed_digest:
        incomplete_reasons.append("missing_sealed_bundle_digest")
    incomplete = [
        a.attempt_id
        for a in attempts
        if (
            not a.sealed_bundle_digest.strip()
            or not a.disconnected_verifier_digest.strip()
            or not a.release_gate_passed
        )
    ]
    if incomplete:
        incomplete_reasons.append(f"incomplete_evidence_attempts:{','.join(incomplete)}")

    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear evidence_completeness_ungated without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="evidence_gate_incomplete",
        blockers=blockers,
    )


def record_stub_evidence_gate_attempt(
    registry: EvidenceGateRegistry,
    *,
    attempt_id: str,
    suite_id: str = "release-evidence-stub",
    sealed_bundle_digest: str = "",
    disconnected_verifier_digest: str = "",
    release_gate_passed: bool = False,
) -> EvidenceGateAttempt:
    """Helper to record a stub evidence-gate attempt (does not clear blockers)."""
    return registry.record(
        EvidenceGateAttempt(
            attempt_id=attempt_id,
            suite_id=suite_id,
            recorded_at=datetime.now(timezone.utc),
            sealed_bundle_digest=sealed_bundle_digest,
            disconnected_verifier_digest=disconnected_verifier_digest,
            release_gate_passed=release_gate_passed,
        )
    )
