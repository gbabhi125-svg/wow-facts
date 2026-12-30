export type Check = { pass: boolean; why: string; by?: string; score?: number; band?: string; grade?: number; level?: string | null; quote?: string };
export type Candidate = {
  id: string; text: string; status: "kept" | "rejected"; rank?: number; failed_check?: string; reason?: string;
  comparison?: string | null; age_band?: string; safety_level?: string; cost_usd: number;
  checks: Record<string, Check>;
  evidence: { source: string; title: string; revid: number; sentences: string[]; quote?: string };
};
export type RunResult = {
  run_id?: string; topic: string; note?: string;
  resolved: { title: string; description: string; kind: string; url: string } | null;
  alternatives: { title: string; description: string }[];
  models?: { generate: string; judge: string; embed: string | null };
  kept: Candidate[]; rejected: Candidate[];
  stats: { candidates: number; kept: number; rejected: number; cost_usd: number; cost_per_1000_kept_usd: number | null; seconds?: number };
};
export type Fact = { id: string; text: string; comparison: string | null; fun: number; age_band: string; safety: string; source: string; quote?: string | null };
export type FetchResult = {
  topic: string; status: "ok" | "exhausted" | "queued"; message?: string | null;
  matched?: { title: string; description: string; how: string };
  alternatives?: { title: string; description: string }[];
  facts: Fact[]; server_ms: number;
};

async function call<T>(path: string, init?: RequestInit): Promise<{ data: T; headers: Headers; ms: number }> {
  const t0 = performance.now();
  const r = await fetch(`/api${path}`, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers || {}) } });
  const ms = performance.now() - t0;
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body?.detail || `Request failed (${r.status})`);
  return { data: body as T, headers: r.headers, ms };
}

export const api = {
  fetchFacts: (p: { topic: string; reader: string; age: string; safety: string; n?: number; sense?: string }) => {
    const q = new URLSearchParams({ topic: p.topic, reader: p.reader, age: p.age, safety: p.safety, n: String(p.n ?? 5) });
    if (p.sense) q.set("sense", p.sense);
    return call<FetchResult>(`/v1/fetch?${q}`);
  },
  generate: (topic: string, sense?: string, gen_model?: string, judge_model?: string) =>
    call<RunResult>("/v1/generate", { method: "POST", body: JSON.stringify({ topic, sense, gen_model, judge_model }) }),
  models: () => call<{ key: string; provider: string; model_id: string }[]>("/v1/models"),
  stats: () => call<Record<string, number | null>>("/v1/stats"),
  pull: (id: string, reason: string, token: string) =>
    call<{ pulled: string }>(`/v1/facts/${encodeURIComponent(id)}/pull`, { method: "POST", body: JSON.stringify({ reason }), headers: { "X-Admin-Token": token } }),
  audit: (id: string) => call<Record<string, unknown>>(`/v1/facts/${encodeURIComponent(id)}`),
};

export function readerId(): string {
  if (typeof window === "undefined") return "server";
  let id = localStorage.getItem("ffl-reader");
  if (!id) {
    id = "reader_" + Math.random().toString(36).slice(2, 10);
    localStorage.setItem("ffl-reader", id);
  }
  return id;
}
