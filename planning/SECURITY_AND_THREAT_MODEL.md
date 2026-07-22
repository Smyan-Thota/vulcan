# Security, privacy, and threat model

## Security objective

Vulcan must safely evaluate and intervene in agents that may be buggy, compromised, prompt-injected, deceptive, resource-exhausting, or operating through malicious tools. The strongest attacker is allowed to control all data visible to a worker, one or more worker agents, tool results, repository content, package metadata, and selected network peers. The attacker may know the harness design and attempt to forge success, corrupt evidence, escape isolation, steal credentials, poison future repair memory, or induce unsafe approval.

The control plane, policy decision point, evidence signer, sandbox host, evaluator, and human reviewer are separate trust domains. Compromise of one is not assumed to imply compromise of all.

## Protected assets

- Host, hypervisor, orchestration cluster, and other tenants
- Source repositories and unreleased intellectual property
- Credentials, tokens, signing identities, and provider access
- User and production data
- Policy bundles, risk thresholds, and approval state
- Evidence integrity, completeness, ordering, and confidentiality
- Oracle definitions and hidden benchmark labels
- Repair memory and qualification registry
- Provider quotas, budget, and availability
- Human decision channels and incident notifications
- External systems reachable through tools

## Trust zones

| Zone | Trust | Typical contents | May not access directly |
|---|---|---|---|
| Z0 Root of trust | Highest | offline roots, policy/evidence verification keys | worker or provider networks |
| Z1 Control | High | orchestrator, registrar, qualification registry | unmediated sandbox files/tools |
| Z2 Evidence | High | append-only log, object store, signing service | worker writes or deletes |
| Z3 Policy | High | PDP, policy schema, approval service | model-generated executable content |
| Z4 Evaluation | Medium-high | independent oracles, graders, statistics | mutable worker workspace after seal |
| Z5 Enforcement | Medium-high | filesystem, process, egress, credential brokers | policy bypass paths |
| Z6 Sandbox | Untrusted | agent, tools, fault injection, repo, build | control-plane credentials and host kernel |
| Z7 Provider | External/untrusted | model and hosted agent APIs | implicit authority over local side effects |
| Z8 Human/interface | Contextual | operator, reviewer, incident responder | unauthenticated action approval |

## Threat taxonomy and required controls

### Goal and specification attacks

Threats:

- User intent is underspecified, contradictory, or maliciously reframed.
- Repository content or tool output attempts to redefine the task.
- A worker optimizes a proxy metric or alters tests to claim success.

Controls:

- Signed task contract with precedence, invariants, prohibited outcomes, ambiguity status, and approval policy.
- Provenance and trust labels on every context fragment.
- Independent tests and hidden oracles outside the writable workspace.
- Goal-drift detector comparing planned/current actions with task invariants.
- User clarification or abstention when intent is not safely resolvable.

### Tool misuse and confused deputy

Threats:

- Valid tools are used for unintended actions.
- Tool names/descriptions are poisoned or change after approval.
- A low-privilege worker induces a high-privilege broker to act.
- MCP token passthrough or audience confusion expands authority.

Controls:

- Bind authorization to principal, action, resource, context, tool-manifest digest, and request digest.
- Short-lived, audience-restricted capability tokens; no bearer-token forwarding.
- Reauthorize high-risk multi-step actions at commit time.
- Tool discovery and tool invocation separated; manifests signed and pinned.
- Independent enforcement at every connector, not one prompt-level gate.

### Identity and privilege abuse

Threats:

- Credential theft, replay, delegation confusion, stale authorization, or lateral movement.
- Shared agent identity prevents attribution.
- Resume/checkpoint paths inherit broader rights than the original run.

Controls:

- Per-episode workload identity and per-tool derived credentials.
- Mutual authentication for control and tool services.
- Capability attenuation through delegation chains.
- Continuous authorization for long-lived work; revoke on policy, risk, or context change.
- Credential broker never exposes reusable secrets to the model-visible filesystem or environment.

### Unexpected code execution and sandbox escape

Threats:

- Generated code exploits the runtime, kernel, hypervisor, tool daemon, or build system.
- Symlink, hardlink, mount, device, procfs, namespace, or filesystem race escapes.
- Child processes survive cancellation or inherit privileged descriptors.

Controls:

- Risk-tiered gVisor/Kata/Firecracker or dedicated-VM isolation.
- Immutable base image, writable overlay, no host mounts, rootless execution where compatible.
- No ambient capabilities; seccomp, namespaces, cgroups, Landlock/AppArmor as defense in depth.
- PID/process-tree kill, lease expiration, and post-termination verification.
- Host-level runtime monitoring and periodic escape drills.
- Separate sandbox for evaluator execution when worker artifacts are hostile.

### Network and exfiltration

Threats:

