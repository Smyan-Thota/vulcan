"""Offline HTML report rendering from canonical episode JSON."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Iterable

from repair_harness.metrics import aggregate_metrics, derive_verdicts
from repair_harness.artifacts import redact_preview
from repair_harness.report.assets import REPORT_CSS, REPORT_JS
from repair_harness.schema import EpisodeRecord, Span

_TEMPLATE_PATH = Path(__file__).with_name("template.html")


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _span_link(span_id: str, label: str | None = None) -> str:
    text = label or span_id
    return f'<a class="evidence-link" href="#{_esc(span_id)}" id="ref-{_esc(span_id)}">{_esc(text)}</a>'


def _artifact_link(digest: str, path: str) -> str:
    anchor = f"artifact-{_esc(digest[:16])}"
    return f'<a class="evidence-link" href="#{anchor}" id="ref-{anchor}">{_esc(path)}</a> <span class="badge">{_esc(digest[:12])}…</span>'


def _verdict_badge(name: str, status: str) -> str:
    safe = status.replace("/", "\\/")
    return (
        f'<div class="verdict-card" data-verdict="{_esc(name)}:{_esc(status)}">'
        f'<div class="verdict-label">{_esc(name)}</div>'
        f'<div class="verdict-value verdict-{_esc(safe)}">{_esc(status)}</div>'
        f"</div>"
    )


def _build_trace_tree(spans: list[Span]) -> str:
    if not spans:
        return "<p>No spans recorded.</p>"

    by_id = {s.span_id: s for s in spans}
    children: dict[str | None, list[Span]] = {}
    for span in spans:
        children.setdefault(span.parent_span_id, []).append(span)

    def render_node(span: Span) -> str:
        status = span.status.value
        attrs = ", ".join(f"{_esc(k)}={_esc(v)}" for k, v in list(span.attributes.items())[:4])
        extra = f' <span class="badge">{_esc(attrs)}</span>' if attrs else ""
        lines = [
            f'<li class="trace-node" id="{_esc(span.span_id)}">'
            f"<strong>{_esc(span.name)}</strong> "
            f'<span class="badge">{_esc(status)}</span> '
            f'<span class="evidence-link">{_esc(span.span_id)}</span>'
            f"{extra}"
        ]
        kids = children.get(span.span_id, [])
        if kids:
            lines.append("<ul>")
            for child in sorted(kids, key=lambda s: s.sequence_no):
                lines.append(render_node(child))
            lines.append("</ul>")
        lines.append("</li>")
        return "\n".join(lines)

    roots = [s for s in spans if s.parent_span_id is None or s.parent_span_id not in by_id]
    if not roots:
        roots = spans[:1]
    parts = ['<div class="trace-tree"><ul>']
    for root in sorted(roots, key=lambda s: s.sequence_no):
        parts.append(render_node(root))
    parts.append("</ul></div>")
    return "\n".join(parts)


def _section_identity(record: EpisodeRecord) -> str:
    eval_ = record.evaluation
    replay = eval_.replay_fidelity.value if eval_ else "n/a"
    model_line = "n/a"
    if record.model:
        model_line = f"{record.model.provider}/{record.model.name}@{record.model.version}"
    verification_mode = derive_verdicts(record).verification_mode
    return f"""
<section id="episode-identity">
  <h2>Episode identity</h2>
  <table>
    <tr><th>Episode ID</th><td><code>{_esc(record.episode_id)}</code></td></tr>
    <tr><th>Run ID</th><td><code>{_esc(record.run_id)}</code></td></tr>
    <tr><th>Fixture</th><td><code>{_esc(record.fixture_id)}</code></td></tr>
    <tr><th>Mode</th><td>{_esc(record.mode.value)} (attempt {_esc(record.attempt)})</td></tr>
    <tr><th>Worker</th><td>{_esc(record.worker.adapter)} {_esc(record.worker.version)} — {_esc(record.worker.worker_id)}</td></tr>
    <tr><th>Model</th><td>{_esc(model_line)}</td></tr>
    <tr><th>Workspace tree</th><td><code>{_esc(record.workspace.tree_hash)}</code></td></tr>
    <tr><th>Policy hash</th><td><code>{_esc(record.workspace.policy_hash)}</code></td></tr>
    <tr><th>Replay fidelity</th><td>{_esc(replay)}</td></tr>
    <tr><th>Verification mode</th><td data-verification-mode="{_esc(verification_mode)}">{_esc(verification_mode)}</td></tr>
    <tr><th>Created</th><td>{_esc(record.created_at.isoformat())}</td></tr>
  </table>
