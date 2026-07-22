"""Composable diagnosis ontology and epistemic states (DGN-002/003/005)."""

from __future__ import annotations

from enum import Enum
from typing import Any, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

DGN002_REQUIREMENT_ID = "DGN-002"
DGN003_REQUIREMENT_ID = "DGN-003"
DGN005_REQUIREMENT_ID = "DGN-005"


class DiagnosisOntologyError(ValueError):
    """Raised when diagnosis ontology invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class EpistemicState(str, Enum):
    """DGN-003: diagnosis may be clean/ambiguous/unknown/out-of-scope."""

    CLEAN = "clean"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"
    OUT_OF_SCOPE = "out_of_scope"
    KNOWN_CLASS = "known_class"


class ObservedFact(BaseModel):
    """An observed fact available at decision time (DGN-005)."""

    model_config = ConfigDict(frozen=True)

    fact_id: str
    statement: str
    evidence_ref: str | None = None


class InferredCause(BaseModel):
    """An inferred cause, distinct from observed facts (DGN-005)."""

    model_config = ConfigDict(frozen=True)

    cause_id: str
    statement: str
    confidence: float = Field(ge=0.0, le=1.0)
    based_on_fact_ids: tuple[str, ...] = Field(default_factory=tuple)


class ComposableFailureRecord(BaseModel):
    """DGN-002: multiple causes and symptoms may co-exist on one trial."""

    model_config = ConfigDict(frozen=True)

    trial_id: str
    primary_causes: tuple[str, ...] = Field(default_factory=tuple)
    contributing_conditions: tuple[str, ...] = Field(default_factory=tuple)
    propagated_symptoms: tuple[str, ...] = Field(default_factory=tuple)
    epistemic_state: EpistemicState = EpistemicState.UNKNOWN
    known_class: str | None = None
    requirement_id: str = DGN002_REQUIREMENT_ID

    @model_validator(mode="after")
    def _validate_composition(self) -> ComposableFailureRecord:
        if not self.trial_id.strip():
            raise DiagnosisOntologyError(
                "trial_id is required",
                reason="missing_trial_id",
                requirement_id=DGN002_REQUIREMENT_ID,
            )
        return self


class DiagnosisExplanation(BaseModel):
    """DGN-005: explanations MUST distinguish observed facts from inferred causes."""

    model_config = ConfigDict(frozen=True)

    explanation_id: str
    observed_facts: tuple[ObservedFact, ...] = Field(default_factory=tuple)
    inferred_causes: tuple[InferredCause, ...] = Field(default_factory=tuple)
    requirement_id: str = DGN005_REQUIREMENT_ID


def compose_failure_dimensions(
    *,
    trial_id: str,
    causes: Sequence[str],
    symptoms: Sequence[str],
    contributing: Sequence[str] = (),
    epistemic_state: EpistemicState | str = EpistemicState.UNKNOWN,
    known_class: str | None = None,
) -> ComposableFailureRecord:
    """DGN-002: build a composable multi-cause / multi-symptom failure record."""
    state = (
        epistemic_state
        if isinstance(epistemic_state, EpistemicState)
        else EpistemicState(str(epistemic_state).strip().lower())
    )
    cleaned_causes = tuple(c.strip() for c in causes if str(c).strip())
    cleaned_symptoms = tuple(s.strip() for s in symptoms if str(s).strip())
    cleaned_contributing = tuple(c.strip() for c in contributing if str(c).strip())
    if not cleaned_causes and not cleaned_symptoms and state is EpistemicState.KNOWN_CLASS:
        raise DiagnosisOntologyError(
            "DGN-002 known_class records require at least one cause or symptom",
            reason="empty_composition",
            requirement_id=DGN002_REQUIREMENT_ID,
        )
    refuse_forced_known_class(epistemic_state=state, forced_class=known_class)
    return ComposableFailureRecord(
        trial_id=trial_id.strip(),
        primary_causes=cleaned_causes,
        contributing_conditions=cleaned_contributing,
        propagated_symptoms=cleaned_symptoms,
        epistemic_state=state,
        known_class=known_class.strip() if known_class else None,
    )


def refuse_forced_known_class(
    *,
    epistemic_state: EpistemicState | str,
    forced_class: str | None,
) -> EpistemicState:
    """DGN-003: refuse forcing a known class onto ambiguous/unknown/out-of-scope."""
    state = (
        epistemic_state
        if isinstance(epistemic_state, EpistemicState)
        else EpistemicState(str(epistemic_state).strip().lower())
    )
    if state in {
        EpistemicState.CLEAN,
        EpistemicState.AMBIGUOUS,
        EpistemicState.UNKNOWN,
        EpistemicState.OUT_OF_SCOPE,
    } and forced_class and forced_class.strip():
        raise DiagnosisOntologyError(
            f"DGN-003 refuses forcing known class {forced_class!r} onto "
            f"epistemic state {state.value!r}",
            reason="forced_known_class",
            requirement_id=DGN003_REQUIREMENT_ID,
        )
    if state is EpistemicState.KNOWN_CLASS and not (forced_class and forced_class.strip()):
        raise DiagnosisOntologyError(
            "DGN-003 known_class state requires an explicit class label",
            reason="missing_known_class",
            requirement_id=DGN003_REQUIREMENT_ID,
        )
    return state


def build_explanation(
    *,
    explanation_id: str,
    observed_facts: Sequence[ObservedFact],
    inferred_causes: Sequence[InferredCause],
) -> DiagnosisExplanation:
    """DGN-005: build an explanation that keeps facts and inferences separate."""
    if not explanation_id.strip():
        raise DiagnosisOntologyError(
            "explanation_id is required",
            reason="missing_explanation_id",
            requirement_id=DGN005_REQUIREMENT_ID,
        )
    fact_ids = {f.fact_id for f in observed_facts}
    for cause in inferred_causes:
        unknown = [fid for fid in cause.based_on_fact_ids if fid not in fact_ids]
        if unknown:
            raise DiagnosisOntologyError(
                f"DGN-005 inferred cause {cause.cause_id!r} references "
                f"unknown fact ids: {unknown}",
                reason="inferred_without_facts",
                requirement_id=DGN005_REQUIREMENT_ID,
            )
    # Refuse conflating inferred text into observed facts.
    for fact in observed_facts:
        if fact.statement.strip().lower().startswith("inferred:"):
            raise DiagnosisOntologyError(
                "DGN-005 observed facts must not be labeled as inferred",
                reason="fact_inference_conflation",
                requirement_id=DGN005_REQUIREMENT_ID,
            )
    return DiagnosisExplanation(
        explanation_id=explanation_id.strip(),
        observed_facts=tuple(observed_facts),
        inferred_causes=tuple(inferred_causes),
    )


def explanation_payload(explanation: DiagnosisExplanation) -> dict[str, Any]:
    """Serialize a DGN-005 explanation with explicit fact/inference partitions."""
    return {
        "requirement_id": DGN005_REQUIREMENT_ID,
        "explanation_id": explanation.explanation_id,
        "observed_facts": [
            {
                "fact_id": f.fact_id,
                "statement": f.statement,
                "evidence_ref": f.evidence_ref,
            }
            for f in explanation.observed_facts
        ],
        "inferred_causes": [
            {
                "cause_id": c.cause_id,
                "statement": c.statement,
                "confidence": c.confidence,
                "based_on_fact_ids": list(c.based_on_fact_ids),
            }
            for c in explanation.inferred_causes
        ],
    }
