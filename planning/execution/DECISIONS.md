# DECISIONS

Append-only.

## D-001 — Preserve harness as legacy-v0.1

- UTC: 2026-07-22T06:55:00Z
- Decision: Freeze existing five-fixture harness results and behavior as `legacy-v0.1` conformance/regression baseline. Continuum ontology MUST NOT be optimized around F1–F5 alone (CLM-010).
- Alternatives: extend F1–F5 into core Continuum schema (rejected — conflates layers; false generalization risk).
- Consequences: import path must label legacy episodes as `legacy_synthetic` / fixture-specific; never as executable live evidence.
- Requirements: CLM-010, RUN-003.

## D-002 — Pin subagents via project files + Task model slugs

- UTC: 2026-07-22T06:55:00Z
- Decision: Create `.cursor/agents/vulcan-grok.md` and `vulcan-composer.md`; invoke with Task `model` `cursor-grok-4.5-medium` and `composer-2.5` until named-agent Task routing exists.
- Alternatives: block all work until exact `grok-4.5` slug (rejected — prevents Wave 0; see B-001).
- Consequences: human must verify UI cards; if 5.6 appears, cancel immediately.
- Requirements: program model contract.

## D-003 — Feature branch; no push

- UTC: 2026-07-22T06:55:00Z
- Decision: Work on `feature/vulcan-continuum-wave0`; small local commits; never push without later explicit human authorization.
- Requirements: security envelope.

## D-004 — Make the 186-ID ledger authoritative before new qualification work

- UTC: 2026-07-23T07:35:59Z
- Decision: Treat the 186 unique IDs in `planning/REQUIREMENTS_AND_ACCEPTANCE.md` and `planning/execution/_req_ids.txt` as the authoritative requirement population. `planning/execution/REQUIREMENT_LEDGER.md` must contain exactly one row per ID; the previous status count of 187 was a physical-row/header counting error.
- Alternatives: leave the stale count until later implementation work (rejected — it undermines the measurement constitution and makes qualification progress ambiguous).
- Consequences: status now reports 186 implemented-unqualified and 0 qualified; no blocker is cleared by this bookkeeping correction. The next substantive gate is W0 reviewer agreement followed by one real end-to-end evidence trial.
- Requirements: CLM-001, CLM-002, CLM-004, EVL-004, EVL-015.

## D-005 - Blinded reviewer packets before W0 agreement

- UTC: 2026-07-23T08:24:00Z
- Decision: W0 reviewer agreement must begin from reviewer-specific randomized packets that expose only vignette IDs/prompts, source digests, and the preregistered label domains. Expected classifications and reviewer notes remain withheld from packets.
- Rationale: A scorer that reads answer-bearing source assets can manufacture agreement and contaminate the gate. Packet generation and scoring are separate, domain-validated, complete-set operations; missing, duplicate, malformed, or identity-mismatched labels fail closed.
- Implementation: `src/vulcan_continuum/evaluation/reviewer_packets.py`, `scripts/prepare_reviewer_packets.py`, and `scripts/score_reviewer_agreement.py`; tests cover blinding, independent randomization, manifest digests, domain validation, and exact agreement.
- Status: infrastructure complete; no human labels have been generated or inferred. W0 remains unexecuted and does not clear readiness.
- Next substantive gate: two independent reviewers fill the generated packets, submit complete JSON labels, and run the scorer with preregistered thresholds while retaining disagreements for adjudication.

## D-006 - Evidence packages advance infrastructure, never qualification by implication

- UTC: 2026-07-23T08:39:00Z
- Decision: Local evidence packages may advance a blocker from `not_started` to `evidence_recorded` only when their files, digests, tamper probes, and clear-path references verify. They must retain `qualified_claim=false`; a process boundary, local HMAC, local reproduction, in-memory chaos, or toolchain probe cannot imply production qualification.
- Rationale: Requiring explicit provenance scope prevents incremental scaffolding from silently becoming a release claim. Every package now has a verifier and a clear-path refusal reason for the missing external predicate.
- Consequences: Chaos, reproduction, and evidence-completeness packages are durable local evidence; formal is explicitly incomplete until a real checker run; process-oracle remains unqualified until OS isolation; reviewer W0 remains unexecuted until two humans submit labels.
- Next substantive gate: execute W0 with two independent reviewers and install/run a pinned TLC or Apalache toolchain in a clean environment.
