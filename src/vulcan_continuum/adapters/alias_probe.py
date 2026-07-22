"""Model alias + mutable provider-default probe stubs (ADP-009).

Continuous probes record a baseline fingerprint (model id, alias resolution,
default knobs). Material change INVALIDATES qualification — fail closed for
claims that require qualification. Alias string changes are never treated as
the same treatment, even when a resolved id looks identical.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

ADP009_REQUIREMENT_ID = "ADP-009"

# Knobs whose mutation is treated as material provider-default drift.
MATERIAL_DEFAULT_KEYS: frozenset[str] = frozenset(
    {
        "temperature",
        "top_p",
        "top_k",
        "max_tokens",
        "max_output_tokens",
        "seed",
        "response_format",
        "stop",
        "tools",
        "tool_choice",
    }
)


class QualificationStatus(str, Enum):
    """Qualification state for adapter claims that depend on model identity."""

    UNPROBED = "unprobed"
    VALID = "valid"
    INVALIDATED = "invalidated"


class AliasProbeError(ValueError):
    """Raised when ADP-009 probes refuse a claim or detect integrity violations."""


@dataclass(frozen=True)
class ModelAliasFingerprint:
    """Baseline / observed identity for alias + mutable defaults (ADP-009)."""

    requested_alias: str
    resolved_model_id: str
    provider_defaults: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        alias = self.requested_alias.strip()
        resolved = self.resolved_model_id.strip()
        if not alias:
            raise AliasProbeError("requested_alias is required for ADP-009 fingerprint")
        if not resolved:
            raise AliasProbeError("resolved_model_id is required for ADP-009 fingerprint")
        object.__setattr__(self, "requested_alias", alias)
        object.__setattr__(self, "resolved_model_id", resolved)
        cleaned = {
            str(k): v
            for k, v in dict(self.provider_defaults).items()
            if str(k).strip()
        }
        object.__setattr__(self, "provider_defaults", cleaned)

    def material_defaults(self) -> dict[str, Any]:
        """Subset of defaults that count as material drift axes."""
        return {
            k: self.provider_defaults[k]
            for k in sorted(self.provider_defaults)
            if k in MATERIAL_DEFAULT_KEYS
        }

    def treatment_digest(self) -> str:
        """Stable digest; alias is always part of treatment identity."""
        payload = {
            "requested_alias": self.requested_alias,
            "resolved_model_id": self.resolved_model_id,
            "material_defaults": self.material_defaults(),
        }
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), default=str
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "requested_alias": self.requested_alias,
            "resolved_model_id": self.resolved_model_id,
            "provider_defaults": dict(self.provider_defaults),
            "material_defaults": self.material_defaults(),
            "treatment_digest": self.treatment_digest(),
        }


@dataclass(frozen=True)
class ProbeTickResult:
    """Result of one continuous-probe scheduler tick (no network)."""

    tick_index: int
    qualification_status: QualificationStatus
    material_change: bool
    alias_changed: bool
    resolved_id_changed: bool
    defaults_changed: bool
    same_treatment: bool
    notes: tuple[str, ...] = ()
    audit: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": ADP009_REQUIREMENT_ID,
            "tick_index": self.tick_index,
            "qualification_status": self.qualification_status.value,
            "material_change": self.material_change,
            "alias_changed": self.alias_changed,
            "resolved_id_changed": self.resolved_id_changed,
            "defaults_changed": self.defaults_changed,
            "same_treatment": self.same_treatment,
            "notes": list(self.notes),
            "audit": list(self.audit),
        }


@dataclass
class AliasDefaultProbeStub:
    """Records baseline fingerprint and INVALIDATES on material change (ADP-009)."""

    adapter_id: str
    baseline: ModelAliasFingerprint | None = None
    qualification_status: QualificationStatus = QualificationStatus.UNPROBED
    probe_count: int = 0
    invalidation_reasons: list[str] = field(default_factory=list)

    def record_baseline(self, fingerprint: ModelAliasFingerprint) -> ModelAliasFingerprint:
        """Establish baseline; transitions UNPROBED → VALID."""
        if self.baseline is not None:
            raise AliasProbeError(
                f"baseline already recorded for adapter {self.adapter_id!r}; "
                "material change must invalidate, not silently replace"
            )
        self.baseline = fingerprint
        self.qualification_status = QualificationStatus.VALID
        return fingerprint

    def probe(self, observed: ModelAliasFingerprint) -> ProbeTickResult:
        """Compare observed fingerprint to baseline; invalidate on material drift."""
        self.probe_count += 1
        if self.baseline is None:
            self.qualification_status = QualificationStatus.UNPROBED
            return ProbeTickResult(
                tick_index=self.probe_count,
                qualification_status=QualificationStatus.UNPROBED,
                material_change=False,
                alias_changed=False,
                resolved_id_changed=False,
                defaults_changed=False,
                same_treatment=False,
                notes=("no baseline recorded; refuse same-treatment assumption",),
                audit=("adp009_unprobed", "fail_closed"),
            )

        alias_changed = observed.requested_alias != self.baseline.requested_alias
        resolved_changed = (
            observed.resolved_model_id != self.baseline.resolved_model_id
        )
        defaults_changed = (
            observed.material_defaults() != self.baseline.material_defaults()
        )
        # Alias change is never the same treatment — even if resolved id matches.
        same_treatment = (
            not alias_changed
            and not resolved_changed
            and not defaults_changed
            and observed.treatment_digest() == self.baseline.treatment_digest()
        )
        material_change = alias_changed or resolved_changed or defaults_changed

        notes: list[str] = []
        audit: list[str] = ["adp009_probe"]
        if alias_changed:
            notes.append(
                f"alias changed {self.baseline.requested_alias!r} → "
                f"{observed.requested_alias!r}; not same treatment"
            )
            audit.append("adp009_alias_changed_not_same_treatment")
        if resolved_changed:
            notes.append(
                f"resolved model id changed {self.baseline.resolved_model_id!r} → "
                f"{observed.resolved_model_id!r}"
            )
            audit.append("adp009_resolved_id_changed")
        if defaults_changed:
            notes.append("material provider defaults changed")
            audit.append("adp009_defaults_changed")

        if material_change:
            self.qualification_status = QualificationStatus.INVALIDATED
            reason = "; ".join(notes) if notes else "material fingerprint change"
            self.invalidation_reasons.append(reason)
            audit.append("adp009_qualification_invalidated")
        else:
            audit.append("adp009_fingerprint_stable")
            if self.qualification_status is QualificationStatus.UNPROBED:
                self.qualification_status = QualificationStatus.VALID

        return ProbeTickResult(
            tick_index=self.probe_count,
            qualification_status=self.qualification_status,
            material_change=material_change,
            alias_changed=alias_changed,
            resolved_id_changed=resolved_changed,
            defaults_changed=defaults_changed,
            same_treatment=same_treatment,
            notes=tuple(notes),
            audit=tuple(audit),
        )

    def assert_qualification_allows_claim(self) -> None:
        """Fail closed for claims that require a valid qualification (ADP-009)."""
        if self.qualification_status is QualificationStatus.VALID:
            return
        if self.qualification_status is QualificationStatus.INVALIDATED:
            raise AliasProbeError(
                f"adapter {self.adapter_id!r} qualification INVALIDATED; "
                "refusing claims that require qualification (ADP-009)"
            )
        raise AliasProbeError(
            f"adapter {self.adapter_id!r} qualification UNPROBED; "
            "fail closed for claims that require qualification (ADP-009)"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": ADP009_REQUIREMENT_ID,
            "adapter_id": self.adapter_id,
            "qualification_status": self.qualification_status.value,
            "probe_count": self.probe_count,
            "baseline": self.baseline.to_dict() if self.baseline else None,
            "invalidation_reasons": list(self.invalidation_reasons),
        }


@dataclass
class AliasDefaultProbeRegistry:
    """Per-adapter ADP-009 probe stubs bound to the capability registry surface."""

    _probes: dict[str, AliasDefaultProbeStub] = field(default_factory=dict)

    def register(
        self,
        adapter_id: str,
        *,
        baseline: ModelAliasFingerprint | None = None,
    ) -> AliasDefaultProbeStub:
        key = adapter_id.strip()
        if not key:
            raise AliasProbeError("adapter_id is required for ADP-009 probe registry")
        if key in self._probes:
            raise AliasProbeError(f"ADP-009 probe already registered for {key!r}")
        stub = AliasDefaultProbeStub(adapter_id=key)
        if baseline is not None:
            stub.record_baseline(baseline)
        self._probes[key] = stub
        return stub

    def get(self, adapter_id: str) -> AliasDefaultProbeStub:
        key = adapter_id.strip()
        try:
            return self._probes[key]
        except KeyError as exc:
            raise AliasProbeError(
                f"no ADP-009 probe registered for adapter {key!r}"
            ) from exc

    def __contains__(self, adapter_id: str) -> bool:
        return adapter_id.strip() in self._probes

    def __len__(self) -> int:
        return len(self._probes)


@dataclass
class ContinuousProbeSchedulerStub:
    """Callable/tick continuous probe scheduler — not a real network loop (ADP-009)."""

    registry: AliasDefaultProbeRegistry
    adapter_id: str
    tick_count: int = 0
    last_result: ProbeTickResult | None = None

    def tick(self, observed: ModelAliasFingerprint) -> ProbeTickResult:
        """One scheduler tick: probe observed fingerprint against baseline."""
        self.tick_count += 1
        probe = self.registry.get(self.adapter_id)
        result = probe.probe(observed)
        # Re-index tick against scheduler counter for audit clarity.
        result = ProbeTickResult(
            tick_index=self.tick_count,
            qualification_status=result.qualification_status,
            material_change=result.material_change,
            alias_changed=result.alias_changed,
            resolved_id_changed=result.resolved_id_changed,
            defaults_changed=result.defaults_changed,
            same_treatment=result.same_treatment,
            notes=result.notes + (f"scheduler_tick={self.tick_count}",),
            audit=result.audit + ("adp009_scheduler_tick", "no_network_loop"),
        )
        self.last_result = result
        return result

    def __call__(self, observed: ModelAliasFingerprint) -> ProbeTickResult:
        """Callable alias for ``tick`` — continuous probe without a network loop."""
        return self.tick(observed)


def adp009_semantics_rule() -> str:
    """Normative ADP-009 summary for documentation and report surfaces."""
    return (
        "Model aliases and mutable provider defaults MUST trigger continuous probes "
        "and qualification invalidation when behavior changes materially; alias "
        "changes MUST NOT be treated as the same treatment."
    )
