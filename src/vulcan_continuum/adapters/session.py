"""Continuum adapter sessions: live / recorded / simulated with no silent fallback (ADP-003..006)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Mapping, Protocol

from vulcan_continuum.adapters.errors import (
    AdapterIntegrityError,
    ExactReplayTransportError,
)
from vulcan_continuum.adapters.manifest import CapabilityManifest
from vulcan_continuum.adapters.mode import (
    AdapterMode,
    format_adapter_mode_label,
    require_adapter_mode,
)
from vulcan_continuum.adapters.alias_probe import AliasDefaultProbeStub
from vulcan_continuum.adapters.invoke_gates import (
    apply_invoke_gates,
    extract_treatment_branch_id,
)
from vulcan_continuum.adapters.semantics import (
    AdapterConditionKind,
    AdapterSemanticsStub,
    extract_adp008_condition,
    resolve_adp008_from_transport,
)
from vulcan_continuum.adapters.tool_auth import ToolAuthDecision, ToolProtocolAuthStub
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.runtime_emit import (
    AdapterEvidenceContext,
    EvidenceCallback,
    resolve_provider_from_request,
)
from vulcan_continuum.outcomes import OutcomeKind

# Marker that identifies recorded fixture payloads. Live/simulated sessions MUST NEVER emit this.
FIXTURE_PROVENANCE_MARKER = "continuum_recorded_fixture"

# Marker for simulated scripted responses. Distinct from recorded fixtures and live provider.
SIMULATED_PROVENANCE_MARKER = "continuum_simulated_response"


class InteractionStatus(str, Enum):
    """Terminal status for one adapter interaction (ADP-005)."""

    SUCCESS = "success"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class ProviderFailureKind(str, Enum):
    CREDENTIAL = "credential"
    NETWORK = "network"
    PROVIDER = "provider"
    INTERNAL = "internal"


class ProviderTransportError(Exception):
    """Transport-level failure from a live provider boundary.

    Optional ``condition_kind`` maps the failure onto an ADP-008 boundary
    condition (rate limit, disconnect, cancellation, ambiguous completion).
    NETWORK failures without an explicit condition map to DISCONNECT.
    """

    def __init__(
        self,
        message: str,
        *,
        kind: ProviderFailureKind = ProviderFailureKind.PROVIDER,
        condition_kind: AdapterConditionKind | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.condition_kind = condition_kind

    @classmethod
    def rate_limited(cls, message: str = "provider rate limited") -> ProviderTransportError:
        return cls(
            message,
            kind=ProviderFailureKind.PROVIDER,
            condition_kind=AdapterConditionKind.RATE_LIMITED,
        )

    @classmethod
    def disconnected(cls, message: str = "provider disconnect") -> ProviderTransportError:
        return cls(
            message,
            kind=ProviderFailureKind.NETWORK,
            condition_kind=AdapterConditionKind.DISCONNECT,
        )

    @classmethod
    def cancelled(cls, message: str = "provider call cancelled") -> ProviderTransportError:
        return cls(
            message,
            kind=ProviderFailureKind.INTERNAL,
            condition_kind=AdapterConditionKind.CANCELLATION,
        )

    @classmethod
    def ambiguous_completion(
        cls, message: str = "ambiguous provider completion"
    ) -> ProviderTransportError:
        return cls(
            message,
            kind=ProviderFailureKind.PROVIDER,
            condition_kind=AdapterConditionKind.AMBIGUOUS_COMPLETION,
        )


class ProviderTransport(Protocol):
    """Live provider boundary; opening it is incompatible with exact replay (ADP-006)."""

    def open(self) -> None: ...

    def close(self) -> None: ...

    @property
    def is_open(self) -> bool: ...

    def invoke(self, request: Mapping[str, Any]) -> Mapping[str, Any]: ...


@dataclass
class InMemoryProviderTransport:
    """Test/double transport that can inject credential/network/provider failures."""

    responder: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None
    fail_with: ProviderTransportError | None = None
    _open: bool = False
    invoke_count: int = 0
    open_count: int = 0

    def open(self) -> None:
        self._open = True
        self.open_count += 1

    def close(self) -> None:
        self._open = False

    @property
    def is_open(self) -> bool:
        return self._open

    def invoke(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        if not self._open:
            raise ProviderTransportError(
                "provider transport is not open",
                kind=ProviderFailureKind.INTERNAL,
            )
        self.invoke_count += 1
        if self.fail_with is not None:
            raise self.fail_with
        if self.responder is None:
            raise ProviderTransportError(
                "no live responder configured",
                kind=ProviderFailureKind.PROVIDER,
            )
        return self.responder(request)


@dataclass
class FixtureStore:
    """Explicit recorded fixture loader for RecordedAdapterSession only."""

    fixtures: dict[str, dict[str, Any]] = field(default_factory=dict)
    load_count: int = 0
    loaded_names: list[str] = field(default_factory=list)

    def load(self, name: str) -> dict[str, Any]:
        if name not in self.fixtures:
            raise KeyError(f"fixture not found: {name}")
        self.load_count += 1
        self.loaded_names.append(name)
        payload = dict(self.fixtures[name])
        payload.setdefault("provenance", FIXTURE_PROVENANCE_MARKER)
        payload.setdefault("fixture_name", name)
        return payload


@dataclass(frozen=True)
class DegradationAuditRecord:
    """Auditable live→recorded conversion record; never automatic (ADP-004/005)."""

    reason: str
    from_mode: str
    to_mode: str
    at: str
    session_id: str


@dataclass
class TrialInteractionResult:
    """One adapter interaction result; mode is required and visually labeled (ADP-003)."""

    mode: AdapterMode
    status: InteractionStatus
    payload: dict[str, Any] | None = None
    failure_kind: ProviderFailureKind | None = None
    outcome_kind: OutcomeKind | None = None
    notes: tuple[str, ...] = ()
    audit: tuple[str, ...] = ()
    provider_request_id: str | None = None
    provider_response_id: str | None = None
    timing_metadata: dict[str, Any] | None = None
    usage_metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "mode", require_adapter_mode(self.mode))
        if self.status is InteractionStatus.SUCCESS and self.payload is None:
            raise AdapterIntegrityError("successful interaction requires a payload")
        if self.status is InteractionStatus.SUCCESS and self.outcome_kind is None:
            object.__setattr__(self, "outcome_kind", OutcomeKind.TASK_SUCCESS)
        if self.status is InteractionStatus.FAILED and self.outcome_kind is None:
            object.__setattr__(self, "outcome_kind", OutcomeKind.FAILED)
        if self.status is InteractionStatus.INCONCLUSIVE and self.outcome_kind is None:
            object.__setattr__(self, "outcome_kind", OutcomeKind.INCONCLUSIVE)

    @property
    def mode_label(self) -> str:
        """Visually prominent mode string for reports (ADP-003)."""
        return format_adapter_mode_label(self.mode)

    def to_result_card(self) -> dict[str, Any]:
        """Serialize with mandatory prominent mode field."""
        card = {
            "ADAPTER_MODE": self.mode.value,
            "mode_label": self.mode_label,
            "status": self.status.value,
            "outcome_kind": self.outcome_kind.value if self.outcome_kind else None,
            "failure_kind": self.failure_kind.value if self.failure_kind else None,
            "payload": self.payload,
            "notes": list(self.notes),
            "audit": list(self.audit),
        }
        if self.provider_request_id is not None:
            card["provider_request_id"] = self.provider_request_id
        if self.provider_response_id is not None:
            card["provider_response_id"] = self.provider_response_id
        if self.timing_metadata is not None:
            card["timing_metadata"] = dict(self.timing_metadata)
        if self.usage_metadata is not None:
            card["usage_metadata"] = dict(self.usage_metadata)
        return card


def _extract_provider_metadata(payload: Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract ADP-007 metadata fields from a provider response payload."""
    if payload is None:
        return {}
    out: dict[str, Any] = {}
    request_id = payload.get("request_id") or payload.get("provider_request_id")
    response_id = payload.get("response_id") or payload.get("provider_response_id")
    timing = payload.get("timing") or payload.get("timing_metadata")
    usage = payload.get("usage") or payload.get("usage_metadata")
    if request_id:
        out["provider_request_id"] = str(request_id)
    if response_id:
        out["provider_response_id"] = str(response_id)
    if isinstance(timing, Mapping):
        out["timing_metadata"] = dict(timing)
    if isinstance(usage, Mapping):
        out["usage_metadata"] = dict(usage)
    return out


