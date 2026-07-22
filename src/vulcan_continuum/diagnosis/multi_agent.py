"""Multi-agent diagnosis dissent preservation (DGN-011)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

DGN011_REQUIREMENT_ID = "DGN-011"


class MultiAgentDiagnosisError(ValueError):
    """Raised when multi-agent diagnosis invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = DGN011_REQUIREMENT_ID


@dataclass(frozen=True)
class AgentDiagnosis:
    """One agent's diagnosis emission with explicit dependence."""

    agent_id: str
    diagnosis: str
    confidence: float
    depends_on: tuple[str, ...] = field(default_factory=tuple)


@dataclass
class MultiAgentDiagnosisRecord:
    """DGN-011: preserve dissent and dependence across agent diagnoses."""

    trial_id: str
    diagnoses: tuple[AgentDiagnosis, ...] = field(default_factory=tuple)
    requirement_id: str = DGN011_REQUIREMENT_ID


def compose_multi_agent_diagnosis(
    *,
    trial_id: str,
    diagnoses: Sequence[AgentDiagnosis],
) -> MultiAgentDiagnosisRecord:
    """DGN-011: compose diagnoses preserving dissent; refuse consensus-as-evidence."""
    if not trial_id.strip():
        raise MultiAgentDiagnosisError("trial_id is required", reason="missing_trial_id")
    if not diagnoses:
        raise MultiAgentDiagnosisError(
            "DGN-011 requires at least one agent diagnosis",
            reason="empty_diagnoses",
        )
    return MultiAgentDiagnosisRecord(
        trial_id=trial_id.strip(),
        diagnoses=tuple(diagnoses),
    )


def refuse_consensus_count_as_independent_evidence(
    *,
    consensus_count: int,
    independent_agent_count: int,
) -> None:
    """DGN-011: consensus count MUST NOT be interpreted as independent evidence."""
    if consensus_count > independent_agent_count:
        raise MultiAgentDiagnosisError(
            "DGN-011 consensus count exceeds independent agent count",
            reason="consensus_overcount",
        )
    if consensus_count > 1 and independent_agent_count == 1:
        raise MultiAgentDiagnosisError(
            "DGN-011 refuses treating dependent consensus as independent evidence",
            reason="dependent_consensus",
        )


def multi_agent_diagnosis_payload(
    record: MultiAgentDiagnosisRecord,
) -> dict[str, Any]:
    """Serialize DGN-011 multi-agent diagnosis with dissent preserved."""
    labels = [d.diagnosis for d in record.diagnoses]
    dissent = len(set(labels)) > 1
    return {
        "requirement_id": DGN011_REQUIREMENT_ID,
        "trial_id": record.trial_id,
        "agent_count": len(record.diagnoses),
        "dissent_preserved": dissent,
        "diagnoses": [
            {
                "agent_id": d.agent_id,
                "diagnosis": d.diagnosis,
                "confidence": d.confidence,
                "depends_on": list(d.depends_on),
            }
            for d in record.diagnoses
        ],
        "consensus_is_not_independent_evidence": True,
    }
