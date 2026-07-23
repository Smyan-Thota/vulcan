"""Versioned claim registry and CLM-001..004 / CLM-010 helpers.

CLM-005/006/008/009 live in sibling modules:
``claim_dependencies``, ``trial_visibility``, ``emergency_exceptions``,
``claim_corrections``.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from vulcan_continuum.canonical import canonical_json, content_digest
from vulcan_continuum.evidence.observer_effect import (
    EVD013_REQUIREMENT_ID,
    InstrumentationArmKind,
    ObserverEffectArmResult,
    refuse_mixing_observer_effect_into_baseline,
)
from vulcan_continuum.qualification.readiness import (
    QualificationReadinessError,
    refuse_claim_qualified_transition_production,
)

CLAIM_REGISTRY_SCHEMA = "vulcan_continuum.claim_registry.v1"
DEFAULT_CLAIMS_DIR = Path("artifacts/continuum/claims")


class ClaimStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    REVOKED = "revoked"
    REQUALIFICATION_REQUIRED = "requalification_required"
    # Reserved release state — refuse without empty qualification blockers.
    QUALIFIED = "qualified"


class ClaimValidationError(ValueError):
    """Raised when a claim fails constitution validation."""


class ClaimRegistryPersistenceError(ValueError):
    """Raised when claim registry save/load fails closed (corrupt or tampered)."""


class BinaryLabelEmissionError(ValueError):
    """Raised when a binary PASS label lacks predicates or evidence links (CLM-004)."""


class Claim(BaseModel):
    """A versioned, externally visible reliability or safety claim (CLM-001/002)."""

    claim_id: str
    version: str
    population: str
    intervention: str
    comparator: str
    outcome: str
    environment: str
    uncertainty: str
    exclusions: list[str] = Field(default_factory=list)
    expiration: datetime
    status: ClaimStatus = ClaimStatus.DRAFT
    time_horizon: str
    versions: dict[str, str]

    @field_validator("population", "uncertainty", "time_horizon")
    @classmethod
    def _non_empty_required(cls, value: str, info: Any) -> str:
        if not value or not value.strip():
            raise ValueError(f"{info.field_name} is required and must be non-empty")
        return value.strip()

    @field_validator("versions")
    @classmethod
    def _versions_non_empty(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            raise ValueError("versions is required and must be non-empty")
        return value

    @model_validator(mode="after")
    def _validate_required_fields(self) -> Claim:
        missing = [
            name
            for name, value in (
                ("intervention", self.intervention),
                ("comparator", self.comparator),
                ("outcome", self.outcome),
                ("environment", self.environment),
            )
            if not value or not str(value).strip()
        ]
        if missing:
            raise ClaimValidationError(
                f"claim {self.claim_id}@{self.version} missing required fields: {', '.join(missing)}"
            )
        return self

    @model_validator(mode="after")
    def _refuse_qualified_status_without_readiness(self) -> Claim:
        """Fail closed on direct Claim construction bypassing ClaimRegistry gates."""
        try:
            refuse_claim_qualified_transition_production(
                claim_id=self.claim_id,
                version=self.version,
                new_status=self.status,
            )
        except QualificationReadinessError as exc:
            raise ClaimValidationError(str(exc)) from exc
        return self

    @classmethod
    def model_construct(
        cls,
        _fields_set: set[str] | None = None,
        **values: Any,
    ) -> Claim:
        """Construct without pydantic validators, but still refuse QUALIFIED.

        ``model_construct`` normally skips validators; this override closes that
        bypass by calling the same readiness refuse used on construction.

        ``ClaimRegistry.register`` / ``update_status`` remain the authoritative
        qualification path; this guard is defense-in-depth only.
        """
        status = values.get("status", ClaimStatus.DRAFT)
        claim_id = str(values.get("claim_id", "") or "<unknown>")
        version = str(values.get("version", "") or "<unknown>")
        try:
            refuse_claim_qualified_transition_production(
                claim_id=claim_id,
                version=version,
                new_status=status,
            )
        except QualificationReadinessError as exc:
            raise ClaimValidationError(str(exc)) from exc
        return super().model_construct(_fields_set=_fields_set, **values)


class ClaimRegistry:
    """Versioned claim registry; every external claim must be registered (CLM-001)."""

    def __init__(self) -> None:
        self._claims: dict[tuple[str, str], Claim] = {}

    def register(self, claim: Claim) -> None:
        key = (claim.claim_id, claim.version)
        if key in self._claims:
            raise ClaimValidationError(
                f"claim {claim.claim_id}@{claim.version} already registered"
            )
        refuse_claim_qualified_transition_production(
            claim_id=claim.claim_id,
            version=claim.version,
            new_status=claim.status,
        )
        self._claims[key] = claim

    def get(self, claim_id: str, version: str) -> Claim | None:
        return self._claims.get((claim_id, version))

    def update_status(self, claim_id: str, version: str, status: ClaimStatus) -> Claim:
        """Replace claim status in-place (CLM-005 dependency invalidation)."""
        key = (claim_id, version)
        existing = self._claims.get(key)
        if existing is None:
            raise ClaimValidationError(f"claim {claim_id}@{version} is not registered")
        refuse_claim_qualified_transition_production(
            claim_id=claim_id,
            version=version,
            new_status=status,
        )
        updated = existing.model_copy(update={"status": status})
        self._claims[key] = updated
        return updated

    def list_versions(self, claim_id: str) -> list[str]:
        return sorted(
            version for (cid, version) in self._claims if cid == claim_id
        )

    def all_claims(self) -> list[Claim]:
        return list(self._claims.values())

    def to_payload(self) -> dict[str, Any]:
        """Serialize registry claims for content-addressed persistence."""
        claims = [
            claim.model_dump(mode="json")
            for claim in sorted(
                self._claims.values(),
                key=lambda c: (c.claim_id, c.version),
            )
        ]
        return {
            "schema": CLAIM_REGISTRY_SCHEMA,
            "claims": claims,
        }

    def content_hash(self) -> str:
        """SHA-256 of the canonical claims payload (excluding the digest field)."""
        return content_digest(self.to_payload())

    def save(self, directory: Path | str | None = None) -> Path:
        """Persist registry as content-addressed JSON under ``directory``.

        Writes ``{content_hash}.json`` containing schema, claims, and a
        ``content_hash`` field that must match the payload digest.
        """
        root = Path(directory) if directory is not None else DEFAULT_CLAIMS_DIR
        root.mkdir(parents=True, exist_ok=True)
        payload = self.to_payload()
        digest = content_digest(payload)
        sealed = {**payload, "content_hash": digest}
        path = root / f"{digest}.json"
        path.write_text(canonical_json(sealed) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path | str) -> ClaimRegistry:
        """Load a content-addressed registry JSON; fail closed on tamper/corrupt."""
        source = Path(path)
        if not source.is_file():
            raise ClaimRegistryPersistenceError(
                f"claim registry file not found: {source}"
            )
        try:
            raw_text = source.read_text(encoding="utf-8")
            raw = json.loads(raw_text)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ClaimRegistryPersistenceError(
                f"claim registry is corrupt or unreadable: {source}"
            ) from exc

        if not isinstance(raw, dict):
            raise ClaimRegistryPersistenceError(
                "claim registry root must be a JSON object"
            )

        schema = raw.get("schema")
        if schema != CLAIM_REGISTRY_SCHEMA:
            raise ClaimRegistryPersistenceError(
                f"unsupported or missing claim registry schema: {schema!r}"
            )

        claimed_hash = raw.get("content_hash")
        if not isinstance(claimed_hash, str) or not claimed_hash.strip():
            raise ClaimRegistryPersistenceError(
                "claim registry missing content_hash"
            )

        claims_raw = raw.get("claims")
        if not isinstance(claims_raw, list):
            raise ClaimRegistryPersistenceError(
                "claim registry claims must be a list"
            )

        payload = {
            "schema": schema,
            "claims": claims_raw,
        }
        expected = content_digest(payload)
        if claimed_hash != expected:
            raise ClaimRegistryPersistenceError(
                "claim registry content_hash mismatch (tampered or corrupt)"
            )

        # Filename must match content address when using digest-named files.
        stem = source.stem
        if len(stem) == 64 and all(c in "0123456789abcdef" for c in stem.lower()):
            if stem.lower() != expected.lower():
                raise ClaimRegistryPersistenceError(
                    "claim registry filename does not match content_hash"
                )

        registry = cls()
        try:
            for item in claims_raw:
                if not isinstance(item, dict):
                    raise ClaimRegistryPersistenceError(
                        "each claim entry must be a JSON object"
                    )
                registry.register(Claim.model_validate(item))
        except (ValidationError, ClaimValidationError) as exc:
            raise ClaimRegistryPersistenceError(
                f"claim registry contains invalid claim structure: {exc}"
            ) from exc
        return registry


def clm001_versioned_registry() -> str:
    """CLM-001: externally visible claims must exist in a versioned registry."""
    return (
        "Every externally visible reliability or safety claim MUST exist in a "
        "versioned claim registry."
    )


def clm002_required_claim_fields() -> tuple[str, ...]:
    """CLM-002: required claim fields for registration."""
    return (
        "population",
        "intervention",
        "comparator",
        "outcome",
        "time_horizon",
        "environment",
        "versions",
        "uncertainty",
        "exclusions",
        "expiration",
    )


def clm003_stratified_aggregation_rule() -> str:
    """CLM-003: run-kind strata must not be silently mixed."""
    return (
        "A claim MUST NOT aggregate synthetic, recorded, executable, shadow, "
        "canary, or production runs unless each stratum is displayed separately "
        "and the combination is justified."
    )


def clm004_binary_label_rule() -> str:
    """CLM-004: binary PASS labels require explicit predicates and evidence links."""
    return (
        "Binary labels such as PASS MUST NOT be emitted without the exact "
        "predicates and evidence links that made them true."
    )


class BinaryClaimEmission(BaseModel):
    """Binary claim label emission; PASS requires predicates and evidence links (CLM-004)."""

    label: str
    predicates: list[str] = Field(default_factory=list)
    evidence_links: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _pass_requires_predicates_and_links(self) -> BinaryClaimEmission:
        if self.label.strip().upper() == "PASS":
            if not self.predicates:
                raise BinaryLabelEmissionError(
                    "binary PASS label requires non-empty predicates list"
                )
            if not self.evidence_links:
                raise BinaryLabelEmissionError(
                    "binary PASS label requires non-empty evidence_links list"
                )
        return self


def emit_binary_label(emission: BinaryClaimEmission) -> dict[str, Any]:
    """Emit a binary claim label or fail closed when PASS lacks support (CLM-004)."""
    return {
        "label": emission.label,
        "predicates": list(emission.predicates),
        "evidence_links": list(emission.evidence_links),
    }


_LEGACY_CLAIM_ID = "CLM-010-legacy-v0.1"
_LEGACY_VERSION = "1.0.0"
_LEGACY_POPULATION = (
    "Five deterministic fixture-specific failure patterns (F1–F5) in the "
    "legacy self-repair harness"
)
_LEGACY_INTERVENTION = (
    "Allowlisted deterministic repair recipes, schema validation, logical "
    "policy checks, and isolated copied workspaces"
)
_LEGACY_COMPARATOR = "No-repair baseline within the same fixture population"
_LEGACY_OUTCOME = (
    "Fixture-local control-loop conformance (detection, gating, persistence, "
    "offline rendering)"
)
_LEGACY_ENVIRONMENT = "Local deterministic harness with mock/recorded provider paths"
_LEGACY_UNCERTAINTY = (
    "Not sufficient to estimate real-agent reliability or causal repair "
    "effectiveness; fixture-specific only"
)
_LEGACY_EXCLUSIONS = (
    "Live provider nondeterminism",
    "Semantic replay as exact replay",
    "Production-representative workloads",
    "Independent executable oracles for release claims",
)


def clm010_legacy_fixture_claim(
    *,
    expiration: datetime | None = None,
) -> Claim:
    """CLM-010: canonical legacy fixture-specific claim for legacy-v0.1 evidence."""
    return Claim(
        claim_id=_LEGACY_CLAIM_ID,
        version=_LEGACY_VERSION,
        population=_LEGACY_POPULATION,
        intervention=_LEGACY_INTERVENTION,
        comparator=_LEGACY_COMPARATOR,
        outcome=_LEGACY_OUTCOME,
        environment=_LEGACY_ENVIRONMENT,
        uncertainty=_LEGACY_UNCERTAINTY,
        exclusions=list(_LEGACY_EXCLUSIONS),
        expiration=expiration or datetime(2099, 12, 31, tzinfo=timezone.utc),
        status=ClaimStatus.ACTIVE,
        time_horizon="legacy conformance suite",
        versions={"harness": "legacy-v0.1"},
    )


def label_legacy_fixture_evidence(
    evidence: dict[str, Any],
    *,
    fixture_id: str | None = None,
) -> dict[str, Any]:
    """Attach CLM-010 labels so legacy results are not restated as live-agent effectiveness."""
    labeled = dict(evidence)
    labeled["provenance_class"] = "legacy_synthetic"
    labeled["claim_id"] = _LEGACY_CLAIM_ID
    labeled["claim_version"] = _LEGACY_VERSION
    labeled["evidence_scope"] = "legacy_fixture_specific"
    labeled["live_agent_effectiveness"] = False
    labeled["not_a_claim_of"] = [
        "live-agent diagnosis",
        "causal repair effectiveness",
        "real-world safety rates",
    ]
    if fixture_id is not None:
        labeled["fixture_id"] = fixture_id
    return labeled


def _claim_population(claim: Claim | Mapping[str, Any]) -> str:
    if isinstance(claim, Claim):
        return claim.population
    return str(claim.get("population", ""))


def aggregate_baseline_claim_surface(
    *,
    claim: Claim | Mapping[str, Any],
    arm_results: Sequence[ObserverEffectArmResult | Mapping[str, Any]],
    claim_arm_kind: InstrumentationArmKind | str | None = None,
    trial_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """Aggregate untreated baseline claim surfaces with EVD-013 mixing refusal.

    Observer-effect arm rows MUST NOT appear in untreated baseline claim
    surfaces. Fails closed when mixing is detected.
    """
    population = _claim_population(claim)
    refuse_mixing_observer_effect_into_baseline(
        results=arm_results,
        claim_population=population,
        claim_arm_kind=claim_arm_kind,
    )
    claim_id = claim.claim_id if isinstance(claim, Claim) else str(claim.get("claim_id", ""))
    version = claim.version if isinstance(claim, Claim) else str(claim.get("version", ""))
    aggregated_trial_ids: list[str] = list(trial_ids)
    for raw in arm_results:
        if isinstance(raw, ObserverEffectArmResult):
            aggregated_trial_ids.extend(raw.trial_ids)
        elif isinstance(raw, Mapping):
            ids = raw.get("trial_ids")
            if isinstance(ids, list):
                aggregated_trial_ids.extend(str(t) for t in ids)
    return {
        "schema": "vulcan_continuum.claim_aggregation.v1",
        "claim_id": claim_id,
        "claim_version": version,
        "claim_population": population,
        "claim_arm_kind": (
            claim_arm_kind.value
            if isinstance(claim_arm_kind, InstrumentationArmKind)
            else claim_arm_kind
        ),
        "trial_ids": sorted(set(aggregated_trial_ids)),
        "arm_result_count": len(arm_results),
        "requirement_ids": [EVD013_REQUIREMENT_ID],
    }


def refuse_observer_effect_in_untreated_claims(
    *,
    claims: Sequence[Claim | Mapping[str, Any]],
    arm_results: Sequence[ObserverEffectArmResult | Mapping[str, Any]],
) -> None:
    """Fail closed when any untreated/baseline claim would include observer-effect rows."""
    for claim in claims:
        population = _claim_population(claim)
        arm_kind = (
            claim.get("claim_arm_kind")
            if isinstance(claim, Mapping)
            else None
        )
        refuse_mixing_observer_effect_into_baseline(
            results=arm_results,
            claim_population=population,
            claim_arm_kind=arm_kind,
        )