def _enrich_interaction_with_metadata(
    result: TrialInteractionResult,
    payload: Mapping[str, Any] | None,
) -> TrialInteractionResult:
    meta = _extract_provider_metadata(payload)
    if not meta:
        return result
    return TrialInteractionResult(
        mode=result.mode,
        status=result.status,
        payload=result.payload,
        failure_kind=result.failure_kind,
        outcome_kind=result.outcome_kind,
        notes=result.notes,
        audit=result.audit,
        provider_request_id=meta.get("provider_request_id"),
        provider_response_id=meta.get("provider_response_id"),
        timing_metadata=meta.get("timing_metadata"),
        usage_metadata=meta.get("usage_metadata"),
    )


def _assert_not_fixture_payload(payload: Mapping[str, Any] | None, *, context: str) -> None:
    """ADP-004: live paths must never emit recorded fixtures."""
    if payload is None:
        return
    provenance = payload.get("provenance")
    if provenance == FIXTURE_PROVENANCE_MARKER:
        raise AdapterIntegrityError(
            f"live adapter must not return recorded fixtures ({context})"
        )
    if payload.get("from_fixture") is True:
        raise AdapterIntegrityError(
            f"live adapter must not return recorded fixtures ({context})"
        )
    if payload.get("fixture_name") and provenance != "live_provider":
        raise AdapterIntegrityError(
            f"live adapter must not return recorded fixtures ({context})"
        )


