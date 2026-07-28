#!/usr/bin/env python3
"""CCR command-line recorder (P2.4).

Record a fixture run into a sealed CCR proof bundle and print a single JSON
object describing the result. Optionally sign the bundle with a fresh
ephemeral Ed25519 key and emit the key id + public key so a disconnected
verifier can confirm the bundle with nothing but the bundle directory and that
public key.

Usage::

    uv run python scripts/ccr_record.py --fixture f3 --out <bundle_dir> [--sign]

Stdout is exactly one JSON object::

    {"bundle_dir": str, "tape_digest": str, "key_id": str|null,
     "public_key_hex": str|null}

Diagnostics, if ever needed, go to stderr only.

Context: scripts/ccr_record.py -- CCR CLI recorder.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey
from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.recorder import record_fixture_run


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Record a fixture run into a sealed CCR proof bundle.",
    )
    parser.add_argument("--fixture", default="f3", help="fixture id to record (default: f3)")
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="bundle output directory (created if missing)",
    )
    parser.add_argument(
        "--sign",
        action="store_true",
        help="sign the bundle with a fresh ephemeral Ed25519 key",
    )
    args = parser.parse_args()

    bundle_dir = Path(args.out)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    result = record_fixture_run(args.fixture, bundle_dir)
    tape = result.tape

    key_id: str | None = None
    public_key_hex: str | None = None
    key: Ed25519SigningKey | None = None
    if args.sign:
        key = Ed25519SigningKey.generate()
        key_id = key.key_id
        public_key_hex = key.public_key_hex()

    seal_tape_bundle(tape, bundle_dir, key=key)

    payload = {
        "bundle_dir": str(bundle_dir),
        "tape_digest": tape.tape_digest(),
        "key_id": key_id,
        "public_key_hex": public_key_hex,
    }
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
