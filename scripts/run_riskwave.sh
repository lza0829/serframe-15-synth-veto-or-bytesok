#!/bin/sh
# 硬门一：风险波形仿真门。
# 逐套样本驱动真实成帧通路与综合/合装旁路钩，产出 data/runs/riskwave.log。
# 门是否通过只看测试台是否打印 TB_PASS risk_wave（测试台内部已对每条
# 风险条目与每一帧事实做自检）；风险样本“有风险条目”是如实观测，不是门失败。
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

# 本机用户态解压的 Icarus Verilog（无 root 安装、不在系统 PATH 时）；
# root11 为可用的 v11 工具链，优先于 root 下与本机 glibc 不兼容的 v12。
for d in "$HOME/tools/root11/usr/bin" "$HOME/tools/root/usr/bin"; do
  if [ -x "$d/iverilog" ]; then
    PATH="$d:$PATH"
    break
  fi
done
export PATH

IVERILOG_BIN="${IVERILOG:-iverilog}"
VVP_BIN="${VVP:-vvp}"

"$IVERILOG_BIN" -g2012 -I rtl -o "$OUT/riskwave.vvp" \
  rtl/baud_gen.v \
  rtl/parity_unit.v \
  rtl/uart_tx.v \
  rtl/uart_rx.v \
  rtl/break_watch.v \
  rtl/mid_pulse.v \
  rtl/sticky_err.v \
  rtl/dual_lane.v \
  rtl/batch_lane.v \
  rtl/uart_top.v \
  tb/tb_risk_wave.v

"$VVP_BIN" "$OUT/riskwave.vvp" 2>&1 | tee "$OUT/riskwave.log"
grep -q "TB_PASS risk_wave" "$OUT/riskwave.log"
grep -q "RISK_WAVE_GATE" "$OUT/riskwave.log"
echo "RISKWAVE_PASS" | tee -a "$OUT/riskwave.log"
