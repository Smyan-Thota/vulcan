"""Blinded W0 reviewer packets and submission scoring.

Packet generation is deliberately separate from scoring.  It exposes only the
vignette prompt and a content digest; expected classifications and reviewer
notes are never copied into a packet.  Scoring requires complete independent
submissions and never invents labels when a reviewer file is absent.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from vulcan_continuum.canonical import canonical_json
from vulcan_continuum.constitution import load_constitution
from vulcan_continuum.evaluation.reviewer_agreement import (
    AGREEMENT_FIELDS,
    ReviewerAgreementReport,
    ReviewerLabel,
    analyze_reviewer_agreement,
    require_agreement_threshold,
)
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.vignettes import W0Vignette, load_w0_vignettes

REVIEW_PACKET_SCHEMA = "vulcan_continuum.w0_reviewer_packet.v1"
REVIEW_PACKET_MANIFEST_SCHEMA = "vulcan_continuum.w0_reviewer_packet_manifest.v1"
W0_EXCLUSION_CODES = (
    "none",
    "timed_out",
    "evidence_invalid",
    "mixed_run_kind_aggregation_without_stratification",
)
ALLOWED_REVIEW_LABELS: dict[str, tuple[str, ...]] = {
    "claim_ladder_step": tuple(load_constitution().claim_ladder),
    "run_kind": tuple(kind.value for kind in RunKind),
    "outcome": tuple(kind.value for kind in OutcomeKind),
    "exclusion": W0_EXCLUSION_CODES,
}


class ReviewerPacketError(ValueError):
    """Raised when blinded packet or submission invariants fail."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ReviewerPacketItem:
    """One blinded vignette prompt, with no expected answer fields."""

    vignette_id: str
    prompt: str
    position: int
    source_digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "vignette_id": self.vignette_id,
            "prompt": self.prompt,
            "position": self.position,
            "source_digest": self.source_digest,
        }


@dataclass(frozen=True)
class ReviewerPacket:
    """A reviewer-specific randomized, answer-blinded packet."""

    experiment_id: str
    reviewer_id: str
    randomization_seed: int
    generated_at: datetime
    items: tuple[ReviewerPacketItem, ...]

    def __post_init__(self) -> None:
        if not self.experiment_id.strip() or not self.reviewer_id.strip():
            raise ReviewerPacketError("experiment_id and reviewer_id are required", reason="missing_identity")
        if self.generated_at.tzinfo is None:
            raise ReviewerPacketError("generated_at must be timezone-aware", reason="naive_timestamp")
        ids = [item.vignette_id for item in self.items]
        if not ids or len(ids) != len(set(ids)):
            raise ReviewerPacketError("packet vignette IDs must be unique and non-empty", reason="invalid_items")

    @property
    def vignette_ids(self) -> tuple[str, ...]:
        return tuple(item.vignette_id for item in self.items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": REVIEW_PACKET_SCHEMA,
            "experiment_id": self.experiment_id,
            "reviewer_id": self.reviewer_id,
            "randomization_seed": self.randomization_seed,
            "generated_at": self.generated_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "label_fields": list(AGREEMENT_FIELDS),
            "allowed_values": {key: list(values) for key, values in ALLOWED_REVIEW_LABELS.items()},
            "instructions": (
                "Classify every vignette independently. Submit one label object per vignette. "
                "Do not infer or copy expected answers from any repository fixture."
            ),
            "items": [item.to_dict() for item in self.items],
            "qualified_claim": False,
            "labels_present": False,
        }


def create_reviewer_packet(
    vignettes: Sequence[W0Vignette],
    *,
    experiment_id: str,
    reviewer_id: str,
    randomization_seed: int,
    generated_at: datetime | None = None,
) -> ReviewerPacket:
    """Create one blinded packet from validated source vignettes."""
    if not vignettes:
        raise ReviewerPacketError("at least one vignette is required", reason="empty_population")
    order = list(vignettes)
    random.Random(randomization_seed).shuffle(order)
    items = tuple(
        ReviewerPacketItem(
            vignette_id=vignette.vignette_id,
            prompt=vignette.prompt,
            position=index,
            source_digest=_vignette_digest(vignette),
        )
        for index, vignette in enumerate(order)
    )
    return ReviewerPacket(
        experiment_id=experiment_id,
        reviewer_id=reviewer_id,
        randomization_seed=randomization_seed,
        generated_at=generated_at or datetime.now(timezone.utc),
        items=items,
    )