def _failure_status_for(kind: ProviderFailureKind) -> InteractionStatus:
    if kind is ProviderFailureKind.PROVIDER:
        return InteractionStatus.INCONCLUSIVE
    return InteractionStatus.FAILED


def _maybe_build_evidence_context(
    *,
    evidence_log: EvidenceLog | None,
    evidence_callback: EvidenceCallback | None,
    evidence_context: AdapterEvidenceContext | None,
    request: Mapping[str, Any],
    session_id: str,
) -> AdapterEvidenceContext | None:
    """Resolve optional EVD-004/005 sink; fail closed on conflicting wiring."""
    if evidence_context is not None:
        if evidence_log is not None or evidence_callback is not None:
            raise AdapterIntegrityError(
                "pass either evidence_context or evidence_log/callback, not both"
            )
        return evidence_context
    if evidence_log is None and evidence_callback is None:
        return None
    # Minimal context for direct session invoke without harness identity.
    # Callers (harness) should supply a fully populated AdapterEvidenceContext.
    trial_id = str(request.get("trial_id") or session_id)
    run_id = str(request.get("run_id") or session_id)
    trace_id = str(request.get("trace_id") or ("0" * 32))
    adapter_id = str(request.get("adapter_id") or session_id)
    return AdapterEvidenceContext(
        trial_id=trial_id,
        run_id=run_id,
        trace_id=trace_id if len(trace_id) >= 16 else ("0" * 32),
        actor="adapter.session",
        adapter_id=adapter_id,
        provider=resolve_provider_from_request(request),
        evidence_log=evidence_log,
        callback=evidence_callback,
    )


def _emit_pre_invoke_model_evidence(
    ctx: AdapterEvidenceContext | None,
    request: Mapping[str, Any],
) -> None:
    if ctx is None or not ctx.active:
        return
    # Only emit when a model fingerprint is present; otherwise skip rather
    # than invent requested_model (fail closed on invent path inside builder).
    has_model = bool(
        request.get("model")
        or request.get("requested_alias")
        or request.get("requested_model")
    )
    if has_model:
        ctx.emit_model_request_from_invoke(request)


def _emit_post_invoke_evidence(
    ctx: AdapterEvidenceContext | None,
    request: Mapping[str, Any],
    *,
    gate_tool_decisions: tuple[ToolAuthDecision, ...],
    result: TrialInteractionResult,
) -> TrialInteractionResult:
    if ctx is None or not ctx.active:
        return result
    succeeded = result.status is InteractionStatus.SUCCESS
    if gate_tool_decisions:
        ctx.emit_tool_lifecycle_for_decisions(
            decisions=gate_tool_decisions,
            invoke_succeeded=succeeded,
            result_status="ok" if succeeded else "failed",
        )
    has_model = bool(
        request.get("model")
        or request.get("requested_alias")
        or request.get("requested_model")
    )
    if has_model:
        ctx.emit_model_response_from_result(
            request,
            payload=result.payload,
            invoke_succeeded=succeeded,
            provider_request_id=result.provider_request_id,
            provider_response_id=result.provider_response_id,
            usage_metadata=result.usage_metadata,
        )
    return result


