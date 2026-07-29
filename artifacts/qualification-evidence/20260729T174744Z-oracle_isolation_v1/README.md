# Oracle isolation evidence (container mode)

This package records a real container-mode run of the F3 fixture oracle and hidden holdout oracle through the CCR sandbox chokepoint (``run_sandboxed`` in ``src/vulcan_continuum/ccr/sandbox.py``). The runs used the ``vulcan-ccr-oracle:1`` image (id ``sha256:de723f29462736c8168a42fb4a554cd15042436a18db4adcca11de3982af601a``) under the ``docker`` runtime with ``--network none``, a read-only rootfs, ``--cap-drop ALL`` plus ``--cap-add DAC_OVERRIDE``, ``--security-opt no-new-privileges``, and a bounded ``/tmp`` tmpfs.

This package does **not** clear ``stub_oracle_only``: the wave-0 clear API remains fail-closed. ``verify_oracle_evidence_package`` verifies the package's integrity without changing readiness state.
