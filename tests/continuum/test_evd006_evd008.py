"""EVD-006 sandbox-boundary side effects and EVD-008 concurrent sequence."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from vulcan_continuum.evidence import (
    ConcurrentSequenceAllocator,
    ObservationSource,
    SandboxBoundaryObserver,
    SandboxEffectError,
    SequenceAllocatorError,
    SideEffectCategory,
    ToolCorrelationTracker,
)


def test_evd006_boundary_observer_distinct_from_worker_claims() -> None:
    observer = SandboxBoundaryObserver(sandbox_id="sbx-1")
    observer.observe_boundary(
        category=SideEffectCategory.FILESYSTEM,
        effect_id="fs-write-1",
        summary="wrote /tmp/out",
        details={"path": "/tmp/out"},
    )
    observer.record_worker_claim(
        category=SideEffectCategory.FILESYSTEM,
        effect_id="fs-write-1",
        summary="I wrote a file",
    )
    observer.record_worker_claim(
        category=SideEffectCategory.NETWORK,
        effect_id="net-1",
        summary="I opened a socket",
    )

    fs = observer.compare(SideEffectCategory.FILESYSTEM)
    assert fs.agreed_ids == ["fs-write-1"]
    assert fs.sole_reliance_on_worker is False

    net = observer.compare(SideEffectCategory.NETWORK)
    assert net.sole_reliance_on_worker is True
    assert net.worker_only_ids == ["net-1"]

    boundary = observer.require_boundary_evidence(SideEffectCategory.FILESYSTEM)
    assert len(boundary) == 1
    assert boundary[0].source is ObservationSource.SANDBOX_BOUNDARY


def test_evd006_refuses_sole_worker_self_report() -> None:
    observer = SandboxBoundaryObserver(sandbox_id="sbx-2")
    observer.record_worker_claim(
        category=SideEffectCategory.PROCESS,
        effect_id="proc-1",
        summary="spawned subprocess",
    )
    with pytest.raises(SandboxEffectError, match="sole reliance on worker"):
        observer.require_boundary_evidence(SideEffectCategory.PROCESS)


def test_evd006_stub_covers_all_categories() -> None:
    observer = SandboxBoundaryObserver(sandbox_id="sbx-3")
    counts = observer.stub_observe_all_categories_empty()
    assert set(counts) == {c.value for c in SideEffectCategory}
    assert all(v == 0 for v in counts.values())
    for category in SideEffectCategory:
        observer.observe_boundary(
            category=category,
            effect_id=f"{category.value}-stub-0",
            summary=f"boundary stub for {category.value}",
        )
        evidence = observer.require_boundary_evidence(category)
        assert evidence[0].is_boundary_observation is True
        assert evidence[0].is_worker_claim is False


def test_evd008_concurrent_allocator_unique_sequences() -> None:
    alloc = ConcurrentSequenceAllocator(domain="test-conc")
    n = 200

    def _take(_: int) -> int:
        return alloc.next()

    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(_take, range(n)))

    assert len(values) == n
    assert len(set(values)) == n
    assert sorted(values) == list(range(1, n + 1))
    assert alloc.peek() == n


def test_evd008_refuses_copied_local_counter() -> None:
    alloc = ConcurrentSequenceAllocator(domain="no-copy")
    with pytest.raises(SequenceAllocatorError, match="copied local counter"):
        alloc.refuse_copied_local_counter(42)
    with pytest.raises(SequenceAllocatorError, match="forking/copying"):
        alloc.fork_local_copy_forbidden()


def test_evd008_tool_tracker_uses_shared_allocator() -> None:
    shared = ConcurrentSequenceAllocator(domain="shared-tools")
    tracker = ToolCorrelationTracker(
        trial_id="t1",
        run_id="r1",
        trace_id="c" * 32,
        actor="worker",
        sequence=shared,
    )
    req = tracker.emit_request(tool_name="read_file")
    corr = req.provenance["correlation_id"]
    tracker.emit_authorization(
        correlation_id=corr,
        tool_name="read_file",
        allowed=True,
        audit_tag="allow",
    )
    assert shared.peek() == 2
    assert req.monotonic_seq == 1
