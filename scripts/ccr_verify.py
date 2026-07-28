#!/usr/bin/env python3
"""CCR command-line verifier (P2.4).

Verify a sealed CCR proof bundle from the command line. With nothing but the
bundle directory and (optionally) a public key id + hex, this proves the
bundle is untampered and re-executes to the recorded outcome.

Usage::

    uv run python scripts/ccr_verify.py <bundle_dir> \
        [--key-id <id> --public-key-hex <hex>]

Stdout is exactly one JSON object::

    {"signature_status": str, "reexecution_ok": bool, "mismatch_count": int}

On a caught ``BundleVerificationError`` / ``CcrError`` (tamper or structural
failure) it prints ``{"error": str(exc)}`` and exits 1. A partial key
specification (exactly one of ``--key-id`` / ``--public-key-hex``) also prints
``{"error": ...}`` and exits 1, rather than silently verifying unsigned.
Exit 0 requires the crypto path to pass with no exception AND
``reexecution_ok`` to be true; otherwise exit 1.

Context: scripts/ccr_verify.py -- CCR CLI verifier.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulcan_continuum.ccr.certified_verify import certified_verify
from vulcan_continuum.ccr.ed25519_signing import Ed25519TrustStore
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import BundleVerificationError


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify a sealed CCR proof bundle.",
    )
    parser.add_argument("bundle_dir", type=Path, help="sealed bundle directory to verify")
    parser.add_argument(
        "--key-id",
        default=None,
        help="Ed25519 key id of the public key to verify against",
    )
    parser.add_argument(
        "--public-key-hex",
        default=None,
        help="Ed25519 public key as lowercase hex (raw 32-byte key)",
    )
    args = parser.parse_args()

    bundle_dir = Path(args.bundle_dir)

    # Fail closed on a partial key specification: exactly one of --key-id /
    # --public-key-hex supplied means the caller meant to verify a signature
    # but forgot the other half. Verifying unsigned would mask that with a
    # misleading "absent" pass, so refuse instead.
    key_args = [args.key_id, args.public_key_hex]
    if any(key_args) and not all(key_args):
        missing = "--public-key-hex" if args.key_id is not None else "--key-id"
        sys.stdout.write(
            json.dumps(
                {"error": f"partial key specification: --key-id and --public-key-hex must be supplied together (missing {missing})"},
                sort_keys=True,
            )
            + "\n"
        )
        return 1

    trust_store: Ed25519TrustStore | None = None
    if args.key_id is not None and args.public_key_hex is not None:
        trust_store = Ed25519TrustStore()
        trust_store.add_public_key(
            key_id=args.key_id, public_key_hex=args.public_key_hex
        )

    try:
        result = certified_verify(bundle_dir, trust_store=trust_store)
    except (BundleVerificationError, CcrError) as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}, sort_keys=True) + "\n")
        return 1

    payload = {
        "signature_status": result.signature_status,
        "reexecution_ok": bool(result.reexecution_ok),
        "mismatch_count": len(result.mismatches),
    }
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    if result.reexecution_ok:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
