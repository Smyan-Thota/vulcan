"""Replay error types (RPL-001/002/009)."""

from __future__ import annotations


class ReplayError(ValueError):
    """Base error for continuum replay failures."""


class EvidenceInvalid(ReplayError):
    """Raised when sealed evidence is empty, truncated, or incomplete (RPL-009)."""


class ForbiddenProviderCallError(ReplayError):
    """Raised when exact replay would invoke a new provider/model call (RPL-001)."""
