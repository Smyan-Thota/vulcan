# Local hostile-workload chaos drill

This package exercises default-deny egress, post-termination capability
revocation, evaluated-model self-authorization denial, kill-switch blocking,
cancellation fan-out, and every declared fail-safe trigger. It records policy
receipts, an independent verification report, and a tamper probe.

The APIs are local process/in-memory controls, not an independently operated
microVM/cyber-range chaos program. `qualified_claim=false` is intentional and
the Wave-0 clear API remains fail-closed.
