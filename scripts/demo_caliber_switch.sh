#!/usr/bin/env bash
# 口径拨档对调 + 全新进程冷启动锚定的可见演示（不跑完整验收，只打关键证据）。
# 用法：scripts/demo_caliber_switch.sh [BASE_URL]
# 前提：API 已在 BASE_URL（默认 http://127.0.0.1:13000）运行。
set -u
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
for d in "$HOME/tools/root11/usr/bin" "$HOME/tools/root/usr/bin"; do
  [ -x "$d/iverilog" ] && PATH="$d:$PATH" && break
done
export PATH PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
PY="$HOME/venv/bin/python"; [ -x "$PY" ] || PY="$(command -v python3)"
BASE="${1:-http://127.0.0.1:13000}"
TMPD="$(mktemp -d /tmp/serframe-demo.XXXXXX)"
trap 'rm -rf "$TMPD"' EXIT

say() { printf '\n==== %s ====\n' "$*"; }

fmt_policy() {
  "$PY" - "$1" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
print("  now caliber =", d.get("caliber"), "|", d.get("caliber_label"))
PYEOF
}

fmt_suite() {
  "$PY" - "$1" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
print("  %s: ok = %s  rule_ok = %s  background_ok = %s  caliber = %s" % (
    d.get("active_sample"), d.get("ok"), d.get("rule_ok"), d.get("background_ok"), d.get("caliber")))
print("  summary:", d.get("summary"))
PYEOF
}

fmt_cold() {
  "$PY" - "$1" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
print("caliber =", d["caliber"], " active_sample =", d.get("active_sample"))
for k, v in d["samples"].items():
    print("  %-18s active=%-5s veto=%-5s bytesok=%-5s risk=%s tx=%s rx=%s" % (
        k, v["lit_active"], v["lit_synth_veto"], v["lit_synth_bytesok"],
        v["risk_entries"], v["tx_edge_ok"], v["rx_bytes_ok"]))
PYEOF
}

say "0. 起始落盘口径"
printf 'caliber.txt = '; cat policies/caliber.txt
printf 'active      = '; cat policies/active
printf 'sample      = '; cat policies/active_sample.txt 2>/dev/null || echo "(默认 risk_latch_soft)"

say "1. 冷启动探针（全新解释器进程）：当前口径下带风险样本的 active 灯"
"$PY" -m harness.coldprobe > "$TMPD/cold0.json"
fmt_cold "$TMPD/cold0.json"

say "2. 经运行中的 API 在当前口径下裁决 risk_latch_soft"
curl -sS -X POST "$BASE/api/suite?sample_id=risk_latch_soft" -H 'Content-Type: application/json' -d '{}' > "$TMPD/s0.json"
fmt_suite "$TMPD/s0.json"

say "3. 把口径拨到对面 synth_bytesok（经 API 落盘 policies/caliber.txt）"
curl -sS -X POST "$BASE/api/policy" -H 'Content-Type: application/json' -d '{"caliber":"synth_bytesok"}' > "$TMPD/p1.json"
fmt_policy "$TMPD/p1.json"
printf 'caliber.txt = '; cat policies/caliber.txt

say "4. 同一带风险样本再裁决：soft 与 hard 必须同步翻亮"
for sid in risk_latch_soft risk_latch_hard; do
  curl -sS -X POST "$BASE/api/suite?sample_id=$sid" -H 'Content-Type: application/json' -d '{}' > "$TMPD/$sid.json"
  fmt_suite "$TMPD/$sid.json"
done

say "5. 对照组在 bytesok 下档位不变：green_all 亮；两组反向对照灭"
for sid in green_all green_rx_broken green_tx_broken; do
  curl -sS -X POST "$BASE/api/suite?sample_id=$sid" -H 'Content-Type: application/json' -d '{}' > "$TMPD/$sid.json"
  fmt_suite "$TMPD/$sid.json"
done

say "6. 再次全新进程冷启动探针：必须锚定拨后的 synth_bytesok"
"$PY" -m harness.coldprobe > "$TMPD/cold1.json"
fmt_cold "$TMPD/cold1.json"

say "DEMO_SWITCH_DONE（口径当前留在 synth_bytesok；scripts/set_caliber.sh veto 可复原）"