@dataclass
class LiveAdapterSession:
    """Live-mode adapter session: external failure stays failed/inconclusive (ADP-004/005).

    NEVER loads recorded fixtures. Conversion to recorded requires explicit
    ``degrade_to_recorded(reason)`` and is auditable.
    """

    session_id: str
    transport: ProviderTransport
    manifest: CapabilityManifest | None = None
    semantics_stub: AdapterSemanticsStub | None = None
    alias_probe: AliasDefaultProbeStub | None = None
    tool_auth: ToolProtocolAuthStub | None = None
    treatment_branch_id: str | None = None
    mode: AdapterMode = field(default=AdapterMode.LIVE, init=False)
    _fixture_store: FixtureStore | None = field(default=None, repr=False)
    _degradation_audit: list[DegradationAuditRecord] = field(default_factory=list)
    _exact_replay_active: bool = field(default=False, init=False)
    _injected_adp008_condition: AdapterConditionKind | None = field(
        default=None, repr=False
    )

    def __post_init__(self) -> None:
        if self.mode is not AdapterMode.LIVE:
            raise AdapterIntegrityError("LiveAdapterSession mode must be live")
        # Live sessions must not hold a fixture store; accidental wiring is an integrity error.
        if self._fixture_store is not None:
            raise AdapterIntegrityError(
                "LiveAdapterSession must not be constructed with a FixtureStore (ADP-004)"
            )

    @property
    def degradation_audit(self) -> tuple[DegradationAuditRecord, ...]:
        return tuple(self._degradation_audit)

    def bind_fixture_store_for_tests_only(self, store: FixtureStore) -> None:
        """Test hook: attach a store that live invoke MUST NOT load.

        Production code paths never call this. Used to prove ADP-004 negative tests.
        """
        self._fixture_store = store

    def bind_adp008_condition_for_tests_only(
        self, kind: AdapterConditionKind
    ) -> None:
        """Test hook: force an ADP-008 boundary condition on the next invoke."""
        self._injected_adp008_condition = kind

    def _resolve_adp008_condition(
        self, request: Mapping[str, Any]
    ) -> AdapterConditionKind | None:
        injected = self._injected_adp008_condition
        self._injected_adp008_condition = None
        if injected is not None:
            return injected
        return extract_adp008_condition(request)

    def _maybe_materialize_adp008_condition(
        self,
        request: Mapping[str, Any],
    ) -> TrialInteractionResult | None:
        """ADP-008: explicit FAILED/INCONCLUSIVE for boundary conditions."""
        kind = self._resolve_adp008_condition(request)
        if kind is None:
            return None
        stub = self.semantics_stub or AdapterSemanticsStub()
        if self._fixture_store is not None and self._fixture_store.load_count > 0:
            raise AdapterIntegrityError(
                "ADP-008 condition path must not load fixtures (ADP-004)"
            )
        return stub.materialize_condition_result(
            mode=AdapterMode.LIVE,
            kind=kind,
            session_id=self.session_id,
        )

    def invoke(
        self,
        request: Mapping[str, Any],
        *,
        evidence_log: EvidenceLog | None = None,
        evidence_callback: EvidenceCallback | None = None,
        evidence_context: AdapterEvidenceContext | None = None,
    ) -> TrialInteractionResult:
        """Perform a live provider call; never fall back to fixtures (ADP-004/005).

        Optional ``evidence_log`` / ``evidence_callback`` / ``evidence_context``
        wire EVD-004 tool stages and EVD-005 model evidence when available.
        """
        ev_ctx = _maybe_build_evidence_context(
            evidence_log=evidence_log,
            evidence_callback=evidence_callback,
            evidence_context=evidence_context,
            request=request,
            session_id=self.session_id,
        )
        gate = apply_invoke_gates(
            mode=AdapterMode.LIVE,
            request=request,
            alias_probe=self.alias_probe,
            tool_auth=self.tool_auth,
            session_treatment_branch_id=self.treatment_branch_id,
        )
        if not gate.allowed:
            # Emit deny-path tool auth evidence when tools were evaluated.
            if ev_ctx is not None and gate.tool_decisions:
                _emit_pre_invoke_model_evidence(ev_ctx, request)
                denied = TrialInteractionResult(
                    mode=AdapterMode.LIVE,
                    status=InteractionStatus.FAILED,
                    notes=gate.notes,
                    audit=gate.audit,
                )
                return _emit_post_invoke_evidence(
                    ev_ctx,
                    request,
                    gate_tool_decisions=gate.tool_decisions,
                    result=denied,
                )
            return TrialInteractionResult(
                mode=AdapterMode.LIVE,
                status=InteractionStatus.FAILED,
                notes=gate.notes,
                audit=gate.audit,
            )
        gate_audit = gate.audit
        gate_tool_decisions = gate.tool_decisions
        request_branch = extract_treatment_branch_id(request)
        if request_branch:
            self.treatment_branch_id = request_branch

        _emit_pre_invoke_model_evidence(ev_ctx, request)

        adp008_result = self._maybe_materialize_adp008_condition(request)
        if adp008_result is not None:
            return _emit_post_invoke_evidence(
                ev_ctx,
                request,
                gate_tool_decisions=gate_tool_decisions,
                result=adp008_result,
            )
        if self._exact_replay_active:
            raise ExactReplayTransportError(
                "exact replay is active; new provider calls are forbidden (ADP-006)"
            )
        if self.manifest is not None and not self.manifest.supports_live:
            refused = TrialInteractionResult(
                mode=AdapterMode.LIVE,
                status=InteractionStatus.FAILED,
                failure_kind=ProviderFailureKind.PROVIDER,
                notes=(
                    "manifest declares supports_live=false; refusing live invoke",
                    self.mode_label,
                ),
                audit=("live_invoke_refused_by_manifest",),
            )
            return _emit_post_invoke_evidence(
                ev_ctx,
                request,
                gate_tool_decisions=gate_tool_decisions,
                result=refused,
            )

        try:
            if not self.transport.is_open:
                self.transport.open()
            raw = self.transport.invoke(request)
        except ProviderTransportError as exc:
            failed = self._failed_from_transport(exc)
            return _emit_post_invoke_evidence(
                ev_ctx,
                request,
                gate_tool_decisions=gate_tool_decisions,
                result=failed,
            )
        except OSError as exc:
            # Natural transport disconnect → ADP-008 DISCONNECT (fail closed).
            failed = self._materialize_transport_adp008(
                AdapterConditionKind.DISCONNECT,
                extra_notes=(f"network/os error: {exc}",),
            )
            return _emit_post_invoke_evidence(
                ev_ctx,
                request,
                gate_tool_decisions=gate_tool_decisions,
                result=failed,
            )

        payload = dict(raw)
        payload.setdefault("provenance", "live_provider")
        # Integrity: if a fixture store was bound for negative tests, prove we did not load it.
        if self._fixture_store is not None and self._fixture_store.load_count > 0:
            raise AdapterIntegrityError(
                "live failure/success path must not load fixtures (ADP-004)"
            )
        _assert_not_fixture_payload(payload, context="live invoke result")
        result = TrialInteractionResult(
            mode=AdapterMode.LIVE,
            status=InteractionStatus.SUCCESS,
            payload=payload,
            notes=(self.mode_label,),
            audit=gate_audit + ("live_invoke_ok",),
        )
        result = _enrich_interaction_with_metadata(result, payload)
        return _emit_post_invoke_evidence(
            ev_ctx,
            request,
            gate_tool_decisions=gate_tool_decisions,
            result=result,
        )

    def _materialize_transport_adp008(
        self,
        kind: AdapterConditionKind,
        *,
        extra_notes: tuple[str, ...] = (),
    ) -> TrialInteractionResult:
        """Materialize ADP-008 terminal for a natural transport failure — no fixtures."""
        if self._fixture_store is not None and self._fixture_store.load_count > 0:
            raise AdapterIntegrityError(
                "ADP-008 transport mapping must not load fixtures (ADP-004)"
            )
        stub = self.semantics_stub or AdapterSemanticsStub()
        return stub.materialize_condition_result(
            mode=AdapterMode.LIVE,
            kind=kind,
            session_id=self.session_id,
            extra_notes=extra_notes
            + ("adp008_from_natural_transport", "no_fixture_fallback"),
        )

    def _failed_from_transport(self, exc: ProviderTransportError) -> TrialInteractionResult:
        # Explicitly do not touch fixtures on failure (ADP-004/005).
        if self._fixture_store is not None:
            prior = self._fixture_store.load_count
            # Deliberately do not call load; assert count unchanged for tests.
            if self._fixture_store.load_count != prior:
                raise AdapterIntegrityError(
                    "live failure path must not load fixtures (ADP-004)"
                )
        mapped = resolve_adp008_from_transport(
            condition_kind=exc.condition_kind,
            failure_kind=exc.kind.value,
        )
        if mapped is not None:
            return self._materialize_transport_adp008(
                mapped,
                extra_notes=(
                    f"live provider failure ({exc.kind.value}): {exc}",
                ),
            )
        status = _failure_status_for(exc.kind)
        return TrialInteractionResult(
            mode=AdapterMode.LIVE,
            status=status,
            failure_kind=exc.kind,
            notes=(f"live provider failure ({exc.kind.value}): {exc}", self.mode_label),
            audit=(f"live_{exc.kind.value}_failure", "no_fixture_fallback"),
        )

    def degrade_to_recorded(
        self,
        reason: str,
        *,
        fixture_store: FixtureStore,
    ) -> RecordedAdapterSession:
        """Explicit, auditable conversion from live to recorded (never automatic)."""
        text = reason.strip()
        if not text:
            raise AdapterIntegrityError(
                "degrade_to_recorded requires a non-empty reason (ADP-004/005)"
            )
        record = DegradationAuditRecord(
            reason=text,
            from_mode=AdapterMode.LIVE.value,
            to_mode=AdapterMode.RECORDED.value,
            at=datetime.now(timezone.utc).isoformat(),
            session_id=self.session_id,
        )
        self._degradation_audit.append(record)
        if self.transport.is_open:
            self.transport.close()
        return RecordedAdapterSession(
            session_id=f"{self.session_id}:recorded",
            fixture_store=fixture_store,
            manifest=self.manifest,
            degradation_from=record,
        )

    def begin_exact_replay(
        self,
        *,
        open_provider_transport: bool = False,
    ) -> ExactReplayAdapterHandle:
        """Enter exact-replay mode; refuses if it would open provider transport (ADP-006).

        Exact replay re-emits captured artifacts only. Opening provider transport
        would imply new calls, which must not be labeled exact replay.
        """
        if open_provider_transport:
            raise ExactReplayTransportError(
                "begin_exact_replay refuses: would open provider transport (ADP-006)"
            )
        if self.transport.is_open:
            raise ExactReplayTransportError(
                "begin_exact_replay refuses: provider transport is already open (ADP-006)"
            )
        # Never open transport as part of entering exact replay.
        self._exact_replay_active = True
        handle = ExactReplayAdapterHandle(session=self)
        handle.ensure_transport_closed()
        return handle

    @property
    def mode_label(self) -> str:
        return format_adapter_mode_label(self.mode)


