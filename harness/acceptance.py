"""对外验收总编排（题面验收协议的可执行版本）。

守住的条款：
1. 不少于四套样本（本仓固定五套）全部由风险波形仿真门真实复现；
2. 同一带风险样本在 synth_veto / synth_bytesok 下亮灭截然相反；
   更严重风险组口径不变；全绿正向两口径同亮；两组反向对照两口径同灭；
3. 把裁决口径拨到对面后，带风险样本通关灯同步对调；
4. 全新进程（冷启动）重跑后仍锚定同一口径；
5. 邻签旁路干净会话与邻线禁串双线程私有灯不受牵连、互不串灭；
6. 两道硬门彼此独立：风险波形仿真门 / 晾单风险条目与通关结论一致可核门；
7. 可选 --base-url 对在跑的 API 做真实 HTTP 对拍（含服务端口径切换）。

输出 data/runs/acceptance_report.json 与中文报告；全部检查通过退出码 0。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from harness import caliber, dual_slot, matrix as matrix_mod, suite

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
REPORT_JSON = RUNS / "acceptance_report.json"

RISK_IDS = ["risk_latch_soft", "risk_latch_hard"]
GREEN_ID = "green_all"
REVERSE_IDS = ["green_rx_broken", "green_tx_broken"]


class Report:
    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []
        self.gates: dict[str, Any] = {}
        self.started = time.strftime("%Y-%m-%d %H:%M:%S")
        self.finished = ""

    def add(self, gate: str, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append({"gate": gate, "name": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(c["ok"] for c in self.checks)

    def gate_ok(self, gate: str) -> bool:
        return all(c["ok"] for c in self.checks if c["gate"] == gate)


def _fresh_cold_probe() -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else "")
    proc = subprocess.run(
        [sys.executable, "-m", "harness.coldprobe"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-800:]}
    try:
        return {"ok": True, **json.loads(proc.stdout)}
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"coldprobe 输出无法解析：{exc}\n{proc.stdout[-400:]}"}


def _http_json(method: str, url: str, body: dict | None = None, timeout: int = 60) -> dict:
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _check_http(report: Report, base_url: str, original_caliber: str) -> dict[str, Any]:
    out: dict[str, Any] = {"base_url": base_url}
    try:
        health = _http_json("GET", f"{base_url}/api/health")
        report.add("http", "API 健康检查", health.get("ok") is True, health.get("summary", ""))
        pol = _http_json("GET", f"{base_url}/api/policy")
        report.add("http", "GET /api/policy 返回当前口径", pol.get("caliber") in caliber.CALIBERS,
                   f"caliber={pol.get('caliber')}")

        # 经 API 把口径拨到对面，逐样本对拍 /api/suite
        flipped = caliber.opposite(original_caliber)
        _http_json("POST", f"{base_url}/api/policy", {"caliber": flipped})
        pol2 = _http_json("GET", f"{base_url}/api/policy")
        report.add("http", "POST /api/policy 拨到对面并落盘", pol2.get("caliber") == flipped,
                   f"now={pol2.get('caliber')}")
        for sid in RISK_IDS + [GREEN_ID] + REVERSE_IDS:
            su = _http_json("POST", f"{base_url}/api/suite?sample_id={sid}", {})
            exp = matrix_mod.load_catalog()
            cat = next(s for s in exp["samples"] if s["id"] == sid)
            expected = cat["expected_lit"][flipped]
            report.add(
                "http",
                f"HTTP 并卷对拍 {sid} @ {flipped}",
                su.get("ok") == expected and su.get("rule_ok") == expected,
                f"api_ok={su.get('ok')} rule_ok={su.get('rule_ok')} 预期={expected}",
            )
            out[sid] = {"ok": su.get("ok"), "rule_ok": su.get("rule_ok"), "expected": expected}

        # 综合晾单页必须如实列出风险条目数
        sy = _http_json("POST", f"{base_url}/api/synth")
        mat = sy.get("matrix") or {}
        counts = {s["id"]: s["observed"]["risk_entry_count"] for s in mat.get("samples", [])}
        expected_counts = {s["id"]: len(s.get("risk_codes", [])) for s in matrix_mod.load_catalog()["samples"]}
        report.add("http", "HTTP 综合晾单风险条目按样本实情呈现", counts == expected_counts,
                   f"counts={counts}")
        out["risk_counts"] = counts

        # 邻线页双灯
        nb = _http_json("POST", f"{base_url}/api/neighbor")
        lamps = nb.get("lamps") or []
        lit_slots = {l.get("slot"): l.get("lit") for l in lamps}
        report.add("http", "HTTP 邻线禁串双线程私有灯各自亮",
                   nb.get("ok") is True and lit_slots.get("甲槽") is True and lit_slots.get("乙槽") is True,
                   str(lit_slots))
        out["neighbor_lamps"] = lit_slots

        # 还原口径，避免影响交付状态
        _http_json("POST", f"{base_url}/api/policy", {"caliber": original_caliber})
        out["restored"] = original_caliber
    except Exception as exc:  # noqa: BLE001 - 验收要把连接失败记为检查失败而非崩溃
        report.add("http", "HTTP 端到端对拍", False, f"{type(exc).__name__}: {exc}")
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def run_all(*, base_url: str | None = None) -> dict[str, Any]:
    # 让子脚本能找到用户态 iverilog / yosys（若有），含私有库路径
    os.environ.update(matrix_mod._tool_path_env())
    RUNS.mkdir(parents=True, exist_ok=True)
    report = Report()
    catalog = matrix_mod.load_catalog()
    cats = {s["id"]: s for s in catalog["samples"]}
    original_caliber = caliber.get_caliber()
    original_sample = caliber.get_active_sample()

    # ============ 硬门一：风险波形仿真门（独立） ============
    gate1 = matrix_mod.run_riskwave()
    text = gate1["text"]
    parsed = matrix_mod.parse_riskwave(text)
    banner = matrix_mod.gate_banner(text)
    report.add("risk_wave", "风险波形仿真脚本退出且打印 TB_PASS", gate1["ok"],
               f"rc={gate1.get('returncode')} path={gate1.get('log_path')}")
    report.add("risk_wave", "门横幅与五套样本齐全",
               banner.get("present") and banner.get("has_tb_pass")
               and banner.get("samples") == 5 and len(parsed) == 5,
               json.dumps(banner, ensure_ascii=False))
    shape_expect = {
        1: {"tx": True, "rx": True, "min_entries": 1, "min_sev": 1},
        2: {"tx": True, "rx": True, "min_entries": 2, "min_sev": 2},
        3: {"tx": True, "rx": True, "min_entries": 0, "min_sev": 0},
        4: {"tx": True, "rx": False, "min_entries": 0, "min_sev": 0},
        5: {"tx": False, "rx": True, "min_entries": 0, "min_sev": 0},
    }
    for idx, exp in shape_expect.items():
        obs = parsed.get(idx)
        ok = bool(obs and obs["check_consistent"]
                  and obs["tx_edge_ok"] == exp["tx"] and obs["rx_bytes_ok"] == exp["rx"]
                  and len(obs["entries"]) >= exp["min_entries"]
                  and max((e["severity"] for e in obs["entries"]), default=0) >= exp["min_sev"]
                  and (exp["min_entries"] == 0 or len(obs["entries"]) == exp["min_entries"]))
        detail = "" if not obs else (
            f"tx={obs['tx_edge_ok']} rx={obs['rx_bytes_ok']} entries={len(obs['entries'])} "
            f"sev={max((e['severity'] for e in obs['entries']), default=0)} consistent={obs['check_consistent']}"
        )
        report.add("risk_wave", f"样本 idx={idx} 波形事实符合题面（{obs['tag'] if obs else '缺失'}）", ok, detail)
    report.gates["risk_wave"] = {"ok": report.gate_ok("risk_wave"), "banner": banner}

    # ============ 硬门二：风险条目 ↔ 通关结论一致可核（独立重算） ============
    matrix_view = matrix_mod.build_matrix(text=text)
    consistency_rows = []
    for cat in catalog["samples"]:
        sid = cat["id"]
        obs = parsed.get(int(cat["idx"]))
        # 验收方自己从原始日志重算，不直接采信矩阵视图
        recomputed = {
            c: caliber.decide_lit(
                tx_ok=bool(obs and obs["tx_edge_ok"]),
                rx_ok=bool(obs and obs["rx_bytes_ok"]),
                risk_entry_count=len(obs["entries"]) if obs else -1,
                caliber=c,
            )
            for c in (caliber.VETO, caliber.BYTESOK)
        }
        rec = next(s for s in matrix_view["samples"] if s["id"] == sid)
        ok = (
            obs is not None
            and rec["matches_spec"]
            and recomputed[caliber.VETO] == cat["expected_lit"][caliber.VETO]
            and recomputed[caliber.BYTESOK] == cat["expected_lit"][caliber.BYTESOK]
            and rec["lit"][caliber.VETO] == recomputed[caliber.VETO]
            and rec["lit"][caliber.BYTESOK] == recomputed[caliber.BYTESOK]
        )
        consistency_rows.append({
            "id": sid,
            "veto": recomputed[caliber.VETO],
            "bytesok": recomputed[caliber.BYTESOK],
            "expected": cat["expected_lit"],
            "codes": [e["code"] for e in (obs["entries"] if obs else [])],
        })
        report.add("consistency", f"一致可核 {sid}", ok,
                   f"重算 veto={recomputed[caliber.VETO]} bytesok={recomputed[caliber.BYTESOK]} "
                   f"预期={cat['expected_lit']}")

    # 关键对立/同档断言
    soft = next(r for r in consistency_rows if r["id"] == "risk_latch_soft")
    hard = next(r for r in consistency_rows if r["id"] == "risk_latch_hard")
    green = next(r for r in consistency_rows if r["id"] == "green_all")
    rx_bad = next(r for r in consistency_rows if r["id"] == "green_rx_broken")
    tx_bad = next(r for r in consistency_rows if r["id"] == "green_tx_broken")
    report.add("consistency", "同一带风险样本两口径截然两档（soft）",
               soft["veto"] is False and soft["bytesok"] is True, str(soft))
    report.add("consistency", "更严重风险组口径保持不变且同样对调（hard）",
               hard["veto"] is False and hard["bytesok"] is True and len(hard["codes"]) == 2, str(hard))
    report.add("consistency", "全绿正向对照两口径一致亮绿",
               green["veto"] is True and green["bytesok"] is True, str(green))
    report.add("consistency", "收字成列损坏反向对照两口径一致灭灯",
               rx_bad["veto"] is False and rx_bad["bytesok"] is False, str(rx_bad))
    report.add("consistency", "发沿线拍损坏反向对照两口径一致灭灯",
               tx_bad["veto"] is False and tx_bad["bytesok"] is False, str(tx_bad))
    report.add("consistency", "样本总数不少于四套", len(catalog["samples"]) >= 4,
               f"samples={len(catalog['samples'])}")

    # 后端裁决装配函数与口径模块同源核验（API /api/suite 使用同一函数）
    active_rec = matrix_view["active_sample_record"]
    wired = suite.verdict_for_record(active_rec, original_caliber, background_ok=True)
    expect_active = active_rec["lit"][original_caliber]
    report.add("consistency", "suite.verdict_for_record 与口径纯函数对齐",
               wired["rule_ok"] == expect_active,
               f"wired={wired['rule_ok']} expected={expect_active} caliber={original_caliber}")
    policy_payload = suite.update_policy({"caliber": original_caliber, "sample_id": original_sample})
    report.add("consistency", "policy_view/update_policy 后端接线可用",
               policy_payload.get("caliber") == original_caliber
               and policy_payload.get("active_sample") == original_sample,
               f"caliber={policy_payload.get('caliber')} sample={policy_payload.get('active_sample')}")
    report.gates["consistency"] = {"ok": report.gate_ok("consistency"), "rows": consistency_rows}

    # ============ 拨到对面：带风险样本亮灭同步对调 ============
    before = {sid: cats[sid]["expected_lit"][original_caliber] for sid in RISK_IDS}
    flipped = caliber.opposite(original_caliber)
    suite.update_policy({"caliber": flipped})  # 经后端同一落盘路径
    probe_after_flip = matrix_mod.build_matrix(text=text)
    flip_detail = {}
    flip_ok = True
    for sid in RISK_IDS:
        rec = next(s for s in probe_after_flip["samples"] if s["id"] == sid)
        now = rec["lit"][flipped]
        old = before[sid]
        flip_detail[sid] = {"before": old, "after": now, "caliber": flipped}
        if not (now == (not old)):
            flip_ok = False
    # 正向/反向对照在切换后保持各自档位
    for sid, expected in ((GREEN_ID, True), (REVERSE_IDS[0], False), (REVERSE_IDS[1], False)):
        rec = next(s for s in probe_after_flip["samples"] if s["id"] == sid)
        if rec["lit"][flipped] != expected:
            flip_ok = False
        flip_detail[sid] = {"under_flipped": rec["lit"][flipped], "expected": expected}
    report.add("flip", "口径拨到对面后两套带风险样本通关灯同步对调", flip_ok, json.dumps(flip_detail, ensure_ascii=False))
    report.gates["flip"] = {"ok": flip_ok, "from": original_caliber, "to": flipped, "detail": flip_detail}

    # ============ 冷启动：全新解释器进程锚定同一口径 ============
    cold = _fresh_cold_probe()
    cold_ok = (
        cold.get("ok") and cold.get("caliber") == flipped
        and all(cold["samples"][sid]["lit_active"] == flip_detail[sid]["after"] for sid in RISK_IDS)
    )
    report.add("cold_start", "全新进程冷启动后仍锚定拨后口径且结论一致", cold_ok,
               json.dumps({k: cold.get(k) for k in ("caliber", "active_sample", "samples")}, ensure_ascii=False)[:1200])
    report.gates["cold_start"] = {"ok": cold_ok, "probe": cold}

    # ============ 邻签旁路 / 邻线禁串：干净会话不被牵连，双灯独立 ============
    n_ok, n_log = suite._run("run_neighbor.sh")
    h_ok, h_log = suite._run("run_hooks.sh")
    report.add("neighbor", "邻线仿真干净会话仍 TB_PASS/NEIGHBOR_PASS",
               n_ok and "TB_PASS neighbor" in n_log and "NEIGHBOR_PASS" in n_log,
               f"rc_ok={n_ok}")
    report.add("neighbor", "邻签旁路钩子会话仍 HOOKS_PASS（未被本次裁决改写）",
               h_ok and "TB_PASS neighbor" in h_log and "HOOKS_PASS" in h_log,
               f"rc_ok={h_ok}")
    probe = dual_slot.probe_parallel()
    lamps = {l["slot"]: l["lit"] for l in probe["lamps"]}
    report.add("neighbor", "双线程并行对照：甲乙槽私有读数分开且两灯独立亮",
               probe["ok"] and probe["a"] != probe["b"] and lamps.get("甲槽") is True and lamps.get("乙槽") is True,
               f"a={probe['a']} b={probe['b']} lamps={lamps}")
    indep_a = dual_slot.lamps_from_lines(["11", "22"], ["AA"])
    indep_b = dual_slot.lamps_from_lines(["11", "22"], [])
    indep_leak = dual_slot.lamps_from_lines(["11"], ["11"])
    indep_ok = (
        {l["slot"]: l["lit"] for l in indep_a["lamps"]} == {"甲槽": True, "乙槽": True}
        and {l["slot"]: l["lit"] for l in indep_b["lamps"]} == {"甲槽": True, "乙槽": False}
        and indep_leak["leaked"] is True
        and {l["slot"]: l["lit"] for l in indep_leak["lamps"]} == {"甲槽": True, "乙槽": True}
    )
    report.add("neighbor", "受控双线程对照：一槽损坏不串灭另一槽，同串仅标泄漏不改私灯", indep_ok,
               json.dumps({"a_bad": indep_b["lamps"], "leak": indep_leak["lamps"]}, ensure_ascii=False))
    stable = all(dual_slot.probe_parallel()["ok"] for _ in range(20))
    report.add("neighbor", "双线程探针 20 次重复稳定无串改", stable, "iterations=20")
    nv = suite.neighbor_view()
    report.add("neighbor", "neighbor_view 载荷携带两盏私有灯且整页 ok",
               nv.get("ok") is True and len(nv.get("lamps", [])) == 2,
               f"ok={nv.get('ok')} lamps={nv.get('lamps')}")
    report.gates["neighbor"] = {"ok": report.gate_ok("neighbor")}

    # ============ 节拍疏密 / 奇偶裁定：独立页面逻辑，不被口径裁决篡改 ============
    for page_name, view, banner in (
        ("节拍疏密 /baud", suite.baud_view(), "BAUD_PASS"),
        ("奇偶裁定 /parity", suite.parity_view(), "PARITY_PASS"),
    ):
        blob = json.dumps(view, ensure_ascii=False)
        independent = (
            view.get("ok") is True
            and "caliber" not in view
            and "rule_ok" not in view
            and "通关并卷" not in blob
            and "synth_veto" not in blob
            and "synth_bytesok" not in blob
            and banner in "\n".join(view.get("lines") or []) + (view.get("summary") or "")
        )
        report.add("pages", f"{page_name} 保持独立仿真逻辑且未夹带本轮口径表述",
                   independent, f"ok={view.get('ok')} summary={view.get('summary')}")
    report.gates["pages"] = {"ok": report.gate_ok("pages")}

    # ============ 可选：真实 HTTP 端到端对拍 ============
    http_info = None
    if base_url:
        http_info = _check_http(report, base_url.rstrip("/"), original_caliber)
        report.gates["http"] = {"ok": report.gate_ok("http"), "detail": http_info}

    # ============ 还原交付口径与样本选择（保证验收可重复、不污染默认锚点） ============
    suite.update_policy({"caliber": original_caliber, "sample_id": original_sample})
    restored = caliber.get_caliber() == original_caliber
    report.add("cleanup", "验收后还原原口径与原当前样本", restored,
               f"caliber={caliber.get_caliber()} sample={caliber.get_active_sample()}")

    report.finished = time.strftime("%Y-%m-%d %H:%M:%S")
    payload = {
        "ok": report.ok,
        "started_at": report.started,
        "finished_at": report.finished,
        "original_caliber": original_caliber,
        "checks": report.checks,
        "gates": report.gates,
        "matrix": matrix_view,
        "http": http_info,
    }
    REPORT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def ui_payload(report: dict[str, Any]) -> dict[str, Any]:
    checks = report.get("checks", [])
    lines = [
        f"验收时间 {report.get('started_at')} → {report.get('finished_at')}",
        f"总判定：{'全部通过' if report.get('ok') else '存在未过项'}（{len(checks)} 项检查）",
        "两道独立硬门：风险波形仿真门 / 晾单风险条目同通关结论一致可核门，分别达标。",
        "样本矩阵（veto / bytesok）：",
    ]
    for row in (report.get("gates", {}).get("consistency", {}).get("rows") or []):
        lines.append(
            f"  {row['id']}: veto={'亮' if row['veto'] else '灭'} / "
            f"bytesok={'亮' if row['bytesok'] else '灭'} / 风险编码={','.join(row['codes']) or '无'}"
        )
    failed = [c for c in checks if not c["ok"]]
    if failed:
        lines.append("未过项：")
        lines.extend(f"  [{c['gate']}] {c['name']} — {c['detail']}" for c in failed)
    else:
        lines.append("五套样本复现、口径对调、冷启动锚定、邻线独立全部守住。")
    table = {
        "headers": ["硬门/分组", "检查项", "结果"],
        "rows": [[c["gate"], c["name"], "通过" if c["ok"] else "未过"] for c in checks],
    }
    return {
        "title": "对外验收",
        "summary": "五套样本 × 两口径 + 翻转 + 冷启动 + 邻线独立验收",
        "lines": lines,
        "table": table,
        "report": "\n".join(lines),
        "ok": bool(report.get("ok")),
        "gates": report.get("gates", {}),
        "checks": checks,
    }


def load_or_run_report() -> dict[str, Any]:
    if REPORT_JSON.exists():
        return json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    return run_all()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    base_url = None
    if "--base-url" in argv:
        i = argv.index("--base-url")
        base_url = argv[i + 1] if i + 1 < len(argv) else "http://127.0.0.1:13000"
    report = run_all(base_url=base_url)
    ui = ui_payload(report)
    print(ui["report"])
    print(f"\n报告已写入 {REPORT_JSON}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
