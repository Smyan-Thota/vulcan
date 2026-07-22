# Independence and conflict-of-interest policy (CLM-007)

Version: 0.1.0  
Status: Wave 0 policy text — **not an enforcement runtime**  
Requirement: CLM-007

## Purpose

Release-level reliability and safety claims must not be owned solely by the people who implemented the system under evaluation. This document records the independence / COI rule for Vulcan Continuum Gate W0.

## Rule

Evaluation ownership MUST be independent of the sole implementation owner for release-level claims.

Concretely:

- The **evaluation owner** (who designs analysis plans, selects oracles, accepts claim wording, and signs release claim decisions) MUST NOT be the same single person or single agent role as the **sole implementer** of the capability under claim.
- Dual-agent implementation loops do **not** by themselves satisfy CLM-007 for release claims; independence requires a distinct evaluation ownership role with authority to refuse or revoke claims.
- Legacy fixture conformance results remain labeled fixture-specific evidence and cannot be promoted to release claims by implementer attestation alone.

## Required roles

| Role | Responsibility | Prohibition |
|------|----------------|-------------|
| Implementation owner | Builds detectors, adapters, repair operators, harness code | Must not be the sole authority accepting release claims |
| Evaluation owner | Owns claim registry entries for release scope, analysis plans, oracle selection, independence attestation | Must not be identical to the sole implementation owner for the same claim |
| Independent reviewer | Challenges over-claims, label leakage, and missing denominators | Must record dissent when independence is violated |

## Conflict-of-interest disclosures

Before a release-level claim is activated:

1. Disclose who implemented the measured capability.
2. Disclose who owns evaluation for that claim.
3. Record whether any shared trajectory, shared model judge, or shared fixture author creates dependence.
4. If evaluation owner equals sole implementer, the claim status MUST remain non-release (`draft` / fixture-only) and MUST NOT be presented as qualified release evidence.

## Non-goals (Wave 0)

- This file does not implement cryptographic role separation.
- This file does not authorize production activation.
- Passing unit tests is not independence.

## Acceptance pointer

Gate W0 records the rule in policy text and exposes it via `load_independence_policy()`. Runtime enforcement and release attestation belong to later waves.
