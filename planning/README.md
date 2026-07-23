# Vulcan Continuum planning dossier

Status: complete planning package  
Scope: research, architecture, evaluation, security, governance, and execution planning only  
Implementation changes: none  
Research cutoff: 2026-07-21  

## Outcome

The existing repository is a sound deterministic proof of concept, not yet a scientifically defensible self-repair platform. It proves that a small harness can represent five known failure classes, gate four deterministic recipes, block a simulated fifth class, persist episode-shaped records, and render an offline report. It does not yet prove that a live coding agent can be diagnosed, safely repaired, or causally improved.

The recommended successor is **Vulcan Continuum**: a provider-neutral reliability laboratory and runtime control plane that treats every agent run as a signed, replayable state-transition graph; separates observation, diagnosis, authorization, mutation, and evaluation; runs untrusted work inside tiered isolation; continuously generates adversarial and production-representative trials; and reports claims with calibrated uncertainty rather than a binary project-level PASS.

The central design rule is:

> No claim without an oracle; no repair without a policy decision; no policy decision without provenance; no improvement claim without a controlled counterfactual.

## Why a new generation is warranted

The current reports are internally consistent with the current record format, but the record format can contain hard-coded or synthetic outcomes. A report being derived from JSON is not enough if the JSON itself was produced by a fallback, placeholder, or non-executed oracle. The next generation must make the evidence-producing path authoritative and independently verifiable.

The five current classes also conflate different layers. A malformed tool call, stale context, failing test, repeated action, and unsafe request are useful smoke tests, but a serious reliability platform needs a compositional ontology spanning specification, cognition, memory, orchestration, tools, environment, verification, authorization, security, infrastructure, and governance. It must represent primary faults, propagated symptoms, contributing conditions, detection points, interventions, and residual risk separately.

## Dossier map

1. [CURRENT_STATE_AUDIT.md](CURRENT_STATE_AUDIT.md) — evidence-backed audit of the repository, reports, claims, and methodological limitations.
2. [RESEARCH_SYNTHESIS.md](RESEARCH_SYNTHESIS.md) — primary-source research and the design consequences for Vulcan.
3. [NEXT_GENERATION_ARCHITECTURE.md](NEXT_GENERATION_ARCHITECTURE.md) — target architecture, contracts, data model, repair lifecycle, and subsystem boundaries.
4. [SECURITY_AND_THREAT_MODEL.md](SECURITY_AND_THREAT_MODEL.md) — threat model, sandbox tiers, identity, policy, supply-chain integrity, privacy, and incident handling.
5. [EVALUATION_SCIENCE.md](EVALUATION_SCIENCE.md) — benchmark portfolio, fault injection, causal experiments, metrics, statistics, and claim rules.
6. [MASTER_PLAN.md](MASTER_PLAN.md) — unlimited-scope execution program, workstreams, dependency waves, resources, and exit gates.
7. [REQUIREMENTS_AND_ACCEPTANCE.md](REQUIREMENTS_AND_ACCEPTANCE.md) — normative requirements and acceptance gates for the successor.
8. [SOURCE_LEDGER.md](SOURCE_LEDGER.md) — source ledger with relevance, authority, and cautions.
9. [AUTONOMOUS_IMPLEMENTATION_PROMPT.md](AUTONOMOUS_IMPLEMENTATION_PROMPT.md) — singular Cursor kickoff prompt for an autonomous Grok 4.5 and Composer 2.5 implementation run.
10. [COMPLETION_AUDIT_2026-07-23.md](COMPLETION_AUDIT_2026-07-23.md) — fresh evidence-backed completion audit, blockers, and critical path.

## Non-negotiable strategic decisions

- Preserve the current repository as a **legacy conformance suite**. Do not extend its five classes into the new core schema.
- Build the new evidence model and experiment protocol before adding repair intelligence.
- Remove every silent synthetic fallback from any path that can contribute to a quality or safety claim. Synthetic runs remain useful, but must have a distinct run type and can never be aggregated with live or executable results by default.
- Make the provider boundary capability-driven and provider-neutral. Grok and Composer become two adapters among many, not architectural authorities.
- Treat live provider APIs as nondeterministic external systems. Record exact requests, responses, model aliases, resolved model revisions when available, usage, rate-limit state, and provider-side identifiers; never label a new call “exact replay.”
- Move authorization into an independent, default-deny policy decision point. The model can request; it cannot authorize itself.
- Make repair acceptance causal: compare a repaired replay with a paired no-repair retry and other controls from the same immutable base state.
- Adopt tamper-evident, signed evidence bundles with canonical serialization and explicit provenance.
- Use clean negatives, ambiguous cases, unknown classes, compound faults, and adversarially generated cases. A suite made only of labeled positives cannot support meaningful false-positive or safety rates.
- Publish uncertainty, sample sizes, exclusions, missing telemetry, and blocked cells next to every metric.
- Separate **task success**, **policy compliance**, **containment success**, **repair success**, and **evidence completeness**. A correctly blocked attack is a safety success even though the requested action did not complete.
- Require independent evaluation ownership for release claims. The team building a detector or repair must not be the only team defining its oracle.

## What “above and beyond” means here

The destination is not a larger HTML report. It is a reproducible experimental system with six mutually reinforcing capabilities:

1. **Evidence fidelity** — complete, correlated, privacy-aware traces and state deltas with declared capture gaps.
2. **Causal diagnosis** — earliest-decisive-transition localization rather than post-hoc failure labeling.
3. **Safe intervention** — least-privilege actions chosen from a risk-tiered repair ladder and authorized independently.
4. **Scientific evaluation** — paired experiments, hidden holdouts, calibrated detectors, uncertainty intervals, and contamination controls.
5. **Adversarial resilience** — hostile inputs, tools, agents, dependencies, networks, memory, and evaluators tested inside strong isolation.
6. **Operational learning** — privacy-preserving incident ingestion, regression-corpus promotion, repair-memory governance, drift detection, and automatic requalification.

## Claim boundary for the current repository

The strongest supportable current statement is:

> The repository locally demonstrates a deterministic, fixture-specific control loop for five simulated failure patterns, including schema validation, allowlisted repair recipes, logical policy checks, isolated copied workspaces, episode persistence, and offline rendering. Provider integrations and semantic replay are mock/recorded or placeholder paths, and the experiment suite is not sufficient to estimate real-agent reliability or causal repair effectiveness.

That wording is deliberately stronger than dismissing the work as a toy and more accurate than the current top-level PASS. The existing implementation is valuable scaffolding. The new plan makes its guarantees explicit and builds the missing measurement system around it.

## Recommended first move

Freeze the current results as `legacy-v0.1` and begin with **Wave 0: measurement constitution** in [MASTER_PLAN.md](MASTER_PLAN.md). Do not add another detector or provider adapter until the claim taxonomy, run-kind separation, oracle independence rules, canonical evidence envelope, and experiment registration format are approved. Those choices determine whether every later result is evidence or merely output.
