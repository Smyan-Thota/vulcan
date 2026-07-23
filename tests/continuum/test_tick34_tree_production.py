"""Wave-0 tick 34: refuse_qualified_in_tree_production public surface."""

from __future__ import annotations

import pytest

from vulcan_continuum import qualification as qualification_pkg
from vulcan_continuum.qualification import (
    QualificationReadinessError,
    refuse_qualified_in_tree_production,
)
from vulcan_continuum.qualification.readiness import refuse_qualified_in_tree


def test_tree_helper_not_on_public_package() -> None:
    assert "refuse_qualified_in_tree" not in qualification_pkg.__all__
    assert not hasattr(qualification_pkg, "refuse_qualified_in_tree")
    assert "refuse_qualified_in_tree_production" in qualification_pkg.__all__
    assert hasattr(qualification_pkg, "refuse_qualified_in_tree_production")


def test_tree_production_refuses_nested_qualified() -> None:
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_in_tree_production({"outer": {"qualified": True}})
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_in_tree_production([{"qualified": 1}])


def test_tree_production_typeerror_on_blockers_kwarg() -> None:
    with pytest.raises(TypeError):
        refuse_qualified_in_tree_production({"a": 1}, blockers=())  # type: ignore[call-arg]


def test_tree_test_only_empty_bypass_still_works() -> None:
    refuse_qualified_in_tree(
        {"outer": {"qualified": True}},
        blockers=(),
        allow_empty_blockers_for_tests=True,
    )
