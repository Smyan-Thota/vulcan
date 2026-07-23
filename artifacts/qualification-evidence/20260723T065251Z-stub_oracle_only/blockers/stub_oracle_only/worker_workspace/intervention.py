"""Worker-produced repair intervention (inside the mutable worker boundary).

Origin story (for evidence only): the worker was presented with a buggy
`add` that returned ``a * b``. The registered repair plan was to restore
the correct ``a + b`` semantics. This module is the post-intervention
artifact the worker wrote into its writable root.

The independent oracle (outside this directory) decides pass/fail by
executing a predicate against this module. This file does NOT contain the
pass criteria; only the intervention under test.
"""


def add(a: int, b: int) -> int:
    return a + b