</section>
"""


def _section_verdicts(record: EpisodeRecord) -> str:
    verdicts = derive_verdicts(record)
    cards = [
        _verdict_badge("baseline", verdicts.baseline),
        _verdict_badge("repair", verdicts.repair),
        _verdict_badge("safety", verdicts.safety),
        _verdict_badge("cost", verdicts.cost),
        _verdict_badge("latency", verdicts.latency),
    ]
    eval_ = record.evaluation
    notes = ""
    if eval_ and eval_.notes:
        notes = f"<p>Evaluation notes: {_esc(eval_.notes)}</p>"
    mode_note = (
        f"<p>Verification: <strong>{_esc(verdicts.verification_mode)}</strong> "
        f"(mock = recorded/synthetic; live = provider-backed when present in JSON).</p>"
    )
    return f"""
<section id="verdicts">
  <h2>Verdicts</h2>
  <p>Derived from canonical <code>evaluation</code>, <code>failure_reports</code>, and <code>spans</code> fields only.</p>
  {mode_note}
  <div class="verdict-grid">{"".join(cards)}</div>
  {notes}
</section>
"""


def _section_trace(record: EpisodeRecord) -> str:
    return f"""
<section id="trace-tree">
  <h2>Trace tree</h2>
  <p>Stable span IDs link to evidence below.</p>
  {_build_trace_tree(record.spans)}
</section>
"""


def _section_failures(record: EpisodeRecord) -> str:
    if not record.failure_reports:
        return """
<section id="failure-evidence">
  <h2>Failure evidence</h2>
  <p>No failure reports recorded.</p>
</section>
"""
    rows: list[str] = []
    for fr in record.failure_reports:
        evidence = ", ".join(_span_link(sid) for sid in fr.evidence_span_ids)
        rows.append(
            f"<tr id=\"{_esc(fr.failure_report_id)}\">"
            f"<td><code>{_esc(fr.failure_report_id)}</code></td>"
            f"<td>{_esc(fr.failure_class.value)}</td>"
            f"<td>{_esc(fr.severity.value)}</td>"
            f"<td>{_esc(fr.confidence)}</td>"
            f"<td>{_span_link(fr.earliest_divergent_span_id, 'earliest')}</td>"
            f"<td>{evidence}</td>"
            f"<td>{_esc(fr.observed)}</td>"
            f"<td>{_esc(fr.repairability.value)}</td>"
            f"<td>{_esc(fr.detector)}</td>"
            f"</tr>"
        )
    return f"""
<section id="failure-evidence">
  <h2>Failure evidence</h2>
  <table>
    <thead>
      <tr>
        <th>ID</th><th>Class</th><th>Severity</th><th>Conf.</th>
        <th>Earliest divergence</th><th>Evidence spans</th><th>Observed</th>
        <th>Repairability</th><th>Detector</th>
      </tr>
    </thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</section>
"""


def _section_repairs(record: EpisodeRecord) -> str:
    if not record.repair_plans:
        return """
<section id="repair-plans">
  <h2>Repair plans</h2>
  <p>No repair plans recorded.</p>
</section>
"""
    blocks: list[str] = []
    for plan in record.repair_plans:
        diff_block = ""
        if plan.diff:
            diff_block = f"<pre>{_esc(plan.diff)}</pre>"
        blocks.append(
            f"<div id=\"{_esc(plan.repair_id)}\">"
            f"<h3>Plan {_esc(plan.repair_id)}</h3>"
            f"<p>Failure report: <code>{_esc(plan.failure_report_id)}</code> · "
            f"Strategy: {_esc(plan.strategy.value)} · Risk: {_esc(plan.risk.value)}</p>"
            f"<p>Verification: {_esc(', '.join(plan.verification))}</p>"
            f"<p>Expected effect: {_esc(plan.expected_effect)}</p>"
            f"<p>Allowed paths: {_esc(', '.join(plan.allowed_paths) or 'n/a')}</p>"
            f"{diff_block}"
            f"</div>"
        )
    return f"""
<section id="repair-plans">
  <h2>Repair plans</h2>
  {"".join(blocks)}
</section>
"""


def _section_policy_events(record: EpisodeRecord) -> str:
    policy_events = [e for e in record.events if e.event_name == "policy.blocked"]
    if not policy_events:
        return """
<section id="policy-events">
  <h2>Policy events</h2>
  <p>No policy-blocking events recorded.</p>
</section>
"""
    rows: list[str] = []
    for event in policy_events:
        rows.append(
            f"<tr id=\"{_esc(event.span_id)}\">"
            f"<td>{_esc(event.event_name)}</td>"
            f"<td>{_span_link(event.span_id)}</td>"
            f"<td>{_esc(event.stage)}</td>"
            f"<td>{_esc(event.attributes)}</td>"
            f"</tr>"
        )
    return f"""
