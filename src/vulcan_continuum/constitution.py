"""Machine-readable constitution loader."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from vulcan_continuum.claims import (
    clm001_versioned_registry,
    clm002_required_claim_fields,
    clm003_stratified_aggregation_rule,
    clm004_binary_label_rule,
)
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind

_CONSTITUTION_PATH = Path(__file__).with_name("constitution.md")


@dataclass(frozen=True)
class Constitution:
    """Parsed measurement constitution summary."""

    version: str
    claim_ladder: tuple[str, ...]
    independence_rules: dict[str, str]
    run_kinds: tuple[str, ...]
    outcome_kinds: tuple[str, ...]
    metric_required_fields: tuple[str, ...]
    source_path: Path

    def summary(self) -> dict[str, object]:
        return {
            "version": self.version,
            "claim_ladder": list(self.claim_ladder),
            "independence_rules": dict(self.independence_rules),
            "run_kinds": list(self.run_kinds),
            "outcome_kinds": list(self.outcome_kinds),
            "metric_required_fields": list(self.metric_required_fields),
            "source_path": str(self.source_path),
        }


_CLAIM_LADDER: tuple[str, ...] = (
    "conformance",
    "detection",
    "localization",
    "containment",
    "recovery",
    "causal_repair_efficacy",
    "robustness",
    "calibration",
    "efficiency",
    "operational_readiness",
)

_METRIC_REQUIRED_FIELDS: tuple[str, ...] = (
    "numerator",
    "denominator",
    "exclusions",
    "uncertainty_method",
    "evidence_predicate",
)


def load_constitution(path: Path | None = None) -> Constitution:
    """Load constitution metadata; markdown body is the human-readable source."""
    source = path or _CONSTITUTION_PATH
    if not source.is_file():
        raise FileNotFoundError(f"constitution document not found: {source}")

    version = "0.1.0"
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.startswith("Version:"):
            version = line.split(":", 1)[1].strip().split()[0]
            break

    return Constitution(
        version=version,
        claim_ladder=_CLAIM_LADDER,
        independence_rules={
            "CLM-001": clm001_versioned_registry(),
            "CLM-002": "Required fields: " + ", ".join(clm002_required_claim_fields()),
            "CLM-003": clm003_stratified_aggregation_rule(),
            "CLM-004": clm004_binary_label_rule(),
            "CLM-010": (
                "Legacy harness results are legacy_synthetic fixture evidence; "
                "not live-agent effectiveness."
            ),
        },
        run_kinds=tuple(kind.value for kind in RunKind),
        outcome_kinds=tuple(kind.value for kind in OutcomeKind),
        metric_required_fields=_METRIC_REQUIRED_FIELDS,
        source_path=source,
    )
