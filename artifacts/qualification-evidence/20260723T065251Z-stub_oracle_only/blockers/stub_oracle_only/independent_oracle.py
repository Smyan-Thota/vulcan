#!/usr/bin/env python3
"""Independent oracle command (OUTSIDE the worker writable root).

This oracle is a sibling of ``worker_workspace/`` and is NOT inside the
worker's contracted writable root. It executes the oracle-owned predicate
as a SEPARATE OS process (``subprocess.run``) against the worker-produced
intervention. The verdict is DERIVED from the subprocess return code and
captured stdout -- it is never hard-coded.

Outputs (written outside the worker writable root):
  * oracle_execution.log -- full stdout/stderr of the predicate subprocess
  * verdict.json          -- IndependentOracleVerdict-shaped result

RPR-008 shape: execution_status="executed" because the subprocess actually
ran; passed is the predicate's boolean result. refused if not executed.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ORACLE_ID = "independent-oracle.subprocess.v1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predicate", required=True)
    parser.add_argument("--intervention-dir", required=True)
    parser.add_argument("--plan-id", required=True)
    parser.add_argument("--log-out", required=True)
    parser.add_argument("--verdict-out", required=True)
    args = parser.parse_args()

    cmd = [
        sys.executable,
        args.predicate,
        "--intervention-dir",
        str(Path(args.intervention_dir).resolve()),
    ]

    started_at = datetime.now(timezone.utc).isoformat()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    finished_at = datetime.now(timezone.utc).isoformat()

    executed = proc.returncode in (0, 1)
    passed = executed and proc.returncode == 0

    log_lines = [
        f"oracle_id: {ORACLE_ID}",
        f"plan_id: {args.plan_id}",
        f"started_at: {started_at}",
        f"finished_at: {finished_at}",
        f"command: {' '.join(cmd)}",
        f"returncode: {proc.returncode}",
        "--- stdout ---",
        proc.stdout,
        "--- stderr ---",
        proc.stderr,
    ]
    log_text = "\n".join(log_lines)
    Path(args.log_out).write_text(log_text)

    verdict = {
        "plan_id": args.plan_id,
        "execution_status": "executed" if executed else "not_executed",
        "passed": bool(passed),
        "oracle_id": ORACLE_ID,
        "returncode": proc.returncode,
        "predicate_stdout": proc.stdout.strip(),
        "notes": (
            "subprocess executed oracle-owned predicate outside worker writable root",
        ),
    }
    Path(args.verdict_out).write_text(json.dumps(verdict, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
