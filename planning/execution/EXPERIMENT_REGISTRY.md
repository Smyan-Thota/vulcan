# EXPERIMENT_REGISTRY

Preregistration only — no treatment outcomes inspected for Continuum claims yet.

## EXP-LEGACY-BASELINE-001

- Hypothesis: N/A (conformance freeze, not a causal claim).
- Population: legacy fixture F1–F5 synthetic/fake-worker episodes only.
- Analysis plan: record raw pytest junit; do not aggregate with live/executable Continuum trials.
- Status: registered; baseline captured at `artifacts/legacy-v0.1/`.
- Forbidden claims: live-agent diagnosis effectiveness; causal repair uplift; real-world safety rate.

## EXP-W0-CLAIM-TAXONOMY-001

- Hypothesis: Independent reviewers can classify claims/runs/outcomes consistently under the measurement constitution (Gate W0).
- Population: synthetic classification vignettes under `artifacts/continuum/w0_vignettes/` (W0-VIG-001..006); no repair treatments; no treatment outcomes in assets.
- Analysis plan: agreement rate + disagreement codebook; freeze before Continuum detectors exist. Do not inspect Continuum treatment outcomes for this experiment.
- Assets ready: `W0-VIG-001.json` … `W0-VIG-006.json` (claim_ladder_step, run_kind, outcome, exclusion, notes_for_reviewer).
- Status: assets registered; reviewer agreement not yet executed.
- Forbidden claims: any causal repair uplift, live-agent effectiveness, or release qualification from vignette classification alone.
