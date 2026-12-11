#!/bin/sh
# 裁决口径拨档助手：
#   scripts/set_caliber.sh veto                 # 晾单一票否决（默认）
#   scripts/set_caliber.sh bytesok              # 通关只认成帧页
#   scripts/set_caliber.sh bytesok risk_latch_hard   # 同时指定本轮样本
# 落盘 policies/caliber.txt 与 policies/active，冷启动新进程同样读到。
set -eu

ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
for d in "$HOME/tools/root11/usr/bin" "$HOME/tools/root/usr/bin"; do
  if [ -x "$d/iverilog" ]; then PATH="$d:$PATH"; break; fi
done
export PATH
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

CAL="${1:?用法: set_caliber.sh veto|bytesok [sample_id]}"
SAMPLE="${2:-}"

if [ -x "$HOME/venv/bin/python" ]; then PY="$HOME/venv/bin/python"; else PY="$(command -v python3)"; fi

if [ -n "$SAMPLE" ]; then
  "$PY" - "$CAL" "$SAMPLE" <<'PYEOF'
import sys
from harness import caliber
cal = caliber.set_caliber(sys.argv[1])
sid = caliber.set_active_sample(sys.argv[2])
print(f"caliber={cal} ({caliber.CALIBERS[cal]['label']}) active_sample={sid}")
PYEOF
else
  "$PY" - "$CAL" <<'PYEOF'
import sys
from harness import caliber
cal = caliber.set_caliber(sys.argv[1])
print(f"caliber={cal} ({caliber.CALIBERS[cal]['label']}) active_sample={caliber.get_active_sample()}")
PYEOF
fi
