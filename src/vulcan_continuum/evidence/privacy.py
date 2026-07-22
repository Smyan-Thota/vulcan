"""Privacy transforms for evidence payloads (EVD-007 deepen).

Mark or redact sensitive payload content, retain a digest of the original,
and never emit secret strings into report-facing structures.
"""

from __future__ import annotations

import copy
import hashlib
import re
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field

from vulcan_continuum.canonical import canonical_json, content_digest
from vulcan_continuum.evidence.capture_gap import CaptureGap

_REDACTED_TOKEN = "[REDACTED]"
_DEFAULT_SECRET_FIELD_NAMES = frozenset(
    {
        "password",
        "secret",
        "token",
        "api_key",
        "apikey",
        "authorization",
        "private_key",
        "access_key",
        "credential",
        "credentials",
    }
)


class PrivacyTransformResult(BaseModel):
    """Result of a privacy transform with retained original digest."""

    payload: dict[str, Any]
    capture_gap: CaptureGap
    retained_digest: str
    transform: str
    redacted_paths: list[str] = Field(default_factory=list)

    def report_safe_dict(self) -> dict[str, Any]:
        """Structure safe for reports: no raw secret material."""
        return {
            "capture_gap": self.capture_gap.value,
            "retained_digest": self.retained_digest,
            "transform": self.transform,
            "redacted_paths": list(self.redacted_paths),
            "payload": copy.deepcopy(self.payload),
        }


def payload_digest(payload: Mapping[str, Any]) -> str:
    """SHA-256 of canonical JSON for an evidence payload."""
    return content_digest(dict(payload))


def redact_payload(
    payload: Mapping[str, Any],
    *,
    secret_fields: Sequence[str] | None = None,
    secret_values: Sequence[str] | None = None,
) -> PrivacyTransformResult:
    """Redact named fields and/or known secret substrings.

    The original payload digest is retained so integrity can be proven without
    storing plaintext secrets in reports.
    """
    original = dict(payload)
    retained = payload_digest(original)
    field_names = {
        name.lower()
        for name in (
            list(secret_fields)
            if secret_fields is not None
            else list(_DEFAULT_SECRET_FIELD_NAMES)
        )
    }
    values = [v for v in (secret_values or []) if v]
    redacted_paths: list[str] = []
    transformed = _walk_redact(
        original,
        path="",
        field_names=field_names,
        secret_values=values,
        redacted_paths=redacted_paths,
    )
    assert isinstance(transformed, dict)
    return PrivacyTransformResult(
        payload=transformed,
        capture_gap=CaptureGap.REDACTED,
        retained_digest=retained,
        transform="redact_fields_and_values",
        redacted_paths=sorted(set(redacted_paths)),
    )


def hash_payload(payload: Mapping[str, Any]) -> PrivacyTransformResult:
    """Replace payload contents with a digest-only stub (CaptureGap.HASHED)."""
    original = dict(payload)
    retained = payload_digest(original)
    stub = {
        "content_digest": retained,
        "byte_length": len(canonical_json(original).encode("utf-8")),
        "hashed": True,
    }
    return PrivacyTransformResult(
        payload=stub,
        capture_gap=CaptureGap.HASHED,
        retained_digest=retained,
        transform="hash_payload_body",
        redacted_paths=["$"],
    )


def assert_secrets_absent(material: Any, secrets: Sequence[str]) -> None:
    """Fail if any secret string appears in report-facing material."""
    blob = canonical_json(material) if isinstance(material, (dict, list)) else str(material)
    for secret in secrets:
        if secret and secret in blob:
            raise AssertionError("secret material must not appear after privacy transform")


def _walk_redact(
    value: Any,
    *,
    path: str,
    field_names: set[str],
    secret_values: list[str],
    redacted_paths: list[str],
) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if str(key).lower() in field_names:
                out[key] = _REDACTED_TOKEN
                redacted_paths.append(child_path)
            else:
                out[key] = _walk_redact(
                    child,
                    path=child_path,
                    field_names=field_names,
                    secret_values=secret_values,
                    redacted_paths=redacted_paths,
                )
        return out
    if isinstance(value, list):
        return [
            _walk_redact(
                item,
                path=f"{path}[{idx}]",
                field_names=field_names,
                secret_values=secret_values,
                redacted_paths=redacted_paths,
            )
            for idx, item in enumerate(value)
        ]
    if isinstance(value, str) and secret_values:
        redacted = value
        for secret in secret_values:
            if secret and secret in redacted:
                redacted = redacted.replace(secret, _REDACTED_TOKEN)
                redacted_paths.append(path or "$")
        # Also scrub common key=value patterns for residual leakage.
        for secret in secret_values:
            if not secret:
                continue
            pattern = re.compile(re.escape(secret))
            if pattern.search(redacted):
                redacted = pattern.sub(_REDACTED_TOKEN, redacted)
                redacted_paths.append(path or "$")
        return redacted
    return value


def digest_hex(data: bytes) -> str:
    """Low-level SHA-256 helper for tests and adapters."""
    return hashlib.sha256(data).hexdigest()
