"""冷启动探针：在全新解释器进程里读取落盘口径，并用已有风险波形日志重算亮灭。

用法：python -m harness.coldprobe
"""

from __future__ import annotations

import json

from harness import caliber, matrix as matrix_mod


def main() -> int:
    mat = matrix_mod.build_matrix(run=False)
    payload = {
        "caliber": caliber.get_caliber(),
        "active_sample": caliber.get_active_sample(),
        "samples": {
            s["id"]: {
                "lit_synth_veto": s["lit"]["synth_veto"],
                "lit_synth_bytesok": s["lit"]["synth_bytesok"],
                "lit_active": s["lit"]["active"],
                "risk_entries": s["observed"]["risk_entry_count"],
                "tx_edge_ok": s["observed"]["tx_edge_ok"],
                "rx_bytes_ok": s["observed"]["rx_bytes_ok"],
            }
            for s in mat["samples"]
        },
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
