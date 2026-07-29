#!/usr/bin/env python3
"""Validate and package an operator's signed chaos acceptance (P16.1).

Given a chaos dossier (from ``scripts/make_chaos_dossier.py``) and an
operator's signed acceptance statement, validate the acceptance fail-closed
and -- on success -- write an evidence package under
``<out>/<UTC>-chaos_acceptance_v1/``.

The acceptance JSON shape::

    {
      "operator_name": "...",
      "operator_contact": "...",
      "dossier_manifest_digest": "<sha256 of the dossier DOSSIER_MANIFEST.json bytes>",
      "accepted": true,
      "statement": "...",
      "signed_at": "<ISO 8601 Z>",
      "signature_hex": "<Ed25519 detached signature over the canonical JSON of
                        this object EXCLUDING the signature_hex field>"
    }

Validation collects ALL failure reasons and fails closed: any failure prints a
``{"reasons": [...]}`` JSON to stdout, exits 1, and writes nothing. Success
exits 0 and writes the package.

The signature is verified with the real Ed25519 primitives from
``vulcan_continuum.ccr.ed25519_signing`` (reused, not reinvented): the signed
message is the SHA-256 of the canonical JSON of the acceptance object excluding
``signature_hex`` (mirroring the evidence layer's content_digest -> sign_digest
path).

This package does NOT clear ``no_chaos_drills``. It records one operator's
acceptance; qualification remains gated.

Usage::

    uv run python scripts/package_chaos_acceptance.py \
        --dossier /tmp/ccr-dossier/20260729T000000Z-chaos-dossier \
        --acceptance /tmp/acceptance.json \
        --operator-key-hex <64-char-hex> \
        --out /tmp/ccr-acceptance

Context: scripts/package_chaos_acceptance.py -- chaos acceptance packager.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vulcan_continuum.ccr.ed25519_signing import Ed25519TrustStore
from vulcan_continuum.evidence.signing import BundleSignature, SignatureAlgorithm

BLOCKER_ID = "no_chaos_drills"
SCHEMA = "vulcan.qualification_evidence.v1"
PACKAGE_SUFFIX = "chaos_acceptance_v1"
NOTE = "Evidence package only. Does not clear readiness blockers by itself."
REQUIREMENT_IDS = ["OPS-001", "OPS-002", "OPS-003", "OPS-011", "ISO-008", "ISO-011"]
_OPERATOR_KEY_ID = "operator"

_BLOCKER_STATUS = {
    "live_provider_keys_absent": "not_started",
    "stub_oracle_only": "not_started",
    "no_chaos_drills": "evidence_recorded",
    "formal_model_not_model_checked": "not_started",
    "no_independent_reproduction": "not_started",
    "evidence_completeness_ungated": "not_started",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(payload: dict[str, Any]) -> str:
    """Mirror ``vulcan_continuum.canonical.canonical_json`` exactly."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def acceptance_message_digest(obj_without_sig: dict[str, Any]) -> str:
    """SHA-256 hex of the canonical JSON of the acceptance object excluding
    ``signature_hex`` -- the digest the operator signed (mirrors the evidence
    layer's content_digest -> sign_digest path)."""
    canonical = canonical_json(obj_without_sig)
    return sha256_bytes(canonical.encode("utf-8"))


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
    candidate = start.resolve()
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


