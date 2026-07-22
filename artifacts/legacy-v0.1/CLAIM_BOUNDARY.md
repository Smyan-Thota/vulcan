# Legacy v0.1 claim boundary

Status: frozen conformance baseline  
Source: [planning/README.md](../../planning/README.md) — "Claim boundary for the current repository"

## Strongest supportable statement

> The repository locally demonstrates a deterministic, fixture-specific control loop for five simulated failure patterns, including schema validation, allowlisted repair recipes, logical policy checks, isolated copied workspaces, episode persistence, and offline rendering. Provider integrations and semantic replay are mock/recorded or placeholder paths, and the experiment suite is not sufficient to estimate real-agent reliability or causal repair effectiveness.

## What legacy-v0.1 evidence MAY support

- Conformance with the five-fixture harness schema and control loop
- Deterministic behavior on labeled F1–F5 fixtures
- Policy gating, repair recipe allowlisting, and episode persistence
- Offline report rendering from persisted episode records

## What legacy-v0.1 evidence MUST NOT support

- Live-agent diagnosis accuracy
- Causal repair effectiveness
- Real-world safety rates or false-positive/false-negative estimates for production agents
- General reliability claims beyond the fixture population
- Equivalence between mock/recorded provider paths and live provider behavior

## Provenance class

All legacy harness episodes and reports MUST be labeled:

- `provenance_class`: `legacy_synthetic`
- `run_kind`: `legacy_synthetic` (RUN-003 extension)
- `claim_id`: `CLM-010-legacy-v0.1`

## Relationship to Vulcan Continuum

The legacy harness remains a regression/conformance suite. Vulcan Continuum MUST NOT optimize its core ontology around F1–F5 alone. New measurement claims require the Wave 0+ constitution contracts and independent oracles.
