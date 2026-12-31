"""Run the default pipeline on the 10 sample topics, store the facts, and write samples/*.jsonl."""
from __future__ import annotations

import sys

from common import ROOT, TOPICS, get, post, write_json

lines, summary = [], []
for topic in TOPICS:
    try:
        res = post("/v1/generate", {"topic": topic, "save": True})
    except Exception as e:  # one failed topic should not lose the other nine
        print(f"{topic}: failed {e}", file=sys.stderr)
        summary.append({"topic": topic, "kept": 0, "error": str(e)[:200]})
        continue
    if not res.get("run_id"):
        print(f"{topic}: no article", file=sys.stderr)
        summary.append({"topic": topic, "kept": 0, "note": res.get("note")})
        continue
    lines.append(get(f"/v1/runs/{res['run_id']}/jsonl"))
    s = res["stats"]
    summary.append({"topic": topic, "resolved": res["resolved"]["title"], "kind": res["resolved"]["kind"],
                    "run_id": res["run_id"], "candidates": s["candidates"], "kept": s["kept"],
                    "cost_usd": s["cost_usd"], "seconds": s.get("seconds")})
    print(f"{topic}: kept {s['kept']} of {s['candidates']}, ${s['cost_usd']:.5f}", file=sys.stderr)

out = ROOT / "samples" / "sample_10_topics.jsonl"
out.parent.mkdir(exist_ok=True)
out.write_text("".join(lines))
write_json("samples/summary.json", summary)