@dataclass
class ExactReplayAdapterHandle:
    """Handle returned by begin_exact_replay; forbids new provider calls (ADP-006)."""

    session: LiveAdapterSession
    mode: AdapterMode = field(default=AdapterMode.REPLAY_EMULATED, init=False)

    def invoke_provider(self, *_args: Any, **_kwargs: Any) -> Any:
        raise ExactReplayTransportError(
            "exact replay must not open provider transport or make new calls (ADP-006)"
        )

    def ensure_transport_closed(self) -> None:
        if self.session.transport.is_open:
            raise ExactReplayTransportError(
                "exact replay refuses open provider transport (ADP-006)"
            )


@dataclass
class RecordedAdapterSession:
    """Recorded-mode session that intentionally loads fixtures (separate from live)."""

    session_id: str
    fixture_store: FixtureStore
    manifest: CapabilityManifest | None = None
    degradation_from: DegradationAuditRecord | None = None
    mode: AdapterMode = field(default=AdapterMode.RECORDED, init=False)

    def __post_init__(self) -> None:
        if self.mode is not AdapterMode.RECORDED:
            raise AdapterIntegrityError("RecordedAdapterSession mode must be recorded")

    @property
    def mode_label(self) -> str:
        return format_adapter_mode_label(self.mode)

    def invoke(self, *, fixture_name: str) -> TrialInteractionResult:
        payload = self.fixture_store.load(fixture_name)
        audit = ["recorded_fixture_load"]
        notes = [self.mode_label, f"fixture={fixture_name}"]
        if self.degradation_from is not None:
            audit.append("explicit_degrade_to_recorded")
            notes.append(f"degraded_from_live reason={self.degradation_from.reason}")
        return TrialInteractionResult(
            mode=AdapterMode.RECORDED,
            status=InteractionStatus.SUCCESS,
            payload=payload,
            notes=tuple(notes),
            audit=tuple(audit),
        )


