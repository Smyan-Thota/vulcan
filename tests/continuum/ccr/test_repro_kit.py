"""P15.1: the CCR reproduction kit -- independent-reproduction proof.

These tests build a one-command reproduction kit, then simulate a foreign
machine by copying the kit to a fresh temp directory and running the vendored
verifier there with ONLY ``cryptography`` available (no ``vulcan_continuum``,
no repo on ``PYTHONPATH``). The critical property: a stranger with the kit can
reproduce the sealed-bundle verdict without the repo, and every tamper path
fails closed with a named reason.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
MAKE_KIT = REPO_ROOT / "scripts" / "make_repro_kit.py"
VENDORED = "repro_kit_verify.py"

# The foreign-machine simulation uses `uv run --with cryptography`, which
# builds a transient environment containing ONLY cryptography (no
# vulcan_continuum, no repo). It is fast (cached, ~0.2s) and proves the
# verifier needs nothing but stdlib + cryptography. If `uv` is unavailable in
# a given environment, tests fall back to `sys.executable -I` (the repo
# venv has cryptography installed); that path still proves the verifier
# script does not import vulcan_continuum because `-I` drops PYTHONPATH.
_UV = shutil.which("uv") is not None


def _run(cmd: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, cwd=str(cwd), capture_output=True, text=True, shell=False
    )


def _build_kit(tmp_path: Path, *, created_at: str = "20260729T000000Z") -> tuple[Path, dict[str, str]]:
    """Build a kit under tmp_path; return (kit_dir, metadata)."""
    proc = _run(
        [
            "uv",
            "run",
            "python",
            str(MAKE_KIT),
            "--out",
            str(tmp_path / "out"),
            "--created-at",
            created_at,
        ],
        cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, (
        f"make_repro_kit exited {proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    meta = json.loads(proc.stdout)
    kit_dir = Path(meta["kit_dir"])
    assert kit_dir.is_dir()
    return kit_dir, meta


def _first_artifact(bundle_dir: Path) -> Path:
    """Return the first artifact blob file under a bundle's object store."""
    for path in (bundle_dir / "artifacts" / "objects").rglob("*"):
        if path.is_file():
            return path
    raise AssertionError(f"no artifact blobs found under {bundle_dir}")


def _foreign_verify(kit_dir: Path, *, key_id: str, public_key_hex: str) -> subprocess.CompletedProcess[str]:
    """Run the vendored verifier from inside a copy of the kit, isolated."""
    if _UV:
        cmd = [
            "uv",
            "run",
            "--with",
            "cryptography",
            "python",
            VENDORED,
            "bundle",
            "--key-id",
            key_id,
            "--public-key-hex",
            public_key_hex,
        ]
    else:
        cmd = [
            sys.executable,
            "-I",
            VENDORED,
            "bundle",
            "--key-id",
            key_id,
            "--public-key-hex",
            public_key_hex,
        ]
    return _run(cmd, cwd=kit_dir)


def _copy_kit(kit_dir: Path, dest: Path) -> Path:
    shutil.copytree(kit_dir, dest)
    return dest


