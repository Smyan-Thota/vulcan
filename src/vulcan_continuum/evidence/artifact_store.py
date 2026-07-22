"""Continuum content-addressed artifact store (wraps repair_harness.artifacts)."""

from __future__ import annotations

from pathlib import Path

from repair_harness.artifacts import ArtifactStore as _HarnessArtifactStore
from repair_harness.artifacts import redact_preview, sha256_digest
from repair_harness.schema import ArtifactRef, Sha256Digest

from vulcan_continuum.evidence.capture_gap import CaptureGap


class ContinuumArtifactStore:
    """Content-addressed artifact store for continuum evidence bundles.

    Wraps ``repair_harness.artifacts.ArtifactStore`` without changing its
    public behavior.
    """

    def __init__(self, root: Path | str) -> None:
        self._store = _HarnessArtifactStore(root)

    @property
    def root(self) -> Path:
        return self._store.root

    def put_bytes(
        self,
        data: bytes,
        *,
        path: str,
        media_type: str = "application/octet-stream",
        include_preview: bool = True,
        capture_gap: CaptureGap = CaptureGap.RAW,
    ) -> ArtifactRef:
        ref = self._store.put_bytes(
            data,
            path=path,
            media_type=media_type,
            include_preview=include_preview,
        )
        return ref

    def put_text(
        self,
        text: str,
        *,
        path: str,
        media_type: str = "text/plain; charset=utf-8",
        include_preview: bool = True,
        capture_gap: CaptureGap = CaptureGap.RAW,
    ) -> ArtifactRef:
        return self._store.put_text(
            text,
            path=path,
            media_type=media_type,
            include_preview=include_preview,
        )

    def exists(self, digest: Sha256Digest) -> bool:
        return self._store.exists(digest)

    def get_bytes(self, digest: Sha256Digest) -> bytes:
        return self._store.get_bytes(digest)

    def get_text(self, digest: Sha256Digest) -> str:
        return self._store.get_text(digest)

    @staticmethod
    def digest_bytes(data: bytes) -> Sha256Digest:
        return sha256_digest(data)

    @staticmethod
    def preview_text(content: str, *, max_len: int = 200) -> str:
        return redact_preview(content, max_len=max_len)
