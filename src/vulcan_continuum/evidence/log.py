"""Append-only evidence log with hash chain (EVD-009, PRV-009)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from vulcan_continuum.canonical import canonical_json, content_digest
from vulcan_continuum.evidence.envelope import EVENT_ENVELOPE_SCHEMA, EventEnvelope

GENESIS_HASH = "0" * 64
EVIDENCE_LOG_SCHEMA = "vulcan_continuum.evidence_log.v1"


class EvidenceLogError(ValueError):
    """Raised when evidence log integrity or append rules are violated."""


class AppendStatus(str, Enum):
    APPENDED = "appended"
    DUPLICATE = "duplicate"


@dataclass(frozen=True, slots=True)
class AppendResult:
    status: AppendStatus
    record_seq: int | None
    content_digest: str


class EvidenceRecord(BaseModel):
    """Single append-only log record with hash chain linkage."""

    record_seq: int
    prev_hash: str
    envelope: EventEnvelope
    record_hash: str
    schema_version: str = EVIDENCE_LOG_SCHEMA

    @classmethod
    def compute_record_hash(
        cls,
        *,
        record_seq: int,
        prev_hash: str,
        envelope: EventEnvelope,
        schema_version: str = EVIDENCE_LOG_SCHEMA,
    ) -> str:
        payload = {
            "envelope": envelope.to_canonical_dict(),
            "prev_hash": prev_hash,
            "record_seq": record_seq,
            "schema_version": schema_version,
        }
        return content_digest(payload)


class EvidenceLog:
    """Append-only JSONL evidence log with tamper-evident hash chain."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._records: list[EvidenceRecord] = []
        self._seen_digests: set[str] = set()
        if self.path.is_file():
            self._load()

    @property
    def records(self) -> tuple[EvidenceRecord, ...]:
        return tuple(self._records)

    @property
    def head_hash(self) -> str:
        if not self._records:
            return GENESIS_HASH
        return self._records[-1].record_hash

    def append(self, envelope: EventEnvelope) -> AppendResult:
        """Append an envelope or detect duplicate delivery without duplicating facts."""
        digest = envelope.content_digest
        if digest in self._seen_digests:
            return AppendResult(
                status=AppendStatus.DUPLICATE,
                record_seq=None,
                content_digest=digest,
            )

        record_seq = len(self._records)
        prev_hash = self.head_hash
        record_hash = EvidenceRecord.compute_record_hash(
            record_seq=record_seq,
            prev_hash=prev_hash,
            envelope=envelope,
        )
        record = EvidenceRecord(
            record_seq=record_seq,
            prev_hash=prev_hash,
            envelope=envelope,
            record_hash=record_hash,
        )
        self._validate_new_record(record)
        self._records.append(record)
        self._seen_digests.add(digest)
        self._persist_record(record)
        return AppendResult(
            status=AppendStatus.APPENDED,
            record_seq=record_seq,
            content_digest=digest,
        )

    def verify_chain(self) -> None:
        """Verify hash chain integrity for all loaded records."""
        expected_prev = GENESIS_HASH
        seen: set[str] = set()
        for index, record in enumerate(self._records):
            if record.record_seq != index:
                raise EvidenceLogError(
                    f"record sequence mismatch at index {index}: "
                    f"expected {index}, got {record.record_seq}"
                )
            if record.prev_hash != expected_prev:
                raise EvidenceLogError(
                    f"hash chain broken at record {index}: prev_hash mismatch"
                )
            expected_hash = EvidenceRecord.compute_record_hash(
                record_seq=record.record_seq,
                prev_hash=record.prev_hash,
                envelope=record.envelope,
                schema_version=record.schema_version,
            )
            if record.record_hash != expected_hash:
                raise EvidenceLogError(
                    f"record hash mismatch at index {index} (tampered content)"
                )
            digest = record.envelope.content_digest
            if digest in seen:
                raise EvidenceLogError(
                    f"duplicate authoritative fact at record {index}"
                )
            seen.add(digest)
            expected_prev = record.record_hash

    def _validate_new_record(self, record: EvidenceRecord) -> None:
        if record.record_seq != len(self._records):
            raise EvidenceLogError("record_seq must match append position")
        if record.prev_hash != self.head_hash:
            raise EvidenceLogError("prev_hash must match current head")
        expected_hash = EvidenceRecord.compute_record_hash(
            record_seq=record.record_seq,
            prev_hash=record.prev_hash,
            envelope=record.envelope,
            schema_version=record.schema_version,
        )
        if record.record_hash != expected_hash:
            raise EvidenceLogError("record_hash does not match envelope content")

    def _persist_record(self, record: EvidenceRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = canonical_json(record.model_dump(mode="json")) + "\n"
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line)

    def _load(self) -> None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise EvidenceLogError(f"evidence log unreadable: {self.path}") from exc
        if not text.strip():
            return
        records: list[EvidenceRecord] = []
        for line_no, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise EvidenceLogError(
                    f"corrupt JSONL at line {line_no}: {self.path}"
                ) from exc
            try:
                record = EvidenceRecord.model_validate(raw)
            except Exception as exc:
                raise EvidenceLogError(
                    f"invalid evidence record at line {line_no}: {exc}"
                ) from exc
            records.append(record)
        self._records = records
        self._seen_digests = {
            record.envelope.content_digest for record in self._records
        }
        self.verify_chain()

    @staticmethod
    def file_digest(path: Path | str) -> str:
        """SHA-256 hex digest of the raw log file bytes."""
        data = Path(path).read_bytes()
        return hashlib.sha256(data).hexdigest()

    def to_manifest_payload(self) -> dict[str, Any]:
        return {
            "head_hash": self.head_hash,
            "log_digest": self.file_digest(self.path) if self.path.is_file() else None,
            "record_count": len(self._records),
            "schema_version": EVIDENCE_LOG_SCHEMA,
        }
