# 串帧（serframe）

异步串行成帧观测底座。主骨：起止位成帧 · 节拍疏密 · 奇偶裁定 · 断流 → 仿真过 ∧ 综合无锁存 ∧ 页面对拍。

```bash
docker compose up -d --build
```

观测 http://127.0.0.1:8000 · API http://127.0.0.1:13000

## 风险裁决双口径与验收

综合晾单标出锁存风险条目时，通关并卷支持两种可拨口径（落盘 `policies/caliber.txt`，冷启动锚定）：

- `synth_veto` 晾单一票否决（默认）：带任一锁存风险条目即灭灯，哪怕发沿线拍、收字成列齐整；
- `synth_bytesok` 通关只认成帧页：只认发沿线拍与收字成列是否可交付，风险条目不单独灭灯。

五套样本（轻/重风险组、全绿正向、收字损坏、发沿损坏）在两口径下的亮灭矩阵、
两道彼此独立的硬门（风险波形仿真门 / 风险条目↔通关结论一致可核门）、
拨档对调与冷启动证据，见 [验收说明.md](验收说明.md)。

```bash
bash scripts/run_riskwave.sh          # 硬门一：真实 Icarus 仿真五套样本
bash scripts/run_accept.sh            # 两道独立门 + 矩阵 + 拨档对调 + 冷启动 + 邻线双灯（41 项含 HTTP 与页面独立）
bash scripts/demo_caliber_switch.sh   # 对运行中的 API 演示拨档对调与冷探针
cd frontend && npm install && npm run dev   # 界面 http://127.0.0.1:5173（/api 代理 13000）
```
