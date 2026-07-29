#!/usr/bin/env python3
"""CCR reproduction-kit vendored verifier (P15.1).

A single-file, dependency-light verifier for a sealed CCR proof bundle. It
reimplements, in miniature, the exact integrity checks that
``vulcan_continuum.evidence.bundle.DisconnectedVerifier`` and
``vulcan_continuum.evidence.log.EvidenceLog`` perform: a manifest-digest walk,
an artifact-digest walk, an Ed25519 signature check over the manifest digest,
and the evidence-log hash-chain check. It imports ONLY the standard library
and ``cryptography`` -- no ``pydantic``, no ``vulcan_continuum`` -- so a
stranger can copy this one file plus a sealed bundle onto a second machine
and confirm the evidence is independently reproducible without the repo.

Usage::

    uv run --with cryptography python repro_kit_verify.py BUNDLE_DIR \
        --key-id KEY_ID --public-key-hex PUBLIC_KEY_HEX

Stdout is exactly one JSON object. On success::

    {"verdict": "pass", "bundle_digest": "<manifest_digest>",
     "host_fingerprint": "<sha256>", "verified_at": "<UTC ISO>"}

On any integrity failure it prints::

    {"verdict": "fail", "reason": "<named reason>"}

and exits 1. It never prints partial-verification output: every check must
pass before the receipt is emitted (fail closed).

Context: scripts/repro_kit_verify.py -- CCR reproduction-kit vendored verifier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# These two constants mirror vulcan_continuum.evidence.log and .bundle exactly.
GENESIS_HASH = "0" * 64
BUNDLE_MANIFEST_SCHEMA = "vulcan_continuum.bundle_manifest.v1"
EVENT_ENVELOPE_SCHEMA = "vulcan_continuum.event_envelope.v1"
EVIDENCE_LOG_SCHEMA = "vulcan_continuum.evidence_log.v1"

_HEX64 = frozenset("0123456789abcdef")


def _canonical_json(payload: Any) -> str:
    """Deterministic JSON text (sorted keys, compact separators, ASCII-only).

    Mirrors ``vulcan_continuum.canonical.canonical_json`` byte-for-byte.
    """
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )


def _content_digest(payload: Any) -> str:
    """SHA-256 hex of canonical-JSON bytes. Mirrors ``content_digest``."""
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fail(reason: str) -> int:
    sys.stdout.write(json.dumps({"verdict": "fail", "reason": reason}) + "\n")
    return 1


def _envelope_canonical(envelope: dict[str, Any]) -> dict[str, Any]:
    """Mirror ``EventEnvelope.to_canonical_dict``.

    The stored JSONL envelope is already ``model_dump(mode="json")`` output, so
    the only transformation ``to_canonical_dict`` applies is normalizing
    ``wall_time`` to the ``...Z`` form. We apply the same replacement
    defensively (no-op when already ``Z``).
    """
    canonical = dict(envelope)
    wall = canonical.get("wall_time")
    if isinstance(wall, str):
        canonical["wall_time"] = wall.replace("+00:00", "Z")
    return canonical


def _record_hash(envelope: dict[str, Any], prev_hash: str, record_seq: int) -> str:
    """Mirror ``EvidenceRecord.compute_record_hash`` exactly."""
    payload = {
        "envelope": _envelope_canonical(envelope),
        "prev_hash": prev_hash,
        "record_seq": record_seq,
        "schema_version": EVIDENCE_LOG_SCHEMA,
    }
    return _content_digest(payload)


def _verify_manifest_digest(manifest: dict[str, Any]) -> str | None:
    """Recompute the manifest digest and compare to the sealed value.

    Returns the recomputed digest on match, or ``None`` on mismatch (or if the
    manifest was never sealed). Mirrors ``BundleManifest.digest_payload`` /
    ``compute_digest`` / ``DisconnectedVerifier._verify_manifest_digest``.
    """
    sealed = manifest.get("manifest_digest")
    if not isinstance(sealed, str):
        return None
    capture_gaps = manifest.get("capture_gaps") or {}
    payload = {
        "artifact_digests": list(manifest.get("artifact_digests") or []),
        "capture_gaps": {
            key: gap.value if hasattr(gap, "value") else gap
            for key, gap in sorted(capture_gaps.items())
        },
        "created_at": manifest.get("created_at"),
        "envelope_schema_version": manifest.get("envelope_schema_version"),
        "evidence_head_hash": manifest.get("evidence_head_hash"),
        "evidence_log_digest": manifest.get("evidence_log_digest"),
        "evidence_log_relpath": manifest.get("evidence_log_relpath"),
        "evidence_record_count": manifest.get("evidence_record_count"),
        "log_schema_version": manifest.get("log_schema_version"),
        "run_id": manifest.get("run_id"),
        "schema_version": manifest.get("schema_version"),
        "trial_id": manifest.get("trial_id"),
    }
    recomputed = _content_digest(payload)
    if recomputed != sealed:
        return None
    return sealed


def _verify_artifacts(root: Path, manifest: dict[str, Any]) -> str | None:
    """Recompute sha256 of every artifact blob; compare to its digest.

    Mirrors ``DisconnectedVerifier._verify_artifacts`` over the
    content-addressed store layout ``artifacts/objects/<digest[:2]>/<digest[2:]>``.
    Returns ``None`` on success or a named failure reason.
    """
    objects = root / "artifacts" / "objects"
    for digest in manifest.get("artifact_digests") or []:
        if not isinstance(digest, str) or len(digest) != 64:
            return f"artifact_digest_malformed:{digest!r}"
        blob = objects / digest[:2] / digest[2:]
        if not blob.is_file():
            return f"artifact_missing:{digest}"
        actual = _sha256_file(blob)
        if actual != digest:
            return f"artifact_digest_mismatch:{digest}"
    return None


def _verify_signature(
    manifest: dict[str, Any], key_id: str, public_key_hex: str
) -> str | None:
    """Verify the Ed25519 detached signature over the manifest digest.

    Mirrors ``Ed25519TrustStore.verify``: the signature's ``key_id`` must match
    the supplied key id, and the raw Ed25519 public key must verify the
    signature over ``manifest_digest.encode("ascii")``. Returns ``None`` on
    success or a named failure reason.
    """
    signature = manifest.get("signature")
    if signature is None:
        return "signature_missing"
    if not isinstance(signature, dict):
        return "signature_malformed"
    if signature.get("algorithm") != "ed25519":
        return f"signature_unsupported_algorithm:{signature.get('algorithm')!r}"
    sig_key_id = signature.get("key_id")
    if sig_key_id != key_id:
        return "signature_key_id_mismatch"
    signature_hex = signature.get("signature_hex")
    manifest_digest = manifest.get("manifest_digest")
    if not isinstance(signature_hex, str) or not isinstance(manifest_digest, str):
        return "signature_malformed"
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )
        from cryptography.exceptions import InvalidSignature

        public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        public_key.verify(
            bytes.fromhex(signature_hex), manifest_digest.encode("ascii")
        )
    except InvalidSignature:
        return "signature_invalid"
    except (ValueError, TypeError):
        return "signature_malformed"
    return None


def _verify_evidence_log(
    root: Path, manifest: dict[str, Any]
) -> str | None:
    """Verify the evidence-log hash chain and that its tip binds to the manifest.

    Mirrors ``EvidenceLog.verify_chain`` (record_seq, prev_hash linkage,
    recomputed record_hash, duplicate-fact detection) plus
    ``DisconnectedVerifier._verify_sealed_log_tip`` (head_hash, record_count,
    and whole-file digest). Returns ``None`` on success or a named reason.
    """
    relpath = manifest.get("evidence_log_relpath", "evidence.jsonl")
    log_path = root / relpath
    if not log_path.is_file():
        return "evidence_log_missing"
    try:
        text = log_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "evidence_log_unreadable"
    lines = [line for line in text.splitlines() if line.strip()]
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return f"evidence_log_corrupt_json:line{line_no}"
        records.append(record)

    expected_prev = GENESIS_HASH
    seen_digests: set[str] = set()
    for index, record in enumerate(records):
        if record.get("record_seq") != index:
            return f"evidence_log_record_seq_mismatch:index{index}"
        if record.get("prev_hash") != expected_prev:
            return f"evidence_log_chain_broken:index{index}"
        envelope = record.get("envelope")
        if not isinstance(envelope, dict):
            return f"evidence_log_record_malformed:index{index}"
        expected_hash = _record_hash(
            envelope,
            record.get("prev_hash"),
            record.get("record_seq"),
        )
        if record.get("record_hash") != expected_hash:
            return f"evidence_log_record_hash_mismatch:index{index}"
        content_digest = envelope.get("content_digest")
        if not isinstance(content_digest, str):
            return f"evidence_log_record_malformed:index{index}"
        if content_digest in seen_digests:
            return f"evidence_log_duplicate_fact:index{index}"
        seen_digests.add(content_digest)
        expected_prev = record.get("record_hash")

    head_hash = expected_prev
    record_count = len(records)
    log_digest = _sha256_file(log_path)
    if manifest.get("evidence_record_count") != record_count:
        return "evidence_log_count_mismatch"
    if manifest.get("evidence_head_hash") != head_hash:
        return "evidence_log_head_hash_mismatch"
    if manifest.get("evidence_log_digest") != log_digest:
        return "evidence_log_digest_mismatch"
    return None


def _host_fingerprint() -> str:
    """sha256 of ``<system>|<machine>|<python_version>`` -- the verifying host."""
    payload = f"{platform.system()}|{platform.machine()}|{platform.python_version()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_bundle(bundle_dir: Path, key_id: str, public_key_hex: str) -> int:
    """Run every check in order; fail closed on the first named failure."""
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.is_file():
        return _fail("manifest_missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return _fail("manifest_unreadable")
    if not isinstance(manifest, dict):
        return _fail("manifest_malformed")

    manifest_digest = _verify_manifest_digest(manifest)
    if manifest_digest is None:
        return _fail("manifest_digest_mismatch")

    artifact_reason = _verify_artifacts(bundle_dir, manifest)
    if artifact_reason is not None:
        return _fail(artifact_reason)

    signature_reason = _verify_signature(manifest, key_id, public_key_hex)
    if signature_reason is not None:
        return _fail(signature_reason)

    log_reason = _verify_evidence_log(bundle_dir, manifest)
    if log_reason is not None:
        return _fail(log_reason)

    receipt = {
        "verdict": "pass",
        "bundle_digest": manifest_digest,
        "host_fingerprint": _host_fingerprint(),
        "verified_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    sys.stdout.write(json.dumps(receipt, sort_keys=True) + "\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify a sealed CCR proof bundle with only stdlib + cryptography.",
    )
    parser.add_argument("bundle_dir", type=Path, help="sealed bundle directory to verify")
    parser.add_argument("--key-id", required=True, help="Ed25519 key id of the public key")
    parser.add_argument(
        "--public-key-hex",
        required=True,
        help="Ed25519 public key as lowercase hex (raw 32-byte key)",
    )
    args = parser.parse_args()

    bundle_dir = Path(args.bundle_dir)
    if not bundle_dir.is_dir():
        return _fail(f"bundle_dir_not_found:{bundle_dir}")
    return verify_bundle(bundle_dir, args.key_id, args.public_key_hex)


if __name__ == "__main__":
    raise SystemExit(main())
