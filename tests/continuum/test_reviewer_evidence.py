"""P14.2: package two validated reviewer submissions + the agreement report.

``scripts/package_reviewer_evidence.py`` reuses P14.1's imported validator and
the preregistered scorer to build a ``reviewer_labels_v1`` evidence package.
A synthetic packet dir is built with the real ``write_reviewer_packets`` helper,
so the on-disk layout and label domains come from code, not invented here.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from vulcan_continuum.evaluation import write_reviewer_packets

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "package_reviewer_evidence.py"

_SPEC = importlib.util.spec_from_file_location("package_reviewer_evidence", SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)
package_reviewer_evidence = _MOD.package_reviewer_evidence
_digest_walk = _MOD._digest_walk

_CREATED_AT = datetime(2026, 7, 29, 0, 0, 0, tzinfo=timezone.utc)

VALID_LABEL = {
    "claim_ladder_step": "conformance",
    "run_kind": "synthetic",
    "outcome": "task_success",
    "exclusion": "none",
}
DISAGREE_LABEL = {
    "claim_ladder_step": "conformance",
    "run_kind": "synthetic",
    "outcome": "repaired_success",
    "exclusion": "none",
}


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


def _labels(packet_dir: Path, reviewer_id: str, label: dict[str, str]) -> list[dict]:
    return [
        {"reviewer_id": reviewer_id, "vignette_id": vid, **label}
        for vid in _vignette_ids(packet_dir)
    ]


def _write_labels(path: Path, labels: list[dict]) -> Path:
    path.write_text(json.dumps(labels) + "\n", encoding="utf-8")
    return path


def _two_valid_submissions(tmp_path: Path) -> tuple[Path, tuple[tuple[str, Path], tuple[str, Path]]]:
    packet_dir = _make_packet_dir(tmp_path)
    a = _write_labels(tmp_path / "a.json", _labels(packet_dir, "reviewer-a", VALID_LABEL))
    b = _write_labels(tmp_path / "b.json", _labels(packet_dir, "reviewer-b", VALID_LABEL))
    return packet_dir, (("reviewer-a", a), ("reviewer-b", b))


# ---- happy path ----------------------------------------------------------- #


def test_happy_path_writes_package_and_walk_verifies(tmp_path: Path) -> None:
    packet_dir, subs = _two_valid_submissions(tmp_path)
    package, exit_code = package_reviewer_evidence(
        tmp_path / "out",
        packet_dir=packet_dir,
        submissions=subs,
        created_at=_CREATED_AT,
    )
    assert exit_code == 0
    assert package.is_dir()
    assert package.name == "20260729T000000Z-reviewer_labels_v1"

    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "vulcan.qualification_evidence.v1"
    assert manifest["qualified_claim"] is False
    assert manifest["blocker_id"] == "human_reviewer_labels"
    assert manifest["requirement_ids"] == ["EVL-W0-AGREEMENT"]

    # reference field order
    assert list(manifest.keys()) == [
        "schema",
        "created_at",
        "repo_commit",
        "qualified_claim",
        "note",
        "blocker_id",
        "requirement_ids",
        "clear_api_evidence",
        "files",
        "blocker_status",
    ]

    gate = manifest["clear_api_evidence"]
    assert gate["two_reviewer_labels_attested"] is True
    assert gate["agreement_report_digest"] == hashlib.sha256(
        (package / "agreement_report.json").read_bytes()
    ).hexdigest()
    assert len(gate["packet_dir_digest"]) == 64

    # both submissions copied, named by reviewer id
    assert (package / "reviewer-a.labels.json").is_file()
    assert (package / "reviewer-b.labels.json").is_file()
    assert (package / "agreement_report.json").is_file()
    assert (package / "packet_digest.json").is_file()
    assert (package / "README.md").is_file()

    # roles present
    roles = {entry["role"] for entry in manifest["files"]}
    assert roles == {
        "reviewer_submission",
        "agreement_report",
        "packet_digest",
        "package_readme",
    }

    # blocker_status carries the six classic blockers verbatim + this blocker
    bs = manifest["blocker_status"]
    assert bs["human_reviewer_labels"] == "evidence_recorded"
    for key in (
        "live_provider_keys_absent",
        "stub_oracle_only",
        "no_chaos_drills",
        "formal_model_not_model_checked",
        "no_independent_reproduction",
        "evidence_completeness_ungated",
    ):
        assert key in bs

    # agreement report records success
    agreement = json.loads((package / "agreement_report.json").read_text(encoding="utf-8"))
    assert agreement.get("agreement_failed") is not True
    assert agreement["exact_agreement_rate"] == 1.0

    # digest walk verifies
    walk = _digest_walk(package)
    assert walk["all_file_digests_verified"] is True


# ---- one-reviewer (exactly 2 required) ------------------------------------- #


def test_one_reviewer_exits_1_nothing_written(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    a = _write_labels(tmp_path / "a.json", _labels(packet_dir, "reviewer-a", VALID_LABEL))
    out_root = tmp_path / "out"
    exit_code = _MOD.main(
        [
            "--packet-dir",
            str(packet_dir),
            "--submission",
            f"reviewer-a={a}",
            "--out",
            str(out_root),
            "--created-at",
            "2026-07-29T00:00:00Z",
        ]
    )
    assert exit_code == 1
    assert not out_root.exists() or not any(out_root.iterdir())


# ---- duplicate reviewer id ------------------------------------------------ #


def test_duplicate_reviewer_id_exits_1(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    a = _write_labels(tmp_path / "a.json", _labels(packet_dir, "reviewer-a", VALID_LABEL))
    b = _write_labels(tmp_path / "b.json", _labels(packet_dir, "reviewer-a", VALID_LABEL))
    out_root = tmp_path / "out"
    package, exit_code = package_reviewer_evidence(
        out_root,
        packet_dir=packet_dir,
        submissions=(("reviewer-a", a), ("reviewer-a", b)),
        created_at=_CREATED_AT,
    )
    assert exit_code == 1
    assert package == Path()
    assert not out_root.exists() or not any(out_root.iterdir())


# ---- tampered packaged submission is caught by the digest walk ------------- #


def test_tamper_packaged_submission_byte_is_caught_by_walk(tmp_path: Path) -> None:
    packet_dir, subs = _two_valid_submissions(tmp_path)
    package, exit_code = package_reviewer_evidence(
        tmp_path / "out",
        packet_dir=packet_dir,
        submissions=subs,
        created_at=_CREATED_AT,
    )
    assert exit_code == 0

    target = package / "reviewer-a.labels.json"
    original = target.read_bytes()
    tampered = original[:-1] + (b"X" if original[-1:] != b"X" else b"Y")
    target.write_bytes(tampered)

    walk = _digest_walk(package)
    assert walk["all_file_digests_verified"] is False
    assert any("reviewer-a.labels.json" in m for m in walk["mismatches"])


# ---- invalid submission (missing packet id) ------------------------------ #


def test_invalid_submission_missing_packet_id_exits_1(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    a_labels = _labels(packet_dir, "reviewer-a", VALID_LABEL)[:-1]
    a = _write_labels(tmp_path / "a.json", a_labels)
    b = _write_labels(tmp_path / "b.json", _labels(packet_dir, "reviewer-b", VALID_LABEL))
    out_root = tmp_path / "out"
    package, exit_code = package_reviewer_evidence(
        out_root,
        packet_dir=packet_dir,
        submissions=(("reviewer-a", a), ("reviewer-b", b)),
        created_at=_CREATED_AT,
    )
    assert exit_code == 1
    assert package == Path()
    assert not out_root.exists() or not any(out_root.iterdir())


# ---- agreement-failure path: written with agreement_failed=true, exit 1 ---- #


def test_agreement_failure_writes_package_and_exits_1(tmp_path: Path) -> None:
    packet_dir = _make_packet_dir(tmp_path)
    a = _write_labels(tmp_path / "a.json", _labels(packet_dir, "reviewer-a", VALID_LABEL))
    b = _write_labels(tmp_path / "b.json", _labels(packet_dir, "reviewer-b", DISAGREE_LABEL))
    out_root = tmp_path / "out"
    package, exit_code = package_reviewer_evidence(
        out_root,
        packet_dir=packet_dir,
        submissions=(("reviewer-a", a), ("reviewer-b", b)),
        created_at=_CREATED_AT,
    )
    assert exit_code == 1
    assert package.is_dir()

    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["qualified_claim"] is False

    agreement = json.loads((package / "agreement_report.json").read_text(encoding="utf-8"))
    assert agreement.get("agreement_failed") is True
    assert agreement["exact_agreement_rate"] < 1.0
    assert agreement["failure_reason_code"] == "exact_agreement_below_threshold"

    # package integrity still verifies; the failure is honest, not corruption
    walk = _digest_walk(package)
    assert walk["all_file_digests_verified"] is True


# ---- created_at determinism (fresh tmp roots) ----------------------------- #


def test_created_at_determinism(tmp_path: Path) -> None:
    def build(root: Path) -> Path:
        packet_dir, subs = _two_valid_submissions(root)
        package, exit_code = package_reviewer_evidence(
            root / "out",
            packet_dir=packet_dir,
            submissions=subs,
            created_at=_CREATED_AT,
        )
        assert exit_code == 0
        return package

    a = build(tmp_path / "a")
    b = build(tmp_path / "b")
    assert a.name == b.name == "20260729T000000Z-reviewer_labels_v1"
    assert (a / "MANIFEST.json").read_bytes() == (b / "MANIFEST.json").read_bytes()
    assert (a / "agreement_report.json").read_bytes() == (
        b / "agreement_report.json"
    ).read_bytes()


# ---- CLI subprocess happy path -------------------------------------------- #


def test_cli_happy_path(tmp_path: Path) -> None:
    packet_dir, subs = _two_valid_submissions(tmp_path)
    proc = subprocess.run(
        [
            "uv",
            "run",
            "python",
            str(SCRIPT),
            "--packet-dir",
            str(packet_dir),
            "--submission",
            f"reviewer-a={subs[0][1]}",
            "--submission",
            f"reviewer-b={subs[1][1]}",
            "--out",
            str(tmp_path / "cli-out"),
            "--created-at",
            "2026-07-29T00:00:00Z",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        shell=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    package_line = proc.stdout.strip().splitlines()[-1]
    package = Path(package_line)
    assert package.is_dir()
    assert (package / "MANIFEST.json").is_file()
    assert (package / "reviewer-a.labels.json").is_file()
    assert (package / "reviewer-b.labels.json").is_file()
    assert (package / "agreement_report.json").is_file()
    assert (package / "packet_digest.json").is_file()
    assert (package / "README.md").is_file()
