# RISKS

| ID | Threat/risk | Trigger | Control | Owner | Residual | Status |
|----|-------------|---------|---------|-------|----------|--------|
| R-001 | Silent synthetic success treated as live evidence | Report/demo PASS language | CLM-003/010; run-kind separation; legacy freeze | platform | Medium until Wave 0 gate | open |
| R-002 | Model misroute to 5.6 | Cursor routing defect | Cancel subagent; BLOCKERS; Team allowlist | human+lead | High if unwatched | open |
| R-003 | Label leakage into detectors | Fixture ids in detector inputs | DGN-006 mechanical exclusion tests | eval | Medium | open |
| R-004 | Self-authorization of repairs | Model applies patch directly | POL-001/002 policy PDP outside worker | security | High until Wave 2 | open |
| R-005 | Evidence rewriting | Mutating sealed bundles | PRV append-only + verifier | platform | Medium until Wave 1 | open |
| R-006 | Exfiltration via background agent net | Unattended long run | Disposable env; default-deny; spend limit | human | High if ignored | accepted_for_local_dev |

## R-007 — Signed identity_id not HMAC-bound

- Trigger: spoof identity_id on BundleSignature after sign
- Control: bind identity_id/key_id into signed bytes before PRV-004 promotion
- Residual: Medium for local-test stub; documented Wave1 slice2
- Status: mitigated (length-prefixed HMAC bind)
