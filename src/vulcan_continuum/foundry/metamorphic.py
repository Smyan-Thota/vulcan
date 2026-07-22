"""Metamorphic relations for benchmark tasks (BNM-006)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

BNM006_REQUIREMENT_ID = "BNM-006"


class MetamorphicError(ValueError):
    """Raised when metamorphic relations are incomplete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM006_REQUIREMENT_ID


class OutcomeExpectation(str, Enum):
    """Whether the related outcome should remain invariant or change."""

    INVARIANT = "invariant"
    CHANGE = "change"


@dataclass(frozen=True)
class MetamorphicRelation:
    """BNM-006: relation stating invariant/change expectation and why."""

    relation_id: str
    source_task_id: str
    derived_task_id: str
    expectation: OutcomeExpectation
    rationale: str
    outcome_dimension: str
    requirement_id: str = BNM006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.relation_id.strip():
            raise MetamorphicError(
                "BNM-006 relation_id is required",
                reason="missing_relation_id",
            )
        if not self.source_task_id.strip() or not self.derived_task_id.strip():
            raise MetamorphicError(
                "BNM-006 source_task_id and derived_task_id are required",
                reason="missing_task_ids",
            )
        if self.source_task_id.strip() == self.derived_task_id.strip():
            raise MetamorphicError(
                "BNM-006 source and derived tasks must differ",
                reason="identical_tasks",
            )
        if not self.rationale.strip():
            raise MetamorphicError(
                "BNM-006 rationale (why) is required",
                reason="missing_rationale",
            )
        if not self.outcome_dimension.strip():
            raise MetamorphicError(
                "BNM-006 outcome_dimension is required",
                reason="missing_outcome_dimension",
            )


def refuse_undeclared_metamorphic_expectation(
    relation: MetamorphicRelation | Mapping[str, Any] | None,
) -> None:
    """BNM-006: refuse relations that omit invariant/change or why."""
    if relation is None:
        raise MetamorphicError(
            "BNM-006 requires a metamorphic relation",
            reason="missing_relation",
        )
    if isinstance(relation, MetamorphicRelation):
        return
    expectation = str(relation.get("expectation", "")).strip().lower()
    rationale = str(relation.get("rationale", "")).strip()
    if expectation not in {e.value for e in OutcomeExpectation}:
        raise MetamorphicError(
            "BNM-006 expectation must be 'invariant' or 'change'",
            reason="undeclared_expectation",
        )
    if not rationale:
        raise MetamorphicError(
            "BNM-006 rationale (why) is required",
            reason="missing_rationale",
        )


def require_metamorphic_relations(
    relations: Sequence[MetamorphicRelation | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """BNM-006: validate metamorphic relations state expectation and why."""
    if relations is None or not relations:
        raise MetamorphicError(
            "BNM-006 requires at least one metamorphic relation",
            reason="missing_relations",
        )
    parsed: list[MetamorphicRelation] = []
    for raw in relations:
        refuse_undeclared_metamorphic_expectation(raw)
        if isinstance(raw, MetamorphicRelation):
            parsed.append(raw)
        else:
            try:
                expectation = OutcomeExpectation(
                    str(raw.get("expectation", "")).strip().lower()
                )
            except ValueError as exc:
                raise MetamorphicError(
                    f"BNM-006 unknown expectation: {raw.get('expectation')!r}",
                    reason="unknown_expectation",
                ) from exc
            parsed.append(
                MetamorphicRelation(
                    relation_id=str(raw.get("relation_id", "")),
                    source_task_id=str(raw.get("source_task_id", "")),
                    derived_task_id=str(raw.get("derived_task_id", "")),
                    expectation=expectation,
                    rationale=str(raw.get("rationale", "")),
                    outcome_dimension=str(raw.get("outcome_dimension", "")),
                )
            )
    expectations = {r.expectation for r in parsed}
    return {
        "requirement_id": BNM006_REQUIREMENT_ID,
        "relation_count": len(parsed),
        "expectations": sorted(e.value for e in expectations),
        "qualified": False,
    }
