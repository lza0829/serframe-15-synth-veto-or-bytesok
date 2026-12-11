"""样本矩阵：运行风险波形仿真门、解析逐样本事实、按口径计算通关亮灭。

事实唯一来源是 data/runs/riskwave.log（tb_risk_wave.v 的真实仿真输出）；
data/samples/matrix.json 只登记样本身份与验收预期，不参与事实生成。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from harness import caliber

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "samples" / "matrix.json"
RUNS = ROOT / "data" / "runs"
RISKWAVE_LOG = RUNS / "riskwave.log"
RISKWAVE_SCRIPT = ROOT / "scripts" / "run_riskwave.sh"

_SUMMARY_RE = re.compile(
    r"SAMPLE_SUMMARY idx=(\d+) tx=([01]) rx=([01]) risk_entries=(\d+) severity=(\d+)"
)
_CHECK_RE = re.compile(r"CHECK idx=(\d+) channel=(\S+) ok=([01]) detail=(.*)")
_ENTRY_RE = re.compile(r"RISK_ENTRY idx=(\d+) code=(\S+) severity=(\d+) detail=(.*)")
_CLEAN_RE = re.compile(r"RISK_CLEAN idx=(\d+)")
_BEGIN_RE = re.compile(r"SAMPLE_BEGIN idx=(\d+) tag=(\S+)")
_GATE_RE = re.compile(r"RISK_WAVE_GATE samples=(\d+) risk_samples=(\d+) severe_max=(\d+) reverse_controls=(\d+)")


def load_catalog() -> dict[str, Any]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _tool_path_env() -> dict[str, str]:
    """允许在没有把 iverilog/yosys 装进系统 PATH 的环境里使用用户态解压工具链。"""
    env = dict(os.environ)
    extra: list[str] = []
    home = os.path.expanduser("~")
    for cand in (
        Path(home) / "tools" / "root11" / "usr" / "bin",
        Path(home) / "tools" / "root" / "usr" / "bin",
        Path("/usr/bin"),
    ):
        if (cand / "iverilog").exists() and str(cand) not in extra:
            extra.append(str(cand))
    # 用户态解压的 yosys（Debian .deb 解包），其私有 libtcl 等库走 LD_LIBRARY_PATH
    yosys_bin = Path(home) / "tools" / "yosys" / "usr" / "bin"
    if (yosys_bin / "yosys").exists() and str(yosys_bin) not in extra:
        extra.append(str(yosys_bin))
    if extra:
        env["PATH"] = ":".join(extra + [env.get("PATH", "")])
    yosys_lib = Path(home) / "tools" / "yosys" / "usr" / "lib" / "x86_64-linux-gnu"
    if yosys_lib.is_dir():
        env["LD_LIBRARY_PATH"] = ":".join(
            [str(yosys_lib)] + ([env["LD_LIBRARY_PATH"]] if env.get("LD_LIBRARY_PATH") else [])
        )
    return env


def run_riskwave(timeout: int = 180) -> dict[str, Any]:
    """执行硬门一（风险波形仿真门），返回门结果与日志文本。"""
    RUNS.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            ["sh", str(RISKWAVE_SCRIPT)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_tool_path_env(),
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "ok": False,
            "returncode": 124,
            "text": (exc.stdout or "") + "\n" + (exc.stderr or "") + "\nRISKWAVE_TIMEOUT",
            "log_path": str(RISKWAVE_LOG),
        }
    text = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    log_text = RISKWAVE_LOG.read_text(encoding="utf-8", errors="replace") if RISKWAVE_LOG.exists() else text
    return {
        "ok": proc.returncode == 0 and "TB_PASS risk_wave" in log_text and "RISK_WAVE_GATE" in log_text,
        "returncode": proc.returncode,
        "text": log_text or text,
        "log_path": str(RISKWAVE_LOG),
    }


def parse_riskwave(text: str) -> dict[int, dict[str, Any]]:
    """把风险波形日志解析为 idx -> 观测事实。"""
    samples: dict[int, dict[str, Any]] = {}

    def bucket(idx: int) -> dict[str, Any]:
        if idx not in samples:
            samples[idx] = {
                "idx": idx,
                "tag": None,
                "summary": None,
                "checks": [],
                "entries": [],
                "clean": False,
                "tx_edge_ok": None,
                "rx_bytes_ok": None,
                "check_consistent": True,
            }
        return samples[idx]

    for line in (text or "").splitlines():
        m = _BEGIN_RE.search(line)
        if m:
            bucket(int(m.group(1)))["tag"] = m.group(2)
            continue
        m = _SUMMARY_RE.search(line)
        if m:
            b = bucket(int(m.group(1)))
            b["summary"] = {
                "tx": int(m.group(2)),
                "rx": int(m.group(3)),
                "risk_entries": int(m.group(4)),
                "severity": int(m.group(5)),
            }
            continue
        m = _CHECK_RE.search(line)
        if m:
            b = bucket(int(m.group(1)))
            b["checks"].append(
                {"channel": m.group(2), "ok": int(m.group(3)) == 1, "detail": m.group(4).strip()}
            )
            continue
        m = _ENTRY_RE.search(line)
        if m:
            b = bucket(int(m.group(1)))
            b["entries"].append(
                {"code": m.group(2), "severity": int(m.group(3)), "detail": m.group(4).strip()}
            )
            continue
        m = _CLEAN_RE.search(line)
        if m:
            bucket(int(m.group(1)))["clean"] = True

    for b in samples.values():
        tx_checks = [c["ok"] for c in b["checks"] if c["channel"] == "tx_edge"]
        rx_checks = [c["ok"] for c in b["checks"] if c["channel"] == "rx_bytes"]
        b["tx_edge_ok"] = all(tx_checks) if tx_checks else (
            bool(b["summary"] and b["summary"]["tx"] == 1)
        )
        b["rx_bytes_ok"] = all(rx_checks) if rx_checks else (
            bool(b["summary"] and b["summary"]["rx"] == 1)
        )
        if b["summary"]:
            if b["tx_edge_ok"] != bool(b["summary"]["tx"]):
                b["check_consistent"] = False
            if b["rx_bytes_ok"] != bool(b["summary"]["rx"]):
                b["check_consistent"] = False
            if len(b["entries"]) != b["summary"]["risk_entries"]:
                b["check_consistent"] = False
            sev = max((e["severity"] for e in b["entries"]), default=0)
            if sev != b["summary"]["severity"]:
                b["check_consistent"] = False
    return samples


def gate_banner(text: str) -> dict[str, Any]:
    m = _GATE_RE.search(text or "")
    if not m:
        return {"present": False}
    return {
        "present": True,
        "samples": int(m.group(1)),
        "risk_samples": int(m.group(2)),
        "severe_max": int(m.group(3)),
        "reverse_controls": int(m.group(4)),
        "has_tb_pass": "TB_PASS risk_wave" in (text or ""),
        "fail_lines": [ln for ln in (text or "").splitlines() if "RISK_WAVE_FAIL" in ln],
    }


def _merge_sample(cat: dict[str, Any], obs: dict[str, Any] | None, active_caliber: str) -> dict[str, Any]:
    sid = cat["id"]
    obs = obs or {}
    tx_ok = bool(obs.get("tx_edge_ok", False))
    rx_ok = bool(obs.get("rx_bytes_ok", False))
    entries = obs.get("entries", [])
    n_risk = len(entries)
    severity = max((e["severity"] for e in entries), default=0)

    lit_veto = caliber.decide_lit(
        tx_ok=tx_ok, rx_ok=rx_ok, risk_entry_count=n_risk, caliber=caliber.VETO
    )
    lit_bytes = caliber.decide_lit(
        tx_ok=tx_ok, rx_ok=rx_ok, risk_entry_count=n_risk, caliber=caliber.BYTESOK
    )
    lit_active = caliber.decide_lit(
        tx_ok=tx_ok, rx_ok=rx_ok, risk_entry_count=n_risk, caliber=active_caliber
    )

    mismatches: list[str] = []
    exp_frame = cat.get("frame", {})
    if obs:
        if tx_ok != bool(exp_frame.get("tx_edge")):
            mismatches.append(f"发沿线拍观测={tx_ok} 与样本预期={exp_frame.get('tx_edge')} 不符")
        if rx_ok != bool(exp_frame.get("rx_bytes")):
            mismatches.append(f"收字成列观测={rx_ok} 与样本预期={exp_frame.get('rx_bytes')} 不符")
        exp_codes = list(cat.get("risk_codes", []))
        got_codes = [e["code"] for e in entries]
        if sorted(got_codes) != sorted(exp_codes):
            mismatches.append(f"风险编码观测={got_codes} 与预期={exp_codes} 不符")
        if severity != int(cat.get("severity", 0)):
            mismatches.append(f"严重度观测={severity} 与预期={cat.get('severity')} 不符")
        if not obs.get("check_consistent", False):
            mismatches.append("日志 SUMMARY/CHECK/RISK_ENTRY 自相矛盾")
    else:
        mismatches.append("风险波形日志中缺少该样本")

    exp_lit = cat.get("expected_lit", {})
    if lit_veto != bool(exp_lit.get(caliber.VETO)):
        mismatches.append("veto 口径裁决与题面预期矩阵不符")
    if lit_bytes != bool(exp_lit.get(caliber.BYTESOK)):
        mismatches.append("bytesok 口径裁决与题面预期矩阵不符")

    return {
        "id": sid,
        "idx": cat["idx"],
        "label": cat["label"],
        "group": cat["group"],
        "note": cat.get("note", ""),
        "catalog_severity": int(cat.get("severity", 0)),
        "sheet_green_expected": bool(cat.get("sheet_green")),
        "expected_frame": dict(exp_frame),
        "expected_lit": dict(exp_lit),
        "observed": {
            "tx_edge_ok": tx_ok,
            "rx_bytes_ok": rx_ok,
            "risk_entry_count": n_risk,
            "severity": severity,
            "entries": entries,
            "checks": obs.get("checks", []),
            "clean": bool(obs.get("clean", False)),
            "summary": obs.get("summary"),
        },
        "lit": {
            caliber.VETO: lit_veto,
            caliber.BYTESOK: lit_bytes,
            "active": lit_active,
        },
        "matches_spec": not mismatches,
        "mismatches": mismatches,
    }


def build_matrix(*, run: bool = True, text: str | None = None) -> dict[str, Any]:
    """运行（或复用给定）风险波形门并构造完整样本矩阵视图。"""
    catalog = load_catalog()
    active_caliber = caliber.get_caliber()
    active_sample = caliber.get_active_sample()

    gate: dict[str, Any]
    if text is not None:
        gate = {"ok": "TB_PASS risk_wave" in text and "RISK_WAVE_GATE" in text, "returncode": 0,
                "text": text, "log_path": str(RISKWAVE_LOG)}
    elif run:
        gate = run_riskwave()
        text = gate["text"]
    else:
        text = RISKWAVE_LOG.read_text(encoding="utf-8", errors="replace") if RISKWAVE_LOG.exists() else ""
        gate = {"ok": "TB_PASS risk_wave" in text and "RISK_WAVE_GATE" in text, "returncode": None,
                "text": text, "log_path": str(RISKWAVE_LOG)}

    parsed = parse_riskwave(text or "")
    banner = gate_banner(text or "")
    samples = [_merge_sample(cat, parsed.get(int(cat["idx"])), active_caliber) for cat in catalog["samples"]]

    risk_samples = [s for s in samples if s["observed"]["risk_entry_count"] > 0]
    green_samples = [s for s in samples if s["observed"]["risk_entry_count"] == 0]
    all_match = all(s["matches_spec"] for s in samples) and gate["ok"] and len(samples) >= 4

    active_rec = next((s for s in samples if s["id"] == active_sample), samples[0] if samples else None)

    return {
        "title": "综合晾单风险样本矩阵",
        "caliber": active_caliber,
        "caliber_label": caliber.CALIBERS[active_caliber]["label"],
        "active_sample": active_sample,
        "active_sample_record": active_rec,
        "gate": {
            "name": "风险波形仿真门",
            "ok": bool(gate.get("ok")),
            "returncode": gate.get("returncode"),
            "banner": banner,
            "log_path": gate.get("log_path"),
            "log_tail": [ln for ln in (text or "").splitlines() if ln.strip()][-12:],
        },
        "samples": samples,
        "risk_sample_ids": [s["id"] for s in risk_samples],
        "green_sample_ids": [s["id"] for s in green_samples],
        "sample_count": len(samples),
        "all_samples_reproduced": all_match and len(parsed) == len(catalog["samples"]),
        "all_specs_match": all(s["matches_spec"] for s in samples),
    }


def sample_record(matrix: dict[str, Any], sample_id: str | None) -> dict[str, Any] | None:
    sid = sample_id or matrix.get("active_sample")
    for s in matrix.get("samples", []):
        if s["id"] == sid:
            return s
    return matrix.get("active_sample_record")
