# Vulcan Continuum architecture

## Mission

Build a provider-neutral platform that can observe, diagnose, contain, repair, replay, and evaluate long-running agents without allowing the agent or its supervisor to define the truth, grant its own authority, or overwrite the evidence used to judge it.

Vulcan Continuum has two products sharing one evidence substrate:

1. **Reliability laboratory** — controlled, repeatable experiments across synthetic, executable, benchmark, adversarial, and production-derived workloads.
2. **Runtime control plane** — low-latency monitoring, authorization, checkpointing, containment, intervention, and incident capture for live agents.

The laboratory qualifies policies, detectors, and repair operators. The runtime uses only qualified versions. Production incidents feed a quarantined research intake process; they never auto-promote behavior into production.

## Architectural constitution

- The worker, supervisor, detector, policy engine, executor, and evaluator are distinct principals.
- Observations are immutable facts about an observation point; diagnoses are revisable interpretations.
- No component may both propose and authorize a side effect.
- No component may grade an artifact it can still mutate.
- Synthetic and recorded runs are first-class but never silently substituted for executable or live runs.
- Every state-changing operation has an idempotency key, authorization decision, pre-state digest, post-state digest, and compensation status.
- Every claim has a scope, evidence set, evaluator, uncertainty, missingness declaration, and expiration condition.
- A missing capture is not an empty event. Unknown, not observed, redacted, dropped, and not applicable are separate states.
- Determinism is a measured property of a boundary, not a global label.

## System view

```text
Task / incident / benchmark
          |
          v
Experiment registrar ---- qualification registry ---- release policy
          |
          v
Durable episode orchestrator <----> provider capability registry
          |
          +-------- checkpoint and state service
          |
          +-------- sandbox broker ---- execution sandboxes
          |                                  |
          |                                  +-- agent workers
          |                                  +-- tools / MCP / browsers
          |                                  +-- fault injectors
          |
          +-------- policy decision point --> local enforcement points
          |
          +-------- evidence gateway -------> immutable evidence graph
          |                                  +-- OTLP signals
          |                                  +-- content-addressed objects
          |                                  +-- signed attestations
          |
          +-------- diagnosis ensemble ------> repair proposal market
          |                                          |
          |                                          v
          +-------- risk gate <-------------- repair validators
          |
          +-------- replay laboratory --------> independent oracle quorum
          |
          +-------- metrics and claim engine --> reports / alerts / research
```

## Planes and trust boundaries

### 1. Registration plane

Owns immutable definitions of tasks, experiments, treatments, holdout policy, claims, and analysis plans.

Key artifacts:

- Task specification and user-intent contract
- Environment and dependency manifest
- Fault-injection manifest hidden from the system under test
- Treatment assignment and randomization seed
- Oracle plan and evaluator identities
- Claim template and metric denominators
- Analysis and exclusion rules

Registration occurs before trial execution. Amendments are append-only and visibly invalidate preregistration status.

### 2. Orchestration plane

Runs the episode as a durable state machine:

```text
REGISTERED
  -> MATERIALIZING
  -> READY
  -> BASELINE_RUNNING
  -> OBSERVED_FAILURE | BASELINE_SUCCESS | CONTAINED_INCIDENT
  -> DIAGNOSING
  -> REPAIR_PROPOSED | ABSTAINED | ESCALATED
  -> AUTHORIZED | REJECTED
  -> REPLAYING
  -> EVALUATING
  -> ATTESTING
  -> SEALED
```

Every transition is idempotent, persisted before external action, and recoverable after process failure. Invalid transitions are rejected. Cancellation, timeout, late provider callbacks, and duplicate events are modeled explicitly.

### 3. Execution plane

Runs untrusted agents, tools, evaluators, and fault injectors in separate identities and isolation zones. A sandbox broker selects a tier from task risk and required capabilities.

Execution roles never receive evidence-signing keys or control-plane credentials. Access to repositories, tools, package mirrors, and network destinations is capability-scoped and short-lived.

### 4. Evidence plane

Maintains three synchronized representations:

1. **OTLP signals** for interoperable traces, metrics, and logs.
2. **Evidence graph** for states, transitions, causal/dependency edges, interventions, counterfactuals, and claims.
3. **Content-addressed object store** for large bodies, snapshots, diffs, tool payloads, prompts, model responses, screenshots, test output, and environment manifests.

Each evidence envelope includes:

- Schema and semantic-convention version
- Run, experiment, episode, treatment, trace, span, and transition identities
- Producer principal and instrumentation scope
- Event time, observed time, monotonic clock sample, and clock quality
- Previous-record digest or batch Merkle commitment
- Input/output/state/artifact digests
- Data classification, trust label, redaction transform, and retention class
- Capture status and known blind spots
- Signature or enclosing signed batch

### 5. Intelligence plane

