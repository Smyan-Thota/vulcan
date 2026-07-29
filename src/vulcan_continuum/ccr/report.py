"""CCR flagship HTML report (P6.2; self-healing section added in P10.1).

Renders a single self-contained HTML file summarizing a CCR campaign and its
sequential certification verdict: headline certification status, a per-drill
table, a plain-words statistical statement, and verification instructions for a
stranger. Inline CSS only, no JavaScript, no network resources. All
interpolated values are HTML-escaped.

The certification sentence is phrased from the one ``SequentialVerdict`` the
caller supplies. Attribution accuracy is only meaningful for SABOTAGE_STEP
rows (garbage / disallowed operators do not break the F3 pytest oracle, so
attribution abstains there by design); the caller is expected to certify over
sabotage rows only, but this module just renders the verdict it receives.

``render_full_report`` (P10.1) reuses the exact P6.2 document and appends a
"Self-healing" section over a ``HealSummary``: per-drill heal rows with the
four-gate vector, the healing-rate e-process sentence (certified or honest
refusal), a plain-words explanation of the four acceptance gates, and the
abstention note for non-sabotage drills. With ``heal=None`` its output equals
``render_report``'s byte-for-byte.

Context: src/vulcan_continuum/ccr/report.py — CCR HTML report.
"""

from __future__ import annotations

import html
from pathlib import Path

from vulcan_continuum.ccr.campaign import CampaignSummary
from vulcan_continuum.ccr.eprocess import EProcessVerdict
from vulcan_continuum.ccr.heal_campaign import HealSummary
from vulcan_continuum.ccr.stats import SequentialVerdict

