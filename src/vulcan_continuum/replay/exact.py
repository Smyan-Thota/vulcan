"""Exact replay: deterministic re-emission from captured artifacts only (RPL-001/002/009)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from vulcan_continuum.evidence.bundle import BundleManifest, BundleVerificationError
from vulcan_continuum.evidence.log import EvidenceLog, EvidenceLogError
from vulcan_continuum.evidence.sandbox_effects import SANDBOX_SIDE_EFFECT_EVENT
from vulcan_continuum.replay.equivalence import (
    EquivalenceDeclaration,
    EquivalenceDimension,
    EquivalenceError,
    refuse_global_equivalence_claim,
    require_per_dimension_equivalence,
)
from vulcan_continuum.replay.errors import EvidenceInvalid, ForbiddenProviderCallError, ReplayError
from vulcan_continuum.replay.mode import ReplayMode
from vulcan_continuum.replay.side_effects import (
    ReplaySideEffectPlan,
    require_replay_side_effects_safe,
)

CAPTURED_RESPONSE_EVENT_TYPE = "provider.response.captured"

_DECLARED_SIDE_EFFECT_EVENT_TYPES: frozenset[str] = frozenset(
    {
        SANDBOX_SIDE_EFFECT_EVENT,
        "sandbox.side_effect.observed",
        "external.side_effect.declared",
        "replay.side_effect.declared",
    }
)


@dataclass(frozen=True)
class CapturedProviderResponse:
    """One recorded provider boundary response from sealed evidence."""

    sequence_no: int
    provider: str
    model: str
    response: dict[str, Any]
    content_digest: str


@dataclass
class ExactReplayResult:
    """Outcome of an exact replay run; mode is always ``exact`` (RPL-001)."""

    mode: str = ReplayMode.EXACT.value
    trial_id: str = ""
    run_id: str = ""
    re_emitted: list[dict[str, Any]] = field(default_factory=list)
    captured_count: int = 0
    notes: tuple[str, ...] = field(default_factory=tuple)
    side_effect_audit: dict[str, Any] | None = None
    equivalence_audit: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.mode != ReplayMode.EXACT.value:
            raise ReplayError(f"exact replay result must have mode='exact', got {self.mode!r}")


class ExactReplayEngine:
    """Re-emit captured provider responses without new external calls (RPL-001)."""

    mode: ReplayMode = ReplayMode.EXACT

    def replay(
        self,
        bundle_or_log: Path | str | EvidenceLog | tuple[BundleManifest, EvidenceLog],
        *,
        provider_callback: Callable[..., Any] | None = None,
        side_effect_plan: ReplaySideEffectPlan | None = None,
        equivalence_declaration: EquivalenceDeclaration | None = None,
        global_equivalence_claim: Mapping[str, Any] | bool | None = None,
        required_effect_ids: Sequence[str] = (),
        required_equivalence_dimensions: Sequence[EquivalenceDimension] = (),
    ) -> ExactReplayResult:
        """Replay from a sealed bundle directory, manifest+log pair, or evidence log."""
        if provider_callback is not None:
            raise ReplayError(
                "exact replay does not accept provider_callback; "
                "use forbidden_provider_callback hook instead (RPL-001)"
            )
        if global_equivalence_claim is not None:
            refuse_global_equivalence_claim(global_equivalence_claim)

        manifest, log = self._resolve_inputs(bundle_or_log)
        self._assert_evidence_complete(manifest, log)

        declared_effect_ids = _declared_effect_ids_from_log(log)
        effect_ids = list(required_effect_ids)
        for eid in declared_effect_ids:
            if eid not in effect_ids:
                effect_ids.append(eid)

        side_effect_audit: dict[str, Any] | None = None
        if side_effect_plan is not None or effect_ids:
            # Default-require plan when side effects are declared in evidence.
            side_effect_audit = require_replay_side_effects_safe(
                side_effect_plan,
                required_effect_ids=effect_ids,
            )

        equivalence_audit: dict[str, Any] | None = None
        dims = list(required_equivalence_dimensions)
        # When side effects are declared, require per-dimension equivalence
        # (fail closed — no silent global equivalence assumption).
        if declared_effect_ids and equivalence_declaration is None and not dims:
            raise EquivalenceError(
                "RPL-007 requires per-dimension equivalence declaration when "
                "external side effects are declared for exact replay",
                reason="missing_equivalence_for_declared_effects",
            )
        if equivalence_declaration is not None or dims:
            equivalence_audit = require_per_dimension_equivalence(
                equivalence_declaration,
                required_dimensions=dims,
            )

        captured = _extract_captured_responses(log)
        if not captured:
            raise ReplayError(
                "exact replay requires captured provider responses in evidence (RPL-002)"
            )

        trial_id = manifest.trial_id if manifest is not None else _trial_id_from_log(log)
        run_id = manifest.run_id if manifest is not None else _run_id_from_log(log)
        re_emitted = [
            {
                "sequence_no": item.sequence_no,
                "provider": item.provider,
                "model": item.model,
                "response": dict(item.response),
                "source_digest": item.content_digest,
            }
            for item in captured
        ]
        notes: list[str] = ["re-emitted from captured artifacts only; no provider calls"]
        if side_effect_audit is not None:
            notes.append("RPL-006 side-effect plan validated")
        if equivalence_audit is not None:
            notes.append("RPL-007 per-dimension equivalence validated")

        return ExactReplayResult(
            trial_id=trial_id,
            run_id=run_id,
            re_emitted=re_emitted,
            captured_count=len(captured),
            notes=tuple(notes),
            side_effect_audit=side_effect_audit,
            equivalence_audit=equivalence_audit,
        )

    @property
    def forbidden_provider_callback(self) -> Callable[..., Any]:
        """Hook that MUST be used for provider calls during exact replay; always raises."""

        def _forbidden(*_args: Any, **_kwargs: Any) -> Any:
            raise ForbiddenProviderCallError(
                "exact replay forbids new model/provider calls (RPL-001)"
            )

        return _forbidden

    def _resolve_inputs(
        self,
        bundle_or_log: Path | str | EvidenceLog | tuple[BundleManifest, EvidenceLog],
    ) -> tuple[BundleManifest | None, EvidenceLog]:
        if isinstance(bundle_or_log, tuple):
            manifest, log = bundle_or_log
            return manifest, log
        if isinstance(bundle_or_log, EvidenceLog):
            return None, bundle_or_log
        path = Path(bundle_or_log)
        if path.is_dir() and (path / "manifest.json").is_file():
            manifest = BundleManifest.load(path)
            log_path = path / manifest.evidence_log_relpath
            if not log_path.is_file():
                raise EvidenceInvalid(f"evidence log missing: {log_path}")
            log = EvidenceLog(log_path)
            return manifest, log
        if path.is_file():
            return None, EvidenceLog(path)
        raise EvidenceInvalid(f"replay input not found: {path}")

    def _assert_evidence_complete(
        self,
        manifest: BundleManifest | None,
        log: EvidenceLog,
    ) -> None:
        try:
            log.verify_chain()
        except EvidenceLogError as exc:
            raise EvidenceInvalid(str(exc)) from exc

        record_count = len(log.records)
        if record_count == 0:
            raise EvidenceInvalid(
                "empty evidence log cannot produce exact replay (RPL-009)"
            )

        if manifest is not None:
            if manifest.evidence_record_count != record_count:
                raise EvidenceInvalid(
                    "truncated evidence log: sealed count "
                    f"{manifest.evidence_record_count} != actual {record_count} (RPL-009)"
                )
            tip = log.to_manifest_payload()
            if manifest.evidence_head_hash != tip["head_hash"]:
                raise EvidenceInvalid(
                    "evidence log head_hash mismatch (truncation or tamper) (RPL-009)"
                )
            if manifest.evidence_log_digest != tip["log_digest"]:
                raise EvidenceInvalid(
                    "evidence log digest mismatch (truncation or tamper) (RPL-009)"
                )


def _trial_id_from_log(log: EvidenceLog) -> str:
    if not log.records:
        return ""
    return log.records[0].envelope.trial_id


def _run_id_from_log(log: EvidenceLog) -> str:
    if not log.records:
        return ""
    return log.records[0].envelope.run_id


def _declared_effect_ids_from_log(log: EvidenceLog) -> list[str]:
    """Collect external side-effect ids declared in evidence (RPL-006 hot path)."""
    found: list[str] = []
    seen: set[str] = set()
    for record in log.records:
        envelope = record.envelope
        event_type = str(envelope.event_type)
        payload = envelope.payload if isinstance(envelope.payload, Mapping) else {}
        candidates: list[str] = []
        if event_type in _DECLARED_SIDE_EFFECT_EVENT_TYPES:
            eid = str(payload.get("effect_id", "")).strip()
            if eid:
                candidates.append(eid)
        raw_list = payload.get("declared_side_effects") or payload.get(
            "external_side_effects"
        )
        if isinstance(raw_list, Sequence) and not isinstance(raw_list, (str, bytes)):
            for item in raw_list:
                if isinstance(item, Mapping):
                    eid = str(item.get("effect_id", "")).strip()
                else:
                    eid = str(item).strip()
                if eid:
                    candidates.append(eid)
        for eid in candidates:
            if eid not in seen:
                seen.add(eid)
                found.append(eid)
    return found


def _extract_captured_responses(log: EvidenceLog) -> list[CapturedProviderResponse]:
    captured: list[CapturedProviderResponse] = []
    for record in log.records:
        envelope = record.envelope
        if envelope.event_type != CAPTURED_RESPONSE_EVENT_TYPE:
            continue
        payload = envelope.payload
        provider = str(payload.get("provider", "")).strip()
        model = str(payload.get("model", "")).strip()
        response = payload.get("response")
        if not provider or not model or not isinstance(response, Mapping):
            raise ReplayError(
                "incomplete captured provider response in evidence (RPL-002)"
            )
        sequence_no = int(payload.get("sequence_no", record.record_seq))
        captured.append(
            CapturedProviderResponse(
                sequence_no=sequence_no,
                provider=provider,
                model=model,
                response=dict(response),
                content_digest=envelope.content_digest,
            )
        )
    captured.sort(key=lambda item: item.sequence_no)
    return captured


def load_bundle_for_replay(bundle_dir: Path | str) -> tuple[BundleManifest, EvidenceLog]:
    """Load a sealed bundle for exact replay after manifest/log binding checks."""
    root = Path(bundle_dir)
    manifest = BundleManifest.load(root)
    log_path = root / manifest.evidence_log_relpath
    if not log_path.is_file():
        raise BundleVerificationError(f"evidence log missing: {log_path}")
    return manifest, EvidenceLog(log_path)
