"""Blinded reviewer packet preparation and submission scoring tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.evaluation import (
    ReviewerPacketError,
    create_reviewer_packet,
    score_reviewer_submissions,
    verify_reviewer_packet_set,
    write_reviewer_packets,
)
from vulcan_continuum.vignettes import load_w0_vignettes


def test_packet_is_blinded_and_randomized_per_reviewer(tmp_path: Path) -> None:
    vignettes = load_w0_vignettes()
    first = create_reviewer_packet(
        vignettes,
        experiment_id="EXP-W0-CLAIM-TAXONOMY-001",
        reviewer_id="reviewer-a",
        randomization_seed=7,
        generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    second = create_reviewer_packet(
        vignettes,
        experiment_id="EXP-W0-CLAIM-TAXONOMY-001",
        reviewer_id="reviewer-b",
        randomization_seed=8,
        generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    first_json = first.to_dict()
    assert first.vignette_ids != second.vignette_ids
    assert first_json["labels_present"] is False
    serialized = json.dumps(first_json["items"])
    for field in ("claim_ladder_step", "run_kind", "outcome", "exclusion"):
        assert f'"{field}":' not in serialized
    assert all("source_digest" in item for item in first_json["items"])


def test_packet_manifest_has_digests_and_no_labels(tmp_path: Path) -> None:
    packet_dir = write_reviewer_packets(
        tmp_path / "packets",
        reviewer_ids=("reviewer-a", "reviewer-b"),
        randomization_seed=11,
        generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    manifest = json.loads((packet_dir / "PACKET_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["labels_present"] is False
    assert manifest["qualified_claim"] is False
    assert len(manifest["files"]) == 2
    for item in manifest["files"]:
        assert len(item["sha256"]) == 64
    report = verify_reviewer_packet_set(packet_dir)
    assert report["all_digests_verified"] is True


def test_scoring_requires_domain_valid_complete_independent_labels(tmp_path: Path) -> None:
    packet_dir = write_reviewer_packets(
        tmp_path / "packets",
        reviewer_ids=("reviewer-a", "reviewer-b"),
        randomization_seed=13,
        generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    packet_ids = json.loads((packet_dir / "reviewer-a.packet.json").read_text(encoding="utf-8"))["items"]
    labels = [
        {
            "reviewer_id": "reviewer-a",
            "vignette_id": item["vignette_id"],
            "claim_ladder_step": "conformance",
            "run_kind": "synthetic",
            "outcome": "task_success",
            "exclusion": "none",
        }
        for item in packet_ids
    ]
    labels_a = tmp_path / "a.json"
    labels_b = tmp_path / "b.json"
    labels_a.write_text(json.dumps(labels) + "\n", encoding="utf-8")
    labels_b.write_text(json.dumps([{**label, "reviewer_id": "reviewer-b"} for label in labels]) + "\n", encoding="utf-8")
    report = score_reviewer_submissions(
        packet_dir,
        {"reviewer-a": labels_a, "reviewer-b": labels_b},
        minimum_exact_rate=0.0,
    )
    assert report.pair_count == 1
    assert report.exact_agreement_rate == 1.0

    labels[0]["outcome"] = "not-a-real-outcome"
    labels_a.write_text(json.dumps(labels) + "\n", encoding="utf-8")
    with pytest.raises(ReviewerPacketError, match="invalid outcome label"):
        score_reviewer_submissions(
            packet_dir,
            {"reviewer-a": labels_a, "reviewer-b": labels_b},
            minimum_exact_rate=0.0,
        )


def test_packet_tamper_is_rejected_before_labels_are_scored(tmp_path: Path) -> None:
    packet_dir = write_reviewer_packets(
        tmp_path / "packets",
        reviewer_ids=("reviewer-a", "reviewer-b"),
        randomization_seed=19,
    )
    packet_path = packet_dir / "reviewer-a.packet.json"
    packet_path.write_text(packet_path.read_text(encoding="utf-8").replace("W0-VIG-001", "W0-VIG-001-tampered"), encoding="utf-8")
    with pytest.raises(ReviewerPacketError, match="digest mismatch"):
        verify_reviewer_packet_set(packet_dir)
