import json
import pathlib
import sys

target = pathlib.Path(sys.argv[1])
expected = pathlib.Path(sys.argv[2])
passed = target.read_bytes() == expected.read_bytes()
print(json.dumps({"oracle_id": "process.oracle.v1", "passed": passed}))
raise SystemExit(0 if passed else 1)
