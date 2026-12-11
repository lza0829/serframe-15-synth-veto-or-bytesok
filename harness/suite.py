"""串帧控制面：只回 title/summary/lines/table/report 与少量视图字段。

通关并卷的裁决口径在 harness.caliber 中持久化（synth_veto / synth_bytesok），
样本事实来自 harness.matrix 的风险波形仿真门；发沿线拍、基线综合、邻线禁串
仍是原有背景硬门，全绿样本下的原有通关纪律保持不变。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from harness import caliber, dual_slot, frame_table, matrix as matrix_mod, synth_parse, wave_parse

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    # 兼容本机用户态解压的 iverilog/yosys（无 root 安装、不在系统 PATH 时也能跑）
    env = matrix_mod._tool_path_env()
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=240,
        env=env,
    )
    text = ((proc.stdout or "") + chr(10) + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def catalog_view() -> dict:
    names = (ROOT / "data" / "fixtures" / "scenario_names.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    return {
        "title": "线册首页",
        "summary": f"已装夹具 {len(names)} 套，覆盖回路、奇偶、节拍、断流、邻线与合装",
        "lines": [
            "本册主骨是异步成帧，不是队列满空，也不是行场像素窗。",
            "夹具只作现象样本；通关要仿真、综合晾单与页面对拍同时站住。",
        ],
        "table": {
            "headers": ["序号", "夹具"],
            "rows": [[str(i), n] for i, n in enumerate(names, 1)],
        },
        "ok": True,
    }


def run_tx_wave() -> dict:
    ok, log = _run("run_sim.sh")
    lines = [ln for ln in log.splitlines() if ln.strip()][-12:]
    return {
        "title": "发沿线拍",
        "summary": "发送沿与回路字节已对齐" if ok else "发沿线拍未过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [["回路激励", "通过" if ok else "失败"], ["标记", wave_parse.sim_banner()]],
        },
        "ok": ok,
    }


def rx_view() -> dict:
    rows = frame_table.byte_rows()
    ok = (RUNS / "sim.log").exists() and "TB_PASS" in (RUNS / "sim.log").read_text(
        encoding="utf-8", errors="replace"
    )
    return {
        "title": "收字成列",
        "summary": "接收字节列与期望对齐" if ok else "请先跑发沿线拍",
        "lines": ["成列只展示可读字节与过否，不甩原始结构包。"],
        "table": {"headers": ["字节", "期望"], "rows": rows},
        "ok": ok,
    }


def edges_view() -> dict:
    return {
        "title": "起止格位",
        "summary": "起位拉低、止位拉高是成帧边界",
        "lines": [
            "起位必须能在线上看到一段低电平。",
            "止位回到高电平；毛刺命运由听边策略决定，题面不点名空桩。",
        ],
        "table": {
            "headers": ["格位", "对外观感"],
            "rows": [["起位", "拉低开帧"], ["数据位", "低位先出"], ["止位", "拉高收束"]],
        },
        "ok": True,
    }


def parity_view() -> dict:
    ok, log = _run("run_parity.sh")
    return {
        "title": "奇偶裁定",
        "summary": "奇偶夹具已跑通" if ok else "奇偶裁定未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-10:] or ["（无输出）"],
        "table": {
            "headers": ["用例", "数据", "期望"],
            "rows": frame_table.parity_rows(),
        },
        "ok": ok,
    }


def baud_view() -> dict:
    ok, log = _run("run_baud.sh")
    return {
        "title": "节拍疏密",
        "summary": "节拍发生器吐沿正常" if ok else "节拍疏密未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-8:] or ["（无输出）"],
        "ok": ok,
    }


def break_view() -> dict:
    ok, log = _run("run_break.sh")
    return {
        "title": "断流标记",
        "summary": "长拉低可记一记断流" if ok else "断流标记未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-8:] or ["（无输出）"],
        "ok": ok,
    }


def loop_view() -> dict:
    return {
        "title": "回路对读",
        "summary": wave_parse.sim_banner(),
        "lines": [
            "发送线折回接收后，字节列必须对得上。",
            "对拍与发沿线拍、收字成列同边，缺一未完成。",
        ],
        "table": {"headers": ["序号", "夹具", "状态"], "rows": wave_parse.scenario_rows()},
        "ok": "已绿" in wave_parse.sim_banner(),
    }


def neighbor_view() -> dict:
    ok_n, log = _run("run_neighbor.sh")
    probe = dual_slot.probe_parallel()
    lamps = probe.get("lamps") or dual_slot.parallel_private_lamps()["lamps"]
    ok = ok_n and probe["ok"]
    return {
        "title": "邻线禁串",
        "summary": probe["note"] if ok else "邻线禁串未过",
        "lines": [
            f"甲槽：{' '.join(probe['a'])}",
            f"乙槽：{' '.join(probe['b'])}",
            *[ln for ln in log.splitlines() if ln.strip()][-6:],
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["双线旁路激励", "通过" if ok_n else "失败"],
                ["双线程私有读", "分开" if probe["ok"] else "串改"],
                *[[f"{lamp['slot']}私有通关灯", "亮" if lamp["lit"] else "灭", lamp["reason"]] for lamp in lamps],
            ],
        },
        "lamps": lamps,
        "ok": ok,
    }


def _baseline_synth() -> dict:
    """原有综合硬门：yosys 综合出厂 RTL，不得出现锁存痕迹。"""
    ok, log = _run("run_synth.sh")
    status = synth_parse.synth_status()
    latch_hit = synth_parse.latch_hit(log) if log else status["latch_hit"]
    good = bool(ok and (not latch_hit) and ("SYNTH_PASS" in log))
    return {"ok": good, "latch_hit": latch_hit, "log": log}


def run_synth(sample_id: str | None = None) -> dict:
    """综合晾单页：基线综合硬门 + 五套样本的风险条目如实对拍。"""
    base = _baseline_synth()
    mat = matrix_mod.build_matrix()
    sid = sample_id or mat["active_sample"]
    rec = matrix_mod.sample_record(mat, sid)

    rows: list[list[str]] = []
    for s in mat["samples"]:
        obs = s["observed"]
        if obs["risk_entry_count"]:
            risk_txt = f"{obs['risk_entry_count']} 条 / 最高严重度 {obs['severity']}"
        else:
            risk_txt = "全绿无风险"
        mark = "●本轮 " if s["id"] == mat["active_sample"] else ""
        codes = " ".join(e["code"] for e in obs["entries"]) or "—"
        rows.append([
            mark + s["label"],
            risk_txt,
            "可交付" if obs["tx_edge_ok"] else "不可交付",
            "可交付" if obs["rx_bytes_ok"] else "不可交付",
            codes,
        ])

    active_obs = rec["observed"] if rec else {}
    active_green = active_obs.get("risk_entry_count", 0) == 0
    cal = mat["caliber"]
    lines = [
        f"风险波形仿真门：{'通过' if mat['gate']['ok'] else '未过'}（{mat['gate']['banner'].get('samples', '?')} 套样本）",
        f"基线综合（出厂 RTL）：{'SYNTH_PASS 无锁存' if base['ok'] else '综合未过或有锁存痕迹'}",
        *[
            f"[{s['id']}] {s['label']}：风险 {s['observed']['risk_entry_count']} 条，"
            f"发沿{'过' if s['observed']['tx_edge_ok'] else '坏'} / 收字{'过' if s['observed']['rx_bytes_ok'] else '坏'}"
            + ("；" + "、".join(e["code"] for e in s["observed"]["entries"]) if s["observed"]["entries"] else "")
            for s in mat["samples"]
        ],
        f"本轮样本 {mat['active_sample']} 晾单{'全绿' if active_green else '未亮绿（有锁存风险条目）'}；"
        f"当前口径「{mat['caliber_label']}」。",
    ]
    return {
        "title": "综合晾单",
        "summary": (
            f"已按 {mat['sample_count']} 套样本逐套对拍：{len(mat['risk_sample_ids'])} 套带锁存风险、"
            f"{len(mat['green_sample_ids'])} 套全绿；风险条目按波形实情逐条列出。"
        ),
        "lines": lines,
        "table": {
            "headers": ["样本", "晾单风险条目", "发沿线拍", "收字成列", "风险编码"],
            "rows": rows,
        },
        "ok": bool(base["ok"] and mat["gate"]["ok"] and mat["all_samples_reproduced"]),
        "baseline_synth_ok": base["ok"],
        "active_sample": mat["active_sample"],
        "active_sheet_green": active_green,
        "caliber": cal,
        "matrix": mat,
    }


def policy_view() -> dict:
    cur = caliber.get_caliber()
    catalog = matrix_mod.load_catalog()
    return {
        "title": "裁决口径",
        "summary": f"通关并卷当前锚定：{caliber.CALIBERS[cur]['label']}",
        "lines": [
            caliber.CALIBERS[cur]["rule"],
            "口径选择落盘 policies/caliber.txt（镜像 policies/active），冷启动重跑后仍锚定同一口径。",
        ],
        "table": {
            "headers": ["口径", "名称", "裁决规则", "锚定"],
            "rows": [
                [key, info["label"], info["rule"], "● 当前" if key == cur else ""]
                for key, info in caliber.CALIBERS.items()
            ],
        },
        "ok": True,
        "caliber": cur,
        "caliber_label": caliber.CALIBERS[cur]["label"],
        "calibers": caliber.list_calibers(),
        "active_sample": caliber.get_active_sample(),
        "samples": [{"id": s["id"], "label": s["label"], "group": s["group"]} for s in catalog["samples"]],
    }


def update_policy(body: dict[str, Any]) -> dict:
    cal = body.get("caliber") or body.get("mode") or body.get("policy")
    sid = body.get("sample_id") or body.get("sample")
    if cal:
        caliber.set_caliber(str(cal))
    if sid:
        ids = {s["id"] for s in matrix_mod.load_catalog()["samples"]}
        if str(sid) not in ids:
            raise ValueError(f"未知样本 id：{sid!r}（可选 {sorted(ids)}）")
        caliber.set_active_sample(str(sid))
    return policy_view()


def matrix_view() -> dict:
    mat = matrix_mod.build_matrix()
    rows = []
    for s in mat["samples"]:
        o = s["observed"]
        rows.append([
            s["id"],
            s["label"],
            "亮" if s["lit"][caliber.VETO] else "灭",
            "亮" if s["lit"][caliber.BYTESOK] else "灭",
            "亮" if s["lit"]["active"] else "灭",
            f"{o['risk_entry_count']}条/sev{o['severity']}",
            "一致" if s["matches_spec"] else "矛盾:" + "；".join(s["mismatches"]),
        ])
    return {
        "title": "验收矩阵",
        "summary": f"口径 {mat['caliber_label']}；{mat['sample_count']} 套样本全部复现"
                   if mat["all_samples_reproduced"] else "样本矩阵尚未全部复现",
        "lines": [
            f"硬门一 风险波形仿真门：{'独立通过' if mat['gate']['ok'] else '未通过'}",
            "硬门二 晾单风险条目与通关结论一致可核：见每套样本的两口径亮灭与一致性列",
            "同一带风险样本在 veto/bytesok 下必须截然两档；全绿正向两口径同亮；两组反向对照两口径同灭。",
        ],
        "table": {
            "headers": ["样本", "名称", "veto 并卷", "bytesok 并卷", "当前口径", "风险实情", "对拍"],
            "rows": rows,
        },
        "ok": bool(mat["all_samples_reproduced"] and mat["all_specs_match"]),
        "matrix": mat,
    }


def verdict_for_record(rec: dict[str, Any], cal: str, *, background_ok: bool) -> dict:
    """纯裁决装配：口径规则 + 原有背景硬门，产出通关并卷亮灭。"""
    obs = rec["observed"]
    rule_lit = caliber.decide_lit(
        tx_ok=obs["tx_edge_ok"],
        rx_ok=obs["rx_bytes_ok"],
        risk_entry_count=obs["risk_entry_count"],
        caliber=cal,
    )
    return {
        "rule_ok": rule_lit,
        "background_ok": bool(background_ok),
        "ok": bool(rule_lit and background_ok),
    }


def run_suite(sample_id: str | None = None) -> dict:
    """通关并卷：按持久化口径对当前样本裁决，并保留原有背景合取纪律。"""
    mat = matrix_mod.build_matrix()
    cal = mat["caliber"]
    sid = sample_id or mat["active_sample"]
    rec = matrix_mod.sample_record(mat, sid)
    if rec is None:
        raise ValueError(f"未知样本 id：{sid!r}")

    tx = run_tx_wave()
    base = _baseline_synth()
    nb = neighbor_view()
    background_ok = bool(tx.get("ok") and base["ok"] and nb.get("ok"))
    verdict = verdict_for_record(rec, cal, background_ok=background_ok)
    lit = verdict["ok"]
    obs = rec["observed"]
    cal_info = caliber.CALIBERS[cal]

    if lit:
        head = f"通关并卷亮绿放行（{cal_info['label']} · {rec['label']}）"
    else:
        reasons = []
        if not obs["tx_edge_ok"]:
            reasons.append("发沿线拍不可交付")
        if not obs["rx_bytes_ok"]:
            reasons.append("收字成列不可交付")
        if cal == caliber.VETO and obs["risk_entry_count"] > 0:
            reasons.append(f"综合晾单有 {obs['risk_entry_count']} 条锁存风险，一票否决")
        if not background_ok:
            reasons.append("原有背景硬门（发沿脚本/基线综合/邻线禁串）未齐")
        if not reasons:
            reasons.append("口径裁决未过")
        head = f"通关并卷灭灯判败（{cal_info['label']} · {rec['label']}）：" + "；".join(reasons)

    lines = [
        f"裁决口径：{cal_info['label']}（{cal}）——{cal_info['rule']}",
        f"当前样本：{rec['id']}｜{rec['label']}",
        f"发沿线拍是否可交付：{'是' if obs['tx_edge_ok'] else '否'}（{len([c for c in obs['checks'] if c['channel']=='tx_edge'])} 条波形检查）",
        f"收字成列是否可交付：{'是' if obs['rx_bytes_ok'] else '否'}",
        f"综合晾单风险条目：{obs['risk_entry_count']} 条，最高严重度 {obs['severity']}"
        + ("（" + "、".join(e["code"] for e in obs["entries"]) + "）" if obs["entries"] else "（全绿）"),
        f"口径裁决灯：{'亮' if verdict['rule_ok'] else '灭'}；原有背景硬门：{'齐' if background_ok else '不齐'}",
        f"邻线禁串私有灯：甲槽 {'亮' if any(l['slot']=='甲槽' and l['lit'] for l in nb.get('lamps',[])) else '灭'} / "
        f"乙槽 {'亮' if any(l['slot']=='乙槽' and l['lit'] for l in nb.get('lamps',[])) else '灭'}（双线程独立）",
        head,
        "晾单页与并卷页对同一运动样本、同一口径必须同亮同灭；矛盾即整笔未通过。",
    ]
    table = {
        "headers": ["合取项", "结果"],
        "rows": [
            ["裁决口径", f"{cal_info['label']}（{cal}）"],
            ["当前样本", f"{rec['id']} {rec['label']}"],
            ["发沿线拍（样本波形实情）", "可交付" if obs["tx_edge_ok"] else "不可交付"],
            ["收字成列（样本波形实情）", "可交付" if obs["rx_bytes_ok"] else "不可交付"],
            ["综合晾单风险条目", f"{obs['risk_entry_count']} 条 / 严重度 {obs['severity']}"],
            ["风险条目对本口径的作用", "一票否决，未绿即灭" if cal == caliber.VETO else "不单独灭灯，只认两帧页"],
            ["发沿线拍脚本硬门", "过" if tx.get("ok") else "未过"],
            ["基线综合无锁存硬门", "过" if base["ok"] else "未过"],
            ["邻线禁串双线程私有灯", "过" if nb.get("ok") else "未过"],
            ["口径裁决", "亮绿" if verdict["rule_ok"] else "灭灯"],
            ["通关并卷总灯", "亮绿" if lit else "灭灯"],
        ],
    }
    report = "\n".join([
        "【通关并卷裁决单】",
        f"口径：{cal_info['label']} ({cal})",
        f"样本：{rec['id']} / {rec['label']}",
        f"发沿线拍可交付={obs['tx_edge_ok']}；收字成列可交付={obs['rx_bytes_ok']}",
        f"综合晾单风险条目={obs['risk_entry_count']}（severity={obs['severity']}）",
        f"口径裁决亮灭={verdict['rule_ok']}；背景硬门齐={background_ok}",
        f"通关并卷最终亮灭={'亮绿' if lit else '灭灯'}",
        f"结论：{head}",
    ])
    return {
        "title": "通关并卷",
        "summary": head,
        "lines": lines,
        "table": table,
        "report": report,
        "ok": lit,
        "caliber": cal,
        "caliber_label": cal_info["label"],
        "active_sample": sid,
        "rule_ok": verdict["rule_ok"],
        "background_ok": background_ok,
        "record": rec,
        "matrix": mat,
        "neighbor": {"ok": nb.get("ok"), "lamps": nb.get("lamps", [])},
    }


def guide_view() -> dict:
    return {
        "title": "入门说明",
        "summary": "串帧观测面使用约定",
        "lines": [
            "页面只展示中文摘要、表格与短备忘，不会弹出原始结构包。",
            "先看线册首页，再按需跑发沿线拍、奇偶裁定、节拍疏密、断流标记。",
            "通关并卷支持两种裁决口径：晾单一票否决 / 通关只认成帧页；口径选择持久锚定，冷启动不变。",
            "综合晾单按样本逐条列出锁存风险；风险波形仿真门与一致性可核门是两道彼此独立的硬门。",
            "菜单不用英文缩写或实验室速记词。",
        ],
        "ok": True,
    }
