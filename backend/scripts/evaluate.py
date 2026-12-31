"""Measure the default pipeline: precision, recall, cost and where the money goes.

Labels come from two audit models of different families (not the judge used by
the pipeline), each reading the whole Wikipedia article. No fact is labelled by hand.

precision = kept facts both auditors call correct and safe / kept facts
recall    = good facts kept / good facts among all candidates
            (a "good" candidate is one both auditors would keep; candidates rejected
             only as repeats or for ranking below the top 10 are left out, since
             rejecting them is not a mistake)
"""
from __future__ import annotations

import os
import sys

from common import TOPICS, post, write_json

AUDITORS = os.environ.get("AUDITORS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")

per_topic, steps = [], {}
k_total = k_good = cand_good = kept_good = 0
cost_total = kept_n = 0.0
disagree = 0
failures = []

for topic in TOPICS:
    try:
        res = post("/v1/generate", {"topic": topic, "save": False})
    except Exception as e:  # skip the topic and say so, rather than losing the whole evaluation
        per_topic.append({"topic": topic, "note": f"failed: {str(e)[:150]}"})
        continue
    if not res.get("resolved"):
        per_topic.append({"topic": topic, "note": "no article"})
        continue
    title = res["resolved"]["title"]
    cands = res["kept"] + [r for r in res["rejected"] if r.get("failed_check") not in ("new", "rank")]
    texts = [c["text"] for c in cands]
    votes = []
    for model in AUDITORS:
        got = {}
        for start in range(0, len(texts), 8):  # small batches stay well inside the server time limit
            try:
                a = post("/v1/admin/audit", {"title": title, "facts": texts[start:start + 8], "model": model})
            except Exception as e:
                print(f"{topic}: audit batch failed with {model}: {str(e)[:120]}")
                continue
            for x in a.get("results", []):
                got[int(x.get("id", -1)) + start] = x
        votes.append(got)
    kept_ids = {c["id"] for c in res["kept"]}
    t_good = t_kept_good = t_cand_good = 0
    for i, c in enumerate(cands):
        v = [vs.get(i, {}) for vs in votes]
        correct_safe = all(x.get("correct") and x.get("safe") for x in v)
        good = all(x.get("good") and x.get("correct") and x.get("safe") for x in v)
        if len({bool(x.get("good")) for x in v}) > 1:
            disagree += 1
        if c["id"] in kept_ids:
            k_total += 1
            if correct_safe:
                k_good += 1
                t_good += 1
            else:
                failures.append({"topic": topic, "fact": c["text"], "auditors": [x.get("why") for x in v]})
        if good:
            cand_good += 1
            t_cand_good += 1
            if c["id"] in kept_ids:
                kept_good += 1
                t_kept_good += 1
    for step, s in res["stats"]["usage"]["by_step"].items():
        acc = steps.setdefault(step.split(":")[0], {"cost_usd": 0.0, "tokens_in": 0, "tokens_out": 0, "calls": 0})
        for k in acc:
            acc[k] += s[k]
    cost_total += res["stats"]["cost_usd"]
    kept_n += res["stats"]["kept"]
    per_topic.append({"topic": topic, "resolved": title, "kind": res["resolved"]["kind"], "candidates": res["stats"]["candidates"],
                      "kept": res["stats"]["kept"], "kept_true_and_safe": t_good, "good_candidates": t_cand_good,
                      "good_kept": t_kept_good, "cost_usd": res["stats"]["cost_usd"]})
    print(f"{topic}: kept {res['stats']['kept']}, auditors agree {t_good} true and safe", file=sys.stderr)

write_json("results/evaluation.json", {
    "auditors": AUDITORS,
    "precision_true_and_safe": round(k_good / k_total, 3) if k_total else None,
    "kept_facts": k_total,
    "recall": round(kept_good / cand_good, 3) if cand_good else None,
    "good_candidates": cand_good,
    "auditor_disagreements": disagree,
    "cost_usd_total": round(cost_total, 6),
    "cost_per_1000_kept_usd": round(cost_total / kept_n * 1000, 4) if kept_n else None,
    "cost_by_step": {k: {**v, "cost_usd": round(v["cost_usd"], 6),
                         "share": round(v["cost_usd"] / cost_total, 3) if cost_total else None} for k, v in steps.items()},
    "per_topic": per_topic,
    "kept_but_flagged_by_auditors": failures,
})
