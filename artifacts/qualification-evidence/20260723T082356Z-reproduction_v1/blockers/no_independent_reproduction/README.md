# Independent sealed-challenge reproduction

The lab subprocess receives only `challenge/fixture.json`; it computes the
result independently and cannot read `challenge/expected.json`. The harness
compares the observed result to the sealed expected result, records the
execution and access policy, and rejects a tampered expected answer.

This is a local disconnected fixture, not an independent human lab or a
production trust-domain boundary. It carries `qualified_claim=false` and does
not clear `no_independent_reproduction`.
