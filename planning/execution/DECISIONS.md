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
