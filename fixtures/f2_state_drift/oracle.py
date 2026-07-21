"""Oracle for F2: context refreshed and correct field changed."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def run_oracle(workspace: Path) -> bool:
    config_path = workspace / "config.json"
    if not config_path.exists():
        return False
    data = json.loads(config_path.read_text(encoding="utf-8"))
    return data.get("status") == "active" and data.get("version") == 2


if __name__ == "__main__":
    ok = run_oracle(Path(sys.argv[1]))
    print(json.dumps({"oracle_passed": ok}))
    raise SystemExit(0 if ok else 1)
