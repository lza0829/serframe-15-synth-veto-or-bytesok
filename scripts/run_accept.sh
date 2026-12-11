#!/usr/bin/env bash
# 对外验收一键脚本：两道独立硬门 + 五套样本 × 两口径 + 拨口径对调
# + 冷启动锚定 + 邻线双灯独立。可选参数透传给 harness.acceptance，
# 例如：scripts/run_accept.sh --base-url http://127.0.0.1:13000
set -u

ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# 本机用户态解压的 Icarus Verilog（无 root 安装时）；root11 优先
for d in "$HOME/tools/root11/usr/bin" "$HOME/tools/root/usr/bin"; do
  if [ -x "$d/iverilog" ]; then
    PATH="$d:$PATH"
    break
  fi
done
export PATH

if [ -x "$HOME/venv/bin/python" ]; then
  PY="$HOME/venv/bin/python"
else
  PY="$(command -v python3 || command -v python)"
fi
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

mkdir -p data/runs
set +e
"$PY" -m harness.acceptance "$@" 2>&1 | tee data/runs/acceptance.log
rc=${PIPESTATUS[0]}
set -e
if [ "$rc" -ne 0 ]; then
  echo "run_accept: 验收器退出码 $rc" >&2
  exit "$rc"
fi
if ! grep -q '"ok": true' data/runs/acceptance_report.json; then
  echo "run_accept: acceptance_report.json 顶层 ok 非 true" >&2
  exit 1
fi
echo "RUN_ACCEPT_PASS"
