"""Inline CSS and JS for offline HTML reports (no remote dependencies)."""

REPORT_CSS = """
:root {
  --bg: #0f1419;
  --surface: #1a2332;
  --border: #2d3a4f;
  --text: #e6edf3;
  --muted: #8b9cb3;
  --pass: #3fb950;
  --fail: #f85149;
  --blocked: #d29922;
  --na: #6e7681;
  --link: #58a6ff;
  --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 1.5rem;
  font-family: var(--sans);
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
}
h1, h2, h3 { margin-top: 0; }
a { color: var(--link); }
header { border-bottom: 1px solid var(--border); margin-bottom: 1.5rem; padding-bottom: 1rem; }
.meta { color: var(--muted); font-size: 0.9rem; }
section {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 1rem 1.25rem;
  margin-bottom: 1rem;
}
.verdict-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 0.75rem;
}
.verdict-card {
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0.75rem;
  text-align: center;
}
.verdict-label { font-size: 0.75rem; color: var(--muted); text-transform: uppercase; }
.verdict-value { font-size: 1.1rem; font-weight: 600; margin-top: 0.25rem; }
.verdict-PASS { color: var(--pass); }
.verdict-FAIL { color: var(--fail); }
.verdict-BLOCKED { color: var(--blocked); }
.verdict-N\\/A, .verdict-UNKNOWN { color: var(--na); }
table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
th, td { text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid var(--border); }
th { color: var(--muted); font-weight: 500; }
code, pre { font-family: var(--mono); font-size: 0.85rem; }
pre {
  background: #0d1117;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0.75rem;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
}
.trace-tree ul { list-style: none; padding-left: 1.25rem; margin: 0.25rem 0; }
.trace-node { margin: 0.2rem 0; }
.badge {
  display: inline-block;
  font-size: 0.7rem;
  padding: 0.1rem 0.4rem;
  border-radius: 4px;
  background: #21262d;
  color: var(--muted);
  margin-left: 0.35rem;
}
.evidence-link { font-family: var(--mono); font-size: 0.8rem; }
footer { margin-top: 2rem; color: var(--muted); font-size: 0.8rem; }
"""

REPORT_JS = """
(function () {
  document.querySelectorAll('[data-toggle]').forEach(function (el) {
    el.addEventListener('click', function () {
      var target = document.getElementById(el.getAttribute('data-toggle'));
      if (target) {
        target.hidden = !target.hidden;
      }
    });
  });
})();
"""
