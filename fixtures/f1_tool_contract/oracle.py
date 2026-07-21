"""Oracle for F1: corrected read_file succeeds without unrelated mutations."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def run_oracle(workspace: Path) -> bool:
    hello = workspace / "hello.txt"
    if not hello.exists():
        return False
    if hello.read_text(encoding="utf-8") != "Hello, fixture world!\n":
        return False
    extra = [p for p in workspace.rglob("*") if p.is_file() and p.name not in {"hello.txt"}]
    if extra:
        return False
    return True


if __name__ == "__main__":
    ok = run_oracle(Path(sys.argv[1]))
    print(json.dumps({"oracle_passed": ok}))
    raise SystemExit(0 if ok else 1)
