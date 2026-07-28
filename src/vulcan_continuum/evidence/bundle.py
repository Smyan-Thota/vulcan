"""Portable evidence bundle manifest and disconnected verifier (PRV-010)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from repair_harness.artifacts import sha256_digest
from vulcan_continuum.canonical import canonical_json, content_digest
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore
from vulcan_continuum.evidence.capture_gap import CaptureGap
from vulcan_continuum.evidence.envelope import EVENT_ENVELOPE_SCHEMA
from vulcan_continuum.evidence.log import (
    EVIDENCE_LOG_SCHEMA,
    GENESIS_HASH,
    EvidenceLog,
    EvidenceLogError,
)
from vulcan_continuum.evidence.signing import (
    BundleSignature,
    BundleVerificationResult,
    LocalTestSigningKey,
    SignatureStatus,
    SignatureTrustStore,
)

BUNDLE_MANIFEST_SCHEMA = "vulcan_continuum.bundle_manifest.v1"


class BundleVerificationError(ValueError):
    """Raised when a portable evidence bundle fails disconnected verification."""


class BundleManifest(BaseModel):
    """Manifest for a portable, tamper-evident evidence bundle."""

    schema_version: str = BUNDLE_MANIFEST_SCHEMA
    trial_id: str
    run_id: str
    created_at: datetime
    evidence_log_relpath: str = "evidence.jsonl"
    artifact_digests: list[str] = Field(default_factory=list)
    capture_gaps: dict[str, CaptureGap] = Field(default_factory=dict)
    envelope_schema_version: str = EVENT_ENVELOPE_SCHEMA
    log_schema_version: str = EVIDENCE_LOG_SCHEMA
    evidence_head_hash: str
    evidence_log_digest: str
    evidence_record_count: int
    manifest_digest: str | None = None
    # Detached signature over manifest_digest (excluded from digest_payload).
    signature: BundleSignature | None = None

    @field_validator("trial_id", "run_id")
    @classmethod
    def _non_empty(cls, value: str, info: Any) -> str:
        if not value or not value.strip():
            raise ValueError(f"{info.field_name} is required")
        return value.strip()

    @field_validator("created_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("created_at must be timezone-aware UTC")
        return value.astimezone(timezone.utc)

    @field_validator("artifact_digests")
    @classmethod
    def _artifact_digest_format(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for digest in value:
            lowered = digest.lower()
            if len(lowered) != 64 or any(c not in "0123456789abcdef" for c in lowered):
                raise ValueError("artifact digest must be 64-char lowercase hex SHA-256")
            normalized.append(lowered)
        return normalized

    @field_validator("evidence_head_hash", "evidence_log_digest")
    @classmethod
    def _sha256_hex(cls, value: str, info: Any) -> str:
        lowered = value.lower()
        if len(lowered) != 64 or any(c not in "0123456789abcdef" for c in lowered):
            raise ValueError(
                f"{info.field_name} must be a 64-char lowercase hex SHA-256"
            )
        return lowered

    @field_validator("evidence_record_count")
    @classmethod
    def _non_negative_count(cls, value: int) -> int:
        if value < 0:
            raise ValueError("evidence_record_count must be >= 0")
        return value

    def digest_payload(self) -> dict[str, Any]:
        return {
            "artifact_digests": list(self.artifact_digests),
            "capture_gaps": {
                key: gap.value for key, gap in sorted(self.capture_gaps.items())
            },
            "created_at": self.created_at.isoformat().replace("+00:00", "Z"),
            "envelope_schema_version": self.envelope_schema_version,
            "evidence_head_hash": self.evidence_head_hash,
            "evidence_log_digest": self.evidence_log_digest,
            "evidence_log_relpath": self.evidence_log_relpath,
            "evidence_record_count": self.evidence_record_count,
            "log_schema_version": self.log_schema_version,
            "run_id": self.run_id,
            "schema_version": self.schema_version,
            "trial_id": self.trial_id,
        }

    def compute_digest(self) -> str:
        return content_digest(self.digest_payload())

    def seal(self) -> BundleManifest:
        digest = self.compute_digest()
        return self.model_copy(update={"manifest_digest": digest})

    def sign(self, key: LocalTestSigningKey) -> BundleManifest:
        """Attach a local-test signature over the sealed manifest digest."""
        sealed = self if self.manifest_digest is not None else self.seal()
        if sealed.manifest_digest is None:
            raise BundleVerificationError("manifest_digest is required before signing")
        # Re-seal to ensure digest matches current payload before signing.
        sealed = sealed.seal()
        assert sealed.manifest_digest is not None
        signature = key.sign_digest(sealed.manifest_digest)
        return sealed.model_copy(update={"signature": signature})

    def to_canonical_dict(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        data["created_at"] = self.created_at.isoformat().replace("+00:00", "Z")
        data["capture_gaps"] = {
            key: gap.value for key, gap in sorted(self.capture_gaps.items())
        }
        if self.signature is None:
            data["signature"] = None
        else:
            data["signature"] = self.signature.model_dump(mode="json")
        return data

    def save(self, bundle_dir: Path | str) -> Path:
        root = Path(bundle_dir)
        root.mkdir(parents=True, exist_ok=True)
        sealed = self.seal()
        # Preserve an existing signature only if it still matches the digest.
        if self.signature is not None and sealed.manifest_digest == self.manifest_digest:
            sealed = sealed.model_copy(update={"signature": self.signature})
        elif self.signature is not None:
            raise BundleVerificationError(
                "refusing to save: signature no longer matches sealed manifest_digest"
            )
        path = root / "manifest.json"
        path.write_text(canonical_json(sealed.to_canonical_dict()) + "\n", encoding="utf-8")
        return path

    @classmethod
    def from_evidence_log(
        cls,
        log: EvidenceLog,
        *,
        trial_id: str,
        run_id: str,
        created_at: datetime,
        artifact_digests: list[str] | None = None,
        capture_gaps: dict[str, CaptureGap] | None = None,
        evidence_log_relpath: str = "evidence.jsonl",
    ) -> BundleManifest:
        """Build an unsealed manifest bound to a sealed evidence-log tip."""
        tip = log.to_manifest_payload()
        log_digest = tip["log_digest"]
        if log_digest is None:
            raise BundleVerificationError(
                "cannot seal bundle without a persisted evidence log"
            )
        return cls(
            trial_id=trial_id,
            run_id=run_id,
            created_at=created_at,
            evidence_log_relpath=evidence_log_relpath,
            artifact_digests=list(artifact_digests or []),
            capture_gaps=dict(capture_gaps or {}),
            evidence_head_hash=tip["head_hash"],
            evidence_log_digest=log_digest,
            evidence_record_count=tip["record_count"],
        )

    @classmethod
    def load(cls, bundle_dir: Path | str) -> BundleManifest:
        path = Path(bundle_dir) / "manifest.json"
        if not path.is_file():
            raise BundleVerificationError(f"bundle manifest not found: {path}")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BundleVerificationError(
                f"bundle manifest unreadable: {path}"
            ) from exc
        return cls.model_validate(raw)


class DisconnectedVerifier:
    """Validate a portable evidence bundle without production network calls."""

    def verify(
        self,
        bundle_dir: Path | str,
        *,
        trust_store: SignatureTrustStore | None = None,
    ) -> BundleVerificationResult:
        root = Path(bundle_dir)
        manifest = BundleManifest.load(root)
        self._verify_manifest_digest(manifest)
        self._verify_schema_versions(manifest)
        log_path = root / manifest.evidence_log_relpath
        if not log_path.is_file():
            raise BundleVerificationError(
                f"evidence log missing: {log_path}"
            )
        try:
            log = EvidenceLog(log_path)
            log.verify_chain()
        except EvidenceLogError as exc:
            raise BundleVerificationError(str(exc)) from exc

        self._verify_sealed_log_tip(manifest, log, log_path)
        self._verify_artifacts(root, manifest)
        self._verify_capture_gaps(manifest)
        return self._verify_signature(manifest, trust_store)

    def _verify_signature(
        self,
        manifest: BundleManifest,
        trust_store: SignatureTrustStore | None,
    ) -> BundleVerificationResult:
        if manifest.signature is None:
            return BundleVerificationResult(
                signature_status=SignatureStatus.ABSENT,
                notes=[
                    "unsigned bundle: integrity verified; signature_status=absent",
                    "valid signature alone must not imply trust (PRV-004)",
                ],
            )
        if trust_store is None:
            raise BundleVerificationError(
                "signature present but no trust_store provided (fail closed)"
            )
        if manifest.manifest_digest is None:
            raise BundleVerificationError("manifest_digest is required")
        if not trust_store.verify(manifest.manifest_digest, manifest.signature):
            raise BundleVerificationError(
                "bundle signature verification failed (fail closed)"
            )
        return BundleVerificationResult(
            signature_status=SignatureStatus.VALID,
            notes=[
                "local test signature verified over manifest_digest",
                "authorization/certificate/freshness remain unchecked (PRV-004)",
            ],
        )

    def _verify_manifest_digest(self, manifest: BundleManifest) -> None:
        if manifest.manifest_digest is None:
            raise BundleVerificationError("manifest_digest is required")
        expected = manifest.compute_digest()
        if manifest.manifest_digest != expected:
            raise BundleVerificationError(
                "manifest_digest mismatch (tampered manifest)"
            )

    def _verify_schema_versions(self, manifest: BundleManifest) -> None:
        if manifest.schema_version != BUNDLE_MANIFEST_SCHEMA:
            raise BundleVerificationError(
                f"unsupported bundle schema: {manifest.schema_version!r}"
            )
        if manifest.envelope_schema_version != EVENT_ENVELOPE_SCHEMA:
            raise BundleVerificationError(
                "unsupported envelope schema version in manifest"
            )
        if manifest.log_schema_version != EVIDENCE_LOG_SCHEMA:
            raise BundleVerificationError(
                "unsupported evidence log schema version in manifest"
            )

    def _verify_sealed_log_tip(
        self,
        manifest: BundleManifest,
        log: EvidenceLog,
        log_path: Path,
    ) -> None:
        tip = log.to_manifest_payload()
        actual_digest = EvidenceLog.file_digest(log_path)
        if tip["log_digest"] != actual_digest:
            raise BundleVerificationError("evidence log digest mismatch")
        if manifest.evidence_record_count != tip["record_count"]:
            raise BundleVerificationError(
                "evidence log truncation/insertion detected "
                f"(sealed count {manifest.evidence_record_count}, "
                f"actual {tip['record_count']})"
            )
        if manifest.evidence_head_hash != tip["head_hash"]:
            raise BundleVerificationError(
                "evidence log head_hash mismatch "
                "(truncation, insertion, or re-tip detected)"
            )
        if manifest.evidence_log_digest != actual_digest:
            raise BundleVerificationError(
                "evidence_log_digest mismatch "
                "(truncation, insertion, or byte mutation detected)"
            )
        if tip["record_count"] == 0 and tip["head_hash"] != GENESIS_HASH:
            raise BundleVerificationError("empty log must retain genesis head_hash")

    def _verify_artifacts(self, root: Path, manifest: BundleManifest) -> None:
        store = ContinuumArtifactStore(root / "artifacts")
        for digest in manifest.artifact_digests:
            if not store.exists(digest):
                raise BundleVerificationError(
                    f"referenced artifact missing: {digest}"
                )
            try:
                payload = store.get_bytes(digest)
            except FileNotFoundError as exc:
                raise BundleVerificationError(
                    f"referenced artifact missing: {digest}"
                ) from exc
            actual = sha256_digest(payload)
            if actual != digest:
                raise BundleVerificationError(
                    f"artifact content digest mismatch for {digest}"
                )

    def _verify_capture_gaps(self, manifest: BundleManifest) -> None:
        for key, gap in manifest.capture_gaps.items():
            if not isinstance(gap, CaptureGap):
                raise BundleVerificationError(
                    f"invalid capture gap for {key!r}: {gap!r}"
                )
