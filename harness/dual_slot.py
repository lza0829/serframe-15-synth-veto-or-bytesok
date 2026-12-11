from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FIX = Path(__file__).resolve().parents[1] / "data" / "fixtures"


def _read_slot(name: str) -> list[str]:
    p = FIX / name / "bytes.txt"
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _is_byte_token(token: str) -> bool:
    """槽内私有字节串按两位十六进制字节核验（11/22/AA/CC 均合法）。"""
    if len(token) != 2:
        return False
    try:
        value = int(token, 16)
    except ValueError:
        return False
    return 0 <= value <= 0xFF


def evaluate_slot(slot: str, lines: list[str]) -> dict:
    """单槽私有通关灯：只认本槽自己的字节列，互不读取对方状态。"""
    lines = list(lines or [])
    valid = bool(lines) and all(_is_byte_token(t) for t in lines)
    return {
        "slot": slot,
        "lit": bool(valid),
        "count": len(lines),
        "bytes": lines,
        "reason": "私有字节列完整可核" if valid else "本槽字节列缺失或非法",
    }


def lamps_from_lines(a_lines: list[str], b_lines: list[str]) -> dict:
    """双线程并行对照：两盏私有灯在各自线程内独立判定，互不串灭。"""
    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(evaluate_slot, "甲槽", a_lines)
        fb = pool.submit(evaluate_slot, "乙槽", b_lines)
        lamp_a = fa.result()
        lamp_b = fb.result()
    leaked = list(a_lines or []) == list(b_lines or []) and bool(a_lines)
    return {
        "lamps": [lamp_a, lamp_b],
        "leaked": leaked,
        # 串线（两槽读数相同）时整页对照不通过，但两盏灯仍各自报告本槽状态
        "ok": (not leaked) and lamp_a["lit"] and lamp_b["lit"],
        "note": "两槽私有灯分开亮灭" if not leaked else "两槽字节串相同，疑串改",
    }


def parallel_private_lamps() -> dict:
    """邻线禁串页使用：双线程分别读甲/乙槽并各自点灯。"""
    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(_read_slot, "slot_a_line")
        fb = pool.submit(_read_slot, "slot_b_line")
        a, b = fa.result(), fb.result()
    return lamps_from_lines(a, b)


def probe_parallel() -> dict:
    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(_read_slot, "slot_a_line")
        fb = pool.submit(_read_slot, "slot_b_line")
        a, b = fa.result(), fb.result()
    leaked = a == b
    lamps = lamps_from_lines(a, b)["lamps"]
    return {
        "a": a,
        "b": b,
        "ok": (not leaked) and bool(a) and bool(b),
        "note": "两槽字节串相同，疑串改" if leaked else "两槽私有读数分开",
        # 增量字段：邻线禁串页的甲/乙私有通关灯，由同一组双线程并行对照产出
        "lamps": lamps,
    }