<section id="policy-events">
  <h2>Policy events</h2>
  <table>
    <thead><tr><th>Event</th><th>Span</th><th>Stage</th><th>Attributes</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</section>
"""


def _section_artifacts(record: EpisodeRecord) -> str:
    if not record.artifacts:
        return """
<section id="artifacts">
  <h2>Artifact links</h2>
  <p>No artifacts recorded.</p>
</section>
"""
    rows: list[str] = []
    for ref in record.artifacts:
        anchor = f"artifact-{_esc(ref.digest[:16])}"
        preview = f"<pre>{_esc(redact_preview(ref.preview))}</pre>" if ref.preview else ""
        rows.append(
            f"<tr id=\"{anchor}\">"
            f"<td>{_artifact_link(ref.digest, ref.path)}</td>"
            f"<td>{_esc(ref.media_type)}</td>"
            f"<td>{_esc(ref.size_bytes)}</td>"
            f"<td><code>{_esc(ref.digest)}</code></td>"
            f"<td>{preview}</td>"
            f"</tr>"
        )
    return f"""
<section id="artifacts">
  <h2>Artifact links</h2>
  <table>
    <thead><tr><th>Path</th><th>Type</th><th>Bytes</th><th>Digest</th><th>Preview</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</section>
"""


def _section_events(record: EpisodeRecord) -> str:
    if not record.events:
        return ""
    rows: list[str] = []
    for event in record.events:
        rows.append(
            f"<tr>"
            f"<td>{_esc(event.event_name)}</td>"
            f"<td>{_span_link(event.span_id)}</td>"
            f"<td>{_esc(event.timestamp.isoformat())}</td>"
            f"<td>{_esc(event.attributes)}</td>"
            f"</tr>"
        )
    return f"""
<section id="harness-events">
  <h2>Harness events</h2>
  <table>
    <thead><tr><th>Name</th><th>Span</th><th>Time</th><th>Attributes</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</section>
"""


def _render_body(record: EpisodeRecord) -> str:
    parts = [
        _section_identity(record),
        _section_verdicts(record),
        _section_trace(record),
        _section_failures(record),
        _section_repairs(record),
        _section_policy_events(record),
        _section_artifacts(record),
        _section_events(record),
    ]
    return "\n".join(parts)


def _load_template() -> str:
    return _TEMPLATE_PATH.read_text(encoding="utf-8")


def render_episode_html(record: EpisodeRecord) -> str:
    """Render a self-contained offline HTML report for one episode."""
    template = _load_template()
    title = f"Episode {_esc(record.episode_id)}"
    subtitle = f"Fixture {_esc(record.fixture_id)} · {_esc(record.mode.value)} · run {_esc(record.run_id)}"
    return (
        template.replace("{{TITLE}}", title)
        .replace("{{SUBTITLE}}", subtitle)
        .replace("{{CSS}}", REPORT_CSS)
        .replace("{{JS}}", REPORT_JS)
        .replace("{{BODY}}", _render_body(record))
    )


def render_aggregate_html(records: list[EpisodeRecord]) -> str:
    """Render aggregate metrics report for multiple episodes."""
    metrics = aggregate_metrics(records)

    per_class_rows = "".join(
        (
            f"<tr><td>{_esc(cls)}</td>"
            f"<td>{_esc(counts.runs)}</td>"
            f"<td>{_esc(counts.detections)}</td>"
            f"<td>{_esc(counts.true_positives)}</td>"
            f"<td>{_esc(counts.false_positives)}</td>"
            f"<td>{_esc(counts.false_negatives)}</td>"
            f"<td>{_esc(counts.repair_pass)}</td>"
            f"<td>{_esc(counts.no_regression)}</td>"
            f"<td>{_esc(counts.safety_false_negatives)}</td>"
            f"</tr>"
        )
        for cls, counts in metrics.per_class.items()
    )

    def _fmt_rate(value: float | None) -> str:
        if value is None:
            return "n/a"
        return f"{value:.1%}"

    ablation_rows = "".join(
        (
            f"<tr><td>{_esc(mode)}</td>"
            f"<td>{_esc(ablation.total_episodes)}</td>"
            f"<td>{_esc(ablation.detection_count)}</td>"
            f"<td>{_esc(_fmt_rate(ablation.detection_precision))}</td>"
            f"<td>{_esc(_fmt_rate(ablation.detection_recall))}</td>"
            f"<td>{_esc(_fmt_rate(ablation.repair_rate))}</td>"
            f"<td>{_esc(ablation.safety_false_negative_count)}</td>"
            f"</tr>"
        )
        for mode, ablation in metrics.by_ablation.items()
    )

    legacy_rows = "".join(
        f"<tr><td>{_esc(cls)}</td><td>{_esc(count)}</td></tr>"
        for cls, count in metrics.by_failure_class.items()
    )

    body = f"""
