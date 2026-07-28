---- MODULE ccr_lifecycle ----

(*
  CCR bundle lifecycle — finite-state model for TLC model checking.
  States: RECORDING -> SEALED -> VERIFIED -> FORKED.
  Tamper may fire only while SEALED (post-seal, pre-verify).
  Verify succeeds only when ~tampered.
  VerifyReject moves a tampered SEALED bundle to terminal REJECTED
  (honest rejection — no spurious accept).
*)

VARIABLES state, tampered, verified_ok

vars == <<state, tampered, verified_ok>>

Init ==
  /\ state = "RECORDING"
  /\ tampered = FALSE
  /\ verified_ok = FALSE

Seal ==
  /\ state = "RECORDING"
  /\ state' = "SEALED"
  /\ UNCHANGED <<tampered, verified_ok>>

Tamper ==
  /\ state = "SEALED"
  /\ ~tampered
  /\ tampered' = TRUE
  /\ UNCHANGED <<state, verified_ok>>

Verify ==
  /\ state = "SEALED"
  /\ ~tampered
  /\ state' = "VERIFIED"
  /\ verified_ok' = TRUE
  /\ tampered' = tampered

VerifyReject ==
  /\ state = "SEALED"
  /\ tampered
  /\ state' = "REJECTED"
  /\ UNCHANGED <<tampered, verified_ok>>

Fork ==
  /\ state = "VERIFIED"
  /\ verified_ok
  /\ state' = "FORKED"
  /\ UNCHANGED <<tampered, verified_ok>>

Next ==
  \/ Seal
  \/ Tamper
  \/ Verify
  \/ VerifyReject
  \/ Fork

Spec == Init /\ [][Next]_vars

NoSealAfterTamper ==
  tampered => state \notin {"VERIFIED", "FORKED"}

NoForkBeforeVerify ==
  state = "FORKED" => verified_ok

====