_CSS = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif; margin: 2rem auto; max-width: 960px; color: #1a1a1a; line-height: 1.5; }
h1 { font-size: 1.5rem; border-bottom: 2px solid #2c3e50; padding-bottom: 0.5rem; }
h2 { font-size: 1.15rem; margin-top: 2rem; color: #2c3e50; }
.headline { font-size: 1.1rem; padding: 1rem; border-radius: 6px; margin: 1rem 0; }
.certified { background: #eafaf1; border-left: 4px solid #27ae60; }
.refused { background: #fdf3e7; border-left: 4px solid #e67e22; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; font-size: 0.9rem; }
th, td { border: 1px solid #ccc; padding: 0.4rem 0.6rem; text-align: left; vertical-align: top; }
th { background: #f4f4f4; }
code { background: #f4f4f4; padding: 0.1rem 0.3rem; border-radius: 3px; font-size: 0.85rem; }
.props { font-family: monospace; font-size: 0.8rem; }
.note { color: #555; font-size: 0.85rem; }
"""


def _props_cell(properties: dict[str, bool]) -> str:
    parts = [
        f"{html.escape(name)}={'pass' if holds else 'fail'}"
        for name, holds in properties.items()
    ]
    return ", ".join(parts) if parts else ""


def _statistical_sentence(verdict: SequentialVerdict) -> str:
    threshold_pct = f"{verdict.threshold * 100:g}%"
    lb = f"{verdict.lower_bound:.4f}"
    mean = f"{verdict.mean:.4f}"
    n = verdict.n
    if verdict.certified:
        return (
            f"Certified: sabotage-attribution accuracy exceeds the {threshold_pct} "
            f"threshold at 95% confidence after {n} trials "
            f"(lower bound {lb}, mean {mean})."
        )
    return (
        f"NOT certified: the gate refuses to certify that sabotage-attribution "
        f"accuracy exceeds the {threshold_pct} threshold at 95% confidence after "
        f"{n} trials (lower bound {lb}, mean {mean}). This refusal is by design — "
        f"the gate demands sufficient evidence before emitting any claim."
    )


def _base_document(campaign: CampaignSummary, stats: SequentialVerdict) -> str:
    """The exact P6.2 document string (both renderers build on it)."""
    headline_cls = "certified" if stats.certified else "refused"
    headline = (
        "Certified: sabotage-attribution accuracy exceeds the threshold at 95% "
        "confidence."
        if stats.certified
        else "NOT certified: the gate refuses without sufficient evidence."
    )

    rows_html: list[str] = []
    for row in campaign.rows:
        blamed = "" if row.blamed_step is None else str(row.blamed_step)
        correct = "yes" if row.attribution_correct else "no"
        rows_html.append(
            "      <tr>"
            f"<td>{html.escape(row.bundle_dir)}</td>"
            f"<td>{html.escape(row.operator)}</td>"
            f"<td>{html.escape(str(row.target_step))}</td>"
            f"<td>{html.escape(blamed)}</td>"
            f"<td>{html.escape(correct)}</td>"
            f"<td class=\"props\">{_props_cell(dict(row.properties))}</td>"
            "</tr>"
        )
    rows_block = "\n".join(rows_html)

    sentence = _statistical_sentence(stats)

    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Certified Causal Replay — Demo Report</title>
<style>{_CSS}</style>
</head>
<body>
<h1>Certified Causal Replay — Demo Report</h1>

<div class="headline {headline_cls}">
{html.escape(headline)}
</div>

<h2>Per-drill results</h2>
<table>
  <thead>
    <tr><th>Drill</th><th>Operator</th><th>Target step</th><th>Blamed step</th><th>Attribution correct</th><th>Properties</th></tr>
  </thead>
  <tbody>
{rows_block}
  </tbody>
</table>
<p class="note">Attribution correctness is only meaningful for <code>sabotage_step</code> drills; garbage and disallowed operators do not break the F3 pytest oracle, so attribution abstains there by design.</p>

<h2>Statistical statement</h2>
<p>{html.escape(sentence)}</p>

<h2>How to verify a bundle</h2>
<p>A stranger with only a bundle directory and a public key can confirm it is untampered and re-executes to the recorded outcome:</p>
<p><code>uv run python scripts/ccr_verify.py BUNDLE_DIR [--key-id K --public-key-hex P]</code></p>
<p class="note">Omit the key arguments to verify an unsigned bundle (signature status <code>absent</code>). Supply both to confirm an Ed25519 signature; a partial key specification fails closed.</p>

</body>
</html>
"""

    return document


# Trailing bytes of every document ``_base_document`` returns; the full report
# splices the self-healing section in ahead of them.
_CLOSING_TAGS = "\n</body>\n</html>\n"

# Repair-engine gate key -> short display label, in the fixed gate order. The
# engine names the oracle gates ``visible_oracle`` / ``holdout_oracle``; the
# report shows the plain names.
_GATE_LABELS: tuple[tuple[str, str], ...] = (
    ("footprint", "footprint"),
    ("counterfactual", "counterfactual"),
    ("visible_oracle", "visible"),
    ("holdout_oracle", "holdout"),
)


def render_report(
    campaign: CampaignSummary, stats: SequentialVerdict, out_html: Path
) -> None:
    """Render the campaign + verdict to a self-contained HTML file at ``out_html``."""
    out_html = Path(out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(_base_document(campaign, stats), encoding="utf-8")


def render_full_report(
    campaign: CampaignSummary,
    stats: SequentialVerdict,
    heal: HealSummary | None,
    out_html: Path,
) -> None:
    """Render the campaign + verdict + an optional self-healing section.

    With ``heal=None`` the output is byte-for-byte identical to
    :func:`render_report`'s; the P6.2 document is reused, never duplicated.
    """
    out_html = Path(out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    base = _base_document(campaign, stats)
    if heal is None:
        document = base
    else:
        assert base.endswith(_CLOSING_TAGS)
        document = (
            base[: -len(_CLOSING_TAGS)] + _heal_section(heal) + _CLOSING_TAGS
        )
    out_html.write_text(document, encoding="utf-8")


def _gate_vector(gates: dict[str, bool]) -> str:
    """Fixed-order ``name ✓/✗`` vector; unknown gate names trail, escaped."""
    if not gates:
        return ""
    parts: list[str] = []
    for key, label in _GATE_LABELS:
        if key in gates:
            mark = "✓" if gates[key] else "✗"
            parts.append(f"{html.escape(label)} {mark}")
    for key in sorted(set(gates) - {k for k, _ in _GATE_LABELS}):
        mark = "✓" if gates[key] else "✗"
        parts.append(f"{html.escape(key)} {mark}")
    return " · ".join(parts)


def _heal_sentence(verdict: EProcessVerdict) -> str:
    """The healing-rate e-process sentence, certified or honest refusal."""
    threshold = f"{1 / verdict.delta:g}"
    confidence = f"{1 - verdict.delta:.0%}"
    if verdict.certified:
        return (
            f"Certified: sabotage-repair success exceeds {verdict.p0:.0%} at "
            f"{confidence} confidence — e-value crossed {threshold} at trial "
            f"{verdict.crossing_n} (final e={verdict.final_e:.2f})."
        )
    return (
        f"Not certified: after {verdict.n} sabotage-repair trials "
        f"({verdict.successes} healed), the e-value stands at "
        f"{verdict.final_e:.2f}, below the {threshold} needed for "
        f"{confidence} confidence. The harness makes no healing claim."
    )


def _heal_section(heal: HealSummary) -> str:
    """The "Self-healing" section: rows, e-process sentence, gates, abstention."""
    rows_html: list[str] = []
    for row in heal.rows:
        blamed = "" if row.blamed_step is None else str(row.blamed_step)
        kept = "" if row.kept_hunks is None else str(row.kept_hunks)
        proposed = "yes" if row.proposed else "no"
        accepted = "yes" if row.accepted else "no"
        rows_html.append(
            "      <tr>"
            f"<td>{row.drill}</td>"
            f"<td>{html.escape(row.operator)}</td>"
            f"<td>{html.escape(blamed)}</td>"
            f"<td>{proposed}</td>"
            f"<td>{accepted}</td>"
            f"<td class=\"props\">{_gate_vector(dict(row.gates))}</td>"
            f"<td>{kept}</td>"
            "</tr>"
        )
    rows_block = "\n".join(rows_html)

    counts = (
        "After blaming each drill, the harness attempted a deterministic "
        f"repair on every drill attribution could blame: "
        f"{heal.sabotage_healed} of {heal.sabotage_drills} sabotage drills "
        f"were healed (repair proposed, all four gates passed, patch minimized "
        f"to its causal hunks, outcome sealed in a verifiable bundle)."
    )
    sentence = _heal_sentence(heal.eprocess)

    return f"""
<h2>Self-healing</h2>
<p>{html.escape(counts)}</p>
<table>
  <thead>
    <tr><th>Drill</th><th>Operator</th><th>Blamed step</th><th>Proposed</th><th>Accepted</th><th>Gates</th><th>Kept hunks</th></tr>
  </thead>
  <tbody>
{rows_block}
  </tbody>
</table>
<p>{html.escape(sentence)}</p>
<p>A proposed fix is accepted only if it passes all four acceptance gates, in a fixed order: <code>footprint</code> — the fix may only touch files the blamed step actually changed; <code>counterfactual</code> — replaying history with the fix applied right after the fault must pass; <code>visible</code> — the fixture's own tests must pass on the repaired result; <code>holdout</code> — a second, hidden set of tests the fixer never sees must also pass, against pristine copies of the test files. Any gate failing rejects the fix, and the drill is honestly reported as not healed.</p>
<p class="note"><code>garbage_command</code> and <code>disallowed_command</code> drills do not break the oracle, so attribution abstains and no repair is attempted — the harness never invents a fix for a failure that didn't happen.</p>
"""
