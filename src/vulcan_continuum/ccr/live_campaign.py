"""CSR live-LLM heal campaign and live-keys evidence package (P13.1).

A key-gated variant of :func:`vulcan_continuum.ccr.heal_campaign.run_heal_campaign`
that tries a live OpenAI-compatible model first per drill and falls back to the
deterministic revert proposer when the live proposer abstains (no key, network
failure, malformed completion, out-of-footprint patch — all map to ``None``).
The drill loop itself is reused from ``heal_campaign`` via its ``proposers``
parameter: no loop is copied.

The evidence writer emits a ``vulcan.qualification_evidence.v1`` package for the
``live_provider_keys_absent`` blocker. It records ONLY smoke facts: the model
name, the base-url HOST (scheme+netloc, never the path/query/userinfo that could
carry a token), per-proposer drill counts, accepted/total counts, the e-process
final e-value, and boolean "was set" flags for each provider env var. It NEVER
records key material, request/response bodies, or env values. The package
carries ``qualified_claim=false`` and ``secret_broker_attested=false``: env vars
are not a secret broker, so this is smoke evidence, not a qualification decision.

Context: src/vulcan_continuum/ccr/live_campaign.py — live heal campaign + evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from vulcan_continuum.ccr.heal_campaign import HealSummary, run_heal_campaign
from vulcan_continuum.ccr.proposers.live_llm import LiveLlmProposer
from vulcan_continuum.ccr.proposers.protocol import RevertProposer

LIVE_KEYS_SCHEMA = "vulcan.qualification_evidence.v1"
LIVE_KEYS_BLOCKER_ID = "live_provider_keys_absent"

_KEY_ENV_VARS = ("CSR_LLM_API_KEY", "GLM_API_KEY", "KIMI_API_KEY")
_PRESENCE_ENV_VARS = (
    "CSR_LLM_API_KEY",
    "GLM_API_KEY",
    "KIMI_API_KEY",
    "CSR_LLM_BASE_URL",
    "CSR_LLM_MODEL",
)


def run_live_heal_campaign(
    out_root: Path, *, n_drills: int, base_seed: int
) -> HealSummary:
    """Run a heal campaign with a live-LLM-first, revert-fallback proposer chain.

    Thin wrapper over :func:`run_heal_campaign` with
    ``proposers=[LiveLlmProposer(), RevertProposer()]``: per drill the live
    proposer is tried first; if it abstains (``None``) the deterministic revert
    proposer runs. The drill loop, gates, minimization, sealing, and e-process
    are all reused from ``heal_campaign`` — nothing is copied.
    """
    return run_heal_campaign(
        out_root,
        n_drills=n_drills,
        base_seed=base_seed,
        proposers=[LiveLlmProposer(), RevertProposer()],
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _base_url_host(base_url: str) -> str:
    """Return ``scheme://host[:port]`` for *base_url*, dropping userinfo/path/query.

    The path and query can carry tokens (e.g. ``?token=...``); userinfo carries
    credentials. Only the scheme and host (with optional port) are safe to record
    as smoke evidence, so userinfo is stripped via ``hostname``/``port`` rather
    than ``netloc`` (which keeps ``user:pass@``).
    """
    parsed = urlparse(base_url)
    host = parsed.hostname or ""
    netloc = host if parsed.port is None else f"{host}:{parsed.port}"
    return f"{parsed.scheme}://{netloc}"


def write_live_keys_evidence(
    summary: HealSummary,
    out_dir: Path,
    *,
    model: str,
    base_url: str,
    created_at: datetime | None = None,
) -> Path:
    """Write a live-keys evidence package and return its directory.

    Produces ``<out_dir>/<UTC>-live_keys_v1/`` containing ``MANIFEST.json``,
    ``live_smoke.json``, ``provider_presence.json``, and ``README.md``. The
    MANIFEST carries schema ``vulcan.qualification_evidence.v1``, blocker
    ``live_provider_keys_absent``, ``qualified_claim=false``, a per-file sha256
    list, and ``clear_api_evidence`` with the live-smoke and provider-presence
    digests plus ``secret_broker_attested=false``.

    ``created_at`` is optional so tests can pin the UTC stamp for determinism;
    when omitted it defaults to ``datetime.now(timezone.utc)`` truncated to the
    second. No key material, request/response bodies, or env VALUES are written.
    """
    if created_at is None:
        created_at = datetime.now(timezone.utc).replace(microsecond=0)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    package = Path(out_dir) / f"{stamp}-live_keys_v1"
    package.mkdir(parents=True, exist_ok=False)

    proposer_counts: dict[str, int] = {}
    accepted = 0
    for row in summary.rows:
        pid = row.proposer_id if row.proposer_id is not None else "abstained"
        proposer_counts[pid] = proposer_counts.get(pid, 0) + 1
        if row.accepted:
            accepted += 1

    live_smoke = {
        "schema": "vulcan.live_smoke.v1",
        "model": model,
        "base_url_host": _base_url_host(base_url),
        "proposer_id_counts": proposer_counts,
        "accepted": accepted,
        "total": len(summary.rows),
        "eprocess_final_e": summary.eprocess.final_e,
    }
    (package / "live_smoke.json").write_text(
        json.dumps(live_smoke, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )

    provider_presence = {
        "schema": "vulcan.provider_presence.v1",
        "env_vars": {var: bool(os.environ.get(var)) for var in _PRESENCE_ENV_VARS},
    }
    (package / "provider_presence.json").write_text(
        json.dumps(provider_presence, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )

    readme = (
        "# Live provider-keys smoke evidence\n\n"
        "This package records a live-LLM heal-campaign smoke run against a\n"
        "configured OpenAI-compatible endpoint. The provider key, base URL, and\n"
        "model are read from the process environment; the environment is NOT a\n"
        "secret broker, so `secret_broker_attested=false`. This is smoke evidence\n"
        "of a live call path, not a qualification decision: it does not clear\n"
        "`live_provider_keys_absent`. No key material or request/response bodies\n"
        "are recorded; only the base-url host, model name, proposer counts, and\n"
        "boolean env-var presence flags appear here.\n"
    )
    (package / "README.md").write_text(readme, encoding="utf-8")

    files = []
    for name in ("live_smoke.json", "provider_presence.json", "README.md"):
        files.append(
            {"path": name, "sha256": _sha256_bytes((package / name).read_bytes())}
        )

    smoke_digest = _sha256_bytes((package / "live_smoke.json").read_bytes())
    presence_digest = _sha256_bytes((package / "provider_presence.json").read_bytes())

    manifest = {
        "schema": LIVE_KEYS_SCHEMA,
        "blocker_id": LIVE_KEYS_BLOCKER_ID,
        "qualified_claim": False,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "files": files,
        "clear_api_evidence": {
            "live_smoke_digest": smoke_digest,
            "provider_presence_digest": presence_digest,
            "secret_broker_attested": False,
        },
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return package
