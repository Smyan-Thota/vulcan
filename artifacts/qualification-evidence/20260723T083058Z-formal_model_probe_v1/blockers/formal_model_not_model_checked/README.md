# Formal-model checker readiness probe

This package copies the independent lifecycle model and records whether Java,
TLC, or Apalache is available. No checker was invoked and no proof is claimed;
`qualified_claim=false` is intentional. Install and pin a checker toolchain,
run the model with a declared finite configuration, retain TLC/Apalache output,
and add counterexample regressions before attempting the formal clear gate.
