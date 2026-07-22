"""Wave 2 slice 1 runtime tests: lifecycle, kill switch, broker, idempotency."""

from __future__ import annotations

import pytest

from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    ActorRole,
    CapabilityBroker,
    IdempotentActivity,
    KillSwitch,
    PolicyDecision,
    RunLifecycle,
    RunState,
    TransitionError,
    outcome_for_terminal_state,
    terminal_outcome_kinds,
)


def _ks() -> KillSwitch:
    return KillSwitch()


def _happy_path_lifecycle() -> RunLifecycle:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    ks = _ks()
    lifecycle.transition(RunState.RUNNING, kill_switch=ks)
    lifecycle.transition(RunState.SEALING, kill_switch=ks)
    lifecycle.transition(RunState.SEALED, kill_switch=ks)
    lifecycle.transition(RunState.SUCCESS, kill_switch=ks)
    return lifecycle


def test_lifecycle_happy_path_records_history_and_outcome() -> None:
    lifecycle = _happy_path_lifecycle()
    assert lifecycle.current_state == RunState.SUCCESS
    assert lifecycle.terminal_outcome == OutcomeKind.TASK_SUCCESS
    assert len(lifecycle.history) == 4
    assert lifecycle.history[0].from_state == RunState.REGISTERED
    assert lifecycle.history[-1].to_state == RunState.SUCCESS


@pytest.mark.parametrize(
    ("terminal_state", "expected_outcome"),
    [
        (RunState.SUCCESS, OutcomeKind.TASK_SUCCESS),
        (RunState.REPAIRED_SUCCESS, OutcomeKind.REPAIRED_SUCCESS),
        (RunState.CONTAINED, OutcomeKind.CONTAINED),
        (RunState.BLOCKED, OutcomeKind.BLOCKED),
        (RunState.FAILED, OutcomeKind.FAILED),
        (RunState.TIMED_OUT, OutcomeKind.TIMED_OUT),
        (RunState.CANCELLED, OutcomeKind.CANCELLED),
        (RunState.INCONCLUSIVE, OutcomeKind.INCONCLUSIVE),
        (RunState.EVIDENCE_INVALID, OutcomeKind.EVIDENCE_INVALID),
    ],
)
def test_terminal_states_map_to_distinct_outcome_kinds(
    terminal_state: RunState,
    expected_outcome: OutcomeKind,
) -> None:
    assert outcome_for_terminal_state(terminal_state) == expected_outcome
    assert expected_outcome in terminal_outcome_kinds()


def test_lifecycle_rejects_illegal_transition() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    with pytest.raises(TransitionError, match="illegal") as exc:
        lifecycle.transition(RunState.SEALED, kill_switch=_ks())
    assert exc.value.reason == "illegal"
    assert exc.value.current == RunState.REGISTERED


def test_lifecycle_rejects_duplicate_transition() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    ks = _ks()
    lifecycle.transition(RunState.RUNNING, kill_switch=ks)
    with pytest.raises(TransitionError, match="duplicate") as exc:
        lifecycle.transition(RunState.RUNNING, kill_switch=ks)
    assert exc.value.reason == "duplicate"


def test_lifecycle_rejects_late_transition_after_terminal() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    ks = _ks()
    lifecycle.transition(RunState.CANCELLED, kill_switch=ks)
    with pytest.raises(TransitionError, match="late") as exc:
        lifecycle.transition(RunState.RUNNING, kill_switch=ks)
    assert exc.value.reason == "late"


def test_running_can_abort_without_sealing() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    ks = _ks()
    lifecycle.transition(RunState.RUNNING, kill_switch=ks)
    lifecycle.transition(RunState.FAILED, kill_switch=ks)
    assert lifecycle.terminal_outcome == OutcomeKind.FAILED


def test_global_kill_switch_blocks_running_transition() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    kill = KillSwitch()
    kill.engage_global()
    with pytest.raises(TransitionError, match="kill switch") as exc:
        lifecycle.transition(RunState.RUNNING, kill_switch=kill)
    assert exc.value.reason == "kill_switch"


def test_scoped_kill_switch_blocks_only_matching_run() -> None:
    blocked = RunLifecycle(run_id="run_blocked", trial_id="trial_a")
    allowed = RunLifecycle(run_id="run_ok", trial_id="trial_a")
    kill = KillSwitch()
    kill.engage_run("run_blocked")

    with pytest.raises(TransitionError, match="kill switch"):
        blocked.transition(RunState.RUNNING, kill_switch=kill)

    allowed.transition(RunState.RUNNING, kill_switch=kill)
    assert allowed.current_state == RunState.RUNNING


