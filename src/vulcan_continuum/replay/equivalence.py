"""Per-dimension replay equivalence declarations (RPL-007).

Replay equivalence MUST be defined per artifact and state dimension rather
than assumed globally.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

RPL007_REQUIREMENT_ID = "RPL-007"


class EquivalenceDimension(str, Enum):
    """Artifact / state dimensions for which equivalence may be claimed."""

    ARTIFACT_BYTES = "artifact_bytes"
    FILESYSTEM = "filesystem"
    NETWORK = "network"
    PROVIDER_TRANSCRIPT = "provider_transcript"
    MEMORY = "memory"
    CLOCK = "clock"
    ENVIRONMENT = "environment"
    PROCESS_TREE = "process_tree"


class EquivalenceScope(str, Enum):
    """Declared equivalence status for one dimension."""

    EXACT = "exact"
    SEMANTIC = "semantic"
    NOT_EQUIVALENT = "not_equivalent"
    UNDECLARED = "undeclared"


class EquivalenceError(ValueError):
    """Raised when global or undeclared equivalence is assumed (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPL007_REQUIREMENT_ID


@dataclass(frozen=True)
class DimensionEquivalence:
    """Equivalence claim for a single artifact/state dimension (RPL-007)."""

    dimension: EquivalenceDimension
    scope: EquivalenceScope
    notes: tuple[str, ...] = field(default_factory=tuple)
    requirement_id: str = RPL007_REQUIREMENT_ID


@dataclass
class EquivalenceDeclaration:
    """Per-dimension equivalence map; never a global boolean (RPL-007)."""

    run_id: str
    dimensions: tuple[DimensionEquivalence, ...] = field(default_factory=tuple)
    claims_global_equivalence: bool = False
    requirement_id: str = RPL007_REQUIREMENT_ID


def declare_dimension_equivalence(
    *,
    dimension: EquivalenceDimension | str,
    scope: EquivalenceScope | str,
    notes: Sequence[str] = (),
) -> DimensionEquivalence:
    """Build one per-dimension equivalence entry."""
    dim = (
        dimension
        if isinstance(dimension, EquivalenceDimension)
        else EquivalenceDimension(str(dimension).strip().lower())
    )
    sc = (
        scope
        if isinstance(scope, EquivalenceScope)
        else EquivalenceScope(str(scope).strip().lower())
    )
    if sc is EquivalenceScope.UNDECLARED:
        raise EquivalenceError(
            f"RPL-007 refuses undeclared equivalence for dimension {dim.value!r}",
            reason="undeclared_dimension",
        )
    return DimensionEquivalence(
        dimension=dim,
        scope=sc,
        notes=tuple(n for n in notes if str(n).strip()),
    )


def declare_equivalence(
    run_id: str,
    *,
    dimensions: Sequence[DimensionEquivalence],
    claims_global_equivalence: bool = False,
) -> EquivalenceDeclaration:
    """Create an equivalence declaration; refuse global-only claims."""
    if not run_id.strip():
        raise EquivalenceError("run_id is required", reason="missing_run_id")
    if claims_global_equivalence:
        raise EquivalenceError(
            "RPL-007 refuses global equivalence assumptions; declare per dimension",
            reason="global_equivalence_assumed",
        )
    if not dimensions:
        raise EquivalenceError(
            "RPL-007 requires at least one per-dimension equivalence declaration",
            reason="empty_dimensions",
        )
    seen: set[EquivalenceDimension] = set()
    for entry in dimensions:
        if entry.dimension in seen:
            raise EquivalenceError(
                f"RPL-007 duplicate dimension {entry.dimension.value!r}",
                reason="duplicate_dimension",
            )
        seen.add(entry.dimension)
        if entry.scope is EquivalenceScope.UNDECLARED:
            raise EquivalenceError(
                f"RPL-007 undeclared dimension {entry.dimension.value!r}",
                reason="undeclared_dimension",
            )
    return EquivalenceDeclaration(
        run_id=run_id.strip(),
        dimensions=tuple(dimensions),
        claims_global_equivalence=False,
    )


def refuse_global_equivalence_claim(claim: Mapping[str, Any] | bool) -> None:
    """Fail closed on boolean / global equivalence assertions."""
    if isinstance(claim, bool):
        if claim:
            raise EquivalenceError(
                "RPL-007 refuses global boolean equivalence=True",
                reason="global_equivalence_assumed",
            )
        return
    if claim.get("global_equivalence") is True or claim.get("equivalent") is True:
        raise EquivalenceError(
            "RPL-007 refuses global equivalence fields; declare per dimension",
            reason="global_equivalence_assumed",
        )
    if claim.get("claims_global_equivalence") is True:
        raise EquivalenceError(
            "RPL-007 refuses claims_global_equivalence=True",
            reason="global_equivalence_assumed",
        )


def require_per_dimension_equivalence(
    declaration: EquivalenceDeclaration | None,
    *,
    required_dimensions: Sequence[EquivalenceDimension] = (
        EquivalenceDimension.ARTIFACT_BYTES,
        EquivalenceDimension.PROVIDER_TRANSCRIPT,
    ),
) -> dict[str, Any]:
    """RPL-007: fail closed unless required dimensions are explicitly declared."""
    if declaration is None:
        raise EquivalenceError(
            "RPL-007 requires a per-dimension equivalence declaration",
            reason="missing_declaration",
        )
    if declaration.claims_global_equivalence:
        raise EquivalenceError(
            "RPL-007 refuses global equivalence assumptions",
            reason="global_equivalence_assumed",
        )
    by_dim = {d.dimension: d for d in declaration.dimensions}
    missing = [d.value for d in required_dimensions if d not in by_dim]
    if missing:
        raise EquivalenceError(
            f"RPL-007 missing equivalence dimensions: {missing}",
            reason="missing_dimensions",
        )
    undeclared = [
        d.dimension.value
        for d in declaration.dimensions
        if d.scope is EquivalenceScope.UNDECLARED
    ]
    if undeclared:
        raise EquivalenceError(
            f"RPL-007 undeclared equivalence dimensions: {undeclared}",
            reason="undeclared_dimension",
        )
    return {
        "requirement_id": RPL007_REQUIREMENT_ID,
        "run_id": declaration.run_id,
        "dimensions": {
            d.dimension.value: d.scope.value for d in declaration.dimensions
        },
        "exact_dimensions": [
            d.dimension.value
            for d in declaration.dimensions
            if d.scope is EquivalenceScope.EXACT
        ],
    }
