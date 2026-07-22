"""W3C Trace Context helpers (EVD-002)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_TRACEPARENT_RE = re.compile(
    r"^(?P<version>[0-9a-f]{2})-"
    r"(?P<trace_id>[0-9a-f]{32})-"
    r"(?P<parent_id>[0-9a-f]{16})-"
    r"(?P<flags>[0-9a-f]{2})$",
    re.IGNORECASE,
)

_INVALID_TRACE_ID = "0" * 32
_INVALID_PARENT_ID = "0" * 16


class TraceContextError(ValueError):
    """Raised when traceparent parsing or emission fails."""


@dataclass(frozen=True, slots=True)
class TraceParent:
    """Parsed W3C traceparent fields."""

    version: str
    trace_id: str
    parent_id: str
    flags: str

    @property
    def sampled(self) -> bool:
        return (int(self.flags, 16) & 0x01) == 0x01


def parse_traceparent(value: str) -> TraceParent:
    """Parse a W3C traceparent header value; reject malformed input."""
    if not isinstance(value, str) or not value.strip():
        raise TraceContextError("traceparent must be a non-empty string")

    match = _TRACEPARENT_RE.match(value.strip())
    if match is None:
        raise TraceContextError(f"malformed traceparent: {value!r}")

    version = match.group("version").lower()
    trace_id = match.group("trace_id").lower()
    parent_id = match.group("parent_id").lower()
    flags = match.group("flags").lower()

    if version != "00":
        raise TraceContextError(f"unsupported traceparent version: {version!r}")
    if trace_id == _INVALID_TRACE_ID:
        raise TraceContextError("traceparent trace-id must not be all zeros")
    if parent_id == _INVALID_PARENT_ID:
        raise TraceContextError("traceparent parent-id must not be all zeros")

    return TraceParent(
        version=version,
        trace_id=trace_id,
        parent_id=parent_id,
        flags=flags,
    )


def format_traceparent(
    *,
    trace_id: str,
    parent_id: str,
    flags: str = "01",
    version: str = "00",
) -> str:
    """Emit a W3C traceparent header value."""
    candidate = f"{version}-{trace_id}-{parent_id}-{flags}"
    parsed = parse_traceparent(candidate)
    return (
        f"{parsed.version}-{parsed.trace_id}-"
        f"{parsed.parent_id}-{parsed.flags}"
    )
