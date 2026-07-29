#!/usr/bin/env python3
"""Build a one-command CCR reproduction kit (P15.1).

Assemble a self-contained directory a stranger can copy to a second machine
and use to verify a sealed CCR bundle WITHOUT the repo, proving the evidence is
independently reproducible (blocker ``no_independent_reproduction``).

The kit contains: a freshly recorded, Ed25519-signed F3 bundle; the public key
material; a single-file vendored verifier (``repro_kit_verify.py``); a README
with the exact second-machine command; and a ``KIT_MANIFEST.json`` per-file
sha256 walk of the whole kit.

Usage::

    uv run python scripts/make_repro_kit.py --out PATH [--seed N] [--created-at ISO]

Stdout is exactly one JSON object::

    {"kit_dir": str, "bundle_digest": str, "key_id": str, "public_key_hex": str}

Context: scripts/make_repro_kit.py -- CCR reproduction-kit builder.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey
from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.recorder import record_fixture_run

REPO_ROOT = Path(__file__).resolve().parents[1]
VENDORED_VERIFIER = REPO_ROOT / "scripts" / "repro_kit_verify.py"


def _sha256_file(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _kit_manifest(kit_dir: Path) -> dict[str, str]:
    """Per-file sha256 walk of the whole kit, excluding KIT_MANIFEST.json itself."""
    manifest: dict[str, str] = {}
    for path in sorted(kit_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(kit_dir).as_posix()
        if rel == "KIT_MANIFEST.json":
            continue
        manifest[rel] = _sha256_file(path)
    return manifest


def _readme(key_id: str, public_key_hex: str) -> str:
    verify_cmd = (
        "uv run --with cryptography python repro_kit_verify.py bundle "
        f"--key-id {key_id} --public-key-hex {public_key_hex}"
    )
    return f"""# CCR reproduction kit

A self-contained directory for verifying a sealed CCR proof bundle on a
second machine, with no access to the source repository.

## Requirements

- Python 3.11 or newer.
- `uv` (https://docs.astral.sh/uv/), or any Python 3.11+ environment with the
  `cryptography` package installed.

## Verify the bundle

From this kit directory, run:

```
{verify_cmd}
```

The verifier prints one JSON object. A passing run looks like:

```
{{"verdict": "pass", "bundle_digest": "...", "host_fingerprint": "...", "verified_at": "..."}}
```

A failing run prints `{{"verdict": "fail", "reason": "..."}}` and exits 1. The
verifier depends only on the Python standard library and `cryptography`; it
does not import the `vulcan_continuum` package or any other repo code.

## What this kit proves

Independent reproduction evidence is recorded: a stranger on a second machine
can confirm the sealed bundle is untampered and its evidence log is intact
using only this kit. Qualification remains gated; this kit alone does not
clear any qualification blocker.
"""


def build_kit(out_dir: Path, *, created_at: str | None = None) -> dict[str, str]:
    """Record, sign, and assemble a reproduction kit under ``out_dir``.

    Returns the kit metadata dict printed to stdout.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if created_at is not None:
        stamp = created_at
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    kit_dir = out_dir / f"ccr-repro-kit-{stamp}"
    if kit_dir.exists():
        shutil.rmtree(kit_dir)
    kit_dir.mkdir(parents=True)

    # (a) record a fresh F3 run into a temp bundle dir.
    with tempfile.TemporaryDirectory(prefix="ccr-kit-bundle-") as tmp:
        tmp_bundle = Path(tmp) / "bundle"
        tmp_bundle.mkdir()
        recording = record_fixture_run("f3", tmp_bundle)
        tape = recording.tape
        # (b) generate an Ed25519 keypair; (c) seal the bundle signed.
        key = Ed25519SigningKey.generate()
        seal_tape_bundle(tape, tmp_bundle, key=key)
        # (d) assemble the kit: the sealed bundle dir, copied.
        bundle_dst = kit_dir / "bundle"
        shutil.copytree(tmp_bundle, bundle_dst)

    # public_key.json
    public_key = {
        "key_id": key.key_id,
        "public_key_hex": key.public_key_hex(),
    }
    (kit_dir / "public_key.json").write_text(
        json.dumps(public_key, sort_keys=True) + "\n", encoding="utf-8"
    )

    # copy of the vendored verifier
    shutil.copyfile(VENDORED_VERIFIER, kit_dir / "repro_kit_verify.py")

    # README with the real key id + public key substituted in
    (kit_dir / "README.md").write_text(
        _readme(key.key_id, key.public_key_hex()), encoding="utf-8"
    )

    # KIT_MANIFEST.json -- per-file sha256 walk of the whole kit (excluding itself)
    kit_manifest = _kit_manifest(kit_dir)
    (kit_dir / "KIT_MANIFEST.json").write_text(
        json.dumps(kit_manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )

    bundle_digest = _bundle_digest(bundle_dst)
    return {
        "kit_dir": str(kit_dir),
        "bundle_digest": bundle_digest,
        "key_id": key.key_id,
        "public_key_hex": key.public_key_hex(),
    }


def _bundle_digest(bundle_dir: Path) -> str:
    """Read the sealed manifest_digest from the bundle (already verified on seal)."""
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    return manifest["manifest_digest"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a one-command CCR reproduction kit.",
    )
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="parent output directory; the kit is created under <out>/ccr-repro-kit-<UTC>/",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="accepted for API symmetry; the F3 fixture seed is fixed by its manifest",
    )
    parser.add_argument(
        "--created-at",
        default=None,
        help="ISO/UTC stamp for the kit directory name (deterministic tests); "
        "e.g. 20260729T000000Z",
    )
    args = parser.parse_args()

    payload = build_kit(args.out, created_at=args.created_at)
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
