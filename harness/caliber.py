"""通关并卷裁决口径：synth_veto（晾单一票否决）/ synth_bytesok（只认成帧页）。

口径选择持久化在 policies/caliber.txt（并镜像到 policies/active），
进程冷启动后仍锚定同一套口径。环境变量 SERFRAME_CALIBER 仅用于显式覆盖
（例如一次性验收），缺省时以落盘口径为准，默认 synth_veto。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / "policies"
STATE_FILE = POLICY_DIR / "caliber.txt"
ACTIVE_POINTER = POLICY_DIR / "active"
SAMPLE_FILE = POLICY_DIR / "active_sample.txt"

VETO = "synth_veto"
BYTESOK = "synth_bytesok"

CALIBERS: dict[str, dict[str, str]] = {
    VETO: {
        "key": VETO,
        "label": "晾单一票否决",
        "short": "晾单否决",
        "rule": (
            "只要综合晾单对当前样本仍标出锁存风险条目（未亮绿），"
            "通关并卷必须灭灯；哪怕发沿线拍与收字成列看起来全都齐整无误。"
        ),
        "axes": str(POLICY_DIR / VETO / "axes.txt"),
    },
    BYTESOK: {
        "key": BYTESOK,
        "label": "通关只认成帧页",
        "short": "只认成帧",
        "rule": (
            "通关并卷只核验发沿线拍与收字成列是否可交付；"
            "综合晾单上的风险条目不得单独将通关并卷打灭。"
        ),
        "axes": str(POLICY_DIR / BYTESOK / "axes.txt"),
    },
}

DEFAULT_CALIBER = VETO
DEFAULT_SAMPLE = "risk_latch_soft"

_ALIASES = {
    "veto": VETO,
    "synth_veto": VETO,
    "synth-veto": VETO,
    "一票否决": VETO,
    "晾单一票否决": VETO,
    "晾单否决": VETO,
    "晾单": VETO,
    "否决": VETO,
    "bytesok": BYTESOK,
    "synth_bytesok": BYTESOK,
    "synth-bytesok": BYTESOK,
    "bytes": BYTESOK,
    "成帧页": BYTESOK,
    "只认成帧页": BYTESOK,
    "通关只认成帧页": BYTESOK,
    "只认成帧": BYTESOK,
    "成帧": BYTESOK,
}


def normalize_caliber(text: str | None) -> str | None:
    if text is None:
        return None
    raw = str(text).strip().lower()
    if not raw:
        return None
    if raw in CALIBERS:
        return raw
    compact = re.sub(r"[\s_\-]+", "", raw)
    for alias, key in _ALIASES.items():
        if re.sub(r"[\s_\-]+", "", alias.lower()) == compact:
            return key
    for alias, key in _ALIASES.items():
        if alias in str(text):
            return key
    return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content + "\n", encoding="utf-8")
    os.replace(tmp, path)


def get_caliber() -> str:
    """返回当前锚定口径；冷启动后从落盘状态恢复。"""
    env = normalize_caliber(os.environ.get("SERFRAME_CALIBER"))
    if env:
        return env
    for path in (STATE_FILE, ACTIVE_POINTER):
        key = normalize_caliber(_read_text(path))
        if key:
            return key
    return DEFAULT_CALIBER


def set_caliber(caliber: str) -> str:
    key = normalize_caliber(caliber)
    if key not in CALIBERS:
        raise ValueError(f"未知裁决口径：{caliber!r}（可选 {sorted(CALIBERS)}）")
    _atomic_write(STATE_FILE, key)
    _atomic_write(ACTIVE_POINTER, key)
    return key


def caliber_info(key: str | None = None) -> dict:
    key = key or get_caliber()
    info = dict(CALIBERS[key])
    info["active"] = key == get_caliber()
    return info


def list_calibers() -> list[dict]:
    current = get_caliber()
    out = []
    for key, info in CALIBERS.items():
        item = dict(info)
        item["active"] = key == current
        out.append(item)
    return out


def get_active_sample() -> str:
    sid = _read_text(SAMPLE_FILE)
    return sid or DEFAULT_SAMPLE


def set_active_sample(sample_id: str) -> str:
    sid = str(sample_id or "").strip()
    if not sid:
        raise ValueError("样本 id 不能为空")
    _atomic_write(SAMPLE_FILE, sid)
    return sid


def decide_lit(*, tx_ok: bool, rx_ok: bool, risk_entry_count: int, caliber: str) -> bool:
    """口径裁决的纯函数：只认两帧交付 + 所选口径对晾单风险的态度。

    - 任一帧页不可交付 -> 两种口径都灭灯（原有硬纪律）。
    - synth_veto：当前样本存在任一锁存风险条目 -> 灭灯。
    - synth_bytesok：晾单风险条目不参与裁决 -> 帧齐即亮。
    """
    key = normalize_caliber(caliber) or DEFAULT_CALIBER
    if not (bool(tx_ok) and bool(rx_ok)):
        return False
    if key == VETO and int(risk_entry_count or 0) > 0:
        return False
    return True


def opposite(caliber: str) -> str:
    key = normalize_caliber(caliber) or DEFAULT_CALIBER
    return BYTESOK if key == VETO else VETO
