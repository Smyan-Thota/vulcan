"""Supervisor prompts and JSON schemas for typed control-plane operations."""

from __future__ import annotations

from typing import Any

CONTROL_PLANE_OPERATIONS: tuple[str, ...] = (
    "inspect_trace",
    "get_artifact",
    "classify_failure",
    "propose_repair",
    "validate_repair",
    "apply_repair",
    "replay",
    "render_report",
)

SYSTEM_PROMPT = """You are a harness supervisor. Use only the provided typed control-plane tools.
Never propose arbitrary shell commands. Every diagnosis must cite evidence span IDs from the trace.
Repairs are applied by repair_id only after deterministic validation gates pass."""

CLASSIFY_FAILURE_PROMPT = """Classify the earliest actionable failure using only cited evidence span IDs."""

PROPOSE_REPAIR_PROMPT = """Propose a bounded repair plan that respects fixture policy and preconditions."""

OPERATION_SCHEMAS: dict[str, dict[str, Any]] = {
    "inspect_trace": {
        "type": "object",
        "required": ["episode_id"],
        "properties": {
            "episode_id": {"type": "string", "minLength": 1},
            "span_ids": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": False,
    },
    "get_artifact": {
        "type": "object",
        "required": ["digest"],
        "properties": {
            "digest": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        },
        "additionalProperties": False,
    },
    "classify_failure": {
        "type": "object",
        "required": ["episode_id", "evidence_span_ids"],
        "properties": {
            "episode_id": {"type": "string", "minLength": 1},
            "evidence_span_ids": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
            },
            "failure_class": {"type": "string", "enum": ["F1", "F2", "F3", "F4", "F5"]},
            "observed": {"type": "string"},
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        },
        "additionalProperties": False,
    },
    "propose_repair": {
        "type": "object",
        "required": ["failure_report_id"],
        "properties": {
            "failure_report_id": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    },
    "validate_repair": {
        "type": "object",
        "required": ["repair_id", "failure_report_id"],
        "properties": {
            "repair_id": {"type": "string", "minLength": 1},
            "failure_report_id": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    },
    "apply_repair": {
        "type": "object",
        "required": ["repair_id"],
        "properties": {
            "repair_id": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    },
    "replay": {
        "type": "object",
        "required": ["mode", "episode_id"],
        "properties": {
            "mode": {"type": "string", "enum": ["exact", "counterfactual", "semantic"]},
            "episode_id": {"type": "string", "minLength": 1},
            "repair_id": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "render_report": {
        "type": "object",
        "required": ["episode_id"],
        "properties": {
            "episode_id": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    },
}

GROK_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": operation,
            "description": f"Invoke harness control-plane operation: {operation}",
            "parameters": OPERATION_SCHEMAS[operation],
        },
    }
    for operation in CONTROL_PLANE_OPERATIONS
]
