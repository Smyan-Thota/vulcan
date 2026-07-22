"""Loader for developmental OTLP mapping notes (EVD-003)."""

from __future__ import annotations

from pathlib import Path

_OTLP_MAPPING_PATH = Path(__file__).with_name("otlp_mapping.md")


def otlp_mapping_path() -> Path:
    """Return the path to the developmental OTLP mapping notes."""
    return _OTLP_MAPPING_PATH


def load_otlp_mapping_notes() -> str:
    """Load OTLP mapping notes; fail closed if missing."""
    path = otlp_mapping_path()
    if not path.is_file():
        raise FileNotFoundError(f"OTLP mapping notes missing: {path}")
    return path.read_text(encoding="utf-8")