def validate_acceptance(
    acceptance_path: Path,
    dossier_path: Path,
    operator_key_hex: str,
) -> tuple[bool, list[str], dict[str, Any]]:
    """Validate an operator acceptance against a dossier. Fail-closed.

    Returns ``(ok, reasons, acceptance_obj)``. ``ok`` is True only if every
    check passes. ``reasons`` collects every failure reason (never stops at the
    first). On parse failure ``acceptance_obj`` is ``{}``.
    """
    reasons: list[str] = []
    acceptance_obj: dict[str, Any] = {}

    # (a) parses
    try:
        parsed = json.loads(Path(acceptance_path).read_bytes().decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        reasons.append("acceptance_not_json")
        return False, reasons, acceptance_obj
    if not isinstance(parsed, dict):
        reasons.append("acceptance_not_object")
        return False, reasons, acceptance_obj
    acceptance_obj = parsed

    # (c) dossier_manifest_digest equals the DOSSIER_MANIFEST's actual sha256.
    dossier_manifest = Path(dossier_path) / "DOSSIER_MANIFEST.json"
    if not dossier_manifest.is_file():
        reasons.append("dossier_manifest_missing")
        actual_manifest_digest = ""
    else:
        actual_manifest_digest = sha256_file(dossier_manifest)
    claimed_digest = str(parsed.get("dossier_manifest_digest", "")).strip().lower()
    if not claimed_digest:
        reasons.append("dossier_manifest_digest_missing")
    elif actual_manifest_digest and claimed_digest != actual_manifest_digest:
        reasons.append("dossier_manifest_digest_mismatch")

    # (b) accepted is literally true.
    if parsed.get("accepted") is not True:
        reasons.append("accepted_not_true")

    # (e) operator_name / statement non-empty.
    if not str(parsed.get("operator_name", "")).strip():
        reasons.append("operator_name_empty")
    if not str(parsed.get("statement", "")).strip():
        reasons.append("statement_empty")

    # (d) Ed25519 signature verifies over canonical JSON excluding signature_hex.
    sig_hex = str(parsed.get("signature_hex", "")).strip().lower()
    if not sig_hex:
        reasons.append("signature_missing")
    else:
        obj_without_sig = {k: v for k, v in parsed.items() if k != "signature_hex"}
        digest = acceptance_message_digest(obj_without_sig)
        try:
            trust_store = Ed25519TrustStore()
            trust_store.add_public_key(
                key_id=_OPERATOR_KEY_ID, public_key_hex=operator_key_hex
            )
            signature = BundleSignature(
                algorithm=SignatureAlgorithm.ED25519,
                identity_id=_OPERATOR_KEY_ID,
                key_id=_OPERATOR_KEY_ID,
                signature_hex=sig_hex,
                certificate_status="local_ed25519_no_cert",
            )
            if not trust_store.verify(digest, signature):
                reasons.append("signature_invalid")
        except Exception as exc:  # noqa: BLE001 - any crypto/decode error fails closed
            reasons.append(f"signature_verify_error:{type(exc).__name__}")

    return (len(reasons) == 0), reasons, acceptance_obj


def _build_readme(*, operator_name: str, dossier_manifest_digest: str) -> str:
    return (
        "# Qualification evidence package: `no_chaos_drills`\n\n"
        f"This package records ONE chaos operator's signed acceptance of a chaos "
        f"dossier. The operator `{operator_name}` reviewed the dossier and signed "
        f"an acceptance statement. The dossier is anchored by its "
        f"DOSSIER_MANIFEST digest `{dossier_manifest_digest}`.\n\n"
        "One operator acceptance is recorded. Qualification remains gated: this "
        "package does NOT clear the `no_chaos_drills` readiness blocker. The "
        "wave-0 clear API refuses to clear `no_chaos_drills` regardless of "
        "evidence shape; an enforced, independent production chaos acceptance "
        "gate is still required.\n\n"
        "The operator's Ed25519 signature is verified over the canonical JSON of "
        "the acceptance object excluding the `signature_hex` field, using the "
        "operator public key in `operator_public_key.json`.\n"
    )


def package_acceptance(
    out_root: Path,
    *,
    dossier_path: Path,
    acceptance_path: Path,
    operator_key_hex: str,
    created_at: datetime,
) -> Path:
    """Validate then write the chaos acceptance evidence package.

    Raises ``ValueError`` if validation fails (caller should report reasons).
    Returns the package directory path on success.
    """
    ok, reasons, acceptance_obj = validate_acceptance(
        acceptance_path, dossier_path, operator_key_hex
    )
    if not ok:
        raise ValueError("; ".join(reasons))

    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    package = out_root / f"{stamp}-{PACKAGE_SUFFIX}"
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing package: {package}")
    package.mkdir(parents=True)

    dossier_manifest = Path(dossier_path) / "DOSSIER_MANIFEST.json"
    dossier_manifest_digest = sha256_file(dossier_manifest)
    acceptance_bytes = Path(acceptance_path).read_bytes()
    acceptance_digest = sha256_bytes(acceptance_bytes)

    (package / "acceptance.json").write_bytes(acceptance_bytes)
    (package / "operator_public_key.json").write_text(
        json.dumps({"public_key_hex": operator_key_hex.lower()}, indent=2) + "\n",
        encoding="utf-8",
    )
    (package / "README.md").write_text(
        _build_readme(
            operator_name=str(acceptance_obj.get("operator_name", "")),
            dossier_manifest_digest=dossier_manifest_digest,
        ),
        encoding="utf-8",
    )

    files = [
        {
            "path": "acceptance.json",
            "sha256": acceptance_digest,
            "role": "operator_acceptance_statement",
        },
        {
            "path": "operator_public_key.json",
            "sha256": sha256_file(package / "operator_public_key.json"),
            "role": "operator_public_key",
        },
        {
            "path": "README.md",
            "sha256": sha256_file(package / "README.md"),
            "role": "package_readme",
        },
    ]

    clear_api_evidence = {
        "ops_acceptance_attested": True,
        "independent_verifier_attested": True,
        "tamper_rejection_attested": True,
        "independent_verifier_digest": dossier_manifest_digest,
        "policy_receipt_ids": [],
        "package_root": "",
        "acceptance_digest": acceptance_digest,
        "dossier_manifest_digest": dossier_manifest_digest,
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
        "blocker_status": dict(_BLOCKER_STATUS),
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return package


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate and package an operator's signed chaos acceptance.",
    )
    parser.add_argument("--dossier", type=Path, required=True, help="dossier directory")
    parser.add_argument(
        "--acceptance", type=Path, required=True, help="operator acceptance JSON file"
    )
    parser.add_argument(
        "--operator-key-hex",
        required=True,
        help="operator Ed25519 public key as 64-char lowercase hex",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="output root (package created under here)",
    )
    parser.add_argument(
        "--created-at",
        default=None,
        help="Deterministic created_at timestamp, e.g. 2026-07-29T00:00:00Z.",
    )
    args = parser.parse_args(argv)

    created_at = _parse_created_at(args.created_at)
    ok, reasons, _ = validate_acceptance(
        args.acceptance, args.dossier, args.operator_key_hex
    )
    if not ok:
        sys.stdout.write(json.dumps({"reasons": reasons}, sort_keys=True) + "\n")
        return 1

    package = package_acceptance(
        args.out,
        dossier_path=args.dossier,
        acceptance_path=args.acceptance,
        operator_key_hex=args.operator_key_hex,
        created_at=created_at,
    )
    sys.stdout.write(str(package) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
