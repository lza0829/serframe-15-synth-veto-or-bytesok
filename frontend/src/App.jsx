import React, { useCallback, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

async function api(path, opts) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.summary || data.detail || res.statusText);
  return data;
}

// 顶栏横排芯片：避开纹深左栏 / 场序右侧索引 / 热格顶栏步骤条用名
const NAV = [
  ["/", "线册首页"],
  ["/txwave", "发沿线拍"],
  ["/rxbytes", "收字成列"],
  ["/edges", "起止格位"],
  ["/parity", "奇偶裁定"],
  ["/baud", "节拍疏密"],
  ["/break", "断流标记"],
  ["/loop", "回路对读"],
  ["/neighbor", "邻线禁串"],
  ["/synth", "综合晾单"],
  ["/suite", "通关并卷"],
  ["/accept", "验收总门"],
  ["/guide", "入门说明"],
];

const GATE_LABELS = {
  risk_wave: "硬门一 · 风险波形仿真门",
  consistency: "硬门二 · 风险条目↔通关结论一致可核",
  flip: "拨口径对调",
  cold_start: "冷启动锚定",
  neighbor: "邻线双灯独立",
  pages: "节拍/奇偶页面独立",
  http: "HTTP 端到端对拍",
  cleanup: "状态还原",
};