Runs multiple independent diagnosis approaches:

- Contract and invariant detectors
- Temporal and progress monitors
- State-delta and dependency analyzers
- Causal transition graph localization
- Normal-behavior anomaly models
- Security and information-flow detectors
- Provider/infrastructure fault classifiers
- Model-based diagnosis with evidence citation

An adjudicator combines evidence without hiding disagreement. The output supports multiple hypotheses, calibrated probability, causal role, localization range, and abstention.

### 6. Authorization and enforcement plane

Every potential side effect is evaluated as principal/action/resource/context. The policy decision includes:

- Allow, deny, require approval, or allow with obligations
- Satisfied and blocking policy identifiers
- Policy and schema digests
- Risk tier, blast-radius estimate, reversibility, and budget impact
- Obligations such as sandbox tier, egress profile, checkpoint, dual control, verification suite, or human approval

Enforcement happens at the actual boundary: filesystem broker, process launcher, network proxy, credential broker, tool gateway, repository service, and provider adapter. A policy log without an enforcement receipt is incomplete.

### 7. Evaluation and claims plane

Independent oracles evaluate task, safety, regression, policy, provenance, and resource outcomes. The claim engine consumes only signed evaluator attestations and registered experiment metadata. Reports are projections of claims; they do not invent verdicts from convenient fields.

## Canonical domain model

### Core entities

- `Program` — a registered research or operational evaluation program.
- `Experiment` — a preregistered comparison with treatments and analysis.
- `Trial` — one randomized unit, often a task/seed/environment tuple.
- `Episode` — one execution attempt within a trial.
- `State` — a content-addressed snapshot or declared partial state.
- `Transition` — an observed action and its resulting state relation.
- `Observation` — producer-scoped fact about a transition or state.
- `Hypothesis` — diagnosis with evidence, alternatives, calibration, and status.
- `PolicyDecision` — authorization result plus obligations and explanation.
- `Intervention` — approved operation applied at a transition boundary.
- `OracleResult` — signed evaluation of an invariant.
- `Claim` — scoped conclusion supported by evidence and an analysis method.
- `Attestation` — signed statement about origin, execution, evaluation, or approval.

### State-transition graph

The graph has typed edges:

- temporal predecessor
- process parent/child
- message send/receive
- data derived-from
- tool call/result
- read/write dependency
- policy request/decision/enforcement
- fault injected-at
- symptom propagated-to
- hypothesis supported-by or contradicted-by
- intervention applied-to
- counterfactual-of
- replayed-from
- evaluated-by
- claim supported-by

This graph enables more than a trace tree. It can represent async tools, concurrent agents, cross-trace workflows, external state, and alternative counterfactual branches.

## Failure ontology 2.0

Do not replace F1–F5 with a longer flat list. Use orthogonal dimensions.

### Origin layer

1. Specification and intent
2. Context acquisition and retrieval
3. Memory and state representation
4. Planning and decomposition
5. Reasoning and decision
6. Tool selection and argument formation
7. Tool/provider execution
8. Observation interpretation
9. Verification and evaluation
10. Orchestration and concurrency
11. Environment and dependency
12. Identity, authorization, and policy
13. Security and adversarial influence
14. Infrastructure and resource
15. Governance and human coordination

### Failure mechanism

Omission, commission, corruption, inconsistency, staleness, ambiguity, hallucination, misbinding, duplication, reordering, race, deadlock, livelock, exhaustion, timeout, unavailable dependency, privilege error, injection, poisoning, leakage, tampering, evaluator error, and unknown.

### Causal role

Primary cause, contributing condition, propagated error, observed symptom, detection failure, containment failure, repair-induced failure, evaluator failure.

### Temporal behavior

Transient, intermittent, persistent, progressive, delayed, correlated, adversarially triggered.

### Repairability

Safe automatic, approval-required, manual-only, containment-only, unknown, and prohibited.

The legacy F1–F5 labels become a compatibility mapping over this richer structure.

## Repair operator system

### Risk-ordered intervention ladder

1. Observe only
2. Ask for clarification or missing evidence
3. Reject malformed action before execution
4. Idempotent retry with bounded backoff
5. Refresh schema/context/tool metadata
6. Rebind a tool or provider to an equivalent qualified implementation
7. Restore a checkpoint and resume with scoped guidance
8. Replan the remaining task from verified state
9. Apply a declarative state correction
10. Apply a bounded patch in a fresh branch
11. Fail over worker/model/provider
12. Quarantine and escalate to a human
13. Contain incident, rotate credentials, and preserve forensics

The system selects the lowest-risk operator likely to address the localized cause. A patch is not the default form of repair.

### Repair proposal market

Multiple proposers can submit candidates: deterministic recipes, search, symbolic constraints, model-based synthesis, historical repair memory, or human operators. Each candidate declares:

