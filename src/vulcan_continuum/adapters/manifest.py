"""Machine-readable adapter capability manifests (ADP-001/002)."""

from __future__ import annotations

import json
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from vulcan_continuum.adapters.errors import AdapterCapabilityError

CAPABILITY_MANIFEST_SCHEMA = "vulcan_continuum.adapter_capability_manifest.v1"
_MANIFESTS_DIR = Path(__file__).resolve().parent / "manifests"
_SCHEMA_PATH = _MANIFESTS_DIR / "capability_manifest.schema.json"


class ToolVisibility(str, Enum):
    NONE = "none"
    NAMES_ONLY = "names_only"
    ARGS_AND_RESULTS = "args_and_results"
    PARTIAL = "partial"
    FULL = "full"


class ConformanceLevel(str, Enum):
    SHAPE_ONLY = "shape_only"
    RECORDED_CONTRACT = "recorded_contract"
    SANDBOX_LIVE = "sandbox_live"
    PROVIDER_LIVE = "provider_live"
    PRODUCTION_OBSERVED = "production_observed"


class ObservabilityCoverage(BaseModel):
    provider_request_response: bool
    usage_and_timing: bool
    tool_calls: bool
    streaming_partials: bool
    capture_gaps_declared: bool
    notes: str = ""


class CancellationCapability(BaseModel):
    supported: bool
    semantics: str
    best_effort: bool = False

    @field_validator("semantics")
    @classmethod
    def _semantics_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("cancellation.semantics must be non-empty")
        return value.strip()


class ToolSemantics(BaseModel):
    supported: bool
    visibility: ToolVisibility
    notes: str = ""


class IdentitySupport(BaseModel):
    workload_identity: bool
    remote_execution_identity: bool
    notes: str = ""


class ModelVersionVisibility(BaseModel):
    requested_model_recorded: bool
    resolved_model_visible: bool
    alias_probe_required: bool
    notes: str = ""


class CapabilityManifest(BaseModel):
    """ADP-001/002 machine-readable adapter capability descriptor."""

    model_config = ConfigDict(populate_by_name=True)

    schema_id: str = Field(
        default=CAPABILITY_MANIFEST_SCHEMA,
        alias="schema",
        description="Manifest schema identifier (JSON key: schema)",
    )
    adapter_id: str
    adapter_version: str
    display_name: str = ""
    supports_live: bool
    supports_recorded: bool
    supports_simulated: bool
    observability_coverage: ObservabilityCoverage
    cancellation: CancellationCapability
    tool_semantics: ToolSemantics
    identity_support: IdentitySupport
    model_version_visibility: ModelVersionVisibility
    known_gaps: list[str] = Field(default_factory=list)
    conformance_level: ConformanceLevel | None = None

    @field_validator("adapter_id", "adapter_version")
    @classmethod
    def _required_non_empty(cls, value: str, info: Any) -> str:
        if not value or not value.strip():
            raise ValueError(f"{info.field_name} must be non-empty")
        return value.strip()

    @field_validator("known_gaps")
    @classmethod
    def _gaps_non_empty_items(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = item.strip() if isinstance(item, str) else ""
            if not text:
                raise ValueError("known_gaps entries must be non-empty strings")
            cleaned.append(text)
        return cleaned

    @model_validator(mode="after")
    def _schema_const(self) -> CapabilityManifest:
        if self.schema_id != CAPABILITY_MANIFEST_SCHEMA:
            raise ValueError(
                f"unsupported capability manifest schema: {self.schema_id!r}"
            )
        return self

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)


@lru_cache(maxsize=1)
def load_capability_manifest_schema() -> dict[str, Any]:
    """Load the JSON Schema document for CapabilityManifest validation."""
    if not _SCHEMA_PATH.is_file():
        raise AdapterCapabilityError(
            f"capability manifest schema missing: {_SCHEMA_PATH}"
        )
    try:
        raw = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AdapterCapabilityError(
            f"capability manifest schema unreadable: {_SCHEMA_PATH}"
        ) from exc
    if not isinstance(raw, dict):
        raise AdapterCapabilityError("capability manifest schema root must be an object")
    return raw


def validate_capability_manifest_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate a raw mapping against the JSON Schema (ADP-001/002)."""
    schema = load_capability_manifest_schema()
    try:
        jsonschema.validate(instance=payload, schema=schema)
    except jsonschema.ValidationError as exc:
        raise AdapterCapabilityError(
            f"capability manifest failed JSON Schema validation: {exc.message}"
        ) from exc
    return payload


def parse_capability_manifest(payload: dict[str, Any]) -> CapabilityManifest:
    """JSON Schema validate then parse into CapabilityManifest."""
    validate_capability_manifest_payload(payload)
    try:
        return CapabilityManifest.model_validate(payload)
    except Exception as exc:  # pydantic ValidationError
        raise AdapterCapabilityError(
            f"capability manifest failed structural validation: {exc}"
        ) from exc


def load_capability_manifest(path: Path | str) -> CapabilityManifest:
    """Load and validate a capability manifest JSON file."""
    source = Path(path)
    if not source.is_file():
        raise AdapterCapabilityError(f"capability manifest not found: {source}")
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AdapterCapabilityError(
            f"capability manifest unreadable or corrupt: {source}"
        ) from exc
    if not isinstance(raw, dict):
        raise AdapterCapabilityError("capability manifest root must be a JSON object")
    return parse_capability_manifest(raw)


def example_manifest_path(adapter_id: str) -> Path:
    """Resolve shipped example manifest path by adapter_id."""
    candidate = _MANIFESTS_DIR / f"{adapter_id}.json"
    if not candidate.is_file():
        raise AdapterCapabilityError(
            f"no shipped example manifest for adapter_id={adapter_id!r}"
        )
    return candidate


def load_example_manifest(adapter_id: str) -> CapabilityManifest:
    """Load a shipped example capability manifest (grok_supervisor, composer_worker)."""
    return load_capability_manifest(example_manifest_path(adapter_id))


def manifests_dir() -> Path:
    """Directory containing JSON Schema and shipped example manifests."""
    return _MANIFESTS_DIR
