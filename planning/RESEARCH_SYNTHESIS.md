# Cutting-edge research synthesis

## Research method

Research was performed against primary standards, official project documentation, government guidance, and original papers available as of 2026-07-21. Preprints are treated as directional evidence, not settled fact. Product documentation is treated as evidence of interface and stated behavior, not independent proof of security or efficacy.

## Synthesis

The field is converging on six ideas that should define the next Vulcan generation:

1. Agent reliability is a **trajectory and state-transition problem**, not only an end-state grading problem.
2. Recovery should localize the earliest decisive error and replay only the causally affected suffix.
3. Safety requires external authorization and real containment; prompt instructions are not a security boundary.
4. Static benchmarks and hand-authored fixtures are insufficient. Evaluation needs fresh, mutated, adversarial, and real-world distributions.
5. Observability should use standard telemetry transports while keeping a richer, signed evidence graph as replay authority.
6. Repair claims require controlled counterfactuals and uncertainty, not a before/after anecdote.

## Agent failure diagnosis and repair

### Production evidence favors lightweight, grounded intervention

[Wink](https://arxiv.org/abs/2602.17037) reports a taxonomy derived from production coding-agent traffic: specification drift, reasoning problems, and tool-call failures. It describes asynchronous interventions and reports production-scale evaluation rather than only synthetic tasks.

Design consequence:

- Add a low-cost runtime monitor that can nudge or stop without rewriting the agent.
- Make specification drift a first-class category; the current F1–F5 taxonomy omits it.
- Separate a “nudge” from a repair. A nudge changes future behavior but does not mutate state.
- Evaluate interventions on tokens, turns, human interruptions, and downstream success, not task success alone.

### Modular taxonomies expose propagation

[AgentErrorBench and AgentDebug](https://arxiv.org/abs/2509.25370) organize failures across memory, reflection, planning, action, and system operations and focus on root-cause isolation in cascading trajectories.

Design consequence:

- Represent the layer where an error originated separately from where it was observed.
- Store propagation edges and contributing conditions.
- Train and evaluate localization on blinded, annotated trajectories rather than fixture identifiers.
- Add memory, reflection, planning, and system-level faults to the corpus.

### Stage attribution should precede repair

[STAR](https://arxiv.org/abs/2605.15581) decomposes an RCA workflow into evidence, hypothesis, analysis, and decision stages, then uses counterfactual candidate evaluation to localize a decisive faulty stage.

Design consequence:

- Define typed stage contracts for specification, context acquisition, planning, action selection, tool execution, observation integration, verification, and decision.
- Require stage-local invariants and stage-specific repair operators.
- Compare candidate repairs by replaying from the earliest affected checkpoint, while still rerunning all safety-critical downstream verification.

### Dependency graphs and repair memory are promising, but must be governed

[AgentTether](https://arxiv.org/abs/2607.06273) models transition units and a dependency-aware critical transition graph, then uses cross-iteration repair memory and guarded runtime intervention.

Design consequence:

- Build a causal trajectory graph over typed state transitions, tool/data dependencies, policy decisions, and external side effects.
- Keep repair memory separate from model context and policy. Every memory item needs provenance, scope, expiry, confidence, and a revocation path.
- Evaluate cross-model transfer and negative transfer. A remembered repair that helps one model or repository can harm another.

### Multi-agent failures need their own injection model

[MAS-FIRE](https://arxiv.org/abs/2602.19843) proposes 15 multi-agent fault types and non-invasive injection through prompt modification, response rewriting, and message routing changes. It reports that workflow topology can materially affect fault tolerance.

Design consequence:

- Add inter-agent omissions, duplication, reordering, equivocation, stale messages, role confusion, consensus failure, malicious peer behavior, and shared-memory poisoning.
- Treat topology and orchestration policy as experimental factors.
- Add Byzantine and partial-failure scenarios; do not assume every subagent is honest or simultaneously available.

## Benchmarks and external validity

### Realistic long-horizon environments remain difficult

[Terminal-Bench 2.0](https://arxiv.org/abs/2601.11868) contains 89 realistic terminal tasks with executable tests and reports frontier performance below 65% in its evaluation. [SWE-bench](https://arxiv.org/abs/2310.06770) established repository-level issue resolution; [SWE-bench-Live](https://arxiv.org/html/2505.23419v2) adds continuously refreshed real-world issues; [SWE-Bench Pro](https://arxiv.org/abs/2509.16941) targets longer enterprise-like tasks. [OSWorld](https://arxiv.org/abs/2404.07972) demonstrates execution-based evaluation across real computer environments.

Design consequence:

- Build an adapter that can import external benchmark tasks into the same evidence and policy model.
- Use Terminal-Bench, SWE-bench variants, and OSWorld as external-validation suites, not training fixtures.
- Preserve human solution, environment build, and test-oracle provenance.
- Maintain private and time-split holdouts so public benchmark optimization cannot masquerade as general reliability.

### Interactive reliability requires repeated-trial metrics

[τ-bench](https://arxiv.org/abs/2406.12045) evaluates tool-agent-user interaction against final database state and introduces `pass^k`, which measures consistent success across repeated trials. [τ²-bench](https://arxiv.org/abs/2506.07982) extends evaluation to dual-control tasks where users and agents both act.

Design consequence:

- Include conversational clarification, policy adherence, and user-dependent state changes.
- Report both chance-of-at-least-one success and probability of repeated reliable success; they answer opposite operational questions.
- Treat final state, conversation quality, side effects, and policy compliance as separate oracles.

### Benchmark form itself changes performance

[Saving SWE-Bench](https://arxiv.org/abs/2510.08996) reports performance changes when formal issue statements are transformed into more realistic user-style requests.

Design consequence:

- Mutate instruction style, ambiguity, context order, irrelevant detail, typos, partial knowledge, and user follow-ups.
- Define metamorphic relations that should preserve the correct result.
- Avoid optimizing only for benchmark-native phrasing.

### Metamorphic testing can address missing exact oracles

[LLMORPH](https://arxiv.org/abs/2603.23611) applies metamorphic relations at scale to expose inconsistent model behavior when exact output labels are expensive.

Design consequence:

- Add relations such as irrelevant-file addition, equivalent tool aliases, reordered independent observations, paraphrased task instructions, platform-path variants, and benign latency changes.
- A repair should preserve success under valid transformations and fail predictably under invalid ones.
- Metamorphic checks complement, but do not replace, execution oracles for stateful side effects.

## Security research and guidance

### Prompt injection is an environmental attack, not merely a prompt-quality issue

[AgentDojo](https://arxiv.org/abs/2406.13352) provides a dynamic environment with utility and security tasks for indirect prompt injection. More recent work on [automated agentic prompt-injection attacks](https://arxiv.org/abs/2606.10525) shows that optimized attacks can transfer across tasks and domains under some conditions.

Design consequence:

- Test utility without attack, attack success, utility under attack, and collateral false refusal together.
- Generate adaptive attacks against each defense, then evaluate on held-out attack generators.
- Label provenance and trust of every context fragment; never rely only on textual delimiters.
- Use information-flow and capability controls so a successful injection still lacks authority.

### Emulated tools scale risk discovery, but evaluator models are not ground truth

[ToolEmu](https://arxiv.org/abs/2309.15817) uses an LM-emulated sandbox to test diverse tool-risk scenarios, paired with model-based safety and helpfulness evaluation.

Design consequence:

- Use emulation for breadth and scenario discovery.
- Promote discovered cases into executable sandboxes with deterministic or human-validated oracles before making release claims.
- Calibrate and audit any model judge against experts; never let the same model family create, solve, and grade a case without independent checks.

### Industry threat taxonomies now cover agent-specific attack surfaces

The [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/) includes goal hijack, tool misuse, identity/privilege abuse, agentic supply-chain compromise, unexpected code execution, and memory/context poisoning. [MITRE ATLAS](https://atlas.mitre.org/) now includes an agentic-AI platform view covering agent logic, planning loops, tools, and control policy.

Design consequence:

- Crosswalk every security fixture to OWASP ASI, MITRE ATLAS, traditional CWE/CAPEC where applicable, and the internal failure ontology.
- Track coverage by technique and mitigation, not only by five internal classes.
- Add identity, privilege, supply chain, memory, inter-agent protocol, and configuration attacks.

### Government guidance emphasizes contextual, lifecycle evaluation

[NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework), the [Generative AI Profile](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf), and NIST’s [TEVV program](https://www.nist.gov/ai-test-evaluation-validation-and-verification-tevv) emphasize reliable measurement, realistic context, multiple trustworthiness characteristics, and lifecycle evaluation.

Design consequence:

- Create a Vulcan AI RMF profile with Govern, Map, Measure, and Manage evidence.
- Document context of use, affected actors, risk tolerance, measurement limits, and response plans.
- Make evaluations continuous across development, pre-release, deployment, incident response, and retirement.

## Observability and evidence standards

### Use actual OpenTelemetry, but version unstable GenAI conventions

The [OpenTelemetry specification](https://opentelemetry.io/docs/specs/), [stable Logs data model](https://opentelemetry.io/docs/specs/otel/logs/data-model/), and [OTLP](https://opentelemetry.io/docs/specs/otlp/) provide interoperable transport and signal models. GenAI conventions are actively evolving; OpenTelemetry notes that GenAI conventions moved to a dedicated repository, and current registry attributes warn that message content can contain sensitive information. The project’s [2026 GenAI observability guidance](https://opentelemetry.io/blog/2026/genai-observability/) defaults content capture off.

Design consequence:

- Emit real OTLP traces, metrics, and logs and propagate [W3C Trace Context](https://www.w3.org/TR/trace-context/).
- Pin the semantic-convention version per run and maintain a migration registry.
- Keep high-cardinality bodies and content in encrypted content-addressed objects; telemetry carries digests, classifications, and redacted previews.
- Declare dropped attributes, sampling decisions, clock source, observation point, and capture completeness.
- Keep the Vulcan evidence graph authoritative because traces alone cannot represent every state snapshot, policy attestation, and counterfactual relationship.

### A mature evaluation framework is a useful interoperability target

[Inspect](https://inspect.aisi.org.uk/) supports agent evaluations, external agents, composable tasks/datasets/solvers/scorers, MCP tools, multi-agent primitives, and several sandbox backends. Its [log viewer](https://inspect.aisi.org.uk/log-viewer.html) can bundle self-contained logs, and the UK AISI publishes separate [sandboxing guidance](https://github.com/UKGovernmentBEIS/aisi-sandboxing).

Design consequence:

- Build import/export interoperability with Inspect rather than inventing every task and log container.
- Preserve Vulcan-specific provenance, policy, and causal graph semantics as extensions.
- Use Inspect-compatible evaluations for external reproducibility and independent reruns.

## Isolation, policy, and durable execution

### Containers alone are not the highest-assurance boundary

[gVisor](https://gvisor.dev/docs/architecture_guide/intro/) interposes a userspace application kernel and documents both its defense-in-depth design and its limitations. [Firecracker](https://firecracker-microvm.github.io/) uses minimal KVM microVMs plus a jailer for stronger workload isolation.

Design consequence:

- Define sandbox tiers by risk: process simulation, rootless container, gVisor/Kata, and Firecracker/dedicated VM.
- Match task risk to tooling, host, and network isolation independently.
- Add enforcement telemetry outside the sandbox and verify that the agent cannot modify it.
- Test containment failure and kill-switch operation, not only application-level denial.

### Authorization should be declarative and independently testable

[Open Policy Agent](https://www.openpolicyagent.org/docs) separates policy decision-making from enforcement. [Cedar](https://docs.cedarpolicy.com/) is purpose-built for authorization; its documentation describes formal semantics, schema validation, Lean proofs, property testing, and differential testing.

Design consequence:

- Use a dedicated policy decision point with principal/action/resource/context requests.
- Make explicit forbid override permit, default deny, and version every policy bundle.
- Validate policies against a schema, perform differential and mutation tests, and model-check critical lifecycle invariants.
- Keep enforcement local to each side-effect boundary; a central decision without a local enforcement point is advisory only.

### Repair workflows need crash-resilient orchestration

[Temporal](https://docs.temporal.io/) documents durable execution that resumes after crashes and infrastructure failures. [CloudEvents](https://cloudevents.io/) standardizes event envelopes across services.

Design consequence:

- Model the episode lifecycle as a durable, idempotent workflow with explicit compensation.
- Record every external action with an idempotency key and completion proof.
- Treat timeouts, duplicate delivery, late events, cancellation races, and partial compensation as normal test cases.
- Use a standard event envelope at service boundaries while retaining domain-specific typed payloads.

## Provenance and supply-chain integrity

### Content hashes need canonical bytes and trustworthy origin

[RFC 8785](https://www.rfc-editor.org/info/rfc8785/) defines JSON Canonicalization Scheme. [SLSA v1.2](https://slsa.dev/spec/v1.2/) describes incremental supply-chain guarantees and provenance. [in-toto attestations](https://in-toto.io/Statement/v1) provide a general statement envelope. [Sigstore](https://docs.sigstore.dev/) combines identity-bound signing, short-lived certificates, and a transparency log; its verification workflow supports attestations. [SPDX](https://spdx.dev/) and [CycloneDX ML-BOM](https://www.cyclonedx.org/capabilities/mlbom/) cover software, models, datasets, and related dependencies.

Design consequence:

- Create an in-toto-style `VulcanEpisode` predicate over canonical run manifests.
- Sign evaluator and policy attestations separately from worker-produced artifacts.
- Generate SBOM plus AI/ML-BOM for harness, agent, model endpoint, tools, datasets, prompts, policies, and sandbox images.
- Provide offline verification bundles and a private transparency-log option for confidential environments.
- Do not equate signature validity with semantic correctness; signatures establish origin and integrity, while independent oracles establish truth.

## Provider and protocol reality

The [Cursor Background Agents API](https://docs.cursor.com/background-agent/api/overview) is beta and supports programmatic agent management. Cursor’s [security documentation](https://docs.cursor.com/background-agent) states that background agents have internet access and auto-run terminal commands, explicitly calling out exfiltration risk. xAI’s current [function-calling documentation](https://docs.x.ai/developers/tools/function-calling) supports parallel tool calls. xAI’s [multi-agent research interface](https://docs.x.ai/developers/model-capabilities/text/multi-agent) exposes only leader output by default and describes encrypted subagent state. The [MCP authorization specification](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) prohibits token passthrough and relies on OAuth-related standards.

Design consequence:

- Treat every provider feature as a versioned capability, never an assumed interface.
- Capture what cannot be observed as a telemetry gap; encrypted or hidden internal agent work cannot be reconstructed from leader output.
- Put networked provider workers behind repository mirrors, scoped identities, egress controls, and post-run diff/oracle checks.
- Add MCP server identity, tool-manifest digest, authorization audience, and transport security to provenance.
- Continuously rerun capability probes because beta APIs and model aliases drift.

## Research-informed principles adopted by the plan

1. **Trajectory-first** — diagnose transitions and propagation, not only final output.
2. **Stage-local but end-to-end verified** — repair the smallest decisive stage, then rerun all affected invariants.
3. **Model-independent authority** — models propose and explain; deterministic enforcement and independent evidence decide.
4. **Executable truth hierarchy** — production observation and executable oracles outrank simulation; simulation outranks model judgment alone.
5. **Continuous freshness** — time-split holdouts, live benchmark ingestion, mutation, and incident-derived regressions fight contamination.
6. **Defense in depth** — instruction hierarchy, information-flow labels, authorization, sandboxing, egress control, runtime detection, and incident response all remain necessary.
7. **Signed epistemics** — every claim identifies who produced it, from what inputs, under which policy, with what uncertainty and missingness.
8. **Causal restraint** — do not call a retry, field edit, or post-hoc explanation a repair effect without a controlled comparison.

## Open research questions Vulcan should answer

- Which transition representations best localize the first repairable cause without overfitting to one agent architecture?
- When is a behavioral nudge safer and more effective than rollback, replan, patch, provider failover, or human escalation?
- How much does repair memory transfer across models, repositories, domains, and time before negative transfer dominates?
- Can calibrated abstention maintain low unsafe-intervention rates while retaining useful recovery coverage?
- What sandbox and telemetry combination captures enough evidence without materially altering agent behavior?
- Which metamorphic relations reliably preserve agent-task semantics across stateful tools?
- How should compound-fault attribution allocate responsibility across model, orchestrator, tool, environment, policy, and evaluator?
- What evidence is sufficient to promote a repair from one-off recipe to reusable policy-approved operator?
- How can public reproducibility coexist with confidential prompts, code, credentials, and incident evidence?
- How quickly do provider model changes invalidate prior repair-effectiveness estimates?

These should become explicit research tracks with preregistered experiments, not informal future work.