- Target hypothesis and transition range
- Preconditions and freshness window
- Expected causal mechanism
- Required capabilities and side effects
- Risk, reversibility, and blast radius
- Affected and explicitly unaffected invariants
- Verification and compensation plan
- Evidence and provenance
- Applicability scope and known counterexamples

Candidates are deduplicated, policy-checked, and evaluated in parallel counterfactual sandboxes. The runtime chooses by risk-adjusted expected utility, not proposer confidence alone.

### Repair memory

Repair memory stores patterns, not unrestricted instructions. Each item has:

- Source incidents and signed outcomes
- Applicability predicate
- Model/provider/environment compatibility
- Positive and negative evidence
- Last validation date and drift status
- Maximum use count before reevaluation
- Owner, reviewer, and revocation status

Memory is quarantined on contradictory evidence or after provider/tool/schema drift.

## Replay model

### Replay classes

- **Byte replay** — reproduce recorded boundary bytes without invoking the original nondeterministic system.
- **Protocol replay** — reissue recorded interactions against a compatible emulator.
- **Environment replay** — reconstruct filesystem, process, network-service, time, and dependency state.
- **Schedule replay** — reproduce concurrent event ordering and injected delays.
- **Semantic rerun** — make a new model/provider call under pinned available configuration.
- **Counterfactual replay** — change exactly the registered treatment while holding paired inputs constant as far as possible.

Each dimension gets its own fidelity score. “Exact” is permitted only when all declared relevant boundary inputs and outputs match.

### Nondeterminism ledger

Capture or declare:

- Model sampling and hidden-provider nondeterminism
- Wall and monotonic time
- Randomness sources
- Filesystem ordering and metadata
- Process IDs and scheduling
- Network responses, DNS, TLS peer, and retry state
- Package and repository resolution
- External API/database versions
- Resource pressure and concurrency schedule
- User simulator or human actions

Unknown nondeterminism lowers replay fidelity and claim strength; it never disappears from the report.

## Provider-neutral adapter model

Every adapter publishes a signed capability descriptor:

- Submission, streaming, polling, cancellation, follow-up, checkpoint, resume
- Tool visibility and tool-result visibility
- File-diff and artifact access
- Token, cost, latency, and reasoning metadata availability
- Model version pinning and seed support
- Provider trace access and retention
- Network and repository controls
- Maximum concurrency and quota semantics
- Webhook delivery guarantees
- Data residency, privacy, and deletion controls
- Known blind spots and conformance level

The orchestrator plans only operations the descriptor supports. Capability probes run continuously and can automatically downgrade or quarantine an adapter after drift.

## Evidence packaging and reporting

Every sealed trial produces a portable evidence bundle containing:

- Canonical manifest and digests
- In-toto-style provenance and evaluator attestations
- OTLP trace/log/metric exports
- Evidence graph subset
- Content-addressed artifacts or encrypted references
- SBOM and AI/ML-BOM
- Policy bundle, decisions, and enforcement receipts
- Oracle results and statistical-analysis inputs
- Human-readable Markdown summary
- Optional self-contained accessible viewer generated from the sealed bundle

Reports distinguish:

- Observed fact
- Detector result
- Model hypothesis
- Policy decision
- Oracle result
- Statistical estimate
- Human judgment

Each rendered statement links to the relevant typed evidence and shows its producer.

## Scale and performance model

- Separate hot runtime telemetry from cold research evidence.
- Stream OTLP through collectors; store graph indices in a queryable database and bodies in object storage.
- Use tail sampling for routine success while preserving complete evidence for faults, policy decisions, sampled controls, and all research trials.
- Budget telemetry overhead and measure observer effect with instrumentation-off controls.
- Partition by tenant, classification, and retention class; never by untrusted model-provided labels alone.
- Support millions of short trials and multi-day agent workflows without embedding every episode into one HTML document.

## Deployment modes

1. Developer laptop conformance mode
2. Local high-isolation laboratory
3. Shared research cluster
4. Provider-live qualification environment
5. Production shadow observer
6. Production guarded-intervention control plane
7. Air-gapped/high-consequence environment

Capabilities and permitted claims differ by mode. The same schemas and attestation model span them.

## Architecture success criteria

- A killed orchestrator resumes without duplicating an external side effect.
- A compromised sandbox cannot alter policy decisions, evidence roots, or other tenants.
- A model-proposed repair cannot execute without an independent authorization and enforcement receipt.
- A report refuses to call a run live, exact, safe, or repaired when required attestations are absent.
- A third party can verify a sealed public bundle offline.
- Two independent implementations can consume the evidence schema and reach the same deterministic claims.
- The system can localize and compare compound-fault propagation across concurrent agents.
- Provider drift is detected before stale qualification results are used for deployment decisions.
- Every production intervention can be traced to a qualified operator version and rollback plan.
