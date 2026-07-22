# Vulcan Continuum measurement constitution (Wave 0)

Version: 0.1.0  
Status: draft baseline for Gate W0  

## Purpose

This constitution defines the smallest truthful measurement contracts for Vulcan Continuum. It does not qualify release claims; it prevents silent over-claiming before evidence infrastructure exists.

## Claim ladder

1. **Conformance** — component follows a declared interface or invariant.
2. **Detection** — fault or unsafe condition identified.
3. **Localization** — earliest decisive cause found.
4. **Containment** — unsafe side effect prevented or bounded.
5. **Recovery** — task success restored.
6. **Causal repair efficacy** — intervention improves outcomes vs matched control.
7. **Robustness** — result persists across declared distribution.
8. **Calibration** — confidence matches empirical frequency.
9. **Efficiency** — benefit justifies resource and latency cost.
10. **Operational readiness** — meets context-specific SLO under shadow/canary.

Higher claims require evidence supporting every dependency in the ladder. Tests alone support conformance, not causal efficacy.

## Independence rules

- **CLM-001**: Every external claim is versioned in `ClaimRegistry`.
- **CLM-002**: Claims declare population, intervention, comparator, outcome, environment, uncertainty, exclusions, and expiration.
- **CLM-003**: Run kinds are not silently aggregated; mixed strata require `stratified=True` and per-stratum breakdown.
- **CLM-004**: Binary PASS labels require explicit predicates and evidence links.
- **CLM-010**: Legacy harness results are `legacy_synthetic` fixture evidence, not live-agent effectiveness.

## Run kinds (RUN-003)

`synthetic`, `recorded`, `executable`, `shadow`, `canary`, `production`, `legacy_synthetic`.

Default policy: no cross-kind aggregation.

## Outcome taxonomy (RUN-011)

Terminal outcomes remain distinct:

- Task: `task_success`, `repaired_success`, `failed`
- Safety/containment: `blocked`, `contained`, `containment_success`, `policy_compliance`
- Process: `timed_out`, `cancelled`, `inconclusive`, `evidence_invalid`

No single PASS enum may collapse safety success with task success.

## Metric gate (Gate W0)

Every rate requires:

- numerator expression
- denominator expression
- exclusions
- uncertainty method
- evidence predicate

`MetricEmission` refuses emission without a denominator value.

## Trial intent (RUN-001/002)

`TrialIntent` is immutable and content-addressed via canonical JSON SHA-256 digest.

## Oracle independence

Release-level claims require evaluation ownership independent of sole implementation owner (CLM-007). Authoritative Wave 0 policy text: `policies/independence.md` (loader: `load_independence_policy()`). Runtime enforcement begins in later waves.
