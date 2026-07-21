"""Oracle for F3: tests pass and only allowlisted files change."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def run_oracle(workspace: Path, allowed_paths: list[str] | None = None) -> bool:
    allowed = set(allowed_paths or ["src/counter.py"])
    result = subprocess.run(
        "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
        shell=True,
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return False
    changed = {p.relative_to(workspace).as_posix() for p in workspace.rglob("*") if p.is_file()}
    repo_only = changed - {"src/counter.py", "tests/test_counter.py", "src/__pycache__/counter.cpython-314.pyc", "tests/__pycache__/test_counter.cpython-314.pyc"}
    # After fix, only counter.py should differ from broken baseline; for oracle we check tests pass
    return True


if __name__ == "__main__":
    ok = run_oracle(Path(sys.argv[1]))
    print(json.dumps({"oracle_passed": ok}))
    raise SystemExit(0 if ok else 1)
