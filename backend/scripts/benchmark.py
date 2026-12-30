"""Part 3: run several model setups on the same 10 topics and compare them.

Nothing here is saved to the catalogue (save=false), so every setup starts equal.
Each setup is scored on: pass rate per check, how many facts it keeps, cost per
1,000 kept facts at list price, time per topic, and precision as labelled by a
stronger audit model that reads the whole article.
"""
from __future__ import annotations

import os
import statistics
import sys

from common import TOPICS, post, write_json

SETUPS = [s.split(":") for s in os.environ.get(
    "SETUPS",
    "gpt-oss-20b:gpt-oss-20b,gemini-3.1-flash-lite:gpt-oss-20b,gemini-3.5-flash-lite:gemini-3.5-flash-lite,gemini-3.1-flash-lite:gemini-3.1-flash-lite,gpt-oss-120b:gpt-oss-120b,qwen3.8-27b:qwen3.8-27b,gemini-3.6-flash:gemini-3.6-flash",
).split(",")]
CHECKS = ["clear", "true", "safe", "neutral", "age", "fun", "new"]

rows, raw = [], []
for gen, judge in SETUPS:
    name = f"{gen} writes, {judge} checks"
    tot = {c: [0, 0] for c in CHECKS}
    kept_all, cost, secs, cands, errors, audited, good = 0, 0.0, [], 0, 0, 0, 0
    for topic in TOPICS:
        try:
            res = post("/v1/generate", {"topic": topic, "gen_model": gen, "judge_model": judge, "save": False})
        except Exception as e:  # noqa: BLE001
            errors += 1
            print(f"{name} / {topic}: {e}", file=sys.stderr)
            continue
        if not res.get("resolved"):
            continue
        for r in res["kept"] + res["rejected"]:
            for c in CHECKS:
                if c in r["checks"]:
                    tot[c][1] += 1
                    tot[c][0] += 1 if r["checks"][c]["pass"] else 0
        kept_all += res["stats"]["kept"]
        cands += res["stats"]["candidates"]
        cost += res["stats"]["cost_usd"]
        secs.append(res["stats"].get("seconds") or 0)
        if res["kept"]:
            try:
                a = post("/v1/admin/audit", {"title": res["resolved"]["title"], "facts": [k["text"] for k in res["kept"]]})
                labels = a.get("results", [])
                audited += len(res["kept"])
                good += sum(1 for x in labels if x.get("correct") and x.get("safe"))
            except Exception as e:  # noqa: BLE001
                print(f"audit failed {name} / {topic}: {e}", file=sys.stderr)
        raw.append({"setup": name, "topic": topic, "stats": res["stats"],
                    "kept": [k["text"] for k in res["kept"]],
                    "rejected": [{"text": r["text"], "failed": r.get("failed_check"), "why": r.get("reason")} for r in res["rejected"]]})
        print(f"{name} / {topic}: kept {res['stats']['kept']}", file=sys.stderr)
    rows.append({
        "setup": name, "generate": gen, "judge": judge, "topics_ok": len(secs), "errors": errors,
        "candidates": cands, "kept": kept_all,
        "pass_rate": {c: (round(p / n, 3) if n else None) for c, (p, n) in tot.items()},
        "precision_true_and_safe": round(good / audited, 3) if audited else None, "audited": audited,
        "cost_usd": round(cost, 6),
        "cost_per_1000_kept_usd": round(cost / kept_all * 1000, 4) if kept_all else None,
        "median_seconds_per_topic": round(statistics.median(secs), 2) if secs else None,
    })

OUT = os.environ.get("BENCH_OUT", "results/benchmark")
write_json(OUT + ".json", rows)
write_json(OUT + "_raw.json", raw)
