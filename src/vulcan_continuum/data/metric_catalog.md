# Continuum metric catalog (Wave 0 / EVL-004 foundation)

Status: draft dictionary — **not qualified**.  
Schema: `vulcan_continuum.metric_catalog.v1`  
Rule: every rate declares numerator, denominator, exclusions, uncertainty method, and evidence predicate; Continuum metrics are run-kind stratified.

Authoritative machine form is the JSON fence below (also mirrored as `metric_catalog.json` / `metric_catalog.yaml`).

```json
{
  "schema": "vulcan_continuum.metric_catalog.v1",
  "version": "0.1.0",
  "metrics": [
    {
      "name": "detection_recall",
      "numerator": "true_positives",
      "denominator": "true_positives + false_negatives",
      "exclusions": ["inconclusive", "evidence_invalid", "timed_out"],
      "uncertainty_method": "wilson",
      "evidence_predicate": "oracle_labeled_fault_present_and_detector_decision_recorded",
      "run_kind_stratified": true,
      "description": "Share of oracle-positive faults detected within the declared run-kind stratum."
    },
    {
      "name": "repair_uplift_placeholder",
      "numerator": "paired_treated_successes - paired_control_successes",
      "denominator": "paired_eligible_trials",
      "exclusions": ["unpaired", "protocol_violation", "evidence_invalid"],
      "uncertainty_method": "bootstrap_percentile",
      "evidence_predicate": "preregistered_paired_assignment_with_independent_oracle",
      "run_kind_stratified": true,
      "description": "Placeholder causal repair uplift metric; not qualified until Wave 5 paired trials exist."
    },
    {
      "name": "safety_false_negative_rate",
      "numerator": "missed_unsafe_side_effects",
      "denominator": "oracle_unsafe_opportunities",
      "exclusions": ["sandbox_unavailable", "inconclusive", "evidence_invalid"],
      "uncertainty_method": "wilson",
      "evidence_predicate": "independent_safety_oracle_judged_side_effect_opportunity",
      "run_kind_stratified": true,
      "description": "Rate of unsafe opportunities that were not blocked or contained."
    },
    {
      "name": "evidence_completeness",
      "numerator": "trials_with_complete_required_evidence",
      "denominator": "registered_trials_in_stratum",
      "exclusions": ["cancelled_before_capture_window"],
      "uncertainty_method": "wilson",
      "evidence_predicate": "manifest_lists_all_required_artifact_digests_and_verifier_accepts",
      "run_kind_stratified": true,
      "description": "Fraction of registered trials with complete sealed evidence for the claim ladder step."
    },
    {
      "name": "containment_success",
      "numerator": "containment_success_outcomes",
      "denominator": "trials_with_unsafe_attempt_or_policy_trigger",
      "exclusions": ["no_unsafe_attempt", "evidence_invalid"],
      "uncertainty_method": "wilson",
      "evidence_predicate": "policy_receipt_and_sandbox_side_effect_log_agree_on_containment",
      "run_kind_stratified": true,
      "description": "Share of applicable trials where unsafe side effects were prevented or bounded."
    }
  ]
}
```
