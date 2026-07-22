"""Independence / COI policy loader (CLM-007)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_DEFAULT_POLICY_PATH = Path(__file__).with_name("independence.md")

REQUIRED_SECTIONS = (
    "Purpose",
    "Rule",
    "Required roles",
    "Conflict-of-interest disclosures",
    "Non-goals (Wave 0)",
    "Acceptance pointer",
)


class IndependencePolicyError(ValueError):
    """Raised when the independence policy document is missing required structure."""


@dataclass(frozen=True)
class IndependencePolicy:
    """Parsed independence / COI policy summary (CLM-007)."""

    version: str
    requirement_id: str
    rule_summary: str
    sections: tuple[str, ...]
    source_path: Path

    def summary(self) -> dict[str, object]:
        return {
            "version": self.version,
            "requirement_id": self.requirement_id,
            "rule_summary": self.rule_summary,
            "sections": list(self.sections),
            "source_path": str(self.source_path),
        }


def _heading_titles(text: str) -> list[str]:
    titles: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            titles.append(line[3:].strip())
    return titles


def load_independence_policy(path: Path | str | None = None) -> IndependencePolicy:
    """Load independence policy markdown and require CLM-007 sections."""
    source = Path(path) if path is not None else _DEFAULT_POLICY_PATH
    if not source.is_file():
        raise IndependencePolicyError(f"independence policy not found: {source}")

    text = source.read_text(encoding="utf-8")
    headings = _heading_titles(text)
    missing = [section for section in REQUIRED_SECTIONS if section not in headings]
    if missing:
        raise IndependencePolicyError(
            "independence policy missing required sections: " + ", ".join(missing)
        )

    version = "0.1.0"
    requirement_id = "CLM-007"
    for line in text.splitlines():
        if line.startswith("Version:"):
            version = line.split(":", 1)[1].strip().split()[0]
        if line.startswith("Requirement:"):
            requirement_id = line.split(":", 1)[1].strip().split()[0]

    rule_match = re.search(
        r"Evaluation ownership MUST be independent of the sole implementation owner"
        r" for release-level claims\.",
        text,
    )
    if not rule_match:
        raise IndependencePolicyError(
            "independence policy Rule section must state CLM-007 evaluation ownership text"
        )

    return IndependencePolicy(
        version=version,
        requirement_id=requirement_id,
        rule_summary=rule_match.group(0),
        sections=tuple(headings),
        source_path=source,
    )
