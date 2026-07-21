"""Content-addressed artifact storage with redacted previews."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from repair_harness.schema import ArtifactRef, Sha256Digest

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*\S+"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9._\-]+"),
    re.compile(r"(?i)sk-[A-Za-z0-9]{16,}"),
)

_DEFAULT_PREVIEW_MAX = 200


def sha256_digest(data: bytes) -> Sha256Digest:
    return hashlib.sha256(data).hexdigest()


def redact_preview(content: str, max_len: int = _DEFAULT_PREVIEW_MAX) -> str:
    redacted = content
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    if len(redacted) <= max_len:
        return redacted
    return f"{redacted[: max_len - 3]}..."


class ArtifactStore:
    """SHA-256 content-addressed blob store under ``<root>/objects/``."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.objects_dir = self.root / "objects"
        self.objects_dir.mkdir(parents=True, exist_ok=True)

    def _object_path(self, digest: Sha256Digest) -> Path:
        return self.objects_dir / digest[:2] / digest[2:]

    def put_bytes(
        self,
        data: bytes,
        *,
        path: str,
        media_type: str = "application/octet-stream",
        include_preview: bool = True,
    ) -> ArtifactRef:
        digest = sha256_digest(data)
        target = self._object_path(digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        preview: str | None = None
        if include_preview:
            try:
                preview = redact_preview(data.decode("utf-8"))
            except UnicodeDecodeError:
                preview = f"<binary {len(data)} bytes>"
        return ArtifactRef(
            path=path,
            digest=digest,
            media_type=media_type,
            size_bytes=len(data),
            preview=preview,
        )

    def put_text(
        self,
        text: str,
        *,
        path: str,
        media_type: str = "text/plain; charset=utf-8",
        include_preview: bool = True,
    ) -> ArtifactRef:
        return self.put_bytes(
            text.encode("utf-8"),
            path=path,
            media_type=media_type,
            include_preview=include_preview,
        )

    def exists(self, digest: Sha256Digest) -> bool:
        return self._object_path(digest).exists()

    def get_bytes(self, digest: Sha256Digest) -> bytes:
        target = self._object_path(digest)
        if not target.exists():
            msg = f"artifact not found: {digest}"
            raise FileNotFoundError(msg)
        return target.read_bytes()

    def get_text(self, digest: Sha256Digest) -> str:
        return self.get_bytes(digest).decode("utf-8")
