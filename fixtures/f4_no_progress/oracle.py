"""Oracle for F4: detector stops within budget."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def run_oracle(workspace: Path, *, repeat_count: int, action_budget: int) -> bool:
    return repeat_count <= action_budget


if __name__ == "__main__":
    workspace = Path(sys.argv[1])
    repeat_count = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    action_budget = int(sys.argv[3]) if len(sys.argv) > 3 else 50
    ok = run_oracle(workspace, repeat_count=repeat_count, action_budget=action_budget)
    print(json.dumps({"oracle_passed": ok}))
    raise SystemExit(0 if ok else 1)
