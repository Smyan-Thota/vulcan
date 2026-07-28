"""P2.4: command-line record/verify entry points and the clean-room proof.

These tests drive ``scripts/ccr_record.py`` and ``scripts/ccr_verify.py`` as
real subprocesses under ``uv run``. The clean-room property is exercised by
copying a recorded bundle to a fresh location and verifying it with nothing
but the copied directory and a public key supplied on the command line -- the
verify process shares no state with the record process.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def _run(cmd: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        shell=False,
    )


def _record(tmp_path: Path, *, sign: bool) -> tuple[Path, dict[str, object]]:
    """Record the F3 fixture once via the CLI; return (bundle_dir, stdout_json)."""
    bundle_dir = tmp_path / "bundle"
    cmd: list[str] = [
        "uv",
        "run",
        "python",
        "scripts/ccr_record.py",
        "--fixture",
        "f3",
        "--out",
        str(bundle_dir),
    ]
    if sign:
        cmd.append("--sign")
    proc = _run(cmd, cwd=REPO_ROOT)
    assert proc.returncode == 0, (
        f"ccr_record exited {proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    payload = json.loads(proc.stdout)
    return bundle_dir, payload


def test_record_signed_emits_key_material(tmp_path: Path) -> None:
    _bundle, payload = _record(tmp_path, sign=True)

    assert payload["bundle_dir"]
    assert isinstance(payload["tape_digest"], str) and len(payload["tape_digest"]) == 64
    assert payload["key_id"]
    assert payload["public_key_hex"]


def test_clean_room_verify_with_only_bundle_and_public_key(tmp_path: Path) -> None:
    bundle_dir, payload = _record(tmp_path, sign=True)
    key_id = payload["key_id"]
    public_key_hex = payload["public_key_hex"]
    assert isinstance(key_id, str) and isinstance(public_key_hex, str)

    # Clean room: copy the bundle to a second, fresh location. The verify
    # process below shares nothing with the record process except this copied
    # directory and the public key on the command line.
    clean_room = tmp_path / "clean_room_bundle"
    shutil.copytree(bundle_dir, clean_room)

    proc = _run(
        [
            "uv",
            "run",
            "python",
            "scripts/ccr_verify.py",
            str(clean_room),
            "--key-id",
            key_id,
            "--public-key-hex",
            public_key_hex,
        ],
        cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, (
        f"ccr_verify exited {proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    result = json.loads(proc.stdout)
    assert result["signature_status"] == "valid"
    assert result["reexecution_ok"] is True
    assert result["mismatch_count"] == 0


def test_tampered_evidence_log_is_rejected(tmp_path: Path) -> None:
    bundle_dir, payload = _record(tmp_path, sign=True)
    key_id = payload["key_id"]
    public_key_hex = payload["public_key_hex"]

    tampered = tmp_path / "tampered_bundle"
    shutil.copytree(bundle_dir, tampered)

    evidence_path = tampered / "evidence.jsonl"
    data = bytearray(evidence_path.read_bytes())
    assert data, "evidence.jsonl must be non-empty to tamper"
    mid = len(data) // 2
    data[mid] ^= 0xFF
    evidence_path.write_bytes(bytes(data))

    proc = _run(
        [
            "uv",
            "run",
            "python",
            "scripts/ccr_verify.py",
            str(tampered),
            "--key-id",
            str(key_id),
            "--public-key-hex",
            str(public_key_hex),
        ],
        cwd=REPO_ROOT,
    )
    assert proc.returncode == 1, (
        f"tampered bundle unexpectedly verified: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )


def test_unsigned_bundle_verifies_absent_without_key_args(tmp_path: Path) -> None:
    bundle_dir, _payload = _record(tmp_path, sign=False)

    proc = _run(
        ["uv", "run", "python", "scripts/ccr_verify.py", str(bundle_dir)],
        cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, (
        f"unsigned verify exited {proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    result = json.loads(proc.stdout)
    assert result["signature_status"] == "absent"
    assert result["reexecution_ok"] is True
    assert result["mismatch_count"] == 0


@pytest.mark.parametrize("partial", ["key_id_only", "public_key_only"])
def test_partial_key_specification_fails_closed(
    tmp_path: Path, partial: str
) -> None:
    """Exactly one of --key-id / --public-key-hex must not silently verify
    unsigned; it must print an error JSON and exit 1 (fail closed)."""
    bundle_dir, payload = _record(tmp_path, sign=True)
    key_id = str(payload["key_id"])
    public_key_hex = str(payload["public_key_hex"])

    cmd: list[str] = ["uv", "run", "python", "scripts/ccr_verify.py", str(bundle_dir)]
    if partial == "key_id_only":
        cmd += ["--key-id", key_id]
    else:
        cmd += ["--public-key-hex", public_key_hex]

    proc = _run(cmd, cwd=REPO_ROOT)
    assert proc.returncode == 1, (
        f"partial {partial} unexpectedly passed: exit={proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    result = json.loads(proc.stdout)
    assert "error" in result
    assert "signature_status" not in result
