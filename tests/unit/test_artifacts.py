"""Unit tests for content-addressed artifact storage."""

from __future__ import annotations

import pytest

from repair_harness.artifacts import ArtifactStore, redact_preview, sha256_digest


class TestSha256Digest:
    def test_sha256_digest_stable(self) -> None:
        data = b"hello harness"
        assert sha256_digest(data) == sha256_digest(data)
        assert len(sha256_digest(data)) == 64


class TestRedactPreview:
    def test_redacts_secrets(self) -> None:
        content = "api_key=supersecret value"
        preview = redact_preview(content)
        assert "supersecret" not in preview
        assert "[REDACTED]" in preview

    def test_truncates_long_content(self) -> None:
        content = "x" * 500
        preview = redact_preview(content, max_len=50)
        assert len(preview) <= 50
        assert preview.endswith("...")


class TestArtifactStore:
    def test_put_and_get_bytes(self, tmp_path) -> None:
        store = ArtifactStore(tmp_path)
        data = b"payload bytes"
        ref = store.put_bytes(data, path="logs/output.txt")

        assert store.exists(ref.digest)
        assert store.get_bytes(ref.digest) == data
        assert ref.size_bytes == len(data)
        assert ref.path == "logs/output.txt"

    def test_content_addressing_deduplicates(self, tmp_path) -> None:
        store = ArtifactStore(tmp_path)
        data = b"same content"
        ref1 = store.put_bytes(data, path="a.txt")
        ref2 = store.put_bytes(data, path="b.txt")
        assert ref1.digest == ref2.digest
        blob_files = [p for p in (tmp_path / "objects").rglob("*") if p.is_file()]
        assert len(blob_files) == 1

    def test_put_text_with_preview(self, tmp_path) -> None:
        store = ArtifactStore(tmp_path)
        ref = store.put_text("token=abc123", path="secrets.log")
        assert ref.preview is not None
        assert "abc123" not in ref.preview

    def test_get_missing_raises(self, tmp_path) -> None:
        store = ArtifactStore(tmp_path)
        with pytest.raises(FileNotFoundError):
            store.get_bytes("f" * 64)
