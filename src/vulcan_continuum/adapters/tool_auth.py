"""Tool-protocol authorization stubs (ADP-010).

Deny-by-default tool invocation gate. Platform policy may be stricter than the
protocol allow-list. Every allow/deny is audited; unknown tools are never
silently allowed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable

ADP010_REQUIREMENT_ID = "ADP-010"


class ToolAuthDecisionKind(str, Enum):
    ALLOW = "allow"
    DENY = "deny"


class ToolAuthError(ValueError):
    """Raised when a denied tool invocation is enforced (fail closed)."""


@dataclass(frozen=True)
class ToolAuthDecision:
    """Auditable allow/deny decision for one tool invocation (ADP-010)."""

    tool_name: str
    decision: ToolAuthDecisionKind
    reason: str
    protocol_allowed: bool
    platform_allowed: bool
    audit_tag: str
    requirement_id: str = ADP010_REQUIREMENT_ID

    @property
    def allowed(self) -> bool:
        return self.decision is ToolAuthDecisionKind.ALLOW

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "tool_name": self.tool_name,
            "decision": self.decision.value,
            "reason": self.reason,
            "protocol_allowed": self.protocol_allowed,
            "platform_allowed": self.platform_allowed,
            "audit_tag": self.audit_tag,
        }


@dataclass
class ToolProtocolAuthStub:
    """Deny-by-default tool gate; platform may be stricter than protocol (ADP-010).

    Authorization requires BOTH:
    - tool present on the protocol allow-list
    - tool NOT present on the platform deny-list (stricter local policy)

    Unknown tools are denied with explicit audit evidence — never silent allow.
    """

    protocol_allow_list: frozenset[str] = field(default_factory=frozenset)
    platform_deny_list: frozenset[str] = field(default_factory=frozenset)
    decisions: list[ToolAuthDecision] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.protocol_allow_list = frozenset(
            n.strip() for n in self.protocol_allow_list if str(n).strip()
        )
        self.platform_deny_list = frozenset(
            n.strip() for n in self.platform_deny_list if str(n).strip()
        )

    @classmethod
    def from_lists(
        cls,
        *,
        protocol_allow: Iterable[str] = (),
        platform_deny: Iterable[str] = (),
    ) -> ToolProtocolAuthStub:
        return cls(
            protocol_allow_list=frozenset(protocol_allow),
            platform_deny_list=frozenset(platform_deny),
        )

    def authorize(self, tool_name: str) -> ToolAuthDecision:
        """Evaluate tool invocation; deny by default with auditable evidence."""
        name = tool_name.strip() if isinstance(tool_name, str) else ""
        if not name:
            decision = ToolAuthDecision(
                tool_name=tool_name if isinstance(tool_name, str) else "",
                decision=ToolAuthDecisionKind.DENY,
                reason="empty tool name; deny by default (ADP-010)",
                protocol_allowed=False,
                platform_allowed=False,
                audit_tag="adp010_deny_empty_tool",
            )
            self.decisions.append(decision)
            return decision

        protocol_allowed = name in self.protocol_allow_list
        platform_denied = name in self.platform_deny_list
        platform_allowed = not platform_denied

        if not protocol_allowed:
            decision = ToolAuthDecision(
                tool_name=name,
                decision=ToolAuthDecisionKind.DENY,
                reason=(
                    f"tool {name!r} not on protocol allow-list; "
                    "deny by default (ADP-010)"
                ),
                protocol_allowed=False,
                platform_allowed=platform_allowed,
                audit_tag=(
                    "adp010_deny_unknown_tool"
                    if name not in self.platform_deny_list
                    else "adp010_deny_not_on_protocol_allow_list"
                ),
            )
            self.decisions.append(decision)
            return decision

        if platform_denied:
            # Platform policy stricter than protocol allow-list.
            decision = ToolAuthDecision(
                tool_name=name,
                decision=ToolAuthDecisionKind.DENY,
                reason=(
                    f"tool {name!r} allowed by protocol but denied by stricter "
                    "platform policy (ADP-010)"
                ),
                protocol_allowed=True,
                platform_allowed=False,
                audit_tag="adp010_deny_platform_stricter",
            )
            self.decisions.append(decision)
            return decision

        decision = ToolAuthDecision(
            tool_name=name,
            decision=ToolAuthDecisionKind.ALLOW,
            reason=f"tool {name!r} allowed by protocol and platform (ADP-010)",
            protocol_allowed=True,
            platform_allowed=True,
            audit_tag="adp010_allow",
        )
        self.decisions.append(decision)
        return decision

    def require_allowed(self, tool_name: str) -> ToolAuthDecision:
        """Authorize and raise if denied (enforce gate)."""
        decision = self.authorize(tool_name)
        if not decision.allowed:
            raise ToolAuthError(decision.reason)
        return decision

    def audit_log(self) -> tuple[dict[str, Any], ...]:
        """Evidence of every allow/deny — no silent unknown allows."""
        return tuple(d.to_dict() for d in self.decisions)

    def to_policy_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": ADP010_REQUIREMENT_ID,
            "protocol_allow_list": sorted(self.protocol_allow_list),
            "platform_deny_list": sorted(self.platform_deny_list),
            "deny_by_default": True,
            "decisions": list(self.audit_log()),
        }


def adp010_semantics_rule() -> str:
    """Normative ADP-010 summary for documentation and report surfaces."""
    return (
        "Tool-protocol authorization MUST follow the protocol's current security "
        "requirements and the platform's stricter local policy; unknown tools "
        "MUST be denied with audit evidence."
    )
