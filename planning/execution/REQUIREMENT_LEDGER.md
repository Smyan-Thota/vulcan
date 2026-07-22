# Requirement ledger

Updated: 2026-07-22T06:54:29Z
States: unimplemented | implemented_unqualified | qualified | exception | revoked

| ID | State | Implementation | Tests | Evidence | Reviewer | Dependencies | Expiry | Invalidation |
|----|-------|----------------|-------|----------|----------|--------------|--------|--------------|
| CLM-001 | implemented_unqualified | src/vulcan_continuum/claims.py (+ persistence) | tests/continuum/test_claims.py | Wave0 slice + content-addressed save/load | — | — | — | — |
| CLM-002 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| CLM-003 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| CLM-004 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| CLM-005 | implemented_unqualified | — | — | — | — | — | — | — |
| CLM-006 | implemented_unqualified | — | — | — | — | — | — | — |
| CLM-007 | implemented_unqualified | src/vulcan_continuum/policies/independence.md | tests/continuum/test_independence_policy.py | Wave0 policy text + loader; not runtime enforcement | — | — | — | — |
| CLM-008 | implemented_unqualified | — | — | — | — | — | — | — |
| CLM-009 | implemented_unqualified | — | — | — | — | — | — | — |
| CLM-010 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| RUN-001 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| RUN-002 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| RUN-003 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| RUN-004 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | lifecycle state machine | — | — | — | — |
| RUN-005 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | illegal transition reject | — | — | — | — |
| RUN-006 | implemented_unqualified | — | — | — | — | — | — | — |
| RUN-007 | implemented_unqualified | src/vulcan_continuum/runtime/cancellation.py | tests/continuum/test_runtime_wave2_slice2.py | cancel fan-out within bound_ms; late fail-closed | — | — | — | — |
| RUN-008 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | kill switch global+scoped | — | — | — | — |
| RUN-009 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | idempotent activity dedupe | — | — | — | — |
| RUN-010 | implemented_unqualified | — | — | — | — | — | — | — |
| RUN-011 | implemented_unqualified | src/vulcan_continuum | tests/continuum | Wave0 slice | — | — | — | — |
| RUN-012 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-001 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence.py | EventEnvelope + digest | — | — | — | — |
| EVD-002 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence.py | traceparent parse/format | — | — | — | — |
| EVD-003 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence_slice2.py | OTLP mapping notes developmental | — | — | — | — |
| EVD-004 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-005 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-006 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-007 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence.py | CaptureGap enum | — | — | — | — |
| EVD-008 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-009 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence.py | duplicate delivery semantics | — | — | — | — |
| EVD-010 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence_slice2.py | checklist completeness scoring | — | — | — | — |
| EVD-011 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-012 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-013 | implemented_unqualified | — | — | — | — | — | — | — |
| EVD-014 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-001 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-002 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-003 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence_slice2.py | local-test HMAC signing stub | — | — | — | — |
| PRV-004 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence_slice2.py | verify fail-closed; identity bind residual | — | — | — | — |
| PRV-005 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-006 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-007 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-008 | implemented_unqualified | — | — | — | — | — | — | — |
| PRV-009 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence.py | append-only hash chain + tip seal start | — | — | — | — |
| PRV-010 | implemented_unqualified | src/vulcan_continuum/evidence | tests/continuum/test_evidence.py | DisconnectedVerifier stub start | — | — | — | — |
| ISO-001 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-002 | implemented_unqualified | src/vulcan_continuum/runtime/isolation.py | tests/continuum/test_runtime_wave2_slice2.py | declared tier + threat/privilege profiles | — | — | — | — |
| ISO-003 | implemented_unqualified | src/vulcan_continuum/runtime/isolation.py | tests/continuum/test_runtime_wave2_slice2.py | hostile/high-risk require microvm+ + mediation | — | — | — | — |
| ISO-004 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-005 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-006 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-007 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-008 | implemented_unqualified | src/vulcan_continuum/runtime/network.py | tests/continuum/test_runtime_wave2_slice2.py | NetworkDefaultDeny allowlist; PolicyReceipt | — | — | — | — |
| ISO-009 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-010 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-011 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-012 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-013 | implemented_unqualified | — | — | — | — | — | — | — |
| ISO-014 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-001 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | evaluated model cannot self-auth | — | — | — | — |
| POL-002 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | default-deny broker stub | — | — | — | — |
| POL-003 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-004 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-005 | implemented_unqualified | src/vulcan_continuum/runtime | tests/continuum/test_runtime_wave2_slice1.py | immutable PolicyReceipt | — | — | — | — |
| POL-006 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-007 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-008 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-009 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-010 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-011 | implemented_unqualified | — | — | — | — | — | — | — |
| POL-012 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-001 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-002 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-003 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-004 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-005 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-006 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-007 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-008 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-009 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-010 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-011 | implemented_unqualified | — | — | — | — | — | — | — |
| ADP-012 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-001 | implemented_unqualified | src/vulcan_continuum | tests/continuum | FailureOntology six dimensions | — | — | — | — |
| DGN-002 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-003 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-004 | implemented_unqualified | src/vulcan_continuum | tests/continuum | DetectorResult contract + baseline | — | — | — | — |
| DGN-005 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-006 | implemented_unqualified | src/vulcan_continuum | tests/continuum | mechanical label-leakage exclusion | — | — | — | — |
| DGN-007 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-008 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-009 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-010 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-011 | implemented_unqualified | — | — | — | — | — | — | — |
| DGN-012 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-001 | implemented_unqualified | src/vulcan_continuum | tests/continuum | RepairOperator registry | — | — | — | — |
| RPR-002 | implemented_unqualified | src/vulcan_continuum | tests/continuum | propose vs authorize separation | — | — | — | — |
| RPR-003 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-004 | implemented_unqualified | src/vulcan_continuum | tests/continuum | mutating requires snapshot branch | — | — | — | — |
| RPR-005 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-006 | implemented_unqualified | src/vulcan_continuum | tests/continuum | uplift requires registered control | — | — | — | — |
| RPR-007 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-008 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-009 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-010 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-011 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-012 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-013 | implemented_unqualified | — | — | — | — | — | — | — |
| RPR-014 | implemented_unqualified | — | — | — | — | — | — | — |
| RPL-001 | implemented_unqualified | src/vulcan_continuum | tests/continuum | ExactReplayEngine captured-only | — | — | — | — |
| RPL-002 | implemented_unqualified | src/vulcan_continuum | tests/continuum | fail if captured inputs absent | — | — | — | — |
| RPL-003 | implemented_unqualified | src/vulcan_continuum | tests/continuum | SemanticReplay frozen nondeterministic | — | — | — | — |
| RPL-004 | implemented_unqualified | — | — | — | — | — | — | — |
| RPL-005 | implemented_unqualified | — | — | — | — | — | — | — |
| RPL-006 | implemented_unqualified | — | — | — | — | — | — | — |
| RPL-007 | implemented_unqualified | — | — | — | — | — | — | — |
| RPL-008 | implemented_unqualified | — | — | — | — | — | — | — |
| RPL-009 | implemented_unqualified | src/vulcan_continuum | tests/continuum | empty/truncated → EvidenceInvalid | — | — | — | — |
| RPL-010 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-001 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-002 | implemented_unqualified | src/vulcan_continuum | tests/continuum | five population classes + prevalence | — | — | — | — |
| EVL-003 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-004 | implemented_unqualified | src/vulcan_continuum/metrics.py + data/metric_catalog.* | tests/continuum/test_metrics.py | Wave0 metric dictionary foundation; not qualified rates | — | — | — | — |
| EVL-005 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-006 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-007 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-008 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-009 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-010 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-011 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-012 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-013 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-014 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-015 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-016 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-017 | implemented_unqualified | — | — | — | — | — | — | — |
| EVL-018 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-001 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-002 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-003 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-004 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-005 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-006 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-007 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-008 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-009 | implemented_unqualified | — | — | — | — | — | — | — |
| BNM-010 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-001 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-002 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-003 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-004 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-005 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-006 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-007 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-008 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-009 | implemented_unqualified | — | — | — | — | — | — | — |
| DAT-010 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-001 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-002 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-003 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-004 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-005 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-006 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-007 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-008 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-009 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-010 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-011 | implemented_unqualified | — | — | — | — | — | — | — |
| OPS-012 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-001 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-002 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-003 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-004 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-005 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-006 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-007 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-008 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-009 | implemented_unqualified | — | — | — | — | — | — | — |
| HUM-010 | implemented_unqualified | — | — | — | — | — | — | — |
| FOR-001 | implemented_unqualified | — | — | — | — | — | — | — |
| FOR-002 | implemented_unqualified | — | — | — | — | — | — | — |
| FOR-003 | implemented_unqualified | — | — | — | — | — | — | — |
| FOR-004 | implemented_unqualified | — | — | — | — | — | — | — |
| FOR-005 | implemented_unqualified | — | — | — | — | — | — | — |
| FOR-006 | implemented_unqualified | — | — | — | — | — | — | — |
