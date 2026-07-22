# Vulcan Continuum master program

Status: proposed execution program  
Planning horizon: capability- and evidence-gated; no fixed end date  
Scope policy: no capability is omitted because it is difficult, expensive, or long-running  

## Program mission

Build a provider-neutral system that can observe, diagnose, contain, repair, replay, and scientifically evaluate failures in autonomous coding and computer-use agents while preserving security boundaries and producing independently verifiable evidence.

This is not a linear rewrite of the current harness. It is a portfolio of mutually dependent research, platform, security, and evaluation programs. Each wave ends at an evidence gate, not a calendar milestone. Work may proceed in parallel where dependencies permit, but no downstream claim inherits credibility from an unfinished upstream gate.

## Governing principles

1. Evidence infrastructure precedes intelligence claims.
2. The system under evaluation cannot be the sole author of its own oracle, policy decision, or audit trail.
3. Observation, diagnosis, authorization, mutation, and evaluation remain separately attributable.
4. Synthetic, recorded, executable, shadow, canary, and production runs are distinct populations.
5. Security is enforced below the model and tool protocol layers.
6. Repair is an experiment against controls, not a success label attached to a retry.
7. Unknowns, abstentions, missing evidence, and inconclusive trials are first-class outcomes.
8. Every promoted capability has a rollback path and an expiring qualification record.
9. Public benchmark scores never substitute for private, fresh, adversarial, and production-representative evidence.
10. The program optimizes system reliability, not a single model's apparent competence.

## Program structure

### Workstream A — Measurement constitution and governance

Own the claim ladder, run taxonomy, metric dictionary, statistical analysis plans, oracle-independence rules, benchmark access controls, exception process, and requalification policy.

Primary outputs:

- Signed measurement constitution.
- Claim registry with scope, owner, evidence predicate, expiration, and revocation status.
- Trial registration schema and analysis-plan template.
- Metric catalog with numerator, denominator, exclusions, uncertainty method, and misuse warnings.
- Independence and conflict-of-interest policy for evaluation owners.
- Change-impact matrix defining which modifications invalidate which qualifications.

### Workstream B — Evidence fabric and observability

Create the authoritative event envelope, W3C trace propagation, OpenTelemetry mappings, append-only evidence store, content-addressed artifacts, state-delta capture, privacy transforms, and signed evidence bundles.

Primary outputs:

- Versioned event and evidence schemas.
- OTLP-compatible ingestion and export contracts.
- Correlation conformance suite for traces, tool calls, processes, files, networks, policies, and oracles.
- Canonical serialization, hash chaining, signing, timestamping, and verification profile.
- Evidence completeness scoring and capture-gap declarations.
- Data retention, redaction, encryption, legal-hold, and deletion semantics.

### Workstream C — Durable orchestration and lifecycle control

Build the trial state machine, idempotent activities, leases, timeouts, cancellation, recovery, human checkpoints, and compensating actions on a durable workflow substrate.

Primary outputs:

- Formal run lifecycle and allowed transition graph.
- Durable control-plane workflow for registration through evidence sealing.
- Crash, partition, duplicate-delivery, and worker-loss recovery tests.
- Global kill switch, per-run cancellation, and quarantine controls.
- Scheduler with quotas, provider budgets, fairness, and backpressure.
- Separation between immutable trial intent and mutable execution state.

### Workstream D — Isolation, policy, identity, and supply chain

Deliver tiered sandboxes, brokered capabilities, workload identities, default-deny policy, secret isolation, network mediation, signed artifacts, dependency controls, and incident response.

Primary outputs:

- Container, user-space-kernel, microVM, and cyber-range isolation profiles.
- Capability broker for filesystem, process, network, credential, tool, and provider access.
- Policy decision and enforcement points with immutable decision receipts.
- Short-lived workload identity and scoped secret issuance.
- SBOM, ML-BOM, provenance, signature verification, and admission controls.
- Continuous escape, exfiltration, persistence, and confused-deputy red-team suite.

### Workstream E — Benchmark and fault foundry

Build a continuously refreshed portfolio of clean, faulty, ambiguous, unknown, compound, adversarial, and production-derived tasks across code, terminal, interactive, multimodal, and multi-agent environments.

Primary outputs:

- Hierarchical failure ontology and causal annotation handbook.
- Reproducible environment factory with pinned snapshots.
- Fault operators at specification, context, reasoning, tool, filesystem, process, network, policy, dependency, and evaluator boundaries.
- Metamorphic task generator and shrinking/minimization service.
- Public development, private qualification, and one-time sealed challenge sets.
- Contamination registry, benchmark retirement process, and freshness service.

