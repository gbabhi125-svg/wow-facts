"use client";

import { useEffect, useState } from "react";
import { api, readerId, type Candidate, type FetchResult, type RunResult } from "@/lib/api";

const CHECKS: [string, string][] = [["true", "True"], ["safe", "Safe"], ["fun", "Fun"], ["age", "Age"], ["clear", "Clear"], ["neutral", "Neutral"], ["new", "New"]];

function Pills({ c }: { c: Candidate }) {
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
      {CHECKS.map(([k, label]) => {
        const ch = c.checks[k];
        if (!ch) return <span key={k} className="pill-no" style={{ opacity: 0.6 }}>· {label} not reached</span>;
        const extra = k === "fun" ? ` ${ch.score}/10` : k === "age" ? ` ${ch.band ?? ""} (grade ${ch.grade})` : k === "safe" && ch.level ? ` ${ch.level}` : "";
        return <span key={k} className={ch.pass ? "pill-ok" : "pill-no"} title={`${ch.why} [${ch.by ?? ""}]`}>{ch.pass ? "✓" : "✗"} {label}{extra}</span>;
      })}
    </div>
  );
}

function RunPanel({ initialTopic }: { initialTopic: string }) {
  const [topic, setTopic] = useState(initialTopic);
  const [sense, setSense] = useState("");
  const [gen, setGen] = useState("");
  const [judge, setJudge] = useState("");
  const [models, setModels] = useState<{ key: string; provider: string; model_id: string }[]>([]);
  const [res, setRes] = useState<RunResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { api.models().then((m) => setModels(m.data)).catch(() => {}); }, []);
  const run = async () => {
    setBusy(true); setErr("");
    try { setRes((await api.generate(topic, sense || undefined, gen || undefined, judge || undefined)).data); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10, alignItems: "end" }}>
        <label className="label">Topic<input className="field" value={topic} onChange={(e) => setTopic(e.target.value)} /></label>
        <label className="label">Meaning
          <select className="field" value={sense} onChange={(e) => setSense(e.target.value)}>
            <option value="">Best guess</option>
            {res?.resolved && <option value={res.resolved.title}>{res.resolved.title}</option>}
            {res?.alternatives.map((a) => <option key={a.title} value={a.title}>{a.title}</option>)}
          </select>
        </label>
        <label className="label">Writer model
          <select className="field" value={gen} onChange={(e) => setGen(e.target.value)}>
            <option value="">Default</option>{models.map((m) => <option key={m.key} value={m.key}>{m.key}</option>)}
          </select>
        </label>
        <label className="label">Checker model
          <select className="field" value={judge} onChange={(e) => setJudge(e.target.value)}>
            <option value="">Default</option>{models.map((m) => <option key={m.key} value={m.key}>{m.key}</option>)}
          </select>
        </label>
        <button className="btn small-btn dark-btn" onClick={run} disabled={busy || !topic.trim()}>{busy ? "Checking facts..." : "Run the pipeline"}</button>
      </div>
      {err && <div className="pill-no" style={{ fontSize: 14 }}>{err}</div>}
      {res && !res.resolved && <div className="meta">{res.note}</div>}
      {res?.resolved && (
        <>
          <div className="meta">
            Meaning used: <b>{res.resolved.title}</b> ({res.resolved.description || "no description"}, kind: {res.resolved.kind}).
            Source: <a href={res.resolved.url} target="_blank" rel="noreferrer">Wikipedia</a>. Models: {res.models?.generate} writes, {res.models?.judge} checks.
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 }}>
            {[["Kept", `${res.stats.kept} of ${res.stats.candidates}`], ["Rejected", String(res.stats.rejected)],
              ["Cost of this run", `$${res.stats.cost_usd.toFixed(5)}`],
              ["Per 1,000 kept", res.stats.cost_per_1000_kept_usd == null ? "n/a" : `$${res.stats.cost_per_1000_kept_usd.toFixed(3)}`],
              ["Time", `${res.stats.seconds ?? "?"} s`]].map(([k, v]) => (
              <div key={k} style={{ background: "#F3F1FF", borderRadius: 14, padding: "10px 12px" }}><div className="meta">{k}</div><div className="display" style={{ fontWeight: 700, fontSize: 22 }}>{v}</div></div>
            ))}
          </div>
          {res.run_id && <div className="meta">Audit: <a href={`/api/v1/runs/${res.run_id}`} target="_blank" rel="noreferrer">full run</a> · <a href={`/api/v1/runs/${res.run_id}/jsonl`} target="_blank" rel="noreferrer">JSON Lines, one candidate per line</a></div>}
          <h3 style={{ margin: "6px 0 0" }}>Kept, best first</h3>
          {res.kept.length === 0 && <div className="meta">No candidate passed every check, so nothing was kept. That is the right answer when good facts are thin.</div>}
          {res.kept.map((c) => (
            <div key={c.id} style={{ borderTop: "2px dashed #E2DFF0", paddingTop: 10, display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ fontWeight: 800 }}>{c.rank}. {c.text}</div>
              <Pills c={c} />
              <div style={{ fontSize: 14, background: "#F7F6FC", borderRadius: 12, padding: "8px 12px" }}>
                <b>Evidence:</b> &ldquo;{c.evidence.quote || c.checks.true?.quote}&rdquo; <span className="meta">from {c.evidence.title}, revision {c.evidence.revid}</span>
                {c.comparison && <div><b>Kid-size comparison (checked):</b> {c.comparison}</div>}
              </div>
              <div className="meta">Cost ${c.cost_usd.toFixed(6)} · id <code>{c.id}</code> · <a href={`/api/v1/facts/${c.id}`} target="_blank" rel="noreferrer">audit trail</a></div>
            </div>
          ))}
          <h3 style={{ margin: "6px 0 0" }}>Rejected, and why</h3>
          {res.rejected.map((c) => (
            <div key={c.id} style={{ display: "flex", gap: 10, alignItems: "baseline", flexWrap: "wrap", fontSize: 15 }}>
              <span className="pill-no">✗ {c.failed_check}</span>
              <span style={{ flex: "1 1 300px" }}>&ldquo;{c.text}&rdquo; <span className="meta">{c.reason}</span></span>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

function FetchPanel({ initialTopic }: { initialTopic: string }) {
  const [p, setP] = useState({ topic: initialTopic, reader: "", age: "6-8", safety: "strict", n: 5 });
  const [res, setRes] = useState<{ data: FetchResult; tide: string | null; timing: string | null; ms: number } | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { setP((x) => ({ ...x, reader: x.reader || readerId() })); }, []);
  const go = async () => {
    setErr("");
    try {
      const r = await api.fetchFacts(p);
      setRes({ data: r.data, tide: r.headers.get("X-Catalogue-Tide"), timing: r.headers.get("Server-Timing"), ms: r.ms });
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 10, alignItems: "end" }}>
        <label className="label">Topic<input className="field" value={p.topic} onChange={(e) => setP({ ...p, topic: e.target.value })} /></label>
        <label className="label">Reader<input className="field" value={p.reader} onChange={(e) => setP({ ...p, reader: e.target.value })} /></label>
        <label className="label">Age band<select className="field" value={p.age} onChange={(e) => setP({ ...p, age: e.target.value })}><option>6-8</option><option>9-12</option></select></label>
        <label className="label">Safety<select className="field" value={p.safety} onChange={(e) => setP({ ...p, safety: e.target.value })}><option value="strict">Strict</option><option value="standard">Standard</option></select></label>
        <label className="label">How many<input className="field" type="number" min={1} max={10} value={p.n} onChange={(e) => setP({ ...p, n: Number(e.target.value) })} /></label>
        <button className="btn small-btn dark-btn" onClick={go}>Fetch</button>
      </div>
      {err && <div className="pill-no" style={{ fontSize: 14 }}>{err}</div>}
      {res && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div className="meta">
            Status <b>{res.data.status}</b>{res.data.matched && <> · matched <b>{res.data.matched.title}</b> by {res.data.matched.how}</>}
            {" "}· server {res.data.server_ms} ms ({res.timing}) · round trip {Math.round(res.ms)} ms · X-Catalogue-Tide: {res.tide ?? "missing"}
          </div>
          {res.data.message && <div className="meta">{res.data.message}</div>}
          {res.data.alternatives?.length ? <div className="meta">Other meanings: {res.data.alternatives.map((a) => a.title).join(", ")}</div> : null}
          {res.data.facts.map((f) => <div key={f.id} style={{ fontSize: 15 }}>• {f.text} <span className="meta">(fun {f.fun}, ages {f.age_band}, {f.safety}, id {f.id})</span></div>)}
        </div>
      )}
    </div>
  );
}

