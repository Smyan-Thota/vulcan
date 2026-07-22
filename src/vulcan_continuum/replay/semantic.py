"""Semantic replay stub: nondeterministic, records would-be new provider calls (RPL-003)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.replay.mode import ReplayMode, assert_exact_mode


@dataclass(frozen=True)
class SemanticReplayConditions:
    """Recorded conditions for a would-be semantic replay invocation (RPL-003)."""

    provider: str
    model: str
    prompt: str = ""
    tools: tuple[str, ...] = field(default_factory=tuple)
    environment: dict[str, Any] = field(default_factory=dict)
    sampling: dict[str, Any] = field(default_factory=dict)


class SemanticReplayResult(BaseModel):
    """Nondeterministic semantic replay stub; never labeled exact (RPL-003)."""

    model_config = ConfigDict(frozen=True)

    mode: Literal["semantic"] = ReplayMode.SEMANTIC.value
    nondeterministic: bool = True
    would_make_new_calls: bool = True
    conditions: SemanticReplayConditions | None = None
    notes: tuple[str, ...] = Field(
        default_factory=lambda: (
            "semantic replay is nondeterministic and would make new provider calls",
        )
    )

    def as_exact(self) -> None:
        """Semantic replay cannot be presented as exact (RPL-003)."""
        assert_exact_mode(ReplayMode.SEMANTIC)


class SemanticReplay:
    """Stub semantic replay engine; does not perform live provider calls."""

    mode: ReplayMode = ReplayMode.SEMANTIC
    nondeterministic: bool = True

    def replay(
        self,
        *,
        provider: str,
        model: str,
        prompt: str = "",
        tools: tuple[str, ...] = (),
        environment: dict[str, Any] | None = None,
        sampling: dict[str, Any] | None = None,
    ) -> SemanticReplayResult:
        """Record the conditions under which new provider calls would occur."""
        conditions = SemanticReplayConditions(
            provider=provider,
            model=model,
            prompt=prompt,
            tools=tools,
            environment=dict(environment or {}),
            sampling=dict(sampling or {}),
        )
        return SemanticReplayResult(
            conditions=conditions,
            notes=(
                "semantic replay is nondeterministic and would make new provider calls",
                f"provider={provider!r} model={model!r}",
            ),
        )