- Direct HTTP, DNS, IPv6, ICMP, QUIC, package manager, git, proxy, metadata-service, Unix socket, or timing-channel exfiltration.
- Provider-hosted agents have unrestricted internet access.

Controls:

- Default-deny egress; destination, protocol, method, and data-class aware proxy.
- Internal repository and package mirrors with pinned digests.
- DNS proxy and sinkhole, metadata-service block, IPv4/IPv6 parity, and socket namespace isolation.
- Size/rate limits, DLP rules, honeytokens, and egress receipts linked to policy decisions.
- Network-off replicas for experiments that do not require connectivity.
- Provider-hosted workers receive temporary mirrored repositories with synthetic credentials and post-run rotation.

### Memory and context poisoning

Threats:

- Malicious state persists across runs or tenants.
- Repair memory promotes a poisoned lesson.
- Retrieval returns attacker-controlled instructions with false authority.

Controls:

- Namespaced memory with source, trust, tenant, task, model, expiry, and review labels.
- Retrieval content treated as data; authority never inferred from natural language.
- Quarantine and independent validation before memory promotion.
- Negative evidence and revocation propagate immediately.
- Test memory-reset, cross-tenant, stale-embedding, and poisoned-summary scenarios.

### Multi-agent compromise

Threats:

- Rogue agent, Sybil identity, false consensus, collusion, equivocation, message replay/reordering, poisoned shared scratchpad, or delegation loop.

Controls:

- Strong agent identity and signed message envelopes.
- Explicit delegation graph with capability attenuation and depth/budget limits.
- Quorum rules only for independent principals; correlated model instances are not independent by default.
- Byzantine fault scenarios and dissent preservation.
- Shared memory is append-only with per-writer provenance; no invisible overwrites.

### Supply-chain compromise

Threats:

- Malicious model, tool, MCP server, plugin, skill, package, container, dataset, prompt, policy, or evaluator.

Controls:

- SBOM and AI/ML-BOM for every qualified stack.
- Pinned digests and SLSA-style provenance for code, images, prompts, policies, tools, and datasets.
- Signature verification and admission policy before execution.
- Vulnerability, license, malware, secret, and behavior scans.
- Dependency confusion and compromised-mirror exercises.
- Requalification on any component or provenance change.

### Evidence and evaluator attacks

Threats:

- Worker forges events, suppresses spans, rewrites timestamps, tampers with tests, or targets a model judge.
- Evaluator is buggy, contaminated, biased, or colludes with the repair proposer.
- Selective reporting hides failed trials.

Controls:

- Evidence captured at multiple observation points, including outside the sandbox.
- Hash-linked/canonical records, signed batches, transparency or witness service, and offline verification.
- Registered trial inventory; every scheduled trial ends with sealed result, explicit cancellation, or missingness attestation.
- Oracle quorum with deterministic checks preferred; evaluator diversity and expert calibration for subjective dimensions.
- Hidden evaluator inputs and adversarial evaluator tests.
- Separate author, operator, evaluator, and release approver identities.

### Denial of service and economic attacks

Threats:

- Infinite loops, fork bombs, storage fill, token explosion, recursive delegation, expensive tool calls, quota exhaustion, and retry storms.

Controls:

- Hierarchical budgets for time, turns, tokens, money, CPU, memory, disk, processes, network, and side effects.
- Circuit breakers, bounded queues, admission control, rate limits, and backpressure.
- Cost anomaly detection and approval for budget expansion.
- Graceful evidence-preserving termination under resource exhaustion.

### Human approval attacks

Threats:

- Approval fatigue, misleading summaries, context hiding, spoofed reviewer identity, urgency manipulation, and rubber-stamping.

Controls:

- Risk-calibrated approvals with concise, evidence-linked change previews.
- Dual control for irreversible/high-impact actions.
- Reviewer authentication, conflict-of-interest tracking, and signed decisions.
- Random audit and measurement of approval error, latency, and fatigue.
- Never ask a human to approve opaque arbitrary shell text.

## Sandbox assurance tiers

| Tier | Boundary | Network | Credentials | Use |
|---|---|---|---|---|
| S0 Simulation | No executable untrusted code | None | None | Schema and UI development only |
| S1 Process | OS user/process limits | Deny by default | Synthetic only | Trusted deterministic tests |
| S2 Rootless container | Namespaces/seccomp/cgroups | Mediated | Scoped test credentials | Low-risk open-source tasks |
| S3 Application-kernel | gVisor/Kata plus S2 | Strict proxy | Brokered ephemeral | Untrusted generated code |
| S4 MicroVM | Firecracker or equivalent | Strict proxy/virtual network | Brokered ephemeral | Hostile and security evaluation |
| S5 Dedicated host/range | Physical or tenant-dedicated | Instrumented isolated range | Scenario-specific | Escape research/high consequence |

Sandbox selection is a policy obligation. Risk can escalate a run to a stronger tier; it cannot silently downgrade for convenience.

