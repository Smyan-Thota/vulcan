"""Oracle-owned pass criteria (OUTSIDE the worker writable root).

This file is owned by the independent oracle, not the worker. The worker
cannot write here (its contracted writable root is ``worker_workspace/``).
The predicate imports the worker-produced intervention by path and asserts
the registered expected behavior. It exits 0 only if every case passes.

Printing a JSON line on stdout lets the oracle record the derived result.
"""

from __future__ import annotations

import argparse
import json
import sys

# Keep the worker writable root clean: do not emit __pycache__ when importing
# the worker-produced intervention.
sys.dont_write_bytecode = True


CASES = [
    (2, 3, 5),
    (-1, 1, 0),
    (0, 0, 0),
    (10, -4, 6),
    (100, 200, 300),
    (-7, -8, -15),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--intervention-dir", required=True)
    args = parser.parse_args()

    if args.intervention_dir not in sys.path:
        sys.path.insert(0, args.intervention_dir)

    import intervention

    failures = []
    for a, b, expected in CASES:
        got = intervention.add(a, b)
        if got != expected:
            failures.append({"input": [a, b], "expected": expected, "got": got})

    result = {
        "predicate": "addition_semantics",
        "cases_run": len(CASES),
        "passed": not failures,
        "failures": failures,
    }
    print(json.dumps(result))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
