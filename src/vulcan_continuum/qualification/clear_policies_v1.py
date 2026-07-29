"""Real clear policies for the six classic readiness blockers (P18.1, v1).

These policies are INERT until a human-gated activation packet flips
``CLEAR_GATE_INVENTORY`` to bind them AND flips ``ACTIVATED`` to ``True``.
Until then the wave-0 refuse-always stubs remain bound and clearing is
impossible. Nothing in this module is wired into the live clear-gate
inventory; it only provides the implemented, tested policy bodies a future
human-gated packet may choose to activate.

"Clearing" here means: this one blocker's evidence package is complete and
digest-verified. It NEVER means "the system is qualified". ``qualified`` is
not a concept these policies produce; they return the readiness checklist
with the one blocker dropped, leaving the other five in place.

Each policy verifies evidence directly from the package on disk. The optional
``registry`` parameter is accepted for signature parity with the wave-0 clear
APIs but is never consulted to clear a blocker — registry recordings are
observability, never clearance. A future activation packet that wires these
into ``CLEAR_GATE_INVENTORY`` may pass the matching registry; these policies
ignore it.

Context: src/vulcan_continuum/qualification/clear_policies_v1.py — v1 clear policies (inert).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from vulcan_continuum.ccr.ed25519_signing import Ed25519TrustStore
from vulcan_continuum.evidence.signing import BundleSignature, SignatureAlgorithm
from vulcan_continuum.qualification.completeness_gate import (
    completeness_verdict,
    scan_evidence_packages,
)
from vulcan_continuum.qualification.oracle_clear import (
    STUB_ORACLE_BLOCKER_ID,
    verify_oracle_evidence_package,
)
from vulcan_continuum.qualification.readiness import (
    QualificationBlocker,
    QualificationReadinessError,
    qualification_blockers,
)

ACTIVATED = False
POLICY_VERSION = "v1"

_SCHEMA = "vulcan.qualification_evidence.v1"
_DEFAULT_EVIDENCE_ROOT = "artifacts/qualification-evidence"

# Keys read from ``evidence`` by ``clear_independent_reproduction_with_evidence``
# in reproduction_clear.py (excluding ``package_root``).
_REPRODUCTION_CLEAR_API_KEYS = (
    "sealed_challenge_attested",
    "independent_lab_digest",
    "access_policy_digest",
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(payload: Mapping[str, Any]) -> str:
    """Mirror ``scripts.package_chaos_acceptance.canonical_json`` exactly."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _acceptance_message_digest(obj_without_sig: Mapping[str, Any]) -> str:
    """SHA-256 hex of the canonical JSON of the acceptance object excluding
    ``signature_hex`` — the digest the operator signed (mirrors
    ``scripts.package_chaos_acceptance.acceptance_message_digest``)."""
    return _sha256_bytes(_canonical_json(dict(obj_without_sig)).encode("utf-8"))


