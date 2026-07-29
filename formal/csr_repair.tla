---- MODULE csr_repair ----

(*
  CSR repair lifecycle — finite-state model for TLC model checking.
  Mirrors src/vulcan_continuum/ccr/repair_engine.py :: attempt_repair.

  The real engine runs ALL FOUR acceptance gates (footprint, counterfactual,
  visible_oracle, holdout_oracle) in that fixed order and records every
  verdict even when an earlier gate fails; it never short-circuits and never
  reorders. A repair is accepted iff every gate passed AND the proposal is
  bound to its attribution record and tape AND the run was not tampered. An
  abstaining attribution (blamed_step is None) makes every gate fail without
  evaluation and the outcome is rejected.

  Each gate is a record [evaluated |-> BOOL, passed |-> BOOL]; the spec's
  "unevaluated" state is encoded as evaluated=FALSE (passed is meaningless
  until evaluated=TRUE). TLC cannot hold string and boolean values in one
  field, so this nested form preserves the exact semantics while staying
  machine-checkable.

  CONFORMANCE: gates_all_always_evaluated=true
  CONFORMANCE: abstain_path=all_gates_false_rejected
  CONFORMANCE: binding_failure=later_gates_still_evaluated
  CONFORMANCE: gate_order=footprint_counterfactual_visible_holdout
*)

VARIABLES phase, gates, bound, tampered, was_accepted

vars == <<phase, gates, bound, tampered, was_accepted>>

Init ==
  /\ phase = "PROPOSED"
  /\ gates = [footprint |-> [evaluated |-> FALSE, passed |-> FALSE],
              counterfactual |-> [evaluated |-> FALSE, passed |-> FALSE],
              visible |-> [evaluated |-> FALSE, passed |-> FALSE],
              holdout |-> [evaluated |-> FALSE, passed |-> FALSE]]
  /\ bound \in BOOLEAN
  /\ tampered = FALSE
  /\ was_accepted = FALSE

EvalFootprint ==
  /\ ~gates.footprint.evaluated
  /\ phase \in {"PROPOSED", "GATED"}
  /\ \E v \in BOOLEAN: gates' = [gates EXCEPT !.footprint = [evaluated |-> TRUE, passed |-> v]]
  /\ phase' = "GATED"
  /\ UNCHANGED <<bound, tampered, was_accepted>>

EvalCounterfactual ==
  /\ gates.footprint.evaluated
  /\ ~gates.counterfactual.evaluated
  /\ phase = "GATED"
  /\ \E v \in BOOLEAN: gates' = [gates EXCEPT !.counterfactual = [evaluated |-> TRUE, passed |-> v]]
  /\ UNCHANGED <<phase, bound, tampered, was_accepted>>

EvalVisible ==
  /\ gates.counterfactual.evaluated
  /\ ~gates.visible.evaluated
  /\ phase = "GATED"
  /\ \E v \in BOOLEAN: gates' = [gates EXCEPT !.visible = [evaluated |-> TRUE, passed |-> v]]
  /\ UNCHANGED <<phase, bound, tampered, was_accepted>>

EvalHoldout ==
  /\ gates.visible.evaluated
  /\ ~gates.holdout.evaluated
  /\ phase = "GATED"
  /\ \E v \in BOOLEAN: gates' = [gates EXCEPT !.holdout = [evaluated |-> TRUE, passed |-> v]]
  /\ UNCHANGED <<phase, bound, tampered, was_accepted>>

Tamper ==
  /\ phase \in {"PROPOSED", "GATED"}
  /\ ~tampered
  /\ tampered' = TRUE
  /\ UNCHANGED <<phase, gates, bound, was_accepted>>

Accept ==
  /\ phase = "GATED"
  /\ gates.footprint.evaluated
  /\ gates.counterfactual.evaluated
  /\ gates.visible.evaluated
  /\ gates.holdout.evaluated
  /\ gates.footprint.passed
  /\ gates.counterfactual.passed
  /\ gates.visible.passed
  /\ gates.holdout.passed
  /\ bound
  /\ ~tampered
  /\ phase' = "ACCEPTED"
  /\ was_accepted' = TRUE
  /\ UNCHANGED <<gates, bound, tampered>>

Reject ==
  /\ phase = "GATED"
  /\ gates.footprint.evaluated
  /\ gates.counterfactual.evaluated
  /\ gates.visible.evaluated
  /\ gates.holdout.evaluated
  /\ (~bound \/ tampered
       \/ ~gates.footprint.passed
       \/ ~gates.counterfactual.passed
       \/ ~gates.visible.passed
       \/ ~gates.holdout.passed)
  /\ phase' = "REJECTED"
  /\ UNCHANGED <<gates, bound, tampered, was_accepted>>

Seal ==
  /\ phase = "ACCEPTED"
  /\ phase' = "SEALED"
  /\ UNCHANGED <<gates, bound, tampered, was_accepted>>

Next ==
  \/ EvalFootprint
  \/ EvalCounterfactual
  \/ EvalVisible
  \/ EvalHoldout
  \/ Tamper
  \/ Accept
  \/ Reject
  \/ Seal

Spec == Init /\ [][Next]_vars

NoAcceptWithoutAllGates ==
  phase = "ACCEPTED" => /\ gates.footprint.passed
                        /\ gates.counterfactual.passed
                        /\ gates.visible.passed
                        /\ gates.holdout.passed

NoSealWithoutAccept ==
  phase = "SEALED" => was_accepted

TamperNeverAccepted ==
  tampered => phase \notin {"ACCEPTED", "SEALED"}

UnboundNeverAccepted ==
  ~bound => phase \notin {"ACCEPTED", "SEALED"}

====
