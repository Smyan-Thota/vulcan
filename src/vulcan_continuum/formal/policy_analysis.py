"""Policy formal analysis stub (FOR-004)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

FOR004_REQUIREMENT_ID = "FOR-004"

POLICY_ANALYSIS_CHECKS: frozenset[str] = frozenset(
    {
        "unreachable_rules",
        "conflicting_decisions",
        "unintended_privilege_expansion",
        "missing_scope_constraints",
    }
)


class PolicyAnalysisError(ValueError):
    """Raised when policy analysis cannot complete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = FOR004_REQUIREMENT_ID


class PolicyFindingSeverity(str, Enum):
    """Severity of a policy analysis finding."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"


@dataclass(frozen=True)
class PolicyRule:
    """One policy rule subject to formal analysis."""

    rule_id: str
    action: str
    scope: str
    condition: str
    reachable: bool = True


@dataclass
class PolicyAnalysisReport:
    """FOR-004: formal policy analysis results."""

    policy_version: str
    rules: tuple[PolicyRule, ...] = field(default_factory=tuple)
    findings: list[dict[str, Any]] = field(default_factory=list)
    checks_run: list[str] = field(default_factory=list)
    requirement_id: str = FOR004_REQUIREMENT_ID


def _detect_unreachable_rules(rules: Sequence[PolicyRule]) -> list[dict[str, Any]]:
    return [
        {
            "check": "unreachable_rules",
            "rule_id": r.rule_id,
            "severity": PolicyFindingSeverity.HIGH.value,
        }
        for r in rules
        if not r.reachable
    ]


def _detect_conflicting_decisions(rules: Sequence[PolicyRule]) -> list[dict[str, Any]]:
    by_scope: dict[str, list[PolicyRule]] = {}
    for rule in rules:
        by_scope.setdefault(rule.scope, []).append(rule)
    findings: list[dict[str, Any]] = []
    for scope, scoped in by_scope.items():
        actions = {r.action for r in scoped}
        if "allow" in actions and "deny" in actions:
            findings.append(
                {
                    "check": "conflicting_decisions",
                    "scope": scope,
                    "actions": sorted(actions),
                    "severity": PolicyFindingSeverity.CRITICAL.value,
                }
            )
    return findings


def _detect_privilege_expansion(rules: Sequence[PolicyRule]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for rule in rules:
        if rule.action == "allow" and rule.scope.strip() in ("*", "global", ""):
            findings.append(
                {
                    "check": "unintended_privilege_expansion",
                    "rule_id": rule.rule_id,
                    "scope": rule.scope,
                    "severity": PolicyFindingSeverity.CRITICAL.value,
                }
            )
    return findings


def _detect_missing_scope_constraints(
    rules: Sequence[PolicyRule],
) -> list[dict[str, Any]]:
    return [
        {
            "check": "missing_scope_constraints",
            "rule_id": r.rule_id,
            "severity": PolicyFindingSeverity.HIGH.value,
        }
        for r in rules
        if not r.scope.strip()
    ]


def require_policy_analysis(
    *,
    policy_version: str,
    rules: Sequence[PolicyRule | Mapping[str, Any]] | None = None,
    fail_on_findings: bool = True,
) -> PolicyAnalysisReport:
    """FOR-004: detect unreachable/conflicting/expanding/unscoped policy rules."""
    if not policy_version.strip():
        raise PolicyAnalysisError(
            "FOR-004 policy_version is required",
            reason="missing_version",
        )
    if rules is None:
        raise PolicyAnalysisError(
            "FOR-004 requires policy rules to analyze",
            reason="missing_rules",
        )
    parsed_rules: list[PolicyRule] = []
    for rule in rules:
        if isinstance(rule, PolicyRule):
            parsed_rules.append(rule)
        else:
            parsed_rules.append(
                PolicyRule(
                    rule_id=str(rule.get("rule_id", "")),
                    action=str(rule.get("action", "")),
                    scope=str(rule.get("scope", "")),
                    condition=str(rule.get("condition", "")),
                    reachable=bool(rule.get("reachable", True)),
                )
            )
    if not parsed_rules:
        raise PolicyAnalysisError(
            "FOR-004 requires at least one policy rule",
            reason="empty_rules",
        )

    report = PolicyAnalysisReport(
        policy_version=policy_version.strip(),
        rules=tuple(parsed_rules),
    )
    analyzers: tuple[tuple[str, Any], ...] = (
        ("unreachable_rules", _detect_unreachable_rules),
        ("conflicting_decisions", _detect_conflicting_decisions),
        ("unintended_privilege_expansion", _detect_privilege_expansion),
        ("missing_scope_constraints", _detect_missing_scope_constraints),
    )
    for check_name, analyzer in analyzers:
        report.checks_run.append(check_name)
        report.findings.extend(analyzer(parsed_rules))

    missing_checks = sorted(POLICY_ANALYSIS_CHECKS - set(report.checks_run))
    if missing_checks:
        raise PolicyAnalysisError(
            f"FOR-004 missing analysis checks: {missing_checks}",
            reason="incomplete_analysis",
        )

    if fail_on_findings and report.findings:
        raise PolicyAnalysisError(
            f"FOR-004 policy analysis findings: {report.findings!r}",
            reason="policy_findings",
        )

    return report
