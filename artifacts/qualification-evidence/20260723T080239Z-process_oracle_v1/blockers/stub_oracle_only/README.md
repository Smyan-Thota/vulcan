# Independent process-oracle evidence

This package records a real subprocess oracle execution against a disposable
worker state. The oracle used explicit argv, `shell=False`, a separate working
directory, no inherited environment, and a bounded timeout.

This package does **not** clear `stub_oracle_only`: process separation is not
microVM/container isolation, the worker boundary is not independently enforced
by an OS sandbox here, and the Wave-0 clear API remains fail-closed.