function DataTable({ table }) {
  if (!table?.headers) return null;
  return (
    <table>
      <thead>
        <tr>
          {table.headers.map((h) => (
            <th key={h}>{h}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {(table.rows || []).map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => (
              <td key={j}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Lamp({ lit, label, size = "md" }) {
  return (
    <span className={`lamp lamp-${size} ${lit ? "on" : "off"}`}>
      <span className="lamp-bulb" aria-hidden="true" />
      {label ? <span className="lamp-label">{label}</span> : null}
    </span>
  );
}

function LampBoard({ lamps, title = "邻线禁串 · 双线程私有通关灯" }) {
  if (!Array.isArray(lamps) || lamps.length === 0) return null;
  return (
    <div className="lampboard">
      <div className="lampboard-title">{title}</div>
      <div className="lampboard-row">
        {lamps.map((l) => (
          <div className="lamp-slot" key={l.slot}>
            <Lamp lit={!!l.lit} size="lg" label={`${l.slot} · ${l.lit ? "亮" : "灭"}`} />
            <span className="lamp-reason">{l.reason || (l.lit ? "私有字节列完整" : "本槽未过")}</span>
            {Array.isArray(l.bytes) && l.bytes.length > 0 && (
              <code className="lamp-bytes">{l.bytes.join(" ")}</code>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function GateCards({ gates }) {
  const entries = Object.entries(gates || {}).filter(([, g]) => g && typeof g === "object" && "ok" in g);
  if (entries.length === 0) return null;
  return (
    <div className="gate-cards">
      {entries.map(([key, g]) => (
        <div key={key} className={`gate-card ${g.ok ? "pass" : "fail"}`}>
          <span className="gate-dot" aria-hidden="true" />
          <span className="gate-name">{GATE_LABELS[key] || key}</span>
          <span className="gate-state">{g.ok ? "达标" : "未达"}</span>
        </div>
      ))}
    </div>
  );
}

function Panel({ title, data, err, busy, onRefresh, extra }) {
  return (
    <section className="panel">
      <div className="panel-tools">
        {onRefresh && (
          <button type="button" disabled={busy} onClick={onRefresh}>
            {busy ? "处理中…" : "刷新"}
          </button>
        )}
        {extra}
      </div>
      {err && <p className="err">{err}</p>}
      {data?.ok === true && <span className="chip ok">本项过关</span>}
      {data?.ok === false && <span className="chip bad">本项未过</span>}
      <h2>{data?.title || title}</h2>
      <p className="summary">{data?.summary || (busy ? "读取中…" : "暂无数据")}</p>
      <LampBoard lamps={data?.lamps} />
      {!!data?.lines?.length && (
        <ol className="facts">
          {data.lines.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ol>
      )}
      {data?.report && <pre className="memo">{data.report}</pre>}
      <DataTable table={data?.table} />
    </section>
  );
}

function useUi(path, method = "GET") {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api(path, method === "POST" ? { method: "POST", body: "{}" } : undefined);
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [path, method]);
  useEffect(() => {
    if (method === "GET") load();
  }, [load, method]);
  return { data, err, busy, load };
}

function Page({ title, path, method = "GET", runLabel }) {
  const { data, err, busy, load } = useUi(path, method);
  return (
    <Panel
      title={title}
      data={data}
      err={err}
      busy={busy}
      onRefresh={method === "GET" ? load : undefined}
      extra={
        method === "POST" ? (
          <button type="button" disabled={busy} onClick={load}>
            {busy ? "执行中…" : runLabel || "执行"}
          </button>
        ) : null
      }
    />
  );
}

/* ---------------- 综合晾单：风险条目按样本实情逐条呈现 ---------------- */

function SynthPage() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      setData(await api("/api/synth"));
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const mat = data?.matrix;
  const gate1Ok = !!mat?.gate?.ok;
  const gate2Ok = !!(mat?.all_specs_match && mat?.all_samples_reproduced);

  return (
    <div className="page-stack">
      <Panel
        title="综合晾单"
        data={data}
        err={err}
        busy={busy}
        onRefresh={load}
        extra={<button type="button" disabled={busy} onClick={load}>{busy ? "仿真对拍中…" : "重新跑五套样本"}</button>}
      />

      <section className="panel">
        <h2>两道独立硬门（分别达标，不混作一项）</h2>
        <GateCards
          gates={{
            risk_wave: { ok: gate1Ok },
            consistency: { ok: gate2Ok },
          }}
        />
        <p className="summary">
          硬门一由 <code>scripts/run_riskwave.sh</code> 真实 Icarus 仿真产出
          <code> RISK_ENTRY / SAMPLE_SUMMARY / TB_PASS</code>；硬门二由验收器按原始日志独立重算两口径亮灭，
          与本页、并卷页对拍。
        </p>
      </section>

      <section className="panel">
        <h2>五套样本 · 风险条目实情</h2>
        <p className="summary">事实只来自风险波形仿真日志；下方每条风险编码、严重度与波形细节均由真实仿真驱动。</p>
        <div className="sample-cards">
          {(mat?.samples || []).map((s) => {
            const o = s.observed;
            const active = s.id === mat.active_sample;
            return (
              <article key={s.id} className={`sample-card ${active ? "active" : ""} ${o.risk_entry_count > 0 ? "risky" : "clean"}`}>
                <header className="sample-card-head">
                  <div>
                    <span className="sample-id">{s.id}</span>
                    <h3>{s.label}</h3>
                  </div>
                  {active && <span className="chip ok">本轮样本</span>}
                  {o.risk_entry_count > 0 ? (
                    <span className={`sev-badge sev-${o.severity}`}>风险 {o.risk_entry_count} 条 · 最高 sev{o.severity}</span>
                  ) : (
                    <span className="chip ok">晾单全绿</span>
                  )}
                </header>
                <div className="frame-flags">
                  <span className={`flag ${o.tx_edge_ok ? "yes" : "no"}`}>发沿线拍 {o.tx_edge_ok ? "可交付" : "不可交付"}</span>
                  <span className={`flag ${o.rx_bytes_ok ? "yes" : "no"}`}>收字成列 {o.rx_bytes_ok ? "可交付" : "不可交付"}</span>
                </div>
                {o.entries.length > 0 ? (
                  <ul className="risk-entries">
                    {o.entries.map((e, i) => (
                      <li key={i} className={`risk-entry sev-${e.severity}`}>
                        <span className="sev-tag">sev{e.severity}</span>
                        <span className="risk-code">{e.code}</span>
                        <span className="risk-detail">{e.detail}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="risk-clean">仿真钩子（sticky_err / batch_lane）本轮未产出锁存风险条目。</p>
                )}
                <div className="lit-pair">
                  <Lamp lit={s.lit.synth_veto} label={`veto 口径并卷 ${s.lit.synth_veto ? "亮" : "灭"}`} />
                  <Lamp lit={s.lit.synth_bytesok} label={`bytesok 口径并卷 ${s.lit.synth_bytesok ? "亮" : "灭"}`} />
                </div>
                {!s.matches_spec && <p className="err">对拍矛盾：{s.mismatches.join("；")}</p>}
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}

/* ---------------- 通关并卷：口径拨档 + 大亮灭灯 + 两口径矩阵 ---------------- */

function SuitePage() {
  const [policy, setPolicy] = useState(null);
  const [suite, setSuite] = useState(null);
  const [selected, setSelected] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [switching, setSwitching] = useState(false);

  const runSuite = useCallback(async (sid) => {
    setBusy(true);
    setErr("");
    try {
      const q = sid ? `?sample_id=${encodeURIComponent(sid)}` : "";
      setSuite(await api(`/api/suite${q}`, { method: "POST", body: "{}" }));
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, []);

  const loadPolicy = useCallback(async () => {
    const p = await api("/api/policy");
    setPolicy(p);
    setSelected((cur) => cur || p.active_sample);
    return p;
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const p = await loadPolicy();
        await runSuite(p.active_sample);
      } catch (e) {
        setErr(String(e.message || e));
      }
    })();
  }, [loadPolicy, runSuite]);

  const switchCaliber = async (key) => {
    setSwitching(true);
    setErr("");
    try {
      const p = await api("/api/policy", { method: "POST", body: JSON.stringify({ caliber: key }) });
      setPolicy(p);
      await runSuite(selected || p.active_sample);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setSwitching(false);
    }
  };

  const chooseSample = async (sid) => {
    setSelected(sid);
    setErr("");
    try {
      await api("/api/policy", { method: "POST", body: JSON.stringify({ sample_id: sid }) });
    } catch (e) {
      setErr(String(e.message || e));
    }
    await runSuite(sid);
  };

  const calibers = policy?.calibers || [];
  const currentCal = policy?.caliber || suite?.caliber;
  const rec = suite?.record;
  const mat = suite?.matrix;

  return (
    <div className="page-stack">
      <section className="panel caliber-panel">
        <div className="caliber-head">
          <h2>通关并卷 · 裁决口径拨档</h2>
          <span className="anchor-note">选择落盘 policies/caliber.txt，冷启动新进程依旧锚定</span>
        </div>
        <div className="caliber-switch" role="group" aria-label="裁决口径">
          {calibers.map((c) => (
            <button
              key={c.key}
              type="button"
              className={`caliber-btn ${currentCal === c.key ? "active" : ""}`}
              disabled={switching || busy}
              onClick={() => switchCaliber(c.key)}
            >
              <span className="caliber-btn-name">{c.label}</span>
              <span className="caliber-btn-key">{c.key}</span>
              {currentCal === c.key && <span className="caliber-current">● 当前锚定</span>}
            </button>
          ))}
        </div>
        {currentCal && (
          <p className="caliber-rule">
            <strong>{calibers.find((c) => c.key === currentCal)?.label || suite?.caliber_label}：</strong>
            {calibers.find((c) => c.key === currentCal)?.rule || ""}
          </p>
        )}
        <div className="sample-pick">
          <label htmlFor="suite-sample">本轮样本</label>
          <select id="suite-sample" value={selected} disabled={busy} onChange={(e) => chooseSample(e.target.value)}>
            {(policy?.samples || mat?.samples || []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} · {s.label}
              </option>
            ))}
          </select>
          <button type="button" disabled={busy} onClick={() => runSuite(selected)}>
            {busy ? "裁决复算中…" : "重新跑通关并卷"}
          </button>
        </div>
        {err && <p className="err">{err}</p>}
      </section>

      <section className={`panel verdict-panel ${suite?.ok ? "lit" : suite ? "dark" : ""}`}>
        <div className="verdict-main">
          <Lamp lit={!!suite?.ok} size="xl" />
          <div>
            <h2>{suite ? suite.summary : busy ? "正在跑背景硬门与风险门…" : "暂无裁决"}</h2>
            <p className="summary">
              口径裁决灯：<strong className={suite?.rule_ok ? "text-ok" : "text-bad"}>{suite?.rule_ok ? "亮" : "灭"}</strong>
              ；原有背景硬门（发沿线拍脚本 / 基线综合 / 邻线禁串）：
              <strong className={suite?.background_ok ? "text-ok" : "text-bad"}>{suite?.background_ok ? "齐" : "不齐"}</strong>
            </p>
          </div>
        </div>
        <LampBoard lamps={suite?.neighbor?.lamps} />
        {rec && (
          <div className="verdict-facts">
            <span className={`flag ${rec.observed.tx_edge_ok ? "yes" : "no"}`}>
              发沿线拍 {rec.observed.tx_edge_ok ? "可交付" : "不可交付"}
            </span>
            <span className={`flag ${rec.observed.rx_bytes_ok ? "yes" : "no"}`}>
              收字成列 {rec.observed.rx_bytes_ok ? "可交付" : "不可交付"}
            </span>
            <span className={`flag ${rec.observed.risk_entry_count > 0 ? "risk" : "yes"}`}>
              晾单风险条目 {rec.observed.risk_entry_count} 条 / sev{rec.observed.severity}
            </span>
          </div>
        )}
        {!!suite?.lines?.length && (
          <ol className="facts">
            {suite.lines.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ol>
        )}
        {suite?.report && <pre className="memo">{suite.report}</pre>}
        <DataTable table={suite?.table} />
      </section>

      <section className="panel">
        <h2>五套样本 × 两口径亮灭对拍矩阵</h2>
        <p className="summary">
          同一带风险样本在两口径下必须截然两档；全绿正向两口径同亮；两组反向对照两口径同灭。
          切换上方口径后，「当前口径」列与总灯同步变化。
        </p>
        <div className="table-scroll">
          <table className="matrix-table">
            <thead>
              <tr>
                <th>样本</th>
                <th>晾单风险</th>
                <th>发沿线拍</th>
                <th>收字成列</th>
                <th>synth_veto</th>
                <th>synth_bytesok</th>
                <th>当前口径</th>
                <th>对拍</th>
              </tr>
            </thead>
            <tbody>
              {(mat?.samples || []).map((s) => {
                const isActive = s.id === (suite?.active_sample || policy?.active_sample);
                return (
                  <tr key={s.id} className={isActive ? "row-active" : ""}>
                    <td>
                      <div className="cell-id">{s.id}</div>
                      <div className="cell-label">{s.label}</div>
                    </td>
                    <td>
                      {s.observed.risk_entry_count > 0 ? (
                        <span className={`sev-badge sev-${s.observed.severity}`}>
                          {s.observed.risk_entry_count} 条 / sev{s.observed.severity}
                        </span>
                      ) : (
                        <span className="chip ok">全绿</span>
                      )}
                    </td>
                    <td><LitText lit={s.observed.tx_edge_ok} /></td>
                    <td><LitText lit={s.observed.rx_bytes_ok} /></td>
                    <td><LitText lit={s.lit.synth_veto} /></td>
                    <td><LitText lit={s.lit.synth_bytesok} /></td>
                    <td><LitText lit={s.lit.active} highlight /></td>
                    <td>{s.matches_spec ? <span className="text-ok">一致</span> : <span className="text-bad">{s.mismatches.join("；")}</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function LitText({ lit, highlight }) {
  return (
    <span className={`lit-text ${lit ? "text-ok" : "text-bad"} ${highlight ? "emph" : ""}`}>
      {lit ? "亮" : "灭"}
    </span>
  );
}

/* ---------------- 验收总门：两道独立硬门 + 全部检查清单 ---------------- */

function AcceptPage() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      setData(await api("/api/accept", { method: "POST", body: "{}" }));
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="page-stack">
      <Panel
        title="对外验收总门"
        data={data}
        err={err}
        busy={busy}
        onRefresh={load}
        extra={<button type="button" disabled={busy} onClick={load}>{busy ? "验收执行中（仿真+对拍+冷探）…" : "重新执行完整验收"}</button>}
      />
      <section className="panel">
        <h2>门禁分组</h2>
        <GateCards gates={data?.gates} />
        <p className="summary">
          也可在终端执行 <code>bash scripts/run_accept.sh</code>；报告落盘
          <code> data/runs/acceptance_report.json</code>，历史报告可经
          <code> GET /api/acceptance/report</code> 读取。
        </p>
      </section>
    </div>
  );
}

function Shell({ children }) {
  return (
    <div className="shell">
      <header className="topbrand">
        <h1>串帧</h1>
        <p>异步成帧观测：起止格位、节拍疏密与奇偶裁定合取对拍；综合晾单风险条目与通关并卷双口径可切换、可复现、冷启动锚定。</p>
      </header>
      <nav className="chipnav">
        {NAV.map(([to, label]) => (
          <NavLink key={to} to={to} end={to === "/"}>
            {label}
          </NavLink>
        ))}
      </nav>
      <main>{children}</main>
    </div>
  );
}

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Page title="线册首页" path="/api/catalog" />} />
        <Route
          path="/txwave"
          element={<Page title="发沿线拍" path="/api/txwave" method="POST" runLabel="跑发沿" />}
        />
        <Route path="/rxbytes" element={<Page title="收字成列" path="/api/rxbytes" />} />
        <Route path="/edges" element={<Page title="起止格位" path="/api/edges" />} />
        <Route
          path="/parity"
          element={<Page title="奇偶裁定" path="/api/parity" method="POST" runLabel="跑奇偶" />}
        />
        <Route
          path="/baud"
          element={<Page title="节拍疏密" path="/api/baud" method="POST" runLabel="跑节拍" />}
        />
        <Route
          path="/break"
          element={<Page title="断流标记" path="/api/break" method="POST" runLabel="跑断流" />}
        />
        <Route path="/loop" element={<Page title="回路对读" path="/api/loop" />} />
        <Route
          path="/neighbor"
          element={<Page title="邻线禁串" path="/api/neighbor" method="POST" runLabel="跑邻线" />}
        />
        <Route path="/synth" element={<SynthPage />} />
        <Route path="/suite" element={<SuitePage />} />
        <Route path="/accept" element={<AcceptPage />} />
        <Route path="/guide" element={<Page title="入门说明" path="/api/guide" />} />
      </Routes>
    </Shell>
  );
}
