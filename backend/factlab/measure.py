"""Measurement jobs that run inside the deployed API.

Each job does one small unit of work (one topic, one model setup, or one short load
test), so it fits in one function call. Results go to measure_results, and
scripts/collect_results.py turns them into the files in results/.
"""
from __future__ import annotations

import asyncio
import json
import statistics
import time

import httpx

from . import config, db, llm, prompts


def save(kind: str, label: str, result: dict) -> None:
    db.conn().execute("INSERT INTO measure_results (kind, label, result) VALUES (%s,%s,%s)",
                      (kind, label, json.dumps(result, default=str)))


def rows(kind: str | None = None) -> list[dict]:
    if kind:
        q = db.conn().execute("SELECT kind, label, result, at FROM measure_results WHERE kind=%s ORDER BY id", (kind,))
    else:
        q = db.conn().execute("SELECT kind, label, result, at FROM measure_results ORDER BY id")
    return [dict(r) for r in q.fetchall()]


def audit_labels(model: str, article_text: str, title: str, facts: list[str]) -> tuple[list[dict], dict]:
    if not facts:
        return [], {}
    usage = llm.Usage()
    items = "\n".join(f"Fact {i}: {t}" for i, t in enumerate(facts))
    out = llm.chat_json(model, prompts.AUDIT_SYSTEM,
                        f"Subject: {title}\nSource article:\n{article_text[:14000]}\n\nFacts:\n{items}",
                        usage, "audit", max_tokens=6000)
    res = out.get("results", []) if isinstance(out, dict) else out
    by_id = {}
    for x in res if isinstance(res, list) else []:
        try:
            by_id[int(x.get("id"))] = x
        except (TypeError, ValueError):
            continue
    return [by_id.get(i, {}) for i in range(len(facts))], usage.as_dict()


def summarize_run(res: dict) -> dict:
    checks = ["clear", "true", "safe", "neutral", "age", "fun", "new"]
    tally = {c: [0, 0] for c in checks}
    for r in res["kept"] + res["rejected"]:
        for c in checks:
            if c in r["checks"]:
                tally[c][1] += 1
                tally[c][0] += int(bool(r["checks"][c]["pass"]))
    return {
        "resolved": (res.get("resolved") or {}).get("title"), "kind": (res.get("resolved") or {}).get("kind"),
        "stats": res["stats"], "check_tally": tally,
        "kept": [{"text": k["text"], "fun": k["checks"]["fun"]["score"], "age_band": k.get("age_band"),
                  "safety": k.get("safety_level"), "comparison": k.get("comparison")} for k in res["kept"]],
        "rejected": [{"text": r["text"], "failed_check": r.get("failed_check"), "reason": r.get("reason")} for r in res["rejected"]],
    }


async def _load(url: str, rate: int, seconds: int, topics: list[str]) -> dict:
    server, client_ms, statuses, tide = [], [], {}, 0
    limits = httpx.Limits(max_connections=200, max_keepalive_connections=100)
    async with httpx.AsyncClient(timeout=10, limits=limits) as c:
        async def one(i: int):
            nonlocal tide
            t = topics[i % len(topics)]
            age = "6-8" if i % 2 else "9-12"
            t0 = time.perf_counter()
            try:
                r = await c.get(url, params={"topic": t, "reader": f"load_{i}", "age": age, "safety": "standard", "n": 3})
            except httpx.HTTPError as e:
                statuses[type(e).__name__] = statuses.get(type(e).__name__, 0) + 1
                return
            client_ms.append((time.perf_counter() - t0) * 1000)
            statuses[str(r.status_code)] = statuses.get(str(r.status_code), 0) + 1
            if r.headers.get("x-catalogue-tide") == "ebb":
                tide += 1
            st = r.headers.get("server-timing", "")
            if "dur=" in st:
                server.append(float(st.split("dur=")[1].split(",")[0]))
        tasks = []
        start = time.perf_counter()
        n = rate * seconds
        for i in range(n):
            target = start + i / rate
            delay = target - time.perf_counter()
            if delay > 0:
                await asyncio.sleep(delay)
            tasks.append(asyncio.create_task(one(i)))
        await asyncio.gather(*tasks)
        wall = time.perf_counter() - start

    def pct(xs, p):
        if not xs:
            return None
        xs = sorted(xs)
        return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 2)

    return {
        "target_rate_per_s": rate, "seconds": seconds, "requests": n, "achieved_rate_per_s": round(n / wall, 1),
        "statuses": statuses, "tide_header_ok": tide,
        "server_ms": {"p50": pct(server, 50), "p95": pct(server, 95), "p99": pct(server, 99), "max": pct(server, 100),
                      "mean": round(statistics.mean(server), 2) if server else None, "n": len(server)},
        "client_ms": {"p50": pct(client_ms, 50), "p95": pct(client_ms, 95), "p99": pct(client_ms, 99), "n": len(client_ms)},
    }


def load_test(base_url: str, rate: int, seconds: int) -> dict:
    topics = ["octopus", "octopuses", "volcano", "the moon", "mercury", "cow", "cattel", "godzilla", "ganesha", "unicornfish zzz"]
    return asyncio.run(_load(base_url.rstrip("/") + "/v1/fetch", rate, seconds, topics))
