from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from harness import suite

app = FastAPI(title="串帧", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 控制面页面契约：基础五字段之外，允许少量结构化视图字段供页面点灯/切口径。
_UI_EXTRA_KEYS = (
    "caliber",
    "caliber_label",
    "calibers",
    "active_sample",
    "active_sheet_green",
    "baseline_synth_ok",
    "samples",
    "lamps",
    "matrix",
    "record",
    "rule_ok",
    "background_ok",
    "neighbor",
    "checks",
    "gates",
    "report_json",
)


def ui_only(payload: dict) -> dict:
    out: dict[str, Any] = {
        "title": payload.get("title") or "",
        "summary": payload.get("summary") or "",
        "lines": list(payload.get("lines") or []),
    }
    if payload.get("table") is not None:
        out["table"] = payload["table"]
    if payload.get("report"):
        out["report"] = payload["report"]
    if "ok" in payload:
        out["ok"] = bool(payload["ok"])
    for key in _UI_EXTRA_KEYS:
        if key in payload:
            out[key] = payload[key]
    return out


async def _body_dict(request: Request) -> dict[str, Any]:
    """兼容 JSON、表单与查询参数三种调用方式。"""
    merged: dict[str, Any] = dict(request.query_params)
    ctype = (request.headers.get("content-type") or "").lower()
    try:
        if "application/json" in ctype:
            data = await request.json()
            if isinstance(data, dict):
                merged.update(data)
        elif "form" in ctype or "x-www-form-urlencoded" in ctype:
            form = await request.form()
            merged.update({k: v for k, v in form.items() if v is not None})
    except Exception:
        # 空体或非 JSON：查询参数仍然有效
        pass
    return merged


@app.get("/api/health")
def health():
    return ui_only(
        {
            "title": "健康",
            "summary": "串帧控制面可用",
            "lines": ["异步成帧观测就绪"],
            "ok": True,
        }
    )


@app.get("/api/catalog")
def api_catalog():
    return ui_only(suite.catalog_view())


@app.post("/api/txwave")
def api_txwave():
    return ui_only(suite.run_tx_wave())


@app.get("/api/rxbytes")
def api_rxbytes():
    return ui_only(suite.rx_view())


@app.get("/api/edges")
def api_edges():
    return ui_only(suite.edges_view())


@app.post("/api/parity")
def api_parity():
    return ui_only(suite.parity_view())


@app.post("/api/baud")
def api_baud():
    return ui_only(suite.baud_view())


@app.post("/api/break")
def api_break():
    return ui_only(suite.break_view())


@app.get("/api/loop")
def api_loop():
    return ui_only(suite.loop_view())


@app.post("/api/neighbor")
def api_neighbor():
    return ui_only(suite.neighbor_view())


@app.post("/api/synth")
def api_synth(sample_id: str | None = None):
    return ui_only(suite.run_synth(sample_id=sample_id))


@app.get("/api/synth")
def api_synth_get(sample_id: str | None = None):
    return ui_only(suite.run_synth(sample_id=sample_id))


@app.get("/api/policy")
def api_policy_get():
    return ui_only(suite.policy_view())


@app.post("/api/policy")
async def api_policy_set(request: Request):
    body = await _body_dict(request)
    try:
        return ui_only(suite.update_policy(body))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/matrix")
def api_matrix_get():
    return ui_only(suite.matrix_view())


@app.post("/api/matrix")
def api_matrix_post():
    return ui_only(suite.matrix_view())


@app.post("/api/suite")
def api_suite(sample_id: str | None = None):
    try:
        return ui_only(suite.run_suite(sample_id=sample_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/suite")
def api_suite_get(sample_id: str | None = None):
    try:
        return ui_only(suite.run_suite(sample_id=sample_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/accept")
def api_accept():
    # 延迟导入，保证不跑验收时无额外开销
    from harness import acceptance

    report = acceptance.run_all()
    return ui_only(acceptance.ui_payload(report))


@app.get("/api/acceptance/report")
def api_acceptance_report():
    from harness import acceptance

    return acceptance.load_or_run_report()


@app.get("/api/guide")
def api_guide():
    return ui_only(suite.guide_view())
