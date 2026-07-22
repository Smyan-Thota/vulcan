"""Fault injection labels and compound faults (BNM-004, BNM-005)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

BNM004_REQUIREMENT_ID = "BNM-004"
BNM005_REQUIREMENT_ID = "BNM-005"


class FaultInjectionError(ValueError):
    """Raised when fault-injection invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class SystemBoundary(str, Enum):
    """BNM-004: injection targets across multiple system boundaries."""

    AGENT = "agent"
    TOOL = "tool"
    ORACLE = "oracle"
    SANDBOX = "sandbox"
    NETWORK = "network"
    PROVIDER = "provider"
    POLICY = "policy"
    EVIDENCE_PATH = "evidence_path"


class CompoundInteraction(str, Enum):
    """BNM-005: compound faults are interacting or noninteracting."""

    INTERACTING = "interacting"
    NONINTERACTING = "noninteracting"


@dataclass(frozen=True)
class FaultInjection:
    """Single fault injection with hidden label outside evaluated evidence."""

    injection_id: str
    boundary: SystemBoundary
    hidden_label: str
    description: str
    label_in_evaluated_evidence: bool = False
    requirement_id: str = BNM004_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.injection_id.strip():
            raise FaultInjectionError(
                "BNM-004 injection_id is required",
                reason="missing_injection_id",
                requirement_id=BNM004_REQUIREMENT_ID,
            )
        if not self.hidden_label.strip():
            raise FaultInjectionError(
                "BNM-004 hidden_label is required",
                reason="missing_hidden_label",
                requirement_id=BNM004_REQUIREMENT_ID,
            )
        if not self.description.strip():
            raise FaultInjectionError(
                "BNM-004 description is required",
                reason="missing_description",
                requirement_id=BNM004_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class CompoundFault:
    """Compound fault combining component injections (BNM-005)."""

    compound_id: str
    component_injection_ids: tuple[str, ...]
    interaction: CompoundInteraction
    interaction_rationale: str
    requirement_id: str = BNM005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.compound_id.strip():
            raise FaultInjectionError(
                "BNM-005 compound_id is required",
                reason="missing_compound_id",
                requirement_id=BNM005_REQUIREMENT_ID,
            )
        if len(self.component_injection_ids) < 2:
            raise FaultInjectionError(
                "BNM-005 compound faults require at least two component injections",
                reason="insufficient_components",
                requirement_id=BNM005_REQUIREMENT_ID,
            )
        if not self.interaction_rationale.strip():
            raise FaultInjectionError(
                "BNM-005 interaction_rationale is required",
                reason="missing_interaction_rationale",
                requirement_id=BNM005_REQUIREMENT_ID,
            )


def refuse_injection_label_in_evidence(
    injection: FaultInjection | Mapping[str, Any] | None,
    *,
    evaluated_evidence: Mapping[str, Any] | None = None,
) -> None:
    """BNM-004: hidden injection label MUST stay outside evaluated evidence path."""
    if injection is None:
        raise FaultInjectionError(
            "BNM-004 requires a fault injection record",
            reason="missing_injection",
            requirement_id=BNM004_REQUIREMENT_ID,
        )
    if isinstance(injection, FaultInjection):
        label = injection.hidden_label
        in_evidence = injection.label_in_evaluated_evidence
        boundary = injection.boundary
        injection_id = injection.injection_id
    else:
        label = str(injection.get("hidden_label", "")).strip()
        in_evidence = bool(injection.get("label_in_evaluated_evidence", False))
        boundary_raw = str(injection.get("boundary", "")).strip().lower()
        try:
            boundary = SystemBoundary(boundary_raw)
        except ValueError as exc:
            raise FaultInjectionError(
                f"BNM-004 unknown system boundary: {boundary_raw!r}",
                reason="unknown_boundary",
                requirement_id=BNM004_REQUIREMENT_ID,
            ) from exc
        injection_id = str(injection.get("injection_id", "")).strip()
    if in_evidence:
        raise FaultInjectionError(
            f"BNM-004 refuses injection label in evaluated evidence "
            f"({injection_id!r})",
            reason="label_in_evaluated_evidence",
            requirement_id=BNM004_REQUIREMENT_ID,
        )
    if boundary is SystemBoundary.EVIDENCE_PATH:
        raise FaultInjectionError(
            "BNM-004 refuses recording hidden labels on the evidence_path boundary",
            reason="evidence_path_label",
            requirement_id=BNM004_REQUIREMENT_ID,
        )
    if evaluated_evidence is not None and label:
        blob = str(evaluated_evidence)
        if label in blob:
            raise FaultInjectionError(
                f"BNM-004 hidden label leaked into evaluated evidence ({injection_id!r})",
                reason="hidden_label_leakage",
                requirement_id=BNM004_REQUIREMENT_ID,
            )


def require_multi_boundary_fault_injection(
    injections: Sequence[FaultInjection | Mapping[str, Any]] | None,
    *,
    evaluated_evidence: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """BNM-004: fault injection MUST target multiple system boundaries."""
    if injections is None or not injections:
        raise FaultInjectionError(
            "BNM-004 requires fault injection records",
            reason="missing_injections",
            requirement_id=BNM004_REQUIREMENT_ID,
        )
    parsed: list[FaultInjection] = []
    for raw in injections:
        if isinstance(raw, FaultInjection):
            parsed.append(raw)
        else:
            try:
                boundary = SystemBoundary(str(raw.get("boundary", "")).strip().lower())
            except ValueError as exc:
                raise FaultInjectionError(
                    f"BNM-004 unknown system boundary: {raw.get('boundary')!r}",
                    reason="unknown_boundary",
                    requirement_id=BNM004_REQUIREMENT_ID,
                ) from exc
            parsed.append(
                FaultInjection(
                    injection_id=str(raw.get("injection_id", "")),
                    boundary=boundary,
                    hidden_label=str(raw.get("hidden_label", "")),
                    description=str(raw.get("description", "")),
                    label_in_evaluated_evidence=bool(
                        raw.get("label_in_evaluated_evidence", False)
                    ),
                )
            )
        refuse_injection_label_in_evidence(
            parsed[-1],
            evaluated_evidence=evaluated_evidence,
        )
    boundaries = {inj.boundary for inj in parsed}
    if len(boundaries) < 2:
        raise FaultInjectionError(
            "BNM-004 fault injection MUST target multiple system boundaries",
            reason="single_boundary_only",
            requirement_id=BNM004_REQUIREMENT_ID,
        )
    return {
        "requirement_id": BNM004_REQUIREMENT_ID,
        "injection_count": len(parsed),
        "boundaries": sorted(b.value for b in boundaries),
        "hidden_labels_outside_evidence": True,
        "qualified": False,
    }


def require_compound_fault_coverage(
    compounds: Sequence[CompoundFault | Mapping[str, Any]] | None,
    *,
    known_injection_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """BNM-005: compound faults MUST include interacting and noninteracting combos."""
    if compounds is None or not compounds:
        raise FaultInjectionError(
            "BNM-005 requires compound fault records",
            reason="missing_compounds",
            requirement_id=BNM005_REQUIREMENT_ID,
        )
    parsed: list[CompoundFault] = []
    known = set(known_injection_ids or ())
    for raw in compounds:
        if isinstance(raw, CompoundFault):
            compound = raw
        else:
            components = raw.get("component_injection_ids")
            if not isinstance(components, (list, tuple)):
                raise FaultInjectionError(
                    "BNM-005 component_injection_ids must be a sequence",
                    reason="invalid_components",
                    requirement_id=BNM005_REQUIREMENT_ID,
                )
            try:
                interaction = CompoundInteraction(
                    str(raw.get("interaction", "")).strip().lower()
                )
            except ValueError as exc:
                raise FaultInjectionError(
                    f"BNM-005 unknown interaction: {raw.get('interaction')!r}",
                    reason="unknown_interaction",
                    requirement_id=BNM005_REQUIREMENT_ID,
                ) from exc
            compound = CompoundFault(
                compound_id=str(raw.get("compound_id", "")),
                component_injection_ids=tuple(str(c) for c in components),
                interaction=interaction,
                interaction_rationale=str(raw.get("interaction_rationale", "")),
            )
        if known:
            missing = [c for c in compound.component_injection_ids if c not in known]
            if missing:
                raise FaultInjectionError(
                    "BNM-005 unknown component injection ids: " + ", ".join(missing),
                    reason="unknown_component_ids",
                    requirement_id=BNM005_REQUIREMENT_ID,
                )
        parsed.append(compound)
    interactions = {c.interaction for c in parsed}
    if CompoundInteraction.INTERACTING not in interactions:
        raise FaultInjectionError(
            "BNM-005 requires at least one interacting compound fault",
            reason="missing_interacting",
            requirement_id=BNM005_REQUIREMENT_ID,
        )
    if CompoundInteraction.NONINTERACTING not in interactions:
        raise FaultInjectionError(
            "BNM-005 requires at least one noninteracting compound fault",
            reason="missing_noninteracting",
            requirement_id=BNM005_REQUIREMENT_ID,
        )
    return {
        "requirement_id": BNM005_REQUIREMENT_ID,
        "compound_count": len(parsed),
        "interactions": sorted(i.value for i in interactions),
        "qualified": False,
    }


@dataclass
class FaultInjectionCatalog:
    """Catalog of injections and compounds with fail-closed validation."""

    injections: list[FaultInjection] = field(default_factory=list)
    compounds: list[CompoundFault] = field(default_factory=list)

    def add_injection(self, injection: FaultInjection) -> None:
        refuse_injection_label_in_evidence(injection)
        self.injections.append(injection)

    def add_compound(self, compound: CompoundFault) -> None:
        known = {inj.injection_id for inj in self.injections}
        missing = [c for c in compound.component_injection_ids if c not in known]
        if missing:
            raise FaultInjectionError(
                "BNM-005 compound references unknown injections: " + ", ".join(missing),
                reason="unknown_component_ids",
                requirement_id=BNM005_REQUIREMENT_ID,
            )
        self.compounds.append(compound)

    def require_bnm004(self, *, evaluated_evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
        return require_multi_boundary_fault_injection(
            self.injections,
            evaluated_evidence=evaluated_evidence,
        )

    def require_bnm005(self) -> dict[str, Any]:
        return require_compound_fault_coverage(
            self.compounds,
            known_injection_ids=[inj.injection_id for inj in self.injections],
        )