def test_kit_builds_with_all_expected_files(tmp_path: Path) -> None:
    kit_dir, meta = _build_kit(tmp_path)

    for rel in ("bundle/manifest.json", "bundle/evidence.jsonl", "public_key.json",
                "repro_kit_verify.py", "README.md", "KIT_MANIFEST.json"):
        assert (kit_dir / rel).is_file(), f"missing expected kit file: {rel}"

    assert meta["bundle_digest"]
    assert meta["key_id"]
    assert len(meta["public_key_hex"]) == 64

    # KIT_MANIFEST digest walk verifies: recompute sha256 of every listed file.
    manifest = json.loads((kit_dir / "KIT_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest, "KIT_MANIFEST must not be empty"
    for rel, expected in manifest.items():
        path = kit_dir / rel
        assert path.is_file(), f"KIT_MANIFEST references missing file: {rel}"
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual == expected, f"KIT_MANIFEST digest mismatch for {rel}"
    # KIT_MANIFEST must not list itself.
    assert "KIT_MANIFEST.json" not in manifest


def test_foreign_machine_simulated_verify_passes(tmp_path: Path) -> None:
    kit_dir, meta = _build_kit(tmp_path)
    foreign = _copy_kit(kit_dir, tmp_path / "foreign_machine")

    proc = _foreign_verify(foreign, key_id=meta["key_id"], public_key_hex=meta["public_key_hex"])
    assert proc.returncode == 0, (
        f"foreign verify exited {proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    receipt = json.loads(proc.stdout)
    assert receipt["verdict"] == "pass"
    assert receipt["bundle_digest"] == meta["bundle_digest"]
    assert len(receipt["host_fingerprint"]) == 64
    assert "verified_at" in receipt and receipt["verified_at"].endswith("Z")


def test_tampered_bundle_artifact_fails_closed(tmp_path: Path) -> None:
    kit_dir, meta = _build_kit(tmp_path)
    foreign = _copy_kit(kit_dir, tmp_path / "tampered")

    artifact = _first_artifact(foreign / "bundle")
    data = bytearray(artifact.read_bytes())
    data[0] ^= 0xFF
    artifact.write_bytes(bytes(data))

    proc = _foreign_verify(foreign, key_id=meta["key_id"], public_key_hex=meta["public_key_hex"])
    assert proc.returncode == 1, (
        f"tampered bundle unexpectedly passed: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    receipt = json.loads(proc.stdout)
    assert receipt["verdict"] == "fail"
    assert receipt["reason"].startswith("artifact_")
    assert "mismatch" in receipt["reason"] or "missing" in receipt["reason"]


def test_wrong_public_key_fails_closed(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    foreign = _copy_kit(kit_dir, tmp_path / "wrong_key")

    # Fresh keypair: its key_id will not match the signature's key_id.
    from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey

    wrong = Ed25519SigningKey.generate()

    proc = _foreign_verify(
        foreign, key_id=wrong.key_id, public_key_hex=wrong.public_key_hex()
    )
    assert proc.returncode == 1, (
        f"wrong-key verify unexpectedly passed: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    receipt = json.loads(proc.stdout)
    assert receipt["verdict"] == "fail"
    assert "signature" in receipt["reason"]


def test_truncated_evidence_log_fails_closed(tmp_path: Path) -> None:
    kit_dir, meta = _build_kit(tmp_path)
    foreign = _copy_kit(kit_dir, tmp_path / "truncated")

    log_path = foreign / "bundle" / "evidence.jsonl"
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) >= 2, "fixture must produce >=2 evidence records to truncate"
    log_path.write_text(lines[0] + "\n", encoding="utf-8")

    proc = _foreign_verify(foreign, key_id=meta["key_id"], public_key_hex=meta["public_key_hex"])
    assert proc.returncode == 1, (
        f"truncated log unexpectedly passed: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    receipt = json.loads(proc.stdout)
    assert receipt["verdict"] == "fail"
    assert "evidence_log" in receipt["reason"]


def test_vendored_verifier_agrees_with_certified_verify(tmp_path: Path) -> None:
    """Vendored verdict == certified_verify outcome on both clean and tampered bundles."""
    from vulcan_continuum.ccr.certified_verify import certified_verify
    from vulcan_continuum.ccr.ed25519_signing import Ed25519TrustStore

    kit_dir, meta = _build_kit(tmp_path)
    bundle_dir = kit_dir / "bundle"
    key_id = meta["key_id"]
    public_key_hex = meta["public_key_hex"]

    trust = Ed25519TrustStore()
    trust.add_public_key(key_id=key_id, public_key_hex=public_key_hex)

    # Clean bundle: both must pass.
    real = certified_verify(bundle_dir, trust_store=trust)
    assert real.signature_status == "valid"
    assert real.reexecution_ok is True
    proc = _foreign_verify(_copy_kit(kit_dir, tmp_path / "agree_clean"),
                           key_id=key_id, public_key_hex=public_key_hex)
    assert proc.returncode == 0
    assert json.loads(proc.stdout)["verdict"] == "pass"

    # Tampered bundle: both must fail.
    tampered = _copy_kit(kit_dir, tmp_path / "agree_tampered")
    artifact = _first_artifact(tampered / "bundle")
    data = bytearray(artifact.read_bytes())
    data[0] ^= 0xFF
    artifact.write_bytes(bytes(data))

    with pytest.raises(Exception):
        certified_verify(tampered / "bundle", trust_store=trust)
    proc = _foreign_verify(tampered, key_id=key_id, public_key_hex=public_key_hex)
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["verdict"] == "fail"


def test_receipt_host_fingerprint_is_stable(tmp_path: Path) -> None:
    kit_dir, meta = _build_kit(tmp_path)
    foreign = _copy_kit(kit_dir, tmp_path / "fp1")
    p1 = _foreign_verify(foreign, key_id=meta["key_id"], public_key_hex=meta["public_key_hex"])
    p2 = _foreign_verify(foreign, key_id=meta["key_id"], public_key_hex=meta["public_key_hex"])
    assert p1.returncode == 0 and p2.returncode == 0
    r1 = json.loads(p1.stdout)
    r2 = json.loads(p2.stdout)
    assert r1["host_fingerprint"] == r2["host_fingerprint"]
    assert r1["bundle_digest"] == r2["bundle_digest"] == meta["bundle_digest"]


def test_readme_contains_exact_verify_command_with_real_key(tmp_path: Path) -> None:
    kit_dir, meta = _build_kit(tmp_path)
    readme = (kit_dir / "README.md").read_text(encoding="utf-8")

    expected = (
        "uv run --with cryptography python repro_kit_verify.py bundle "
        f"--key-id {meta['key_id']} --public-key-hex {meta['public_key_hex']}"
    )
    assert expected in readme
    # Honest framing: must not claim any blocker is cleared.
    assert "qualification remains gated" in readme.lower()