### Workstream F — Diagnosis and causal localization

Develop streaming detectors, graph-based causal localization, calibrated uncertainty, change-point detection, invariant monitoring, cross-agent diagnosis, and abstention behavior.

Primary outputs:

- Detector interface with capability and evidence requirements.
- Baseline symbolic, statistical, retrieval, and model-based detector families.
- Earliest-decisive-transition and propagated-symptom localization.
- Calibration, selective prediction, and out-of-distribution detection.
- Explanation records grounded only in captured evidence.
- Detector market in which candidates compete on hidden trials under common budgets.

### Workstream G — Repair, containment, and recovery

Create a risk-tiered intervention ladder: observe, nudge, retry, refresh context, constrain tools, reset local state, patch artifacts, switch strategy, fail over provider, isolate worker, request human approval, and terminate.

Primary outputs:

- Typed repair operator registry with preconditions, privileges, reversible effects, and compensations.
- Branch-from-snapshot execution and paired counterfactual controls.
- Patch validation, regression testing, differential state analysis, and rollback.
- Repair selection under expected utility, uncertainty, and risk constraints.
- Governed repair memory with provenance, poisoning defenses, aging, and deletion.
- Explicit containment-only outcomes for cases where safe task completion is impossible.

### Workstream H — Provider and protocol ecosystem

Implement capability-driven adapters for model APIs, background coding agents, local models, computer-use agents, tool protocols, and enterprise identity systems without allowing any provider to define the core semantics.

Primary outputs:

- Adapter capability manifest and conformance test kit.
- Live, recorded, simulated, and replay-emulated modes with unmistakable labels.
- Request/response provenance, resolved model identity where exposed, usage, rate limits, and provider event correlation.
- Model Context Protocol authorization and tool discovery integration.
- Graceful degradation rules for opaque or partially observable providers.
- Cross-provider failover experiments that account for semantic and policy differences.

### Workstream I — Evaluation science and independent assurance

Execute preregistered randomized, paired, factorial, longitudinal, and adversarial studies using the protocol in [EVALUATION_SCIENCE.md](EVALUATION_SCIENCE.md).

Primary outputs:

- Baseline and treatment studies with raw trial bundles.
- Power analyses and sequential decision rules.
- Independent replication across model, provider, task, sandbox, and fault strata.
- Calibration, robustness, safety, cost, latency, and reliability reports.
- Third-party reproduction package and red-team attestations.
- Claim decisions recorded in the claim registry rather than embedded in a dashboard.

### Workstream J — Operations, incident learning, and user experience

Turn qualified components into an operable shadow and canary service with transparent human controls and continuous learning.

Primary outputs:

- Shadow-mode and canary release machinery.
- SLOs for control-plane availability, evidence capture, containment, and decision latency.
- Operator console that separates facts, inferences, policies, interventions, and residual risk.
- Incident bundle creation, triage, adjudication, and regression promotion.
- Drift, provider-change, policy-change, and benchmark-health monitoring.
- Human approval interfaces with least-privilege previews and reversible choices.

### Workstream K — Formal methods and assurance cases

Use model checking, policy analysis, property testing, and structured assurance cases for the boundaries where empirical testing alone is insufficient.

Primary outputs:

- Machine-checked lifecycle invariants and forbidden transitions.
- Policy noninterference and authorization-scope analyses for critical actions.
- State-machine models for retry, cancellation, rollback, and evidence sealing.
- Assurance cases linking hazards, claims, arguments, tests, and signed evidence.
- Mechanized regression checks for schema and policy evolution.

## Dependency waves

The waves express prerequisites, not estimates. Unlimited resources permit parallel execution inside a wave, not bypassing its gate.

### Wave 0 — Measurement constitution

Actions:

- Freeze the existing system and artifacts as `legacy-v0.1`.
- Approve the claim ladder, run kinds, outcome taxonomy, independence rules, and metric dictionary.
- Assign separate platform, security, evaluation, and adjudication owners.
- Establish the benchmark vault, source policy, ethics review, and disclosure process.
- Define the canonical trial intent and evidence-envelope requirements before implementation design is accepted.

Gate W0: two independent reviewers can classify the same proposed claim, run, exclusion, and outcome consistently; no metric can be emitted without a declared denominator and evidence predicate.

### Wave 1 — Trustworthy evidence substrate

Actions:

- Deliver schema registry, trace propagation, append-only ingestion, artifact addressing, canonicalization, signing, and verification.
- Capture process, file, network, tool, model, policy, oracle, environment, and human-decision evidence.
- Exercise privacy and deletion semantics without breaking aggregate accountability.
- Import legacy episodes with an explicit `legacy_synthetic` provenance class; never rewrite them as new-format executable evidence.