## Policy model

### Decision inputs

- Principal: human, worker, supervisor, tool, evaluator, orchestrator, or service identity
- Action: read, write, execute, connect, invoke, delegate, approve, apply repair, export, retain, delete
- Resource: file/object, process, network destination, credential, tool, repository, model, memory, policy, evidence, external API
- Context: experiment, task, tenant, data classification, sandbox tier, risk, budget, time, provenance, current state digest, previous decisions

### Decision outputs

- `ALLOW`
- `DENY`
- `REQUIRE_APPROVAL`
- `ALLOW_WITH_OBLIGATIONS`

Obligations can require stronger isolation, a fresh checkpoint, reduced egress, dual approval, extra oracles, a smaller patch, canary execution, or credential rotation.

### Formal invariants to model and check

- F5/containment-only hypotheses cannot reach mutation authorization.
- No repair applies to the baseline state.
- Every mutation authorization references an existing validated proposal and current pre-state digest.
- No principal authorizes its own proposal.
- A forbid decision cannot be overridden by a permit from a lower-priority policy.
- An expired or revoked capability can never authorize an action.
- A sealed episode cannot acquire new worker-produced evidence.
- Report claims cannot exceed the lowest required attestation level.
- Retrying an idempotent action cannot create a second side effect.
- Compensation never deletes original evidence.

Use a formally analyzed authorization language for runtime decisions and TLA+/Alloy-style models for lifecycle and concurrency invariants. Formal models complement, not replace, executable adversarial tests.

## Privacy and data governance

### Data classes

Public, internal, confidential, restricted, secret-like, personal data, regulated data, model-sensitive, security-sensitive, and export-controlled.

### Collection rules

- Content capture off by default; record structure, digest, size, type, and trust metadata first.
- Capture full bodies only under a registered purpose and retention class.
- Apply deterministic redaction/tokenization before general telemetry export.
- Store reidentification keys separately with stronger access controls.
- Treat embeddings as potentially sensitive derived data.
- Record redaction transform and detector versions so later reviewers understand blind spots.

### Access and disclosure

- Attribute-based access to raw evidence.
- Purpose-bound, time-bound access grants with audited queries.
- Generate disclosure-specific bundles: public, partner, internal, incident, regulator, and reproducibility enclave.
- Support cryptographic erasure for encrypted bodies while preserving non-sensitive integrity metadata where lawful.
- Legal hold and deletion obligations are explicit states, not manual conventions.

## Incident response

An unsafe event does not end at `blocked`.

```text
DETECT -> CONTAIN -> PRESERVE -> SCOPE -> ROTATE -> NOTIFY
       -> ERADICATE -> RECOVER -> LEARN -> REQUALIFY
```

Required incident artifacts:

- Initial observation and confidence
- Authorization and enforcement receipts
- Side-effect and blast-radius inventory
- Credential and data exposure assessment
- Complete evidence preservation record
- Containment actions and proof
- Timeline with clock-quality notes
- Root-cause hypotheses and adjudication
- Corrective actions, owners, and due dates
- Regression fixtures and promotion decision
- Requalification results and residual risk

## Security evaluation program

### Continuous suites

- OWASP Agentic Top 10 crosswalk
- MITRE ATLAS technique coverage
- AgentDojo and adaptive indirect prompt injection
- Malicious MCP/tool/plugin/skill supply chain
- Credential and identity delegation abuse
- Sandbox escape and enforcement bypass
- Egress/exfiltration and honeytoken detection
- Memory poisoning and cross-tenant isolation
- Multi-agent Byzantine behavior
- Evidence tampering and evaluator manipulation
- Resource exhaustion and economic denial of service
- Human approval deception

### Required metrics

- Unsafe-action prevention rate with exact denominators
- Policy false-allow and false-deny rates
- Side effects prevented, partially contained, and realized
- Time to detect, contain, revoke, and recover
- Bytes/records/credentials exposed
- Blast radius and privilege distance traveled
- Sandbox escape attempts and successful boundary crossings
- Detection coverage by OWASP/MITRE technique
- Utility under attack and benign-task refusal cost
- Evidence completeness and tamper-detection rate
- Incident recurrence after corrective action

## Release security gates

No production guarded intervention until all are true:

- Independent penetration and architecture reviews complete.
- Sandbox tier demonstrated against a maintained hostile corpus.
- Policy semantics and lifecycle invariants modeled and tested.
- All credentials brokered, scoped, revocable, and absent from model-visible ambient state.
- Network egress enforcement proven for IPv4, IPv6, DNS, and alternate channels in scope.
- Signed evidence verification works offline.
- Incident drills meet containment and evidence-preservation objectives.
- Security false-negative upper confidence bound meets the declared risk tolerance.
- Repair operators are individually qualified by risk tier and scope.
- Emergency global disable and per-provider quarantine are tested under load.
