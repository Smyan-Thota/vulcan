"""Wave-0 tick 33: public API hygiene + AST lint locking hot paths to *_production."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from vulcan_continuum import qualification as qualification_pkg
from vulcan_continuum.claims import ClaimStatus
from vulcan_continuum.qualification import (
    finalize_unqualified_emit_production,
    refuse_claim_qualified_transition_production,
    refuse_qualified_flag_production,
    refuse_qualified_in_tree_production,
)
from vulcan_continuum.qualification.readiness import (
    finalize_unqualified_emit,
    refuse_claim_qualified_transition,
    refuse_qualified_flag,
    refuse_qualified_in_tree,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC = _REPO_ROOT / "src" / "vulcan_continuum"

# Test-only bypass APIs must not be the public package surface.
_TEST_ONLY_NAMES = frozenset(
    {
        "finalize_unqualified_emit",
        "refuse_claim_qualified_transition",
        "refuse_qualified_flag",
        "refuse_qualified_in_tree",
    }
)

# Hot paths that seal emits / refuse QUALIFIED must bind only *_production names.
_HOT_PATH_FILES = (
    _SRC / "claims.py",
    _SRC / "claim_governance.py",
    _SRC / "evaluation" / "experiment.py",
    _SRC / "reporting" / "report_card.py",
    _SRC / "formal" / "assurance_case.py",
    _SRC / "formal" / "counterexample_regression.py",
    _SRC / "formal" / "lifecycle_models.py",
    _SRC / "formal" / "limitations.py",
)

_FORBIDDEN_IMPORT_ALIASES = _TEST_ONLY_NAMES
_ALLOWED_PRODUCTION = frozenset(
    {
        "finalize_unqualified_emit_production",
        "refuse_claim_qualified_transition_production",
        "refuse_qualified_flag_production",
        "refuse_qualified_in_tree_production",
    }
)


def _imported_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                bound = alias.asname or alias.name
                names.add(bound)
                names.add(alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name)
    return names


def _called_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                names.add(func.id)
            elif isinstance(func, ast.Attribute):
                names.add(func.attr)
    return names


def test_public_package_omits_test_only_apis() -> None:
    public = set(qualification_pkg.__all__)
    leaked = public & _TEST_ONLY_NAMES
    assert not leaked, f"test-only APIs still in qualification.__all__: {sorted(leaked)}"
    for name in _TEST_ONLY_NAMES:
        assert not hasattr(qualification_pkg, name), (
            f"{name} must not be re-exported from vulcan_continuum.qualification; "
            "import from .readiness in tests only"
        )


def test_hot_paths_import_only_production_refuse_finalize() -> None:
    violations: list[str] = []
    for path in _HOT_PATH_FILES:
        assert path.is_file(), f"missing hot-path file: {path}"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported = _imported_names(tree)
        called = _called_names(tree)
        bad_imports = imported & _FORBIDDEN_IMPORT_ALIASES
        if bad_imports:
            violations.append(f"{path.relative_to(_REPO_ROOT)}: imports {sorted(bad_imports)}")
        # If any refuse/finalize symbol is used, it must be a production twin.
        used = (imported | called) & (_FORBIDDEN_IMPORT_ALIASES | _ALLOWED_PRODUCTION)
        non_production = used & _FORBIDDEN_IMPORT_ALIASES
        if non_production:
            violations.append(
                f"{path.relative_to(_REPO_ROOT)}: uses non-production {sorted(non_production)}"
            )
        production_used = used & _ALLOWED_PRODUCTION
        if not production_used and path.name in {
            "claims.py",
            "claim_governance.py",
            "experiment.py",
            "report_card.py",
        }:
            violations.append(
                f"{path.relative_to(_REPO_ROOT)}: expected at least one *_production call"
            )
    assert not violations, "hot-path production-import lint failed:\n" + "\n".join(violations)


def test_production_wrappers_typeerror_on_blockers_kwarg() -> None:
    with pytest.raises(TypeError):
        refuse_qualified_flag_production({"qualified": False}, blockers=())  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        finalize_unqualified_emit_production({"qualified": False}, blockers=())  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        refuse_claim_qualified_transition_production(
            claim_id="CLM-T33",
            version="1.0.0",
            new_status=ClaimStatus.QUALIFIED,
            blockers=(),  # type: ignore[call-arg]
        )
    with pytest.raises(TypeError):
        refuse_qualified_in_tree_production({"a": 1}, blockers=())  # type: ignore[call-arg]


def test_test_only_apis_still_reachable_via_readiness() -> None:
    # Smoke: readiness module remains the explicit test entrypoint.
    assert callable(refuse_qualified_flag)
    assert callable(finalize_unqualified_emit)
    assert callable(refuse_claim_qualified_transition)
    assert callable(refuse_qualified_in_tree)
