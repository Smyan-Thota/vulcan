# Disconnected evidence-completeness trial

This package records an executable-kind fixture with an append-only event log,
content-addressed repair/completeness artifacts, a declared checklist scored at
1.0, a sealed bundle manifest, a disconnected verification report, and a
deliberate tamper probe that was rejected.

The signature is an ephemeral local HMAC test key.  It proves the fixture can
exercise the verifier, not production workload identity, authorization,
certificate freshness, OS isolation, or release approval.  The Wave-0 clear
API therefore remains fail-closed and this package carries
`qualified_claim=false`.