function PullPanel() {
  const [id, setId] = useState("");
  const [reason, setReason] = useState("");
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState("");
  const go = async () => {
    try { await api.pull(id.trim(), reason, token); setMsg("Pulled. Every fetch stops returning it from now on, and the reason is in its audit trail."); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10, alignItems: "end" }}>
      <label className="label">Fact id<input className="field" value={id} onChange={(e) => setId(e.target.value)} /></label>
      <label className="label">Reason<input className="field" value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      <label className="label">Admin token<input className="field" type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} /></label>
      <button className="btn small-btn" style={{ borderColor: "#8A3B00", color: "#8A3B00" }} onClick={go} disabled={!id || reason.length < 3}>Pull this fact</button>
      {msg && <div className="meta" style={{ gridColumn: "1 / -1" }}>{msg}</div>}
    </div>
  );
}

function StatsPanel() {
  const [s, setS] = useState<Record<string, number | null> | null>(null);
  useEffect(() => { api.stats().then((r) => setS(r.data)).catch(() => {}); }, []);
  if (!s) return <div className="meta">Loading...</div>;
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 10 }}>
      {Object.entries(s).map(([k, v]) => (
        <div key={k} style={{ background: "#F3F1FF", borderRadius: 14, padding: "10px 12px" }}>
          <div className="meta">{k.replace(/_/g, " ")}</div><div className="display" style={{ fontWeight: 700, fontSize: 20 }}>{v ?? "n/a"}</div>
        </div>
      ))}
    </div>
  );
}

export function GrownUps({ topic }: { topic: string }) {
  const [tab, setTab] = useState("run");
  const tabs: [string, string][] = [["run", "Run the pipeline"], ["fetch", "Fetch like a reader"], ["pull", "Pull a wrong fact"], ["stats", "Catalogue"]];
  return (
    <section className="panel" aria-label="Grown-ups and judges" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <h2 style={{ margin: 0, fontSize: 24 }}>Grown-ups and judges</h2>
      <p className="meta" style={{ margin: 0 }}>Every fact a child sees passed 7 checks. Here you can run the pipeline, see each check and its evidence and cost, fetch as a reader, and pull a fact.</p>
      <div role="tablist" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`btn small-btn ${tab === k ? "dark-btn" : ""}`} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      {tab === "run" && <RunPanel initialTopic={topic} />}
      {tab === "fetch" && <FetchPanel initialTopic={topic} />}
      {tab === "pull" && <PullPanel />}
      {tab === "stats" && <StatsPanel />}
    </section>
  );
}
