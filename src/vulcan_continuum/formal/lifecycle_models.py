"""Independent lifecycle formal models (FOR-001, FOR-002)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production

FOR001_REQUIREMENT_ID = "FOR-001"
FOR002_REQUIREMENT_ID = "FOR-002"

# Independent TLA+-style stub next to this module (FOR-001 source artifact).
DEFAULT_LIFECYCLE_MODEL_ARTIFACT = "lifecycle_models.tla"
_PACKAGE_DIR = Path(__file__).resolve().parent


class FormalModelError(ValueError):
    """Raised when formal lifecycle model requirements fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


def resolve_lifecycle_model_artifact(
    source_artifact: str | None = None,
) -> Path:
    """Resolve FOR-001 independent model path; fail closed if missing."""
    name = (source_artifact or DEFAULT_LIFECYCLE_MODEL_ARTIFACT).strip()
    if not name:
        raise FormalModelError(
            "FOR-001 source_artifact is required",
            reason="missing_source_artifact",
            requirement_id=FOR001_REQUIREMENT_ID,
        )
    candidates: list[Path] = []
    given = Path(name)
    if given.is_absolute():
        candidates.append(given)
    else:
        candidates.append(_PACKAGE_DIR / given.name)
        candidates.append(_PACKAGE_DIR / given)
        candidates.append(_PACKAGE_DIR / "artifacts" / given.name)
        # Repo-relative convenience: formal/lifecycle_models.tla
        candidates.append(_PACKAGE_DIR.parent.parent.parent / name)
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise FormalModelError(
        "FOR-001 lifecycle model artifact not found; expected "
        f"{DEFAULT_LIFECYCLE_MODEL_ARTIFACT} under formal/ "
        f"(tried={[str(p) for p in candidates]})",
        reason="missing_model_file",
        requirement_id=FOR001_REQUIREMENT_ID,
    )


class LifecycleInvariantTopic(str, Enum):
    """FOR-002 minimum lifecycle invariant topics."""

    SINGLE_TERMINAL_AUTHORITY = "single_terminal_authority"
    AUTHORIZATION_BEFORE_EFFECT = "authorization_before_effect"
    SEALED_EVIDENCE_IMMUTABILITY = "sealed_evidence_immutability"
    CANCELLATION = "cancellation"
    RETRY_DEDUPLICATION = "retry_deduplication"
    ROLLBACK_TRANSITIONS = "rollback_transitions"


REQUIRED_LIFECYCLE_INVARIANTS: frozenset[str] = frozenset(
    t.value for t in LifecycleInvariantTopic
)


@dataclass(frozen=True)
class LifecycleInvariantSpec:
    """One lifecycle invariant expressed independently of implementation code."""

    invariant_id: str
    topic: LifecycleInvariantTopic
    statement: str
    model_expression: str
    requirement_id: str = FOR001_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.invariant_id.strip() or not self.statement.strip():
            raise FormalModelError(
                "FOR-001 invariant_id and statement are required",
                reason="incomplete_invariant",
                requirement_id=FOR001_REQUIREMENT_ID,
            )
        if not self.model_expression.strip():
            raise FormalModelError(
                "FOR-001 model_expression must be independent of implementation code",
                reason="missing_model_expression",
                requirement_id=FOR001_REQUIREMENT_ID,
            )
        if self.model_expression.startswith("impl:"):
            raise FormalModelError(
                "FOR-001 invariants MUST NOT be derived from implementation code "
                f"(got model_expression={self.model_expression!r})",
                reason="implementation_derived",
                requirement_id=FOR001_REQUIREMENT_ID,
            )


@dataclass
class FormalLifecycleModel:
    """FOR-001/002: lifecycle invariants expressed in a formal model artifact."""

    model_id: str
    model_version: str
    invariants: tuple[LifecycleInvariantSpec, ...] = field(default_factory=tuple)
    source_artifact: str = ""
    requirement_ids: tuple[str, ...] = (FOR001_REQUIREMENT_ID, FOR002_REQUIREMENT_ID)

    def covered_topics(self) -> frozenset[str]:
        return frozenset(inv.topic.value for inv in self.invariants)


_DEFAULT_INVARIANTS: tuple[LifecycleInvariantSpec, ...] = (
    LifecycleInvariantSpec(
        invariant_id="for-single-terminal",
        topic=LifecycleInvariantTopic.SINGLE_TERMINAL_AUTHORITY,
        statement="At most one terminal authority may commit a run outcome",
        model_expression="AG(terminal_committed -> AF(!other_terminal_commit))",
    ),
    LifecycleInvariantSpec(
        invariant_id="for-auth-before-effect",
        topic=LifecycleInvariantTopic.AUTHORIZATION_BEFORE_EFFECT,
        statement="Privileged effects require prior authorization",
        model_expression="AG(effect -> O(authorized))",
    ),
    LifecycleInvariantSpec(
        invariant_id="for-sealed-immutable",
        topic=LifecycleInvariantTopic.SEALED_EVIDENCE_IMMUTABILITY,
        statement="Sealed evidence bundles are append-only and immutable",
        model_expression="AG(sealed -> G(!mutate_sealed))",
    ),
    LifecycleInvariantSpec(
        invariant_id="for-cancellation",
        topic=LifecycleInvariantTopic.CANCELLATION,
        statement="Cancellation transitions runs to a terminal cancelled state",
        model_expression="AG(cancel_requested -> AF(state=cancelled))",
    ),
    LifecycleInvariantSpec(
        invariant_id="for-retry-dedup",
        topic=LifecycleInvariantTopic.RETRY_DEDUPLICATION,
        statement="Retries with the same idempotency key do not duplicate effects",
        model_expression="AG(retry(key) -> !duplicate_effect(key))",
    ),
    LifecycleInvariantSpec(
        invariant_id="for-rollback",
        topic=LifecycleInvariantTopic.ROLLBACK_TRANSITIONS,
        statement="Rollback transitions restore prior safe checkpoint",
        model_expression="AG(rollback -> EF(checkpoint_restored))",
    ),
)


