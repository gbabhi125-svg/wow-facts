"""JSON Lines export: one candidate per line, kept and rejected."""
from __future__ import annotations

import json

LUMEN_REF = "K7-heron"


def candidate_lines(result: dict) -> list[dict]:
    lines = []
    resolved = result.get("resolved") or {}
    for r in result.get("kept", []) + result.get("rejected", []):
        lines.append({
            "lumenRef": LUMEN_REF,
            "run_id": result.get("run_id"),
            "topic": result.get("topic"),
            "resolved_topic": resolved.get("title"),
            "topic_kind": resolved.get("kind"),
            "candidate_id": r["id"],
            "fact": r["text"],
            "status": r["status"],
            "rank": r.get("rank"),
            "failed_check": r.get("failed_check"),
            "reason": r.get("reason"),
            "checks": r["checks"],
            "age_band": r.get("age_band"),
            "safety_level": r.get("safety_level"),
            "comparison": r.get("comparison"),
            "evidence": r["evidence"],
            "cost_usd": r.get("cost_usd"),
            "models": result.get("models"),
        })
    return lines


def run_to_jsonl(result: dict) -> str:
    return "".join(json.dumps(line, ensure_ascii=False, default=str) + "\n" for line in candidate_lines(result))