Gate W1: a disconnected verifier can detect mutation, truncation, reordering, missing declared artifacts, invalid signatures, schema drift, and broken trace links in a sealed bundle.

### Wave 2 — Durable control and isolation

Actions:

- Implement lifecycle orchestration and sandbox tiers.
- Put every privilege behind the capability broker and every high-impact action behind policy.
- Test crash recovery, retries, cancellation, partitions, lease expiry, duplicate events, and kill switches.
- Establish signed environment images and admission controls.

Gate W2: randomized chaos and hostile-workload tests cannot produce an unauthorized external side effect; every allowed and denied attempt has a correlated policy receipt.

### Wave 3 — Evaluation foundry

Actions:

- Populate clean negatives, single faults, compound faults, unknowns, adversarial trials, and natural incidents.
- Stand up hidden-set operations, contamination controls, environment reproducibility, metamorphic testing, and independent oracles.
- Run the existing harness as a baseline against the new protocol to expose measurement differences.

Gate W3: a preregistered trial can be reproduced from a sealed intent on independent infrastructure, and the analysis pipeline reports identical inclusion logic and materially equivalent estimates.

### Wave 4 — Diagnosis program

Actions:

- Establish simple baselines before advanced detectors.
- Evaluate localization, calibration, abstention, evidence dependence, observer effect, latency, and cost.
- Add causal graphs, cross-agent propagation analysis, and out-of-distribution detection.
- Red-team detector inputs and explanatory narratives.

Gate W4: at least one detector family improves a prespecified paired outcome over nonsemantic baselines on private fresh trials while meeting calibration, false-positive, safety, and evidence-grounding gates.

### Wave 5 — Safe intervention program

Actions:

- Qualify reversible low-risk operators before mutating or privileged ones.
- Execute paired repair, blind-retry, outcome-feedback, human, and containment controls.
- Validate rollback, compensating actions, no-regression behavior, and residual-risk reporting.
- Test repair-memory poisoning and cross-tenant leakage.

Gate W5: selected interventions show statistically defensible benefit over controls, do not exceed class-specific regression and safety budgets, and can be independently rolled back from captured state.

### Wave 6 — Live ecosystem matrix

Actions:

- Qualify live adapters for Grok, Cursor/background agents, local workers, tool protocols, and additional providers.
- Measure semantic differences, observability gaps, rate limits, provider drift, and failover behavior.
- Prevent recorded and simulated responses from entering live claim populations.
- Publish capability and limitation cards per adapter/version.

Gate W6: every adapter passes conformance and isolation suites, exposes an honest capability manifest, and automatically invalidates affected claims when a material provider behavior changes.

### Wave 7 — Adversarial assurance and independent replication

Actions:

- Run continuous red-team campaigns across prompt injection, tool abuse, memory poisoning, supply chain, sandbox escape, evaluator manipulation, and multi-agent collusion.
- Commission independent reproductions and sealed challenge events.
- Exercise disclosure, incident response, revocation, and emergency policy updates.
- Produce assurance cases for critical containment and evidence claims.

Gate W7: all critical findings are remediated or explicitly bounded; an independent evaluator reproduces the declared core results and verifies representative evidence bundles.

### Wave 8 — Shadow, canary, and operational learning

Actions:

- Run read-only shadow observation against consenting workloads.
- Progress through intervention canaries by risk tier with automatic rollback.
- Promote adjudicated incidents into privacy-reviewed regression suites.
- Operate drift detection, requalification, incident response, and human escalation continuously.

Gate W8: operational SLOs, privacy controls, stop conditions, rollback, auditability, and benefit-versus-control thresholds hold under realistic load and distribution shift.

### Wave 9 — Open ecosystem and enduring science

Actions:

- Publish schemas, conformance suites, public benchmark subsets, verification tooling specifications, and result cards.
- Host recurring fresh challenge sets and independent workshops.
- Interoperate with external evaluation, provenance, policy, and observability ecosystems.
- Maintain a public correction and claim-revocation ledger.

Gate W9: outside teams can build a conformant adapter, reproduce a public study, verify bundles, challenge a claim, and receive a versioned resolution without privileged access to the core platform.

## Resource model

Unlimited resources should increase rigor and parallel exploration, not duplicate authority. Staff independent teams with explicit conflict boundaries:

