"""Capture-gap declarations for evidence content (EVD-007)."""

from __future__ import annotations

from enum import Enum


class CaptureGap(str, Enum):
    """How event or artifact content was captured."""

    RAW = "raw"
    REDACTED = "redacted"
    HASHED = "hashed"
    SUMMARIZED = "summarized"
    SAMPLED = "sampled"
    UNAVAILABLE = "unavailable"
    NOT_CAPTURED = "not_captured"
