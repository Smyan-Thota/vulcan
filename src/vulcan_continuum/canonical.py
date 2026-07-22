"""Canonical JSON helpers for content-addressed Wave 0 artifacts."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(payload: dict[str, Any] | list[Any]) -> str:
    """Return deterministic JSON text (sorted keys, compact separators)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def content_digest(payload: dict[str, Any] | list[Any]) -> str:
    """SHA-256 hex digest of canonical JSON bytes."""
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
