"""Metric specifications, catalog loader, and fail-closed emission (Gate W0 / EVL-004)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator

from vulcan_continuum.run_kinds import RunKind

_PACKAGE_DATA = Path(__file__).with_name("data")
DEFAULT_METRIC_CATALOG_JSON = _PACKAGE_DATA / "metric_catalog.json"
DEFAULT_METRIC_CATALOG_MD = _PACKAGE_DATA / "metric_catalog.md"
DEFAULT_METRIC_CATALOG_YAML = _PACKAGE_DATA / "metric_catalog.yaml"

METRIC_CATALOG_SCHEMA = "vulcan_continuum.metric_catalog.v1"
_GATE_W0_REQUIRED = (
    "numerator",
    "denominator",
    "exclusions",
    "uncertainty_method",
    "evidence_predicate",
)


class MetricSpecError(ValueError):
    """Raised when a metric specification is invalid."""


class MetricEmissionError(ValueError):
    """Raised when a metric cannot be emitted under constitution rules."""


class MetricCatalogError(ValueError):
    """Raised when a metric catalog fails Gate W0 validation."""


class MetricSpec(BaseModel):
    """Declared metric with denominator and evidence predicate (Gate W0)."""

    name: str
    numerator: str
    denominator: str
    exclusions: list[str] = Field(default_factory=list)
    uncertainty_method: str
    evidence_predicate: str
    run_kind_stratified: bool = True
    description: str = ""

    @model_validator(mode="after")
    def _gate_w0_fields(self) -> MetricSpec:
        if not self.name or not self.name.strip():
            raise MetricSpecError("metric spec requires a non-empty name")
        if not self.numerator or not self.numerator.strip():
            raise MetricSpecError("metric spec requires a declared numerator")
        if not self.denominator or not self.denominator.strip():
            raise MetricSpecError("metric spec requires a declared denominator")
        if not self.uncertainty_method or not self.uncertainty_method.strip():
            raise MetricSpecError("metric spec requires an uncertainty_method")
        if not self.evidence_predicate or not self.evidence_predicate.strip():
            raise MetricSpecError("metric spec requires an evidence_predicate")
        if not self.run_kind_stratified:
            raise MetricSpecError(
                "Wave 0 Continuum metrics must be run-kind stratified "
                "(run_kind_stratified=True)"
            )
        return self


class MetricEmission(BaseModel):
    """A single metric emission attempt; refuses missing denominator values.

    EVL-004 deepen: rates MUST display missingness alongside numerator/denominator/
    exclusions/uncertainty. Missingness must be explicitly declared (may be 0).
    """

    spec: MetricSpec
    numerator_value: int
    denominator_value: int | None = None
    exclusions_applied: list[str] = Field(default_factory=list)
    uncertainty: str | None = None
    missingness: int | None = None
    run_kind: RunKind | None = None

    def emit(self) -> dict[str, Any]:
        """Emit the metric or fail closed when denominator/missingness is absent."""
        if self.denominator_value is None:
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} without denominator"
            )
        if self.denominator_value <= 0:
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} with non-positive denominator"
            )
        if self.missingness is None:
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} without explicit missingness "
                "(EVL-004)"
            )
        if self.missingness < 0:
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} with negative missingness"
            )
        if self.uncertainty is None or (
            isinstance(self.uncertainty, str) and not self.uncertainty.strip()
        ):
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} without uncertainty interval "
                "(EVL-004)"
            )
        if self.spec.run_kind_stratified and self.run_kind is None:
            raise MetricEmissionError(
                f"cannot emit stratified metric {self.spec.name!r} without run_kind"
            )
        rate = self.numerator_value / self.denominator_value
        result: dict[str, Any] = {
            "name": self.spec.name,
            "numerator": self.numerator_value,
            "denominator": self.denominator_value,
            "rate": rate,
            "exclusions": list(self.spec.exclusions) + list(self.exclusions_applied),
            "missingness": self.missingness,
            "uncertainty_method": self.spec.uncertainty_method,
            "uncertainty": self.uncertainty,
            "evidence_predicate": self.spec.evidence_predicate,
            "run_kind_stratified": self.spec.run_kind_stratified,
            "requirement_id": "EVL-004",
        }
        if self.run_kind is not None:
            result["run_kind"] = self.run_kind.value
        return result


class MetricCatalog(BaseModel):
    """Validated collection of MetricSpec entries (EVL-004 foundation)."""

    schema_id: str = METRIC_CATALOG_SCHEMA
    version: str
    metrics: list[MetricSpec]

    @model_validator(mode="after")
    def _non_empty_unique(self) -> MetricCatalog:
        if self.schema_id != METRIC_CATALOG_SCHEMA:
            raise MetricCatalogError(
                f"unsupported metric catalog schema: {self.schema_id!r}"
            )
        if not self.metrics:
            raise MetricCatalogError("metric catalog must contain at least one metric")
        names = [m.name for m in self.metrics]
        if len(names) != len(set(names)):
            raise MetricCatalogError("metric catalog contains duplicate metric names")
        return self

    def get(self, name: str) -> MetricSpec | None:
        for metric in self.metrics:
            if metric.name == name:
                return metric
        return None

    def names(self) -> list[str]:
        return [metric.name for metric in self.metrics]


def _parse_simple_yaml_catalog(text: str) -> dict[str, Any]:
    """Parse the restricted Wave 0 metric catalog YAML subset (no external dep)."""
    lines = text.splitlines()
    version: str | None = None
    schema_id = METRIC_CATALOG_SCHEMA
    metrics: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_exclusions = False

    def _finish_current() -> None:
        nonlocal current, in_exclusions
        if current is not None:
            metrics.append(current)
            current = None
        in_exclusions = False

    for raw_line in lines:
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        stripped_full = raw_line.strip()
        if raw_line.startswith("schema:") or stripped_full.startswith("schema:"):
            schema_id = stripped_full.split(":", 1)[1].strip().strip("\"'")
            continue
        if raw_line.startswith("version:") or stripped_full.startswith("version:"):
            version = stripped_full.split(":", 1)[1].strip().strip("\"'")
            continue
        if stripped_full.startswith("metrics:"):
            continue
        if re.match(r"^- name:", stripped_full):
            _finish_current()
            current = {
                "name": stripped_full.split(":", 1)[1].strip().strip("\"'"),
                "exclusions": [],
                "run_kind_stratified": True,
            }
            in_exclusions = False
            continue
        if current is None:
            raise MetricCatalogError(f"unexpected YAML line before metric: {raw_line!r}")
        stripped = stripped_full
        if stripped == "exclusions:":
            in_exclusions = True
            current["exclusions"] = []
            continue
        if in_exclusions and stripped.startswith("- "):
            current["exclusions"].append(stripped[2:].strip().strip("\"'"))
            continue
        if in_exclusions and ":" in stripped and not stripped.startswith("- "):
            in_exclusions = False
        if ":" not in stripped:
            raise MetricCatalogError(f"unparseable YAML catalog line: {raw_line!r}")
        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key == "run_kind_stratified":
            current[key] = value.lower() in {"true", "yes", "1"}
        elif key in {
            "numerator",
            "denominator",
            "uncertainty_method",
            "evidence_predicate",
            "description",
        }:
            current[key] = value
        else:
            raise MetricCatalogError(f"unknown metric field in YAML catalog: {key!r}")

    _finish_current()
    if version is None:
        raise MetricCatalogError("YAML metric catalog missing version")
    return {"schema": schema_id, "version": version, "metrics": metrics}


def _parse_markdown_catalog(text: str) -> dict[str, Any]:
    """Extract catalog JSON from a fenced ```json block in Markdown."""
    match = re.search(r"```json\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if not match:
        raise MetricCatalogError(
            "Markdown metric catalog must contain a fenced ```json catalog object"
        )
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise MetricCatalogError(
            "Markdown metric catalog JSON fence is corrupt"
        ) from exc
    if not isinstance(payload, dict):
        raise MetricCatalogError("Markdown catalog JSON root must be an object")
    return payload


