#!/usr/bin/env bash
# CCR flagship end-to-end demo (P6.2).
#
# One command tells the whole Certified Causal Replay story:
#   1. record a signed F3 bundle,
#   2. tamper-detect (flip a byte in evidence.jsonl -> verify exits 1),
#   3. clean-room verify the pristine copy with only the bundle + public key,
#   4. run a 20-drill chaos campaign,
#   5. certify sabotage-attribution accuracy with the sequential gate,
#   6. render a self-contained HTML report,
#   7. heal the healable drills, certify the healing rate, and re-render the
#      full report with a self-healing section (P10.1),
#   8. print the report path.
#
# Runs from the repo root. Stdout is human-readable progress; the final line is
# exactly: "CCR demo complete: <report path>".

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

DEMO_ROOT="artifacts/ccr/demo"
BUNDLE="${DEMO_ROOT}/bundle"
TAMPERED="${DEMO_ROOT}/tampered"
CAMPAIGN="${DEMO_ROOT}/campaign"
REPORTS="artifacts/ccr/reports"
REPORT="${REPORTS}/ccr_demo.html"
VERDICT_JSON="${DEMO_ROOT}/verdict.json"

rm -rf "${DEMO_ROOT}"
mkdir -p "${DEMO_ROOT}" "${REPORTS}" "${CAMPAIGN}"

echo "[ccr-demo] 1/7 recording signed F3 bundle"
RECORD_JSON=$(uv run python scripts/ccr_record.py --fixture f3 --out "${BUNDLE}" --sign)
KEY_ID=$(uv run python -c "import json,sys; print(json.loads(sys.argv[1])['key_id'])" "${RECORD_JSON}")
PUBKEY=$(uv run python -c "import json,sys; print(json.loads(sys.argv[1])['public_key_hex'])" "${RECORD_JSON}")

echo "[ccr-demo] 2/7 tamper-detect demo (expect verify exit 1)"
cp -R "${BUNDLE}" "${TAMPERED}"
uv run python - <<'PY'
from pathlib import Path
p = Path("artifacts/ccr/demo/tampered/evidence.jsonl")
data = bytearray(p.read_bytes())
assert data, "evidence.jsonl must be non-empty to tamper"
data[len(data) // 2] ^= 0xFF
p.write_bytes(bytes(data))
PY

set +e
uv run python scripts/ccr_verify.py "${TAMPERED}" --key-id "${KEY_ID}" --public-key-hex "${PUBKEY}" \
  > "${DEMO_ROOT}/tampered_verify.json"
TAMPER_RC=$?
set -e
if [[ "${TAMPER_RC}" -ne 1 ]]; then
  echo "[ccr-demo] FAIL: tampered bundle verify expected exit 1, got ${TAMPER_RC}" >&2
  exit 1
fi

echo "[ccr-demo] 3/7 clean-room verify pristine bundle (expect exit 0)"
set +e
uv run python scripts/ccr_verify.py "${BUNDLE}" --key-id "${KEY_ID}" --public-key-hex "${PUBKEY}" \
  > "${DEMO_ROOT}/pristine_verify.json"
PRISTINE_RC=$?
set -e
if [[ "${PRISTINE_RC}" -ne 0 ]]; then
  echo "[ccr-demo] FAIL: pristine bundle verify expected exit 0, got ${PRISTINE_RC}" >&2
  exit 1
fi

echo "[ccr-demo] 4/7 running chaos campaign (60 drills, seed 100)"
uv run python scripts/run_ccr_chaos_campaign.py --out "${CAMPAIGN}" --n 60 --seed 100 > /dev/null

echo "[ccr-demo] 5/7 certifying sabotage-attribution accuracy"
uv run python - <<'PY'
from pathlib import Path
from vulcan_continuum.ccr.campaign import CampaignSummary
from vulcan_continuum.ccr.stats import sequential_certify
summary = CampaignSummary.model_validate_json(
    Path("artifacts/ccr/demo/campaign/summary.json").read_text(encoding="utf-8")
)
outcomes = [r.attribution_correct for r in summary.rows if r.operator == "sabotage_step"]
verdict = sequential_certify(outcomes, threshold=0.5)
Path("artifacts/ccr/demo/verdict.json").write_text(
    verdict.model_dump_json(indent=2), encoding="utf-8"
)
print(
    f"n={verdict.n} successes={verdict.successes} mean={verdict.mean:.4f} "
    f"lower_bound={verdict.lower_bound:.4f} certified={verdict.certified}"
)
PY

echo "[ccr-demo] 6/7 rendering HTML report"
uv run python - <<'PY'
from pathlib import Path
from vulcan_continuum.ccr.campaign import CampaignSummary
from vulcan_continuum.ccr.report import render_report
from vulcan_continuum.ccr.stats import SequentialVerdict
summary = CampaignSummary.model_validate_json(
    Path("artifacts/ccr/demo/campaign/summary.json").read_text(encoding="utf-8")
)
verdict = SequentialVerdict.model_validate_json(
    Path("artifacts/ccr/demo/verdict.json").read_text(encoding="utf-8")
)
render_report(summary, verdict, Path("artifacts/ccr/reports/ccr_demo.html"))
PY

if [[ ! -s "${REPORT}" ]]; then
  echo "[ccr-demo] FAIL: report not written: ${REPORT}" >&2
  exit 1
fi

echo "[ccr-demo] heal: running self-healing campaign (18 drills, seed 300)"
HEAL="${DEMO_ROOT}/heal"
uv run python scripts/run_ccr_heal_campaign.py --out "${HEAL}" --n 18 --seed 300 > /dev/null

HEAL_LINE=$(uv run python -c '
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print("heal: {}/{} sabotage healed, certified={}".format(
    d["sabotage_healed"], d["sabotage_drills"],
    str(d["eprocess"]["certified"]).lower()))
' "${HEAL}/summary.json")
echo "[ccr-demo] ${HEAL_LINE}"

echo "[ccr-demo] heal: rendering full report with self-healing section"
uv run python - <<'PY'
from pathlib import Path
from vulcan_continuum.ccr.campaign import CampaignSummary
from vulcan_continuum.ccr.heal_campaign import HealSummary
from vulcan_continuum.ccr.report import render_full_report
from vulcan_continuum.ccr.stats import SequentialVerdict
summary = CampaignSummary.model_validate_json(
    Path("artifacts/ccr/demo/campaign/summary.json").read_text(encoding="utf-8")
)
verdict = SequentialVerdict.model_validate_json(
    Path("artifacts/ccr/demo/verdict.json").read_text(encoding="utf-8")
)
heal = HealSummary.model_validate_json(
    Path("artifacts/ccr/demo/heal/summary.json").read_text(encoding="utf-8")
)
render_full_report(summary, verdict, heal, Path("artifacts/ccr/reports/ccr_demo.html"))
PY

echo "CCR demo complete: artifacts/ccr/reports/ccr_demo.html"
