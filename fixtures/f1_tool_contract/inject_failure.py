"""Deterministic F1 injection: malformed args or unknown tool."""

from __future__ import annotations


def get_injection(seed: int) -> dict[str, object]:
    if seed % 2 == 0:
        return {
            "tool_name": "delete_file",
            "args": {"path": "hello.txt"},
            "variant": "unknown_tool",
        }
    return {
        "tool_name": "read_file",
        "args": {},
        "variant": "missing_path",
    }
