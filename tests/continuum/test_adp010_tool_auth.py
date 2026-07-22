"""ADP-010 tool-protocol authorization stubs."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    ToolAuthDecisionKind,
    ToolAuthError,
    ToolProtocolAuthStub,
)


def test_deny_by_default_unknown_tool_with_audit() -> None:
    gate = ToolProtocolAuthStub.from_lists(protocol_allow=["read_file"])
    decision = gate.authorize("shell_exec")
    assert decision.decision is ToolAuthDecisionKind.DENY
    assert decision.protocol_allowed is False
    assert decision.audit_tag == "adp010_deny_unknown_tool"
    assert len(gate.audit_log()) == 1
    assert gate.audit_log()[0]["decision"] == "deny"


def test_platform_stricter_than_protocol_allow_list() -> None:
    gate = ToolProtocolAuthStub.from_lists(
        protocol_allow=["read_file", "write_file", "network"],
        platform_deny=["network", "write_file"],
    )
    allowed = gate.authorize("read_file")
    assert allowed.allowed is True
    assert allowed.audit_tag == "adp010_allow"

    denied = gate.authorize("network")
    assert denied.decision is ToolAuthDecisionKind.DENY
    assert denied.protocol_allowed is True
    assert denied.platform_allowed is False
    assert denied.audit_tag == "adp010_deny_platform_stricter"


def test_require_allowed_raises_on_deny_no_silent_allow() -> None:
    gate = ToolProtocolAuthStub.from_lists(protocol_allow=[])
    with pytest.raises(ToolAuthError, match="deny by default"):
        gate.require_allowed("anything")
    # Empty name also denied with evidence.
    d = gate.authorize("")
    assert d.decision is ToolAuthDecisionKind.DENY
    assert d.audit_tag == "adp010_deny_empty_tool"


def test_policy_dict_records_allow_and_deny_evidence() -> None:
    gate = ToolProtocolAuthStub.from_lists(
        protocol_allow=["a"],
        platform_deny=["a"],
    )
    gate.authorize("a")
    gate.authorize("b")
    policy = gate.to_policy_dict()
    assert policy["requirement_id"] == "ADP-010"
    assert policy["deny_by_default"] is True
    assert len(policy["decisions"]) == 2
    assert {d["decision"] for d in policy["decisions"]} == {"deny"}
