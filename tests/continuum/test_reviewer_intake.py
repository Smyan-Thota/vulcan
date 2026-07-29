"""P14.1: fail-closed intake validator for human reviewer label submissions.

These tests drive ``scripts/validate_reviewer_submission.py`` as real subprocesses
under ``uv run`` (matching the house CLI-test pattern in ``tests/continuum/ccr``).
A tiny synthetic packet dir is built with the real ``write_reviewer_packets``
helper, so the on-disk layout and label domains are derived from code, not
invented here.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.evaluation import write_reviewer_packets

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "validate_reviewer_submission.py"

VALID_LABEL = {
    "claim_ladder_step": "conformance",
    "run_kind": "synthetic",
    "outcome": "task_success",
    "exclusion": "none",
}


def _run(packet_dir: Path, reviewer_id: str, submission_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "uv",
            "run",
            "python",
            str(SCRIPT),
            "--packet-dir",
            str(packet_dir),
            "--submission",
            f"{reviewer_id}={submission_path}",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        shell=False,
    )


def _make_packet_dir(tmp_path: Path) -> Path:
    return write_reviewer_packets(
        tmp_path / "packets",
        reviewer_ids=("reviewer-a", "reviewer-b"),
        randomization_seed=20260723,
        generated_at=datetime(2026, 7, 23, 8, 18, 56, tzinfo=timezone.utc),
    )


def _vignette_ids(packet_dir: Path, reviewer_id: str = "reviewer-a") -> list[str]:
    packet = json.loads((packet_dir / f"{reviewer_id}.packet.json").read_text(encoding="utf-8"))
    return [item["vignette_id"] for item in packet["items"]]


def _valid_labels(packet_dir: Path, reviewer_id: str = "reviewer-a") -> list[dict]:
    return [
        {"reviewer_id": reviewer_id, "vignette_id": vid, **VALID_LABEL}
        for vid in _vignette_ids(packet_dir)
    ]


def _write_labels(path: Path, labels: list[dict]) -> Path:
    path.write_text(json.dumps(labels) + "\n", encoding="utf-8")
    return path


def _packet_dir_digest(packet_dir: Path) -> str:
    packet_files = sorted(packet_dir.glob("*.packet.json"))
    digests = sorted(hashlib.sha256(p.read_bytes()).hexdigest() for p in packet_files)
    return hashlib.sha256("\n".join(digests).encode("utf-8")).hexdigest()


def test_golden_valid_submission_emits_receipt(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    submission = _write_labels(tmp_path / "a.json", _valid_labels(packet_dir))

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"

    receipt = json.loads(proc.stdout)
    assert receipt["reviewer_id"] == "reviewer-a"
    assert receipt["packet_count"] == 2
    assert receipt["packet_dir_digest"] == _packet_dir_digest(packet_dir)
    assert receipt["submission_digest"] == hashlib.sha256(submission.read_bytes()).hexdigest()


def test_missing_packet_id_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    labels = _valid_labels(packet_dir)
    labels = labels[:-1]
    submission = _write_labels(tmp_path / "a.json", labels)

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "missing_packet_id" in result["reasons"]


def test_duplicate_packet_id_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    labels = _valid_labels(packet_dir)
    labels.append(labels[0])
    submission = _write_labels(tmp_path / "a.json", labels)

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "duplicate_packet_id" in result["reasons"]


def test_unknown_packet_id_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    labels = _valid_labels(packet_dir)
    labels.append({"reviewer_id": "reviewer-a", "vignette_id": "W0-VIG-NOPE", **VALID_LABEL})
    submission = _write_labels(tmp_path / "a.json", labels)

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "unknown_packet_id" in result["reasons"]


def test_label_value_outside_domain_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    labels = _valid_labels(packet_dir)
    labels[0]["outcome"] = "not-a-real-outcome"
    submission = _write_labels(tmp_path / "a.json", labels)

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "label_domain_invalid" in result["reasons"]


def test_submission_not_array_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    submission = tmp_path / "a.json"
    submission.write_text(json.dumps({"reviewer_id": "reviewer-a"}) + "\n", encoding="utf-8")

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "submission_not_array" in result["reasons"]


def test_submission_file_missing_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    proc = _run(packet_dir, "reviewer-a", tmp_path / "missing.json")
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "submission_file_missing" in result["reasons"]


def test_submission_unparseable_json_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    submission = tmp_path / "a.json"
    submission.write_text("{not json", encoding="utf-8")

    proc = _run(packet_dir, "reviewer-a", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "submission_corrupt" in result["reasons"]


def test_receipt_digest_is_deterministic(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    submission = _write_labels(tmp_path / "a.json", _valid_labels(packet_dir))

    first = _run(packet_dir, "reviewer-a", submission)
    second = _run(packet_dir, "reviewer-a", submission)
    assert first.returncode == 0 and second.returncode == 0
    assert json.loads(first.stdout) == json.loads(second.stdout)


def test_reviewer_id_mismatch_is_rejected(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    submission = _write_labels(tmp_path / "a.json", _valid_labels(packet_dir))

    proc = _run(packet_dir, "reviewer-b", submission)
    assert proc.returncode == 1, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    result = json.loads(proc.stderr)
    assert result["valid"] is False
    assert "reviewer_id_mismatch" in result["reasons"]