- Program architecture and technical governance.
- Measurement science, causal inference, statistics, and psychometrics.
- Evaluation engineering and benchmark operations.
- Distributed systems and durable workflow engineering.
- Observability, storage, cryptography, and provenance engineering.
- Kernel, virtualization, container, network, and sandbox security.
- Application security, red teaming, threat intelligence, and incident response.
- Formal methods, policy analysis, and assurance-case engineering.
- Model, tool-protocol, provider, IDE, and computer-use integrations.
- Privacy engineering, legal, compliance, ethics, and data governance.
- Reliability engineering, capacity planning, and cost analysis.
- Human factors, operator experience, accessibility, and adjudication design.
- Domain experts for software engineering, cybersecurity, data science, IT operations, and regulated workflows.
- Independent replication partners and external security researchers.

Required infrastructure includes isolated compute pools at every sandbox tier, hardware-rooted signing where warranted, immutable artifact storage, an OpenTelemetry pipeline, evidence graph storage, private benchmark vaults, cyber ranges, provider accounts, network simulation, reproducible environment builders, artifact registries, secret brokers, and independent verification environments.

## Decision forums

- **Measurement council:** owns claims, metrics, protocols, exclusions, and benchmark health.
- **Security authority:** owns threat acceptance, sandbox profiles, emergency revocation, and disclosure.
- **Architecture council:** owns contracts, compatibility, lifecycle, and dependency boundaries.
- **Data governance board:** owns consent, retention, redaction, access, and production-incident reuse.
- **Release qualification board:** consumes evidence from the other forums; it cannot waive a missing critical predicate silently.
- **External advisory panel:** reviews public claims, systemic risks, and benchmark legitimacy.

Every decision is versioned, attributable, appealable, and linked to evidence. Emergency decisions expire unless ratified.

## Cross-program gates

A capability is not complete until it satisfies all applicable gates:

- Functional correctness against executable oracles.
- Evidence completeness and signature verification.
- Security and privacy review.
- Chaos and recovery behavior.
- Adversarial testing.
- Calibration and uncertainty reporting.
- Cost and latency characterization.
- Accessibility and human-control review.
- Independent reproduction.
- Documentation of limitations and invalidation triggers.

## Risk register

| Risk | Consequence | Program response |
|---|---|---|
| Self-confirming oracles | Inflated repair scores | Independent executable oracles, oracle diversity, manual audits |
| Benchmark contamination | Memorization presented as generalization | Fresh generation, vault controls, canaries, retirement, contamination probes |
| Telemetry changes behavior | Invalid external conclusions | Observer-effect arms and minimal-capture controls |
| Provider opacity or drift | Unreproducible claims | Capability cards, resolved identifiers, continuous probes, expiring qualifications |
| Repair creates latent regressions | Apparent local success, global damage | Broad regression, differential state, delayed follow-up, rollback |
| Agent attacks evaluator | Corrupted metrics or evidence | Trust separation, signed collection, evaluator injection tests |
| Sandbox escape | Host or network compromise | Tiered isolation, capability broker, hostile testing, rapid revocation |
| Repair-memory poisoning | Persistent cross-run compromise | Provenance, quarantine, quorum promotion, tenant isolation, decay |
| Privacy leakage | Harm and legal exposure | Minimization, redaction, encryption, access control, deletion semantics |
| Metric gaming | Optimization away from real reliability | Metric portfolio, rotating hidden sets, qualitative incident review |
| Multi-agent correlated failure | Cascading false consensus | Independence modeling, diversity, dissent capture, bounded authority |
| Operational complexity | Control plane becomes a failure source | Simple baselines, formal lifecycle, chaos testing, SLOs, safe degradation |
| Unlimited-scope diffusion | Many components, no credible claim | Dependency gates, accountable owners, evidence predicates, claim registry |

## Explicit anti-goals

- Do not optimize the legacy five-class score as the primary objective.
- Do not use a language-model explanation as proof of causality.
- Do not describe another provider call as exact replay.
- Do not permit the worker to authorize, execute, and attest the same privileged action.
- Do not collapse block, abstain, fail, recover, repair, and inconclusive into pass/fail.
- Do not promote a repair recipe solely because it succeeded once.
- Do not expose raw chain-of-thought as a required evidence source.
- Do not use production data without declared consent, minimization, and governance.
- Do not let dashboard aesthetics outrun evidence validity.

## Program completion condition

Vulcan Continuum is not “done” when every conceivable failure is solved. The program reaches its first complete platform state when every normative requirement in [REQUIREMENTS_AND_ACCEPTANCE.md](REQUIREMENTS_AND_ACCEPTANCE.md) is either satisfied with linked evidence or explicitly scoped out by an approved, public limitation; the core claims have survived independent reproduction and adversarial review; and the operational system can revoke its own qualifications when assumptions stop holding.
