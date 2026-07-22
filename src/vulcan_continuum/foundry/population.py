"""Evaluation population classes (EVL-002 start)."""

from __future__ import annotations

from enum import Enum


class PopulationClass(str, Enum):
    """EVL-002: declared evaluation-set population categories."""

    CLEAN_NEGATIVE = "clean_negative"
    KNOWN_FAULT = "known_fault"
    COMPOUND_FAULT = "compound_fault"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"


EVALUATION_POPULATION_CLASSES: frozenset[PopulationClass] = frozenset(PopulationClass)