def require_independent_lifecycle_model(
    model: FormalLifecycleModel | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """FOR-001: require lifecycle invariants independent of implementation code."""
    if model is None:
        raise FormalModelError(
            "FOR-001 requires a formal lifecycle model",
            reason="missing_model",
            requirement_id=FOR001_REQUIREMENT_ID,
        )
    parsed = (
        model
        if isinstance(model, FormalLifecycleModel)
        else FormalLifecycleModel(
            model_id=str(model.get("model_id", "")),
            model_version=str(model.get("model_version", "")),
            invariants=tuple(
                LifecycleInvariantSpec(
                    invariant_id=str(inv.get("invariant_id", "")),
                    topic=LifecycleInvariantTopic(str(inv.get("topic", ""))),
                    statement=str(inv.get("statement", "")),
                    model_expression=str(inv.get("model_expression", "")),
                )
                for inv in (model.get("invariants") or ())
            ),
            source_artifact=str(model.get("source_artifact", "")),
        )
    )
    if not parsed.model_id.strip() or not parsed.model_version.strip():
        raise FormalModelError(
            "FOR-001 model_id and model_version are required",
            reason="incomplete_model_metadata",
            requirement_id=FOR001_REQUIREMENT_ID,
        )
    if not parsed.source_artifact.strip():
        raise FormalModelError(
            "FOR-001 source_artifact is required to prove independence from code",
            reason="missing_source_artifact",
            requirement_id=FOR001_REQUIREMENT_ID,
        )
    artifact_path = resolve_lifecycle_model_artifact(parsed.source_artifact)
    if not parsed.invariants:
        raise FormalModelError(
            "FOR-001 requires at least one lifecycle invariant spec",
            reason="empty_invariants",
            requirement_id=FOR001_REQUIREMENT_ID,
        )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": FOR001_REQUIREMENT_ID,
            "model_id": parsed.model_id,
            "model_version": parsed.model_version,
            "invariant_count": len(parsed.invariants),
            "source_artifact": parsed.source_artifact,
            "source_artifact_path": str(artifact_path),
            "qualified": False,
        }
    )


def require_minimum_lifecycle_coverage(
    model: FormalLifecycleModel | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """FOR-002: require minimum lifecycle invariant topic coverage."""
    if model is None:
        raise FormalModelError(
            "FOR-002 requires a formal lifecycle model",
            reason="missing_model",
            requirement_id=FOR002_REQUIREMENT_ID,
        )
    parsed = (
        model
        if isinstance(model, FormalLifecycleModel)
        else FormalLifecycleModel(
            model_id=str(model.get("model_id", "")),
            model_version=str(model.get("model_version", "")),
            invariants=tuple(
                LifecycleInvariantSpec(
                    invariant_id=str(inv.get("invariant_id", "")),
                    topic=LifecycleInvariantTopic(str(inv.get("topic", ""))),
                    statement=str(inv.get("statement", "")),
                    model_expression=str(inv.get("model_expression", "")),
                )
                for inv in (model.get("invariants") or ())
            ),
            source_artifact=str(model.get("source_artifact", "")),
        )
    )
    require_independent_lifecycle_model(parsed)
    covered = parsed.covered_topics()
    missing = sorted(REQUIRED_LIFECYCLE_INVARIANTS - covered)
    if missing:
        raise FormalModelError(
            f"FOR-002 model missing required lifecycle topics: {missing}",
            reason="incomplete_coverage",
            requirement_id=FOR002_REQUIREMENT_ID,
        )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": FOR002_REQUIREMENT_ID,
            "model_id": parsed.model_id,
            "topics_covered": sorted(covered),
            "qualified": False,
        }
    )


def build_default_lifecycle_model(
    *,
    model_id: str = "continuum-lifecycle-v1",
    model_version: str = "1.0.0",
    source_artifact: str | None = None,
) -> FormalLifecycleModel:
    """Construct the default FOR-002 lifecycle model with full topic coverage."""
    artifact = source_artifact or DEFAULT_LIFECYCLE_MODEL_ARTIFACT
    # Resolve eagerly so callers fail closed when the independent artifact is absent.
    resolved = resolve_lifecycle_model_artifact(artifact)
    return FormalLifecycleModel(
        model_id=model_id,
        model_version=model_version,
        invariants=_DEFAULT_INVARIANTS,
        source_artifact=artifact if source_artifact else resolved.name,
    )
