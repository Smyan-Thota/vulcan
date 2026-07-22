"""ADP-009/010 invoke-path gates for live and simulated adapter sessions.

Fail closed: no fixture fallback, audit tags on allow/deny/invalidate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from vulcan_continuum.adapters.alias_probe import (
    ADP009_REQUIREMENT_ID,
    AliasDefaultProbeStub,
    ModelAliasFingerprint,
    ProbeTickResult,
    QualificationStatus,
)
from vulcan_continuum.adapters.mode import AdapterMode, format_adapter_mode_label
from vulcan_continuum.adapters.tool_auth import (
    ADP010_REQUIREMENT_ID,
    ToolAuthDecision,
    ToolProtocolAuthStub,
)

TREATMENT_BRANCH_REQUEST_KEY = "treatment_branch_id"


@dataclass(frozen=True)
class InvokeGateOutcome:
    """Result of ADP-009/010 pre-invoke gates."""

    allowed: bool
    audit: tuple[str, ...]
    notes: tuple[str, ...] = ()
    probe_result: ProbeTickResult | None = None
    tool_decisions: tuple[ToolAuthDecision, ...] = ()
    requirement_id: str | None = None


def extract_model_fingerprint(request: Mapping[str, Any]) -> ModelAliasFingerprint | None:
    """Build an ADP-009 fingerprint from an invoke request payload."""
    alias = (
        request.get("model")
        or request.get("requested_alias")
        or request.get("requested_model")
    )
    if not isinstance(alias, str) or not alias.strip():
        return None
    resolved = request.get("resolved_model_id") or request.get("resolved_model")
    if resolved is not None and not isinstance(resolved, str):
        resolved = str(resolved)
    if not resolved or not str(resolved).strip():
        resolved = alias.strip()
    defaults_raw = (
        request.get("provider_defaults")
        or request.get("parameters")
        or request.get("generation_config")
        or {}
    )
    defaults: dict[str, Any] = (
        dict(defaults_raw) if isinstance(defaults_raw, Mapping) else {}
    )
    return ModelAliasFingerprint(
        requested_alias=alias.strip(),
        resolved_model_id=str(resolved).strip(),
        provider_defaults=defaults,
    )


def extract_tool_names(request: Mapping[str, Any]) -> tuple[str, ...]:
    """Collect tool names declared or invoked in a request payload."""
    names: list[str] = []

    tools = request.get("tools")
    if isinstance(tools, list):
        for item in tools:
            if isinstance(item, str) and item.strip():
                names.append(item.strip())
            elif isinstance(item, Mapping):
                fn = item.get("function")
                if isinstance(fn, Mapping):
                    n = fn.get("name")
                    if isinstance(n, str) and n.strip():
                        names.append(n.strip())
                n = item.get("name")
                if isinstance(n, str) and n.strip():
                    names.append(n.strip())

    tool_calls = request.get("tool_calls")
    if isinstance(tool_calls, list):
        for call in tool_calls:
            if not isinstance(call, Mapping):
                continue
            fn = call.get("function")
            if isinstance(fn, Mapping):
                n = fn.get("name")
                if isinstance(n, str) and n.strip():
                    names.append(n.strip())
            n = call.get("name")
            if isinstance(n, str) and n.strip():
                names.append(n.strip())

    single = request.get("tool") or request.get("tool_name")
    if isinstance(single, str) and single.strip():
        names.append(single.strip())

    # Preserve order, dedupe.
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return tuple(ordered)


def extract_treatment_branch_id(request: Mapping[str, Any]) -> str | None:
    """Read treatment branch id from invoke request (ADP-009 / ADP-011 alignment)."""
    raw = request.get(TREATMENT_BRANCH_REQUEST_KEY)
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def run_adp009_invoke_gate(
    probe: AliasDefaultProbeStub,
    request: Mapping[str, Any],
    *,
    session_treatment_branch_id: str | None,
) -> InvokeGateOutcome:
    """ADP-009: probe on invoke; refuse invalidated or alias drift without new branch."""
    prior_status = probe.qualification_status
    fingerprint = extract_model_fingerprint(request)
    audit: list[str] = ["adp009_invoke_gate"]
    notes: list[str] = []

    if fingerprint is None:
        if prior_status is QualificationStatus.INVALIDATED:
            audit.append("adp009_refuse_invalidated")
            return InvokeGateOutcome(
                allowed=False,
                audit=tuple(audit),
                notes=(
                    "qualification INVALIDATED; refusing invoke (ADP-009)",
                ),
                requirement_id=ADP009_REQUIREMENT_ID,
            )
        if prior_status is QualificationStatus.UNPROBED:
            audit.append("adp009_refuse_unprobed_no_fingerprint")
            return InvokeGateOutcome(
                allowed=False,
                audit=tuple(audit),
                notes=(
                    "no model fingerprint in request and qualification UNPROBED; "
                    "fail closed (ADP-009)",
                ),
                requirement_id=ADP009_REQUIREMENT_ID,
            )
        audit.append("adp009_allow_no_fingerprint_valid")
        return InvokeGateOutcome(allowed=True, audit=tuple(audit))

    probe_result = probe.probe(fingerprint)
    audit.extend(probe_result.audit)

    if probe_result.material_change:
        request_branch = extract_treatment_branch_id(request)
        prior = (session_treatment_branch_id or "").strip()
        if request_branch and request_branch != prior:
            audit.append("adp009_allow_new_treatment_branch")
            notes.extend(probe_result.notes)
            notes.append(f"new treatment branch {request_branch!r} after material drift")
            return InvokeGateOutcome(
                allowed=True,
                audit=tuple(audit),
                notes=tuple(notes),
                probe_result=probe_result,
                requirement_id=ADP009_REQUIREMENT_ID,
            )
        audit.append("adp009_refuse_alias_drift_without_new_branch")
        notes.extend(probe_result.notes)
        notes.append("alias/default drift requires new treatment_branch_id (ADP-009)")
        return InvokeGateOutcome(
            allowed=False,
            audit=tuple(audit),
            notes=tuple(notes),
            probe_result=probe_result,
            requirement_id=ADP009_REQUIREMENT_ID,
        )

    if prior_status is QualificationStatus.INVALIDATED:
        audit.append("adp009_refuse_invalidated")
        return InvokeGateOutcome(
            allowed=False,
            audit=tuple(audit),
            notes=probe_result.notes
            + ("qualification INVALIDATED; refusing invoke (ADP-009)",),
            probe_result=probe_result,
            requirement_id=ADP009_REQUIREMENT_ID,
        )

    if probe.qualification_status is QualificationStatus.UNPROBED:
        audit.append("adp009_refuse_unprobed")
        return InvokeGateOutcome(
            allowed=False,
            audit=tuple(audit),
            notes=("qualification UNPROBED; fail closed (ADP-009)",),
            probe_result=probe_result,
            requirement_id=ADP009_REQUIREMENT_ID,
        )

    audit.append("adp009_allow_qualification_valid")
    return InvokeGateOutcome(
        allowed=True,
        audit=tuple(audit),
        notes=tuple(notes),
        probe_result=probe_result,
        requirement_id=ADP009_REQUIREMENT_ID,
    )


def run_adp010_invoke_gate(
    tool_auth: ToolProtocolAuthStub,
    request: Mapping[str, Any],
) -> InvokeGateOutcome:
    """ADP-010: authorize every tool in request; deny unknown; platform stricter wins."""
    tool_names = extract_tool_names(request)
    audit: list[str] = ["adp010_invoke_gate"]
    decisions: list[ToolAuthDecision] = []

    if not tool_names:
        audit.append("adp010_allow_no_tools")
        return InvokeGateOutcome(
            allowed=True,
            audit=tuple(audit),
            tool_decisions=(),
            requirement_id=ADP010_REQUIREMENT_ID,
        )

    for name in tool_names:
        decision = tool_auth.authorize(name)
        decisions.append(decision)
        audit.append(decision.audit_tag)
        if not decision.allowed:
            audit.append("adp010_refuse_tool_denied")
            return InvokeGateOutcome(
                allowed=False,
                audit=tuple(audit),
                notes=(decision.reason,),
                tool_decisions=tuple(decisions),
                requirement_id=ADP010_REQUIREMENT_ID,
            )

    audit.append("adp010_allow_all_tools")
    return InvokeGateOutcome(
        allowed=True,
        audit=tuple(audit),
        tool_decisions=tuple(decisions),
        requirement_id=ADP010_REQUIREMENT_ID,
    )


@dataclass(frozen=True)
class InvokeGateResult:
    """Aggregate outcome from ADP-009/010 invoke gates."""

    allowed: bool
    audit: tuple[str, ...]
    notes: tuple[str, ...] = ()
    tool_decisions: tuple[ToolAuthDecision, ...] = ()


def apply_invoke_gates(
    *,
    mode: AdapterMode,
    request: Mapping[str, Any],
    alias_probe: AliasDefaultProbeStub | None,
    tool_auth: ToolProtocolAuthStub | None,
    session_treatment_branch_id: str | None,
) -> InvokeGateResult:
    """Run attached gates; always returns auditable gate evidence."""
    combined_audit: list[str] = []
    combined_notes: list[str] = [format_adapter_mode_label(mode)]
    tool_decisions: tuple[ToolAuthDecision, ...] = ()

    if alias_probe is not None:
        outcome = run_adp009_invoke_gate(
            alias_probe,
            request,
            session_treatment_branch_id=session_treatment_branch_id,
        )
        combined_audit.extend(outcome.audit)
        combined_notes.extend(outcome.notes)
        if not outcome.allowed:
            combined_audit.append("invoke_refused_adp009")
            return InvokeGateResult(
                allowed=False,
                audit=tuple(combined_audit),
                notes=tuple(combined_notes),
            )

    if tool_auth is not None:
        outcome = run_adp010_invoke_gate(tool_auth, request)
        combined_audit.extend(outcome.audit)
        combined_notes.extend(outcome.notes)
        tool_decisions = outcome.tool_decisions
        if not outcome.allowed:
            combined_audit.append("invoke_refused_adp010")
            return InvokeGateResult(
                allowed=False,
                audit=tuple(combined_audit),
                notes=tuple(combined_notes),
                tool_decisions=tool_decisions,
            )

    if alias_probe is not None or tool_auth is not None:
        combined_audit.append("invoke_gates_passed")
    return InvokeGateResult(
        allowed=True,
        audit=tuple(combined_audit),
        notes=tuple(combined_notes),
        tool_decisions=tool_decisions,
    )
