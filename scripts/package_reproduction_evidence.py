#!/usr/bin/env python3
"""Package reproduction receipts as no_independent_reproduction evidence (P15.2).

Validate reproduction receipts returned from second machines (produced by the
P15.1 vendored verifier) and package them as honest ``no_independent_reproduction``
evidence. The kit is the integrity anchor: a tampered kit invalidates every
receipt. Same-machine receipts are LABELED, not refused -- a kit built and
"reproduced" on one machine is honest smoke evidence, not independent
reproduction, so the package never claims ``independent_host_attested`` on that
basis. Qualification remains gated (``qualified_claim=false``,
``blocker_status`` ``evidence_recorded``).

Usage::

    uv run python scripts/package_reproduction_evidence.py \\
        --kit PATH --receipt PATH [--receipt PATH ...] \\
        --out PATH [--created-at ISO]

Stdout is exactly one JSON object. On success::

    {"ok": true, "package": "<path>", "receipts": N, "same_host": M,
     "independent_host_attested": <bool>, "digest_walk": "clean"}

On any failure it prints a reasons JSON and exits 1; nothing is written.

Context: scripts/package_reproduction_evidence.py -- P15.2 reproduction-receipt packager.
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

SCHEMA = "vulcan.qualification_evidence.v1"
BLOCKER_ID = "no_independent_reproduction"
PACKAGE_SUFFIX = "reproduction_v2"
REQUIREMENT_IDS = ["EVL-015", "PRV-009", "PRV-010"]
NOTE = "Reproduction-receipt evidence only; independent host provenance remains external."

REPO_ROOT = Path(__file__).resolve().parents[1]
VENDORED_VERIFIER = REPO_ROOT / "scripts" / "repro_kit_verify.py"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_host_fingerprint():
    """Import the vendored verifier's _host_fingerprint so this machine's
    fingerprint uses the identical rule. Falls back to the one-liner if the
    module cannot be imported."""
    try:
        spec = importlib.util.spec_from_file_location(
            "_repro_kit_verify", VENDORED_VERIFIER
        )
        if spec is not None and spec.loader is not None:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module._host_fingerprint
    except Exception:
        pass
    import platform

    def _fallback() -> str:
        payload = f"{platform.system()}|{platform.machine()}|{platform.python_version()}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    return _fallback


def _parse_iso(value: str) -> datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        raise ValueError("verified_at must include a timezone")
    return dt.astimezone(timezone.utc)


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


def _repo_commit() -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _verify_kit(kit_dir: Path) -> tuple[list[str], str | None, str | None]:
    """Verify the kit's KIT_MANIFEST digest-walk. Returns (reasons, kit_manifest_digest, bundle_digest).

    kit_manifest_digest is sha256 of KIT_MANIFEST.json bytes; bundle_digest is the
    sealed manifest_digest from the kit bundle's manifest.json.
    """
    reasons: list[str] = []
    kit_manifest_path = kit_dir / "KIT_MANIFEST.json"
    if not kit_manifest_path.is_file():
        return ["kit_manifest_missing"], None, None
    kit_manifest_bytes = kit_manifest_path.read_bytes()
    try:
        kit_manifest = json.loads(kit_manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return ["kit_manifest_unreadable"], None, None
    if not isinstance(kit_manifest, dict) or not kit_manifest:
        return ["kit_manifest_empty_or_malformed"], None, None
    for rel, expected in kit_manifest.items():
        path = kit_dir / rel
        if not path.is_file():
            reasons.append(f"kit_file_missing:{rel}")
            continue
        actual = _sha256_file(path)
        if actual != expected:
            reasons.append(f"kit_digest_mismatch:{rel}")
    kit_manifest_digest = hashlib.sha256(kit_manifest_bytes).hexdigest()
    bundle_manifest_path = kit_dir / "bundle" / "manifest.json"
    bundle_digest: str | None = None
    if not bundle_manifest_path.is_file():
        reasons.append("kit_bundle_manifest_missing")
    else:
        try:
            bundle_manifest = json.loads(
                bundle_manifest_path.read_text(encoding="utf-8")
            )
            sealed = bundle_manifest.get("manifest_digest")
            if isinstance(sealed, str) and len(sealed) == 64:
                bundle_digest = sealed
            else:
                reasons.append("kit_bundle_manifest_digest_missing")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            reasons.append("kit_bundle_manifest_unreadable")
    return reasons, kit_manifest_digest, bundle_digest


def _validate_receipt(
    receipt_path: Path, expected_bundle_digest: str | None
) -> tuple[list[str], dict[str, Any] | None]:
    """Collect ALL failure reasons for one receipt. Returns (reasons, parsed_or_None)."""
    reasons: list[str] = []
    if not receipt_path.is_file():
        return [f"receipt_file_missing:{receipt_path}"], None
    try:
        text = receipt_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [f"receipt_unreadable:{receipt_path}"], None
    try:
        receipt = json.loads(text)
    except json.JSONDecodeError:
        return [f"receipt_not_json:{receipt_path}"], None
    if not isinstance(receipt, dict):
        return [f"receipt_not_object:{receipt_path}"], None
    if receipt.get("verdict") != "pass":
        reasons.append(f"receipt_verdict_not_pass:{receipt.get('verdict')!r}")
    bundle_digest = receipt.get("bundle_digest")
    if expected_bundle_digest is None:
        reasons.append("receipt_bundle_digest_no_anchor")
    elif bundle_digest != expected_bundle_digest:
        reasons.append(
            f"receipt_bundle_digest_mismatch:{bundle_digest!r}!={expected_bundle_digest!r}"
        )
    verified_at = receipt.get("verified_at")
    if not isinstance(verified_at, str):
        reasons.append("receipt_verified_at_missing")
    else:
        try:
            _parse_iso(verified_at)
        except ValueError:
            reasons.append(f"receipt_verified_at_not_iso:{verified_at!r}")
    host_fp = receipt.get("host_fingerprint")
    if not isinstance(host_fp, str) or len(host_fp) != 64:
        reasons.append(f"receipt_host_fingerprint_not_64_hex:{host_fp!r}")
    else:
        if not all(c in "0123456789abcdef" for c in host_fp):
            reasons.append(f"receipt_host_fingerprint_not_hex:{host_fp!r}")
    return reasons, receipt if not reasons else None


def _role(relative_path: str) -> str:
    if relative_path.endswith("README.md"):
        return "reproduction_instructions"
    if relative_path.startswith("receipt_") and relative_path.endswith(".json"):
        return "reproduction_receipt"
    if relative_path == "kit_anchor.json":
        return "evidence_artifact"
    return "evidence_artifact"


def _build_readme(*, receipts: int, same_host: int, independent_host_attested: bool) -> str:
    return (
        "# Reproduction-receipt evidence package\n\n"
        f"This package records {receipts} reproduction receipt(s) returned from "
        f"second-machine runs of the vendored verifier against a sealed CCR "
        f"reproduction kit. {same_host} of {receipts} receipt(s) were produced on "
        f"the same machine that built the kit (same_host=true); those are honest "
        f"smoke evidence, not independent reproduction. "
        f"independent_host_attested={str(independent_host_attested).lower()}.\n\n"
        "The kit is the integrity anchor: a tampered kit invalidates every "
        "receipt. Each receipt's bundle_digest must equal the kit bundle's sealed "
        "manifest_digest.\n\n"
        "Qualification remains gated. This package carries "
        "qualified_claim=false and blocker_status evidence_recorded; it does not "
        "clear no_independent_reproduction.\n"
    )


def _build_kit_anchor(
    *, kit_path: str, kit_manifest_digest: str, bundle_digest: str
) -> dict[str, Any]:
    return {
        "kit_path": kit_path,
        "kit_manifest_digest": kit_manifest_digest,
        "bundle_digest": bundle_digest,
    }


def _write_package(
    out_root: Path,
    *,
    kit_path: str,
    kit_manifest_digest: str,
    bundle_digest: str,
    receipts: list[dict[str, Any]],
    same_host_flags: list[bool],
    created_at: datetime,
) -> tuple[Path, dict[str, Any]]:
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    package = out_root / f"{stamp}-{PACKAGE_SUFFIX}"
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")
    package.mkdir(parents=True)

    receipt_entries: list[dict[str, Any]] = []
    for index, receipt in enumerate(receipts):
        rel = f"receipt_{index}.json"
        dest = package / rel
        dest.write_text(
            json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        receipt_entries.append(
            {
                "path": rel,
                "sha256": _sha256_file(dest),
                "role": _role(rel),
                "same_host": same_host_flags[index],
            }
        )

    kit_anchor = _build_kit_anchor(
        kit_path=kit_path,
        kit_manifest_digest=kit_manifest_digest,
        bundle_digest=bundle_digest,
    )
    kit_anchor_path = package / "kit_anchor.json"
    kit_anchor_path.write_text(
        json.dumps(kit_anchor, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    kit_anchor_entry = {
        "path": "kit_anchor.json",
        "sha256": _sha256_file(kit_anchor_path),
        "role": _role("kit_anchor.json"),
    }

    same_host_count = sum(1 for flag in same_host_flags if flag)
    independent_host_attested = any(not flag for flag in same_host_flags)

    readme_text = _build_readme(
        receipts=len(receipts),
        same_host=same_host_count,
        independent_host_attested=independent_host_attested,
    )
    readme_path = package / "README.md"
    readme_path.write_text(readme_text, encoding="utf-8")
    readme_entry = {
        "path": "README.md",
        "sha256": _sha256_file(readme_path),
        "role": _role("README.md"),
    }

    files = [readme_entry, kit_anchor_entry, *receipt_entries]

    clear_api_evidence: dict[str, Any] = {
        "sealed_challenge_attested": False,
        "independent_lab_attested": False,
        "tamper_rejection_attested": False,
        "sealed_fixture_digest": "",
        "independent_lab_digest": "",
        "access_policy_digest": "",
        "tamper_probe_digest": "",
        "independent_host_attested": independent_host_attested,
        "kit_manifest_digest": kit_manifest_digest,
        "bundle_digest": bundle_digest,
    }

    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": _repo_commit(),
        "qualified_claim": False,
        "note": NOTE,
        "blocker_id": BLOCKER_ID,
        "requirement_ids": list(REQUIREMENT_IDS),
        "clear_api_evidence": clear_api_evidence,
        "files": files,
        "blocker_status": {
            "live_provider_keys_absent": "not_started",
            "stub_oracle_only": "evidence_recorded",
            "no_chaos_drills": "not_started",
            "formal_model_not_model_checked": "not_started",
            "no_independent_reproduction": "evidence_recorded",
            "evidence_completeness_ungated": "not_started",
        },
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return package, manifest


def _digest_walk_own_manifest(package: Path) -> tuple[bool, list[str]]:
    """Recompute sha256 of every file listed in our MANIFEST; compare."""
    manifest_path = package / "MANIFEST.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False, ["own_manifest_unreadable"]
    reasons: list[str] = []
    for entry in manifest.get("files", []):
        rel = entry.get("path")
        expected = entry.get("sha256")
        path = package / rel
        if not path.is_file():
            reasons.append(f"own_file_missing:{rel}")
            continue
        actual = _sha256_file(path)
        if actual != expected:
            reasons.append(f"own_digest_mismatch:{rel}")
    return (len(reasons) == 0, reasons)


def package_reproduction_evidence(
    *,
    kit: Path,
    receipts: list[Path],
    out: Path,
    created_at: str | None = None,
) -> int:
    host_fingerprint = _load_host_fingerprint()
    this_host = host_fingerprint()

    kit_reasons, kit_manifest_digest, bundle_digest = _verify_kit(Path(kit))
    if kit_reasons:
        sys.stdout.write(
            json.dumps({"ok": False, "stage": "kit_anchor", "reasons": kit_reasons})
            + "\n"
        )
        return 1

    all_receipt_reasons: list[str] = []
    parsed_receipts: list[dict[str, Any]] = []
    for receipt_path in receipts:
        reasons, parsed = _validate_receipt(receipt_path, bundle_digest)
        if reasons:
            all_receipt_reasons.extend(reasons)
        if parsed is not None:
            parsed_receipts.append(parsed)
    if all_receipt_reasons:
        sys.stdout.write(
            json.dumps(
                {"ok": False, "stage": "receipts", "reasons": all_receipt_reasons}
            )
            + "\n"
        )
        return 1

    if not parsed_receipts:
        sys.stdout.write(
            json.dumps({"ok": False, "stage": "receipts", "reasons": ["no_valid_receipts"]})
            + "\n"
        )
        return 1

    same_host_flags = [
        receipt.get("host_fingerprint") == this_host
        for receipt in parsed_receipts
    ]
    same_host_count = sum(1 for flag in same_host_flags if flag)
    independent_host_attested = any(not flag for flag in same_host_flags)

    created_dt = _parse_created_at(created_at)
    package, _manifest = _write_package(
        out,
        kit_path=str(kit),
        kit_manifest_digest=kit_manifest_digest,
        bundle_digest=bundle_digest,
        receipts=parsed_receipts,
        same_host_flags=same_host_flags,
        created_at=created_dt,
    )

    clean, walk_reasons = _digest_walk_own_manifest(package)
    if not clean:
        sys.stdout.write(
            json.dumps(
                {"ok": False, "stage": "self_verify", "reasons": walk_reasons}
            )
            + "\n"
        )
        return 1

    result = {
        "ok": True,
        "package": str(package),
        "receipts": len(parsed_receipts),
        "same_host": same_host_count,
        "independent_host_attested": independent_host_attested,
        "digest_walk": "clean",
    }
    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, required=True, help="path to the reproduction kit directory")
    parser.add_argument(
        "--receipt",
        type=Path,
        action="append",
        required=True,
        help="path to a receipt JSON (repeatable, >=1)",
    )
    parser.add_argument("--out", type=Path, required=True, help="output root directory")
    parser.add_argument(
        "--created-at",
        default=None,
        help="deterministic created_at timestamp, e.g. 2026-07-29T17:28:15Z",
    )
    args = parser.parse_args(argv)
    return package_reproduction_evidence(
        kit=args.kit,
        receipts=args.receipt,
        out=args.out,
        created_at=args.created_at,
    )


if __name__ == "__main__":
    raise SystemExit(main())
