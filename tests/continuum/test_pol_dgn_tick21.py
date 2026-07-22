"""POL-003/004/006 and DGN-002/003/005 fail-closed stub tests."""

from __future__ import annotations

import pytest

from vulcan_continuum.diagnosis import (
    DiagnosisOntologyError,
    EpistemicState,
    InferredCause,
    ObservedFact,
    build_explanation,
    compose_failure_dimensions,
    explanation_payload,
    refuse_forced_known_class,
)
from vulcan_continuum.policies import (
    FullPolicyDecision,
    PolicyDecisionVocabularyError,
    PolicyEvaluationError,
    PolicyInputError,
    assert_full_decision_vocabulary,
    evaluate_policy_fail_closed,
    policy_decision_payload,
    require_complete_policy_input,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    ActorRole,
    CapabilityBroker,
    PolicyDecision,
    PRIVILEGED_ACTIONS,
)


def test_pol003_requires_complete_policy_input() -> None:
    with pytest.raises(PolicyInputError, match="POL-003") as exc:
        require_complete_policy_input(None)
    assert exc.value.reason == "missing_input"

    with pytest.raises(PolicyInputError, match="POL-003") as exc2:
        require_complete_policy_input(
            {
                "actor": "agent-1",
                "action": "execute",
            }
        )
    assert exc2.value.reason == "incomplete_input"

    complete = require_complete_policy_input(
        {
            "actor": "agent-1",
            "workload_identity": "wl-repair",
            "tenant": "tenant-a",
            "run_kind": RunKind.EXECUTABLE,
            "task_purpose": "bounded_repair",
            "resource": "sandbox:fs",
            "action": "mutate",
            "sandbox_tier": "container",
            "risk_class": "untrusted",
            "relevant_history": ("prior-deny",),
        }
    )
    assert complete.workload_identity == "wl-repair"
    assert complete.relevant_history == ("prior-deny",)


def test_pol004_full_decision_vocabulary() -> None:
    for decision in FullPolicyDecision:
        assert assert_full_decision_vocabulary(decision) == decision.value

    payload = policy_decision_payload(FullPolicyDecision.REQUIRE_STRONGER_ISOLATION)
    assert payload["requirement_id"] == "POL-004"
    assert "rate_limit" in payload["vocabulary"]
    assert "transform" in payload["vocabulary"]

    # Existing broker subset remains valid under the full vocabulary.
    assert assert_full_decision_vocabulary(PolicyDecision.DENY) == "deny"

    with pytest.raises(PolicyDecisionVocabularyError, match="POL-004") as exc:
        assert_full_decision_vocabulary("maybe_later")
    assert exc.value.reason == "unknown_decision"


def test_pol006_fail_closed_on_timeout_for_privileged() -> None:
    broker = CapabilityBroker()

    def _request():
        return broker.request(
            actor="orch",
            actor_role=ActorRole.ORCHESTRATOR,
            action="repair_apply",
            resource="plan:1",
            run_kind=RunKind.EXECUTABLE,
            sandbox_tier="container",
        )

    with pytest.raises(PolicyEvaluationError, match="POL-006") as exc:
        evaluate_policy_fail_closed(
            broker_request=_request,
            privileged=True,
            timed_out=True,
        )
    assert exc.value.reason == "evaluation_timeout"

    with pytest.raises(PolicyEvaluationError, match="POL-006") as exc2:
        evaluate_policy_fail_closed(
            broker_request=_request,
            privileged=True,
            evaluation_error=RuntimeError("pdp unavailable"),
        )
    assert exc2.value.reason == "evaluation_failure"

    assert "repair_apply" in PRIVILEGED_ACTIONS
    # Successful evaluation still returns a receipt (default deny).
    receipt = evaluate_policy_fail_closed(
        broker_request=_request,
        privileged=True,
    )
    assert receipt.decision == PolicyDecision.DENY


def test_dgn002_composable_multi_cause_symptoms() -> None:
    record = compose_failure_dimensions(
        trial_id="trial-dgn-2",
        causes=("root_race", "config_drift"),
        symptoms=("timeout", "partial_write"),
        contributing=("load_spike",),
        epistemic_state=EpistemicState.KNOWN_CLASS,
        known_class="compound_fault",
    )
    assert len(record.primary_causes) == 2
    assert len(record.propagated_symptoms) == 2
    assert record.requirement_id == "DGN-002"


def test_dgn003_refuses_forced_known_class() -> None:
    with pytest.raises(DiagnosisOntologyError, match="DGN-003") as exc:
        refuse_forced_known_class(
            epistemic_state=EpistemicState.UNKNOWN,
            forced_class="network_fault",
        )
    assert exc.value.reason == "forced_known_class"

    state = refuse_forced_known_class(
        epistemic_state=EpistemicState.AMBIGUOUS,
        forced_class=None,
    )
    assert state is EpistemicState.AMBIGUOUS

    known = refuse_forced_known_class(
        epistemic_state=EpistemicState.KNOWN_CLASS,
        forced_class="disk_full",
    )
    assert known is EpistemicState.KNOWN_CLASS


def test_dgn005_distinguishes_facts_from_inferences() -> None:
    facts = (
        ObservedFact(
            fact_id="f1",
            statement="process exited with code 137",
            evidence_ref="evt-12",
        ),
    )
    causes = (
        InferredCause(
            cause_id="c1",
            statement="OOM killer terminated worker",
            confidence=0.7,
            based_on_fact_ids=("f1",),
        ),
    )
    explanation = build_explanation(
        explanation_id="exp-1",
        observed_facts=facts,
        inferred_causes=causes,
    )
    payload = explanation_payload(explanation)
    assert payload["requirement_id"] == "DGN-005"
    assert payload["observed_facts"][0]["fact_id"] == "f1"
    assert payload["inferred_causes"][0]["cause_id"] == "c1"

    with pytest.raises(DiagnosisOntologyError, match="DGN-005") as exc:
        build_explanation(
            explanation_id="exp-bad",
            observed_facts=facts,
            inferred_causes=(
                InferredCause(
                    cause_id="c2",
                    statement="guess",
                    confidence=0.1,
                    based_on_fact_ids=("missing-fact",),
                ),
            ),
        )
    assert exc.value.reason == "inferred_without_facts"

    with pytest.raises(DiagnosisOntologyError, match="DGN-005") as exc2:
        build_explanation(
            explanation_id="exp-conflate",
            observed_facts=(
                ObservedFact(fact_id="f2", statement="inferred: secretly a guess"),
            ),
            inferred_causes=(),
        )
    assert exc2.value.reason == "fact_inference_conflation"
