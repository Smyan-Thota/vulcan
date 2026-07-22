"""Concurrent-safe monotonic sequence allocator (EVD-008).

Sequence semantics MUST remain unambiguous under concurrency and MUST NOT
rely on copied local counters. Callers share one allocator instance rather
than copying a private ``_seq`` int across threads or forks.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

EVD008_REQUIREMENT_ID = "EVD-008"


class SequenceAllocatorError(ValueError):
    """Raised when sequence allocation invariants are violated."""


@dataclass
class ConcurrentSequenceAllocator:
    """Thread-safe monotonic sequence source (EVD-008).

    A single shared allocator produces globally ordered ``next()`` values for
    a correlation domain. Local counter copies are rejected: use
    ``attach_shared`` / pass the same instance, never ``copy()`` of an int.
    """

    domain: str = "default"
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _value: int = field(default=0, repr=False)
    _allocation_count: int = field(default=0, repr=False)

    def next(self) -> int:
        """Allocate the next strictly increasing sequence number."""
        with self._lock:
            self._value += 1
            self._allocation_count += 1
            return self._value

    def peek(self) -> int:
        """Current high-water mark without allocating."""
        with self._lock:
            return self._value

    @property
    def allocation_count(self) -> int:
        with self._lock:
            return self._allocation_count

    def refuse_copied_local_counter(self, local_value: int) -> None:
        """Fail closed if a caller tries to seed from a copied local counter.

        EVD-008 forbids relying on copied local counters for authoritative
        ordering. Any attempt to inject an external counter as authoritative
        must be refused.
        """
        raise SequenceAllocatorError(
            f"refusing copied local counter value={local_value!r} for domain "
            f"{self.domain!r}; use ConcurrentSequenceAllocator.next() only "
            f"(EVD-008)"
        )

    def fork_local_copy_forbidden(self) -> None:
        """Explicit refusal of fork/copy semantics for sequence state."""
        raise SequenceAllocatorError(
            f"forking/copying sequence allocator state is forbidden for domain "
            f"{self.domain!r} (EVD-008); share the allocator instance"
        )
