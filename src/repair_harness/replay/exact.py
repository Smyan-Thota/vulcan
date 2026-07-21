"""Exact replay by substituting recorded deterministic responses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from repair_harness.schema import ReplayFidelity


@dataclass(frozen=True)
class RecordedResponse:
    stage: str
    sequence_no: int
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass
class ExactReplayResult:
    fidelity: ReplayFidelity = ReplayFidelity.EXACT
    stage: str = ""
    responses: list[dict[str, Any]] = field(default_factory=list)
    matched: int = 0
    substituted: int = 0


def replay_exact(
    recorded: list[RecordedResponse],
    *,
    stage: str,
    tool_calls: list[tuple[str, dict[str, Any]]] | None = None,
) -> ExactReplayResult:
    """Substitute recorded deterministic tool responses for *stage*."""
    stage_records = [r for r in recorded if r.stage == stage]
    stage_records.sort(key=lambda r: r.sequence_no)

    result = ExactReplayResult(stage=stage, fidelity=ReplayFidelity.EXACT)
    if tool_calls is None:
        result.responses = [r.result for r in stage_records]
        result.matched = len(stage_records)
        result.substituted = len(stage_records)
        return result

    call_index = 0
    for record in stage_records:
        if call_index < len(tool_calls):
            tool_name, arguments = tool_calls[call_index]
            if tool_name == record.tool_name and arguments == record.arguments:
                result.responses.append(record.result)
                result.matched += 1
                result.substituted += 1
            else:
                result.responses.append(record.result)
                result.substituted += 1
            call_index += 1
        else:
            result.responses.append(record.result)
            result.substituted += 1

    return result


def load_recorded_responses(data: list[dict[str, Any]]) -> list[RecordedResponse]:
    return [
        RecordedResponse(
            stage=item["stage"],
            sequence_no=int(item["sequence_no"]),
            tool_name=item["tool_name"],
            arguments=dict(item.get("arguments", {})),
            result=dict(item.get("result", {})),
        )
        for item in data
    ]
