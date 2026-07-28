"""CCR certified verification: crypto integrity + faithful re-execution (P2.3).

One call that proves a sealed bundle is untampered *and* actually re-executes to
the recorded outcome. Crypto integrity is established twice on purpose
(defense-in-depth): the disconnected verifier runs first, then
:func:`load_tape_from_bundle` re-verifies while loading the tape. Only if both
succeed do we hand the tape to :func:`replay_tape` and check that the replay
reproduces every recorded field.

Context: src/vulcan_continuum/ccr/certified_verify.py — CCR certified verify.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.replayer import ReplayMismatch, replay_tape
from vulcan_continuum.evidence.bundle import DisconnectedVerifier
from vulcan_continuum.evidence.signing import SignatureTrustStore


class CertifiedVerificationResult(BaseModel):
    """Outcome of a certified verification: crypto status + replay result.

    ``signature_status`` mirrors the disconnected verifier's
    :class:`SignatureStatus` value (``"valid"`` or ``"absent"``).
    ``reexecution_ok`` is ``True`` iff the replay reproduced every recorded
    field (no :class:`ReplayMismatch`).
    """

    model_config = ConfigDict(frozen=True)

    signature_status: str
    reexecution_ok: bool
    mismatches: tuple[ReplayMismatch, ...] = ()


def certified_verify(
    bundle_dir: Path,
    *,
    trust_store: SignatureTrustStore | None = None,
    work_dir: Path | None = None,
) -> CertifiedVerificationResult:
    """Prove *bundle_dir* is untampered and re-executes to the recorded outcome.

    Steps (defense-in-depth crypto, then replay):

    1. ``DisconnectedVerifier().verify(bundle_dir, trust_store=trust_store)`` —
       raises on tamper; let it propagate.
    2. ``load_tape_from_bundle(bundle_dir, trust_store=trust_store)`` —
       re-verifies crypto, then loads and digest-checks the tape.
    3. ``replay_tape(tape, store, work_dir or a fresh tempdir)`` — re-executes
       each recorded step and reports divergences.
    4. ``reexecution_ok`` is ``True`` iff the replay mismatch list is empty.
    """
    root = Path(bundle_dir)
    verification = DisconnectedVerifier().verify(root, trust_store=trust_store)

    tape, store = load_tape_from_bundle(root, trust_store=trust_store)

    replay_work_dir = work_dir if work_dir is not None else Path(
        tempfile.mkdtemp(prefix="ccr_verify_")
    )
    mismatches = replay_tape(tape, store, replay_work_dir)

    return CertifiedVerificationResult(
        signature_status=verification.signature_status.value,
        reexecution_ok=(len(mismatches) == 0),
        mismatches=tuple(mismatches),
    )