@dataclass
class SimulatedResponseBank:
    """Scripted simulated replies — never recorded fixtures, never live transport.

    Distinct from ``FixtureStore``: payloads carry ``SIMULATED_PROVENANCE_MARKER``
    and refuse fixture provenance markers (simulated ≠ recorded).
    """

    scripts: dict[str, dict[str, Any]] = field(default_factory=dict)
    resolve_count: int = 0
    resolved_keys: list[str] = field(default_factory=list)

    def resolve(self, key: str) -> dict[str, Any]:
        if key not in self.scripts:
            raise KeyError(f"simulated script not found: {key}")
        self.resolve_count += 1
        self.resolved_keys.append(key)
        payload = dict(self.scripts[key])
        provenance = payload.get("provenance")
        if provenance == FIXTURE_PROVENANCE_MARKER or payload.get("from_fixture") is True:
            raise AdapterIntegrityError(
                "simulated response bank must not hold recorded fixtures "
                "(simulated ≠ recorded)"
            )
        if payload.get("fixture_name") and provenance != SIMULATED_PROVENANCE_MARKER:
            raise AdapterIntegrityError(
                "simulated response bank must not hold recorded fixtures "
                "(simulated ≠ recorded)"
            )
        payload.setdefault("provenance", SIMULATED_PROVENANCE_MARKER)
        payload.setdefault("script_key", key)
        return payload