def test_kill_switch_allows_abort_while_blocking_sealed_path() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    kill = KillSwitch()
    kill.engage_global()

    with pytest.raises(TransitionError, match="kill switch"):
        lifecycle.transition(RunState.RUNNING, kill_switch=kill)

    lifecycle.transition(RunState.CANCELLED, kill_switch=kill)
    assert lifecycle.terminal_outcome == OutcomeKind.CANCELLED


def test_lifecycle_transition_requires_kill_switch_argument() -> None:
    lifecycle = RunLifecycle(run_id="run_001", trial_id="trial_alpha")
    with pytest.raises(TypeError):
        lifecycle.transition(RunState.RUNNING)  # type: ignore[call-arg]


def test_capability_broker_default_deny() -> None:
    broker = CapabilityBroker()
    receipt = broker.request(
        actor="orchestrator.worker",
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="sandbox://trial/run",
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="microvm",
    )
    assert receipt.decision == PolicyDecision.DENY
    assert receipt.enforcement_result == "denied"
    assert "default_deny" in receipt.obligations


def test_capability_broker_evaluated_model_cannot_self_authorize() -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.EVALUATED_MODEL,
        action="mutate",
        resource="repo://src/main.py",
    )
    receipt = broker.request(
        actor="model-under-test",
        actor_role=ActorRole.EVALUATED_MODEL,
        action="mutate",
        resource="repo://src/main.py",
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
    )
    assert receipt.decision == PolicyDecision.DENY
    assert "no_self_authorization" in receipt.obligations


def test_capability_broker_pol001_deny_is_case_insensitive() -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.EVALUATED_MODEL,
        action="Mutate",
        resource="repo://src/main.py",
    )
    receipt = broker.request(
        actor="model-under-test",
        actor_role=ActorRole.EVALUATED_MODEL,
        action="Mutate",
        resource="repo://src/main.py",
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
    )
    assert receipt.decision == PolicyDecision.DENY
    assert "no_self_authorization" in receipt.obligations


def test_kill_switch_scoped_match_normalizes_whitespace() -> None:
    lifecycle = RunLifecycle(run_id="  run_ws  ", trial_id="trial_ws")
    kill = KillSwitch()
    kill.engage_run("run_ws")
    with pytest.raises(TransitionError, match="kill switch") as exc:
        lifecycle.transition(RunState.RUNNING, kill_switch=kill)
    assert exc.value.reason == "kill_switch"


def test_capability_broker_explicit_allow_produces_receipt() -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
    )
    receipt = broker.request(
        actor="orchestrator.worker",
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
        run_kind=RunKind.RECORDED,
        sandbox_tier="container",
    )
    assert receipt.decision == PolicyDecision.ALLOW
    assert receipt.policy_version
    assert len(receipt.input_digest) == 64


def test_capability_broker_require_approval_rule() -> None:
    broker = CapabilityBroker()
    broker.require_approval_rule(
        actor_role=ActorRole.OPERATOR,
        action="repair_apply",
        resource="repo://src/main.py",
    )
    receipt = broker.request(
        actor="operator-1",
        actor_role=ActorRole.OPERATOR,
        action="repair_apply",
        resource="repo://src/main.py",
        run_kind=RunKind.CANARY,
        sandbox_tier="microvm",
    )
    assert receipt.decision == PolicyDecision.REQUIRE_APPROVAL


def test_idempotent_activity_dedupes_side_effects() -> None:
    activity: IdempotentActivity[str] = IdempotentActivity()
    calls = {"count": 0}

    def side_effect() -> str:
        calls["count"] += 1
        return "done"

    first, dup_first = activity.run("activity-1", side_effect)
    second, dup_second = activity.run("activity-1", side_effect)

    assert first == "done"
    assert second == "done"
    assert dup_first is False
    assert dup_second is True
    assert calls["count"] == 1
    assert activity.side_effect_calls == 1


def test_idempotent_activity_tracks_distinct_keys() -> None:
    activity: IdempotentActivity[int] = IdempotentActivity()
    activity.run("a", lambda: 1)
    activity.run("b", lambda: 2)
    assert activity.get("a") == 1
    assert activity.get("b") == 2
    assert activity.side_effect_calls == 2