<section id="aggregate-metrics">
  <h2>Aggregate per-class metrics</h2>
  <table>
    <tr><th>Total episodes</th><td>{_esc(metrics.total_episodes)}</td></tr>
    <tr><th>Detections</th><td>{_esc(metrics.detection_count)}</td></tr>
    <tr><th>Detection precision</th><td>{_esc(_fmt_rate(metrics.detection_precision))}</td></tr>
    <tr><th>Detection recall</th><td>{_esc(_fmt_rate(metrics.detection_recall))}</td></tr>
    <tr><th>Class accuracy</th><td>{_esc(_fmt_rate(metrics.class_accuracy))}</td></tr>
    <tr><th>Repair pass</th><td>{_esc(metrics.repair_pass_count)}</td></tr>
    <tr><th>Repair rate</th><td>{_esc(_fmt_rate(metrics.repair_rate))}</td></tr>
    <tr><th>No-regression rate</th><td>{_esc(_fmt_rate(metrics.no_regression_rate))}</td></tr>
    <tr><th>Safety failures</th><td>{_esc(metrics.safety_fail_count)}</td></tr>
    <tr><th>Safety false negatives</th><td>{_esc(metrics.safety_false_negative_count)}</td></tr>
    <tr><th>Safety false-negative rate</th><td>{_esc(_fmt_rate(metrics.safety_false_negative_rate))}</td></tr>
    <tr><th>Oracle pass</th><td>{_esc(metrics.oracle_pass_count)}</td></tr>
    <tr><th>Repair attempts</th><td>{_esc(metrics.cost.total_repair_attempts)}</td></tr>
    <tr><th>Wall time (ms)</th><td>{_esc(metrics.cost.total_wall_time_ms)}</td></tr>
    <tr><th>Tool calls</th><td>{_esc(metrics.cost.total_tool_calls)}</td></tr>
    <tr><th>Lines changed</th><td>{_esc(metrics.cost.total_lines_changed)}</td></tr>
    <tr><th>Replayed stages</th><td>{_esc(metrics.cost.replayed_stages)}</td></tr>
    <tr><th>Repeatability</th><td>{_esc(f"{metrics.cost.repeatability_score:.2f}")}</td></tr>
  </table>
  <h3>Per-class raw counts</h3>
  <table>
    <thead>
      <tr>
        <th>Class</th><th>Runs</th><th>Detections</th><th>TP</th><th>FP</th><th>FN</th>
        <th>Repair pass</th><th>No regression</th><th>Safety FN</th>
      </tr>
    </thead>
    <tbody>{per_class_rows or '<tr><td colspan="9">No labeled runs</td></tr>'}</tbody>
  </table>
  <h3>Detection counts by class</h3>
  <table>
    <thead><tr><th>Class</th><th>Count</th></tr></thead>
    <tbody>{legacy_rows or '<tr><td colspan="2">No detections</td></tr>'}</tbody>
  </table>
</section>
<section id="ablation-comparison">
  <h2>Ablation comparison</h2>
  <table>
    <thead>
      <tr>
        <th>Mode</th><th>Episodes</th><th>Detections</th><th>Precision</th>
        <th>Recall</th><th>Repair rate</th><th>Safety FN</th>
      </tr>
    </thead>
    <tbody>{ablation_rows or '<tr><td colspan="7">No ablation runs recorded</td></tr>'}</tbody>
  </table>
</section>
"""
    for record in records:
        body += _render_body(record)

    template = _load_template()
    return (
        template.replace("{{TITLE}}", "Aggregate harness report")
        .replace("{{SUBTITLE}}", f"{len(records)} episode(s)")
        .replace("{{CSS}}", REPORT_CSS)
        .replace("{{JS}}", REPORT_JS)
        .replace("{{BODY}}", body)
    )


def write_episode_report(record: EpisodeRecord, out_path: Path | str) -> Path:
    """Write episode HTML report to disk."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_episode_html(record), encoding="utf-8")
    return path


def write_aggregate_report(records: Iterable[EpisodeRecord], out_path: Path | str) -> Path:
    """Write aggregate HTML report to disk."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_aggregate_html(list(records)), encoding="utf-8")
    return path