def write_reviewer_packets(
    output_dir: Path | str,
    *,
    vignettes: Sequence[W0Vignette] | None = None,
    vignette_dir: Path | str | None = None,
    experiment_id: str = "EXP-W0-CLAIM-TAXONOMY-001",
    reviewer_ids: Sequence[str] = ("reviewer-a", "reviewer-b"),
    randomization_seed: int = 20260723,
    generated_at: datetime | None = None,
) -> Path:
    """Write independent reviewer packets and a digest manifest.

    Existing output is never overwritten.  The manifest intentionally contains
    no labels and carries ``qualified_claim=false``.
    """
    root = Path(output_dir)
    if root.exists():
        raise ReviewerPacketError(f"refusing to overwrite packet directory: {root}", reason="output_exists")
    source = list(vignettes) if vignettes is not None else load_w0_vignettes(vignette_dir)
    reviewers = tuple(str(value).strip() for value in reviewer_ids)
    if len(reviewers) < 2 or any(not value for value in reviewers) or len(set(reviewers)) != len(reviewers):
        raise ReviewerPacketError("at least two distinct reviewer IDs are required", reason="reviewer_set_invalid")
    root.mkdir(parents=True, exist_ok=False)
    timestamp = (generated_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    packet_files: list[dict[str, Any]] = []
    expected_ids = sorted(vignette.vignette_id for vignette in source)
    for index, reviewer_id in enumerate(reviewers):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", reviewer_id):
            raise ReviewerPacketError(f"unsafe reviewer ID: {reviewer_id!r}", reason="reviewer_id_invalid")
        packet = create_reviewer_packet(
            source,
            experiment_id=experiment_id,
            reviewer_id=reviewer_id,
            randomization_seed=randomization_seed + index,
            generated_at=timestamp,
        )
        path = root / f"{reviewer_id}.packet.json"
        path.write_text(json.dumps(packet.to_dict(), sort_keys=True, indent=2) + "\n", encoding="utf-8")
        packet_files.append({"path": path.name, "sha256": _sha256_file(path), "reviewer_id": reviewer_id})
    manifest = {
        "schema": REVIEW_PACKET_MANIFEST_SCHEMA,
        "experiment_id": experiment_id,
        "generated_at": timestamp.isoformat().replace("+00:00", "Z"),
        "expected_vignette_ids": expected_ids,
        "reviewer_ids": list(reviewers),
        "labels_present": False,
        "qualified_claim": False,
        "source": "validated W0 vignette prompts; answer fields and reviewer notes withheld",
        "files": packet_files,
    }
    (root / "PACKET_MANIFEST.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    (root / "README.md").write_text(
        """# W0 blinded reviewer packets

This directory contains independently randomized packets for the registered
W0 claim-taxonomy experiment. Each packet exposes prompts and source digests,
not the answer-bearing vignette fields or reviewer notes. No labels are present
and `qualified_claim=false` is intentional.

Give one packet to each independent reviewer. Collect one JSON label object per
vignette, then run `scripts/score_reviewer_agreement.py` with the two label
files. Missing, duplicate, malformed, or identity-mismatched submissions fail
closed; the scorer never reads the expected answers to manufacture agreement.
""",
        encoding="utf-8",
    )
    return root


def score_reviewer_submissions(
    packet_dir: Path | str,
    label_files: Mapping[str, Path | str],
    *,
    minimum_exact_rate: float = 1.0,
    minimum_field_rates: Mapping[str, float] | None = None,
) -> ReviewerAgreementReport:
    """Score complete reviewer submissions against the packet manifest.

    Every label file must be an array of objects carrying the packet's reviewer
    ID.  Labels are checked against the preregistered domains before agreement
    is computed; no expected vignette answer is read by this function.
    """
    root = Path(packet_dir)
    manifest = verify_reviewer_packet_set(root)["manifest"]
    expected = tuple(str(value) for value in manifest.get("expected_vignette_ids", []))
    experiment_id = str(manifest.get("experiment_id", "")).strip()
    if not expected or not experiment_id:
        raise ReviewerPacketError("packet manifest lacks population or experiment", reason="manifest_incomplete")
    labels: list[ReviewerLabel] = []
    for reviewer_id, raw_path in label_files.items():
        path = Path(raw_path)
        if not path.is_file():
            raise ReviewerPacketError(f"label file not found: {path}", reason="labels_missing")
        try:
            raw_labels = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ReviewerPacketError(f"label file unreadable: {path}", reason="labels_corrupt") from exc
        if not isinstance(raw_labels, list):
            raise ReviewerPacketError("label file must contain a JSON array", reason="labels_invalid")
        for raw in raw_labels:
            if not isinstance(raw, dict):
                raise ReviewerPacketError("each reviewer label must be an object", reason="label_invalid")
            if str(raw.get("reviewer_id", "")).strip() != reviewer_id:
                raise ReviewerPacketError(
                    f"label reviewer_id mismatch for {reviewer_id!r}", reason="reviewer_identity_mismatch"
                )
            for field in AGREEMENT_FIELDS:
                value = str(raw.get(field, "")).strip()
                if value not in ALLOWED_REVIEW_LABELS[field]:
                    raise ReviewerPacketError(
                        f"invalid {field} label {value!r}", reason="label_domain_invalid"
                    )
            labels.append(ReviewerLabel.from_mapping(raw))
    report = analyze_reviewer_agreement(
        labels,
        expected_vignette_ids=expected,
        experiment_id=experiment_id,
        minimum_reviewers=len(label_files),
    )
    return require_agreement_threshold(
        report,
        minimum_exact_rate=minimum_exact_rate,
        minimum_field_rates=minimum_field_rates,
    )


def verify_reviewer_packet_set(packet_dir: Path | str) -> dict[str, Any]:
    """Verify packet manifest digests and blinding invariants before scoring."""
    root = Path(packet_dir)
    manifest_path = root / "PACKET_MANIFEST.json"
    if not manifest_path.is_file():
        raise ReviewerPacketError("packet manifest not found", reason="manifest_missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReviewerPacketError("packet manifest is corrupt or unreadable", reason="manifest_corrupt") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != REVIEW_PACKET_MANIFEST_SCHEMA:
        raise ReviewerPacketError("unsupported packet manifest schema", reason="manifest_schema")
    if manifest.get("labels_present") is not False or manifest.get("qualified_claim") is not False:
        raise ReviewerPacketError("packet manifest must remain blinded and unqualified", reason="blinding_invariant")
    expected = tuple(str(value).strip() for value in manifest.get("expected_vignette_ids", []))
    reviewers = tuple(str(value).strip() for value in manifest.get("reviewer_ids", []))
    experiment_id = str(manifest.get("experiment_id", "")).strip()
    listed = manifest.get("files")
    if not expected or not experiment_id or len(reviewers) < 2 or not isinstance(listed, list):
        raise ReviewerPacketError("packet manifest is incomplete", reason="manifest_incomplete")
    if len(set(expected)) != len(expected) or len(set(reviewers)) != len(reviewers):
        raise ReviewerPacketError("packet manifest contains duplicate IDs", reason="manifest_duplicates")
    if {str(item.get("reviewer_id", "")).strip() for item in listed if isinstance(item, dict)} != set(reviewers):
        raise ReviewerPacketError("packet files do not match reviewer set", reason="reviewer_set_mismatch")
    root_resolved = root.resolve()
    seen_paths: set[str] = set()
    packet_data: list[dict[str, Any]] = []
    for item in listed:
        if not isinstance(item, dict):
            raise ReviewerPacketError("packet manifest file entry must be an object", reason="manifest_file_invalid")
        relative = str(item.get("path", "")).strip()
        if not relative or relative in seen_paths or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ReviewerPacketError(f"invalid packet file path: {relative!r}", reason="manifest_path_invalid")
        seen_paths.add(relative)
        path = root / relative
        if path.is_symlink() or not path.resolve().is_relative_to(root_resolved) or not path.is_file():
            raise ReviewerPacketError(f"packet file is missing or escapes root: {relative}", reason="packet_file_invalid")
        expected_digest = str(item.get("sha256", "")).strip().lower()
        if len(expected_digest) != 64 or _sha256_file(path) != expected_digest:
            raise ReviewerPacketError(f"packet digest mismatch: {relative}", reason="packet_digest_mismatch")
        try:
            packet = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ReviewerPacketError(f"packet is corrupt: {relative}", reason="packet_corrupt") from exc
        if not isinstance(packet, dict) or packet.get("schema") != REVIEW_PACKET_SCHEMA:
            raise ReviewerPacketError(f"unsupported packet schema: {relative}", reason="packet_schema")
        reviewer_id = str(packet.get("reviewer_id", "")).strip()
        if reviewer_id != str(item.get("reviewer_id", "")).strip() or packet.get("experiment_id") != experiment_id:
            raise ReviewerPacketError(f"packet identity mismatch: {relative}", reason="packet_identity_mismatch")
        if packet.get("labels_present") is not False or packet.get("qualified_claim") is not False:
            raise ReviewerPacketError(f"packet is not blinded: {relative}", reason="packet_blinding_invariant")
        items = packet.get("items")
        if not isinstance(items, list) or {str(entry.get("vignette_id", "")).strip() for entry in items if isinstance(entry, dict)} != set(expected):
            raise ReviewerPacketError(f"packet population mismatch: {relative}", reason="packet_population_mismatch")
        for entry in items:
            if not isinstance(entry, dict) or set(entry) != {"vignette_id", "prompt", "position", "source_digest"}:
                raise ReviewerPacketError(f"packet item leaks answer fields: {relative}", reason="packet_answer_leakage")
        packet_data.append(packet)
    return {
        "packet_dir": str(root),
        "manifest": manifest,
        "packet_count": len(packet_data),
        "all_digests_verified": True,
        "labels_present": False,
    }


def _vignette_digest(vignette: W0Vignette) -> str:
    payload = vignette.model_dump(by_alias=True, mode="json")
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