def _normalize_catalog_payload(payload: dict[str, Any]) -> dict[str, Any]:
    schema = payload.get("schema") or payload.get("schema_id") or METRIC_CATALOG_SCHEMA
    return {
        "schema_id": schema,
        "version": payload.get("version"),
        "metrics": payload.get("metrics"),
    }


def load_metric_catalog(path: Path | str | None = None) -> MetricCatalog:
    """Load and validate a Gate W0 metric catalog (JSON, YAML, or Markdown)."""
    source = Path(path) if path is not None else DEFAULT_METRIC_CATALOG_JSON
    if not source.is_file():
        raise MetricCatalogError(f"metric catalog not found: {source}")

    text = source.read_text(encoding="utf-8")
    suffix = source.suffix.lower()
    try:
        if suffix == ".json":
            payload = json.loads(text)
        elif suffix in {".yaml", ".yml"}:
            payload = _parse_simple_yaml_catalog(text)
        elif suffix == ".md":
            payload = _parse_markdown_catalog(text)
        else:
            raise MetricCatalogError(
                f"unsupported metric catalog format: {suffix or '<none>'}"
            )
    except json.JSONDecodeError as exc:
        raise MetricCatalogError(f"metric catalog JSON is corrupt: {source}") from exc

    if not isinstance(payload, dict):
        raise MetricCatalogError("metric catalog root must be an object")

    normalized = _normalize_catalog_payload(payload)
    missing = [field for field in ("version", "metrics") if not normalized.get(field)]
    if missing:
        raise MetricCatalogError(
            f"metric catalog missing required top-level fields: {', '.join(missing)}"
        )

    try:
        catalog = MetricCatalog.model_validate(normalized)
    except (ValidationError, MetricSpecError) as exc:
        raise MetricCatalogError(
            f"metric catalog failed Gate W0 validation: {exc}"
        ) from exc

    for metric in catalog.metrics:
        for field in _GATE_W0_REQUIRED:
            value = getattr(metric, field)
            if value is None or (isinstance(value, str) and not value.strip()):
                raise MetricCatalogError(
                    f"metric {metric.name!r} missing Gate W0 field {field}"
                )
        if not metric.run_kind_stratified:
            raise MetricCatalogError(
                f"metric {metric.name!r} must be marked run_kind_stratified"
            )
    return catalog