def _is_64_hex(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _verify_package_shape(
    package_root: Path | str,
    *,
    blocker_id: str,
) -> dict[str, Any]:
    """Verify the common evidence-package shape for one blocker.

    Returns ``{"manifest": <dict>, "actual_digests": {rel: digest},
    "clear_api_evidence": <dict>}`` on success. Raises
    ``QualificationReadinessError`` listing EVERY detected problem on any
    failure (manifest missing/corrupt, schema, blocker_id, qualified_claim,
    per-file digest walk, absolute/.. paths).
    """
    root = Path(package_root)
    problems: list[str] = []
    manifest_path = root / "MANIFEST.json"
    manifest: Any = None
    if not manifest_path.is_file():
        problems.append("manifest_missing")
    else:
        try:
            raw = manifest_path.read_text(encoding="utf-8")
            manifest = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            problems.append("manifest_corrupt")
            manifest = None
        else:
            if not isinstance(manifest, dict):
                problems.append("manifest_not_object")
                manifest = None

    if isinstance(manifest, dict):
        if manifest.get("schema") != _SCHEMA:
            problems.append("manifest_schema_unsupported")
        if manifest.get("blocker_id") != blocker_id:
            problems.append("manifest_blocker_mismatch")
        if manifest.get("qualified_claim") is not False:
            problems.append("manifest_claim_inflation")

    actual_digests: dict[str, str] = {}
    if isinstance(manifest, dict):
        listed = manifest.get("files")
        if not isinstance(listed, list) or not listed:
            problems.append("files_missing")
        else:
            seen: set[str] = set()
            root_resolved = root.resolve()
            for item in listed:
                if not isinstance(item, dict):
                    problems.append("file_entry_not_object")
                    continue
                rel = item.get("path")
                expected = item.get("sha256")
                if not isinstance(rel, str) or not rel.strip():
                    problems.append("file_path_missing")
                    continue
                if not isinstance(expected, str):
                    problems.append(f"file_digest_missing:{rel}")
                    continue
                expected = expected.strip().lower()
                parts = Path(rel).parts
                if rel.startswith("/") or ".." in parts:
                    problems.append(f"file_path_invalid:{rel}")
                    continue
                if rel in seen:
                    problems.append(f"file_duplicate:{rel}")
                    continue
                seen.add(rel)
                file_path = root / rel
                if not file_path.is_file():
                    problems.append(f"file_missing:{rel}")
                    continue
                resolved = file_path.resolve()
                if not resolved.is_relative_to(root_resolved):
                    problems.append(f"file_path_escapes_root:{rel}")
                    continue
                actual = _sha256_file(file_path)
                if len(expected) != 64 or actual != expected:
                    problems.append(f"digest_mismatch:{rel}")
                    continue
                actual_digests[rel] = actual

        gate = manifest.get("clear_api_evidence")
        if not isinstance(gate, dict):
            problems.append("clear_api_evidence_missing")
            gate = {}

    if problems:
        raise QualificationReadinessError(
            f"evidence package shape invalid for {blocker_id}: "
            + "; ".join(problems),
            reason="package_shape_invalid",
            blockers=qualification_blockers(),
        )

    assert isinstance(manifest, dict)
    return {
        "manifest": manifest,
        "actual_digests": actual_digests,
        "clear_api_evidence": manifest.get("clear_api_evidence", {}),
    }


def _refuse(blocker_id: str, reasons: list[str]) -> None:
    raise QualificationReadinessError(
        f"refusing to clear {blocker_id} without complete evidence: "
        + "; ".join(reasons),
        reason=f"{blocker_id}_evidence_incomplete",
        blockers=qualification_blockers(),
    )


def _cleared(blocker_id: str) -> list[QualificationBlocker]:
    return [b for b in qualification_blockers() if b.blocker_id != blocker_id]


def _digest_matches_suffix(
    gate: Mapping[str, Any],
    key: str,
    actual_digests: Mapping[str, str],
    suffix: str,
) -> str | None:
    """Return the relative path of the packaged file matching ``gate[key]`` by suffix, or None."""
    expected = str(gate.get(key, "")).strip().lower()
    if not expected:
        return None
    for rel, digest in actual_digests.items():
        if rel.endswith(suffix) and digest == expected:
            return rel
    return None


def clear_live_keys_v1(
    package_root: Path | str,
    registry: Any = None,
) -> list[QualificationBlocker]:
    """Clear ``live_provider_keys_absent`` against a real live-keys evidence package.

    Completeness requires: package shape; ``clear_api_evidence.live_smoke_digest``
    and ``clear_api_evidence.provider_presence_digest`` each match a packaged
    file's digest; and a recorded ``secret_broker_attested`` field (its VALUE is
    reported, not required true — env-var smoke evidence is honest at false).
    """
    _ = registry  # signature parity; never consulted to clear
    blocker_id = "live_provider_keys_absent"
    shape = _verify_package_shape(package_root, blocker_id=blocker_id)
    gate = shape["clear_api_evidence"]
    actual = shape["actual_digests"]
    reasons: list[str] = []

    smoke_rel = _digest_matches_suffix(gate, "live_smoke_digest", actual, "live_smoke.json")
    if smoke_rel is None:
        reasons.append("live_smoke_digest_not_matched")

    provider_rel = _digest_matches_suffix(
        gate, "provider_presence_digest", actual, "provider_presence.json"
    )
    if provider_rel is None:
        reasons.append("provider_presence_digest_not_matched")

    if "secret_broker_attested" not in gate:
        reasons.append("secret_broker_attested_field_missing")

    if reasons:
        _refuse(blocker_id, reasons)
    return _cleared(blocker_id)


def clear_stub_oracle_v1(
    package_root: Path | str,
    registry: Any = None,
) -> list[QualificationBlocker]:
    """Clear ``stub_oracle_only`` against a real process-oracle evidence package.

    Delegates the full package contract to ``verify_oracle_evidence_package``
    (it enforces manifest, digest walk, the three clear-gate digest references,
    and ``independent_oracle_attested``). Additionally requires the packaged
    boundary file to record ``isolation == "container"``.
    """
    _ = registry
    blocker_id = STUB_ORACLE_BLOCKER_ID
    root = Path(package_root)
    reasons: list[str] = []

    # Boundary isolation check (accumulated; the delegate below raises on the
    # first package defect, so we collect boundary problems first, then run the
    # delegate and fold its reason in — so a refusal names ALL detectable
    # unmet conditions, not just the first).
    manifest_path = root / "MANIFEST.json"
    boundary_rel: str | None = None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(manifest, dict):
            for item in manifest.get("files", []):
                if isinstance(item, dict) and str(item.get("path", "")).endswith(
                    "boundary.json"
                ):
                    boundary_rel = str(item.get("path", ""))
                    break
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        reasons.append("boundary_manifest_unreadable")

    if boundary_rel is None:
        reasons.append("boundary_file_not_found")
    else:
        boundary_path = root / boundary_rel
        try:
            boundary = json.loads(boundary_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            reasons.append("boundary_file_corrupt")
            boundary = None
        if isinstance(boundary, dict) and boundary.get("isolation") != "container":
            reasons.append(
                f"boundary_isolation_not_container:{boundary.get('isolation')!r}"
            )

    try:
        verify_oracle_evidence_package(root)
    except QualificationReadinessError as exc:
        reasons.append(f"oracle_package_invalid:{exc.reason}")

    if reasons:
        _refuse(blocker_id, reasons)
    return _cleared(blocker_id)


def clear_no_chaos_drills_v1(
    package_root: Path | str,
    registry: Any = None,
) -> list[QualificationBlocker]:
    """Clear ``no_chaos_drills`` against a real P16.1 chaos-acceptance package.

    Completeness requires: package shape; ``clear_api_evidence.ops_acceptance_attested``
    is true; ``clear_api_evidence.acceptance_digest`` matches the sha256 of the
    packaged ``acceptance.json``; ``clear_api_evidence.dossier_manifest_digest``
    is a non-empty 64-char hex digest; and the operator's Ed25519 signature over
    the canonical JSON of ``acceptance.json`` (excluding ``signature_hex``)
    verifies against the packaged ``operator_public_key.json`` — re-verified
    in-policy with the same ``Ed25519TrustStore`` / ``BundleSignature`` primitives
    the packager uses, never by trusting the attestation alone. A package whose
    acceptance was signed by a different key, or whose acceptance bytes were
    edited post-packaging, REFUSES.
    """
    _ = registry
    blocker_id = "no_chaos_drills"
    shape = _verify_package_shape(package_root, blocker_id=blocker_id)
    gate = shape["clear_api_evidence"]
    actual = shape["actual_digests"]
    root = Path(package_root)
    reasons: list[str] = []

    if gate.get("ops_acceptance_attested") is not True:
        reasons.append("ops_acceptance_not_attested")

    acceptance_rel: str | None = None
    expected_acceptance_digest = str(gate.get("acceptance_digest", "")).strip().lower()
    if not expected_acceptance_digest:
        reasons.append("acceptance_digest_missing")
    else:
        for rel, digest in actual.items():
            if rel.endswith("acceptance.json") and digest == expected_acceptance_digest:
                acceptance_rel = rel
                break
        if acceptance_rel is None:
            reasons.append("acceptance_digest_not_matched")

    dossier_digest = str(gate.get("dossier_manifest_digest", "")).strip().lower()
    if not _is_64_hex(dossier_digest):
        reasons.append("dossier_manifest_digest_invalid")

    # In-policy signature re-verification against the packaged operator key.
    if acceptance_rel is not None:
        try:
            acceptance_obj = json.loads((root / acceptance_rel).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            reasons.append("acceptance_file_corrupt")
            acceptance_obj = None
        key_path = next(
            (root / rel for rel in actual if rel.endswith("operator_public_key.json")),
            None,
        )
        if key_path is None:
            reasons.append("operator_public_key_not_found")
        elif not isinstance(acceptance_obj, dict):
            if "acceptance_file_corrupt" not in reasons:
                reasons.append("acceptance_not_object")
        else:
            sig_hex = str(acceptance_obj.get("signature_hex", "")).strip().lower()
            if not sig_hex:
                reasons.append("signature_missing")
            else:
                try:
                    key_obj = json.loads(key_path.read_text(encoding="utf-8"))
                    public_key_hex = str(key_obj["public_key_hex"]).strip().lower()
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, KeyError, TypeError):
                    reasons.append("operator_public_key_corrupt")
                    public_key_hex = ""
                if public_key_hex:
                    obj_without_sig = {
                        k: v for k, v in acceptance_obj.items() if k != "signature_hex"
                    }
                    digest = _acceptance_message_digest(obj_without_sig)
                    try:
                        trust_store = Ed25519TrustStore()
                        trust_store.add_public_key(
                            key_id="operator", public_key_hex=public_key_hex
                        )
                        signature = BundleSignature(
                            algorithm=SignatureAlgorithm.ED25519,
                            identity_id="operator",
                            key_id="operator",
                            signature_hex=sig_hex,
                            certificate_status="local_ed25519_no_cert",
                        )
                        if not trust_store.verify(digest, signature):
                            reasons.append("signature_invalid")
                    except Exception as exc:  # noqa: BLE001 - any crypto error fails closed
                        reasons.append(f"signature_verify_error:{type(exc).__name__}")

    if reasons:
        _refuse(blocker_id, reasons)
    return _cleared(blocker_id)


def clear_formal_model_v1(
    package_root: Path | str,
    registry: Any = None,
) -> list[QualificationBlocker]:
    """Clear ``formal_model_not_model_checked`` against a real TLC evidence package.

    Completeness requires: package shape; ``clear_api_evidence.tool_log_digest``
    matches a packaged tool-log file; ``clear_api_evidence.model_checker_attested``
    is true; and the packaged tool log contains the string ``"No error has been found"``.

    This is the real-TLC policy. It does NOT call the wave-0
    ``verify_formal_model_evidence_package`` verifier, whose digest references
    assume the wave-0 probe shape (``tool_probe.json``); real TLC packages use
    a model-checker tool log instead. This policy does its own digest walk and
    clear_api_evidence checks.
    """
    _ = registry
    blocker_id = "formal_model_not_model_checked"
    shape = _verify_package_shape(package_root, blocker_id=blocker_id)
    gate = shape["clear_api_evidence"]
    actual = shape["actual_digests"]
    reasons: list[str] = []

    tool_log_rel: str | None = None
    expected_log_digest = str(gate.get("tool_log_digest", "")).strip().lower()
    if not expected_log_digest:
        reasons.append("tool_log_digest_missing")
    else:
        for rel, digest in actual.items():
            if digest == expected_log_digest:
                tool_log_rel = rel
                break
        if tool_log_rel is None:
            reasons.append("tool_log_digest_not_matched")

    if gate.get("model_checker_attested") is not True:
        reasons.append("model_checker_not_attested")

    if tool_log_rel is not None:
        log_text = (Path(package_root) / tool_log_rel).read_text(encoding="utf-8")
        if "No error has been found" not in log_text:
            reasons.append("tool_log_missing_no_error_found")

    if reasons:
        _refuse(blocker_id, reasons)
    return _cleared(blocker_id)


def clear_independent_reproduction_v1(
    package_root: Path | str,
    registry: Any = None,
) -> list[QualificationBlocker]:
    """Clear ``no_independent_reproduction`` against a real sealed-challenge package.

    Completeness requires: package shape; ``clear_api_evidence`` carries the
    keys the wave-0 reproduction clear API reads (``sealed_challenge_attested``,
    ``independent_lab_digest``, ``access_policy_digest``); and
    ``clear_api_evidence.independent_host_attested`` is TRUE. Same-machine smoke
    evidence does NOT clear this blocker — that is the blocker's entire point.
    """
    _ = registry
    blocker_id = "no_independent_reproduction"
    shape = _verify_package_shape(package_root, blocker_id=blocker_id)
    gate = shape["clear_api_evidence"]
    reasons: list[str] = []

    for key in _REPRODUCTION_CLEAR_API_KEYS:
        if key not in gate:
            reasons.append(f"clear_api_evidence_missing_key:{key}")

    if gate.get("independent_host_attested") is not True:
        reasons.append("independent_host_not_attested")

    if reasons:
        _refuse(blocker_id, reasons)
    return _cleared(blocker_id)


def clear_evidence_completeness_v1(
    root: Path | str | None = None,
    registry: Any = None,
) -> list[QualificationBlocker]:
    """Clear ``evidence_completeness_ungated`` from the evidence-tree scoreboard.

    Runs ``completeness_verdict(scan_evidence_packages(root or the default
    artifacts/qualification-evidence))`` and clears ONLY when ``complete`` is
    true — i.e. all six classic blockers have at least one digest-verified
    evidence package (``evidence_recorded``). The verdict never qualifies; this
    policy never claims qualification.
    """
    _ = registry
    blocker_id = "evidence_completeness_ungated"
    scan_root = Path(root) if root is not None else Path(_DEFAULT_EVIDENCE_ROOT)
    verdict = completeness_verdict(scan_evidence_packages(scan_root))
    reasons: list[str] = []
    if not verdict.complete:
        reasons.append("completeness_not_complete")
        for bid, status in sorted(verdict.per_blocker.items()):
            if status != "evidence_recorded":
                reasons.append(f"{bid}:{status}")
    if reasons:
        _refuse(blocker_id, reasons)
    return _cleared(blocker_id)
