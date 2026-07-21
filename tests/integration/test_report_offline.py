"""Offline HTML report tests (file:// capable, no CDN)."""

from __future__ import annotations

import re

from repair_harness.report import render_episode_html, write_episode_report

_REMOTE_PATTERNS = (
    re.compile(r"https?://", re.I),
    re.compile(r"//cdn\.", re.I),
    re.compile(r"unpkg\.com", re.I),
    re.compile(r"googleapis\.com", re.I),
    re.compile(r"jsdelivr", re.I),
    re.compile(r"<script[^>]+src=", re.I),
    re.compile(r"<link[^>]+href=['\"]https?://", re.I),
)

_REQUIRED_SECTIONS = (
    "Episode identity",
    "Verdicts",
    "Trace tree",
    "Failure evidence",
    "Repair plans",
    "Policy events",
    "Artifact links",
)


class TestReportOffline:
    def test_no_remote_resources(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        for pattern in _REMOTE_PATTERNS:
            assert not pattern.search(html), f"remote resource pattern matched: {pattern.pattern}"

    def test_required_sections_present(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        for section in _REQUIRED_SECTIONS:
            assert section in html

    def test_inline_styles_and_script(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        assert "<style>" in html
        assert "<script>" in html
        assert "cdn." not in html.lower()

    def test_evidence_ids_linked(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        fr = sample_episode.failure_reports[0]
        assert fr.failure_report_id in html
        for span_id in fr.evidence_span_ids:
            assert span_id in html

    def test_write_report_file(self, sample_episode, tmp_path) -> None:
        out = tmp_path / "report.html"
        write_episode_report(sample_episode, out)
        content = out.read_text(encoding="utf-8")
        assert "Episode identity" in content
        assert out.stat().st_size > 500

    def test_file_url_safe_no_external_deps(self, sample_episode, tmp_path) -> None:
        out = tmp_path / "offline.html"
        write_episode_report(sample_episode, out)
        html = out.read_text(encoding="utf-8")
        assert "http://" not in html
        assert "https://" not in html