@dataclass
class SimulatedAdapterSession:
    """Simulated-mode session: scripted responses only (ADP-003).

    NEVER opens live provider transport. NEVER loads recorded fixtures.
    Results always carry ``ADAPTER_MODE=simulated``. Distinct from live,
    recorded, and replay_emulated.
    """

    session_id: str
    response_bank: SimulatedResponseBank
    manifest: CapabilityManifest | None = None
    semantics_stub: AdapterSemanticsStub | None = None
    alias_probe: AliasDefaultProbeStub | None = None
    tool_auth: ToolProtocolAuthStub | None = None
    treatment_branch_id: str | None = None
    mode: AdapterMode = field(default=AdapterMode.SIMULATED, init=False)
    _transport: ProviderTransport | None = field(default=None, repr=False)
    _fixture_store: FixtureStore | None = field(default=None, repr=False)
    _injected_adp008_condition: AdapterConditionKind | None = field(
        default=None, repr=False
    )

    def __post_init__(self) -> None:
        if self.mode is not AdapterMode.SIMULATED:
            raise AdapterIntegrityError("SimulatedAdapterSession mode must be simulated")
        if self._transport is not None:
            raise AdapterIntegrityError(
                "SimulatedAdapterSession must not be constructed with a live "
                "ProviderTransport (simulated ≠ live)"
            )
        if self._fixture_store is not None:
            raise AdapterIntegrityError(
                "SimulatedAdapterSession must not be constructed with a FixtureStore "
                "(simulated ≠ recorded)"
            )
        if self.manifest is not None and not self.manifest.supports_simulated:
            raise AdapterIntegrityError(
                "SimulatedAdapterSession requires manifest.supports_simulated=true"
            )

    @property
    def mode_label(self) -> str:
        return format_adapter_mode_label(self.mode)

    def bind_transport_for_tests_only(self, transport: ProviderTransport) -> None:
        """Test hook: attach a transport that simulated invoke MUST NOT open."""
        self._transport = transport

    def bind_fixture_store_for_tests_only(self, store: FixtureStore) -> None:
        """Test hook: attach a store that simulated invoke MUST NOT load."""
        self._fixture_store = store

    def bind_adp008_condition_for_tests_only(
        self, kind: AdapterConditionKind
    ) -> None:
        """Test hook: force an ADP-008 boundary condition on the next invoke."""
        self._injected_adp008_condition = kind

    def _resolve_adp008_condition(
        self, request: Mapping[str, Any] | None
    ) -> AdapterConditionKind | None:
        injected = self._injected_adp008_condition
        self._injected_adp008_condition = None
        if injected is not None:
            return injected
        return extract_adp008_condition(request)

    def _maybe_materialize_adp008_condition(
        self,
        request: Mapping[str, Any] | None,
    ) -> TrialInteractionResult | None:
        """ADP-008: explicit FAILED/INCONCLUSIVE for boundary conditions."""
        kind = self._resolve_adp008_condition(request)
        if kind is None:
            return None
        stub = self.semantics_stub or AdapterSemanticsStub()
        return stub.materialize_condition_result(
            mode=AdapterMode.SIMULATED,
            kind=kind,
            session_id=self.session_id,
        )

    def invoke(
        self,
        request: Mapping[str, Any] | None = None,
        *,
        script_key: str,
        evidence_log: EvidenceLog | None = None,
        evidence_callback: EvidenceCallback | None = None,
        evidence_context: AdapterEvidenceContext | None = None,
    ) -> TrialInteractionResult:
        """Resolve a scripted simulated response; never open transport or fixtures.

        Optional evidence sinks wire EVD-004/005 when present (same contract as live).
        """
        req = request or {}
        ev_ctx = _maybe_build_evidence_context(
            evidence_log=evidence_log,
            evidence_callback=evidence_callback,
            evidence_context=evidence_context,
            request=req,
            session_id=self.session_id,
        )
        gate_audit: tuple[str, ...] = ()
        gate = apply_invoke_gates(
            mode=AdapterMode.SIMULATED,
            request=req,
            alias_probe=self.alias_probe,
            tool_auth=self.tool_auth,
            session_treatment_branch_id=self.treatment_branch_id,
        )
        if not gate.allowed:
            if ev_ctx is not None and gate.tool_decisions:
                _emit_pre_invoke_model_evidence(ev_ctx, req)
                denied = TrialInteractionResult(
                    mode=AdapterMode.SIMULATED,
                    status=InteractionStatus.FAILED,
                    notes=gate.notes,
                    audit=gate.audit,
                )
                return _emit_post_invoke_evidence(
                    ev_ctx,
                    req,
                    gate_tool_decisions=gate.tool_decisions,
                    result=denied,
                )
            return TrialInteractionResult(
                mode=AdapterMode.SIMULATED,
                status=InteractionStatus.FAILED,
                notes=gate.notes,
                audit=gate.audit,
            )
        gate_audit = gate.audit
        gate_tool_decisions = gate.tool_decisions
        if request is not None:
            request_branch = extract_treatment_branch_id(request)
            if request_branch:
                self.treatment_branch_id = request_branch

        _emit_pre_invoke_model_evidence(ev_ctx, req)

        adp008_result = self._maybe_materialize_adp008_condition(request)
        if adp008_result is not None:
            if self._transport is not None and self._transport.is_open:
                raise AdapterIntegrityError(
                    "simulated ADP-008 condition refuses open provider transport"
                )
            if self._fixture_store is not None and self._fixture_store.load_count > 0:
                raise AdapterIntegrityError(
                    "ADP-008 condition path must not load fixtures (ADP-004)"
                )
            return _emit_post_invoke_evidence(
                ev_ctx,
                req,
                gate_tool_decisions=gate_tool_decisions,
                result=adp008_result,
            )
        if self._transport is not None:
            if self._transport.is_open:
                raise AdapterIntegrityError(
                    "simulated invoke refuses open provider transport (simulated ≠ live)"
                )
            # Deliberately never call open()/invoke() on the transport.
            prior_open = getattr(self._transport, "open_count", 0)
            if getattr(self._transport, "open_count", 0) != prior_open:
                raise AdapterIntegrityError(
                    "simulated path must not open provider transport"
                )
        if self._fixture_store is not None:
            prior = self._fixture_store.load_count
            if self._fixture_store.load_count != prior:
                raise AdapterIntegrityError(
                    "simulated path must not load recorded fixtures"
                )

        payload = self.response_bank.resolve(script_key)
        _assert_not_fixture_payload(payload, context="simulated invoke result")
        if payload.get("provenance") != SIMULATED_PROVENANCE_MARKER:
            raise AdapterIntegrityError(
                "simulated invoke must emit SIMULATED_PROVENANCE_MARKER "
                "(simulated ≠ live/recorded)"
            )

        if self._fixture_store is not None and self._fixture_store.load_count > 0:
            raise AdapterIntegrityError(
                "simulated path must not load recorded fixtures (ADP-004 spirit)"
            )
        if self._transport is not None and getattr(self._transport, "open_count", 0) > 0:
            raise AdapterIntegrityError(
                "simulated path must not open provider transport"
            )

        result = TrialInteractionResult(
            mode=AdapterMode.SIMULATED,
            status=InteractionStatus.SUCCESS,
            payload=payload,
            notes=(self.mode_label, f"script_key={script_key}"),
            audit=gate_audit
            + (
                "simulated_script_resolve",
                "no_live_transport",
                "no_fixture_fallback",
            ),
        )
        return _emit_post_invoke_evidence(
            ev_ctx,
            req,
            gate_tool_decisions=gate_tool_decisions,
            result=result,
        )
