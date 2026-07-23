"""Wave-0 tick 40: every readiness blocker has a refuse-always clear gate."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    CLEAR_GATE_INVENTORY,
    QualificationReadinessError,
    assert_clear_gates_cover_readiness_blockers,
    clear_gate_blocker_ids,
    qualification_blockers,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_QUAL_DIR = _REPO_ROOT / "src" / "vulcan_continuum" / "qualification"


def test_inventory_covers_all_live_blockers() -> None:
    summary = assert_clear_gates_cover_readiness_blockers()
    assert summary["blocker_count"] == 6
    assert summary["clear_gate_count"] == 6
    assert summary["qualified"] is False
    live = {b.blocker_id for b in qualification_blockers()}
    assert live == clear_gate_blocker_ids()


def test_each_clear_gate_refuses_empty_registry() -> None:
    live_before = {b.blocker_id for b in qualification_blockers()}
    assert len(live_before) == 6
    for spec in CLEAR_GATE_INVENTORY:
        registry = spec.registry_factory()
        with pytest.raises(QualificationReadinessError) as exc:
            spec.clear_fn(registry)
        assert "wave0_stub_refuses_clear" in str(exc.value)
        assert any(b.blocker_id == spec.blocker_id for b in exc.value.blockers)
        # Clear must not mutate the live checklist.
        assert {b.blocker_id for b in qualification_blockers()} == live_before


def test_each_clear_fn_ast_always_raises() -> None:
    """Static: clear_*_with_evidence bodies must raise and must not return."""
    for spec in CLEAR_GATE_INVENTORY:
        module_path = _QUAL_DIR / (spec.module.rsplit(".", 1)[-1] + ".py")
        assert module_path.is_file(), module_path
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        fn_name = spec.clear_fn.__name__
        found = False
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == fn_name:
                found = True
                raises = [n for n in ast.walk(node) if isinstance(n, ast.Raise)]
                returns = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
                assert raises, f"{fn_name} must raise"
                assert not returns, f"{fn_name} must not return (wave-0 refuse-always)"
                source = ast.get_source_segment(module_path.read_text(encoding="utf-8"), node) or ""
                assert "wave0_stub_refuses_clear" in source
        assert found, f"{fn_name} not found in {module_path}"
