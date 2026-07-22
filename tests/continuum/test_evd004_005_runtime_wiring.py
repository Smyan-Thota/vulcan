"""EVD-004/005 runtime emit wiring into adapter/harness invoke paths."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.adapters import (
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    SimulatedAdapterSession,
    SimulatedResponseBank,
    ToolProtocolAuthStub,
)
from vulcan_continuum.evidence import (
    AdapterEvidenceContext,
    EvidenceLog,
    MODEL_REQUEST_EVENT,
    MODEL_RESPONSE_EVENT,
    ModelEvidenceError,
    TOOL_AUTHORIZATION_EVENT,
    TOOL_EXECUTION_EVENT,
    TOOL_OBSERVATION_EVENT,
    TOOL_REQUEST_EVENT,
    TOOL_RESULT_EVENT,
    build_model_response_evidence,
)
from vulcan_continuum.harness.trial import ContinuumTrialHarness
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _live(tool_auth: ToolProtocolAuthStub | None = None) -> LiveAdapterSession:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "ok",
            "request_id": "req-live-1",
            "usage": {"input_tokens": 1, "output_tokens": 2},
            "id": "resp-live-1",
        },
    )
    return LiveAdapterSession(
        session_id="live-evd",
        transport=transport,
        tool_auth=tool_auth,
    )


def _intent(**overrides: object) -> TrialIntent:
    base = {
        "trial_id": "trial-evd-wire-001",
        "population": "evd-wire",
        "task_description": "evd emit wiring",
        "run_kind": RunKind.EXECUTABLE,
        "environment": "test",
        "oracle_id": "stub-oracle",
        "policy_version": "pol-stub",
        "analysis_plan_id": "plan-stub",
    }
    base.update(overrides)
    return TrialIntent(**base)


def test_live_invoke_emits_evd004_and_evd005_into_evidence_log(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path / "ev.jsonl")
    tool_auth = ToolProtocolAuthStub.from_lists(protocol_allow=["read_file"])
    session = _live(tool_auth=tool_auth)
    ctx = AdapterEvidenceContext(
        trial_id="t-evd",
        run_id="r-evd",
        trace_id="a" * 32,
        actor="adapter",
        adapter_id="live-evd",
        provider="test-provider",
        evidence_log=log,
    )
    result = session.invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5-20250701",
            "provider": "test-provider",
            "parameters": {"temperature": 0.0},
            "tools": [{"function": {"name": "read_file"}}],
        },
        evidence_context=ctx,
    )
    assert result.status is InteractionStatus.SUCCESS
    types = [r.envelope.event_type for r in log.records]
    assert MODEL_REQUEST_EVENT in types
    assert MODEL_RESPONSE_EVENT in types
    assert TOOL_REQUEST_EVENT in types
    assert TOOL_AUTHORIZATION_EVENT in types
    assert TOOL_EXECUTION_EVENT in types
    assert TOOL_RESULT_EVENT in types
    assert TOOL_OBSERVATION_EVENT in types
    assert types.count(TOOL_REQUEST_EVENT) == 1
    assert types.count(TOOL_OBSERVATION_EVENT) == 1


def test_live_invoke_deny_emits_auth_only_not_invented_success(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path / "deny.jsonl")
    tool_auth = ToolProtocolAuthStub.from_lists(protocol_allow=["read_file"])
    session = _live(tool_auth=tool_auth)
    ctx = AdapterEvidenceContext(
        trial_id="t-deny",
        run_id="r-deny",
        trace_id="b" * 32,
        actor="adapter",
        adapter_id="live-evd",
        provider="test-provider",
        evidence_log=log,
    )
    result = session.invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5-20250701",
            "tools": [{"name": "shell_exec"}],
        },
        evidence_context=ctx,
    )
    assert result.status is InteractionStatus.FAILED
    types = [r.envelope.event_type for r in log.records]
    assert TOOL_REQUEST_EVENT in types
    assert TOOL_AUTHORIZATION_EVENT in types
    assert TOOL_EXECUTION_EVENT not in types
    assert TOOL_RESULT_EVENT not in types
    assert TOOL_OBSERVATION_EVENT not in types


def test_simulated_invoke_callback_receives_evd005() -> None:
    bank = SimulatedResponseBank(scripts={"s1": {"text": "sim", "usage": {"t": 1}}})
    session = SimulatedAdapterSession(session_id="sim-evd", response_bank=bank)
    seen: list[str] = []

    def _cb(envelope) -> None:
        seen.append(envelope.event_type)

    result = session.invoke(
        {
            "model": "sim-model",
            "resolved_model_id": "sim-model-1",
            "provider": "sim",
        },
        script_key="s1",
        evidence_callback=_cb,
    )
    assert result.status is InteractionStatus.SUCCESS
    assert MODEL_REQUEST_EVENT in seen
    assert MODEL_RESPONSE_EVENT in seen


def test_evd005_refuses_invented_requested_model() -> None:
    with pytest.raises(ModelEvidenceError, match="cannot invent requested_model"):
        build_model_response_evidence(
            request={"prompt": "hi"},
            adapter_id="a",
            provider="p",
            payload={"text": "x"},
            invoke_succeeded=True,
        )


def test_harness_invoke_adapter_forwards_evidence(tmp_path: Path) -> None:
    harness = ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-evd-wire",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
        require_registry=False,
    )
    harness.start()
    tool_auth = ToolProtocolAuthStub.from_lists(protocol_allow=["read_file"])
    session = _live(tool_auth=tool_auth)
    harness.bind_adapter_session(session, adapter_id="live-evd")

    result = harness.invoke_adapter(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5-20250701",
            "provider": "test-provider",
            "tools": [{"name": "read_file"}],
        }
    )
    assert result.status is InteractionStatus.SUCCESS
    assert harness.evidence_log is not None
    types = [r.envelope.event_type for r in harness.evidence_log.records]
    assert MODEL_REQUEST_EVENT in types
    assert TOOL_OBSERVATION_EVENT in types

    harness.seal(terminal_outcome=OutcomeKind.TASK_SUCCESS, containment_success=True, policy_compliant=True)
