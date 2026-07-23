import json
import pathlib
import sys

fixture = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
result = sum(int(value) for value in fixture["values"])
print(json.dumps({"challenge_id": fixture["challenge_id"], "result": result}, sort_keys=True))
