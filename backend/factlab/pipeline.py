"""Part 1: a topic in, checked facts out, each with its evidence and cost."""
from __future__ import annotations

import hashlib
import time
from typing import Callable

from . import config, llm, prompts, wiki
from .checks import code_checks, quote_supported, strict_ok, subject_words
from .textnorm import cosine, jaccard, norm

CHECK_ORDER = ["clear", "true", "safe", "neutral", "age", "fun", "new"]


class TopicNotFound(Exception):
    pass


def fact_id(topic_title: str, text: str) -> str:
    return hashlib.sha1(f"{topic_title}|{norm(text)}".encode()).hexdigest()[:16]


def _best_sentences(fact: str, sents: list[tuple[int, str]], k: int = 3) -> list[int]:
    scored = sorted(sents, key=lambda s: -jaccard(fact, s[1]))
    return [i for i, _ in scored[:k]]


def resolve(topic: str, sense: str | None = None) -> tuple[wiki.Article, list[wiki.Sense]]:
    options = wiki.senses(topic)
    if sense:
        options.sort(key=lambda s: 0 if s.title == sense else 1)
    for opt in options:
        art = wiki.article(opt.title)
        if art and len(art.sentences) >= 2:
            return art, options
    raise TopicNotFound(topic)


def run(
    topic: str,
    sense: str | None = None,
    gen_model: str | None = None,
    judge_model: str | None = None,
    existing: Callable[[str], list[dict]] | None = None,
    near_dup: Callable[[str], str | None] | None = None,
    article: wiki.Article | None = None,
    senses_list: list[wiki.Sense] | None = None,
    use_embeddings: bool = True,
) -> dict:
    """Generate and verify facts for one topic.

    existing(topic_title) returns facts already in the catalogue for this topic
    ([{"id", "text", "embedding"}]), so the New check can refuse repeats.
    """
    t0 = time.monotonic()
    gen_model = gen_model or config.GEN_MODEL
    judge_model = judge_model or config.JUDGE_MODEL
    usage = llm.Usage()
    if article is None:
        article, senses_list = resolve(topic, sense)
    senses_list = senses_list or []
    window = wiki.evidence_window(article)
    sent_map = dict(window)
    subj = subject_words(article.title, [topic] + article.redirects[:10])

    # 1. generate
    sources = "\n".join(f"[{i}] {s}" for i, s in window)
    n_target = config.N_CANDIDATES if len(article.text) > 2500 else 10
    # Tell the writer what the catalogue already holds, so a rerun spends its tokens on new facts
    # instead of near repeats that the New check would reject (keeps cost per kept fact down).
    old = existing(article.title) if existing else []
    avoid = ""
    if old:
        avoid = "\n\nThe catalogue already has these facts. Write different ones, not rewordings:\n" + \
            "\n".join(f"- {f.get('text', '')}" for f in old[:40])
    gen = llm.chat_json(
        gen_model, prompts.GEN_SYSTEM,
        prompts.GEN_USER.format(title=article.title, description=article.description or "no description",
                                kind=article.kind, n=n_target, sources=sources) + avoid,
        usage, "generate", max_tokens=3000,
    )
    raw = gen.get("facts", []) if isinstance(gen, dict) else gen
    cands, seen_norm = [], set()
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, str):
            item = {"fact": item}
        text = str(item.get("fact", "")).strip()
        if not text or norm(text) in seen_norm:
            continue
        seen_norm.add(norm(text))
        src = [int(x) for x in item.get("src", []) if str(x).isdigit() and int(x) in sent_map]
        cands.append({"text": text, "src": src or _best_sentences(text, window),
                      "compare": str(item.get("compare") or "").strip()})
    gen_cost = usage.cost_usd

    # 2. checks in code
    records = []
    for c in cands:
        cc = code_checks(c["text"], subj)
        rec = {
            "id": fact_id(article.title, c["text"]), "text": c["text"], "status": "pending",
            "comparison": c["compare"] or None, "comparison_checked": False,
            "checks": {
                "clear": {"pass": cc["clear"][0], "why": cc["clear"][1], "by": "code"},
                "age": {"pass": cc["age_code"][0], "why": cc["age_code"][1], "grade": cc["grade"], "by": "code"},
                "safe": {"pass": cc["safe_code"][0], "why": cc["safe_code"][1], "by": "code"},
            },
            "evidence": {"source": article.url, "title": article.title, "revid": article.revid,
                         "sentence_ids": c["src"], "sentences": [sent_map[i] for i in c["src"] if i in sent_map]},
        }
        records.append(rec)
    to_judge = [r for r in records if all(r["checks"][k]["pass"] for k in ("clear", "age", "safe"))]

    # 3. model judge, in one batch
    if to_judge:
        items = []
        for j, r in enumerate(to_judge):
            srcs = " | ".join(r["evidence"]["sentences"]) or "(none)"
            cmp_line = f"\nComparison: {r['comparison']}" if r["comparison"] else ""
            items.append(f"Fact {j}: {r['text']}{cmp_line}\nSources: {srcs}")
        verdict = llm.chat_json(
            judge_model, prompts.JUDGE_SYSTEM,
            prompts.JUDGE_USER.format(title=article.title, kind=article.kind, items="\n\n".join(items)),
            usage, "judge", max_tokens=6000,
        )
        results = verdict.get("results", []) if isinstance(verdict, dict) else verdict
        by_id = {}
        for v in results if isinstance(results, list) else []:
            try:
                by_id[int(v.get("id"))] = v
            except (TypeError, ValueError):
                continue
        for j, r in enumerate(to_judge):
            v = by_id.get(j)
            ch = r["checks"]
            if v is None:
                ch["true"] = {"pass": False, "why": "judge gave no verdict", "by": judge_model}
                continue
            quote = str(v.get("quote") or "")
            grounded = quote_supported(quote, " ".join(r["evidence"]["sentences"])) or quote_supported(quote, article.text)
            judged_true = bool(v.get("true"))
            why = str(v.get("why") or "")
            ch["true"] = {
                "pass": judged_true and grounded,
                "why": ("supported by the quoted source line" if judged_true and grounded else
                        ("judge's quote is not in the source" if judged_true else why or "not supported by the source")),
                "quote": quote, "by": f"{judge_model} + quote match",
            }
            level = str(v.get("level") or "standard")
            if level == "strict" and not strict_ok(r["text"]):
                level = "standard"  # code caps the level when the fact mentions death, venom, predators and the like
            ch["safe"] = {"pass": bool(v.get("safe")) and level != "unsafe", "level": level if level != "unsafe" else None,
                          "why": "nothing unsafe found" if v.get("safe") else (why or "judged unsafe"), "by": f"code + {judge_model}"}
            ch["neutral"] = {"pass": bool(v.get("neutral")), "why": "neutral" if v.get("neutral") else (why or "states a belief as fact or is political"), "by": judge_model}
            band = "6-12" if str(v.get("band")) == "6-12" and ch["age"]["grade"] <= config.YOUNG_GRADE + 2 else "9-12"
            ch["age"] = {**ch["age"], "pass": bool(v.get("age")), "band": band,
                         "why": ch["age"]["why"] + ("" if v.get("age") else f"; judge: {why or 'too hard'}"), "by": f"code + {judge_model}"}
            try:
                fun = int(v.get("fun") or 0)
            except (TypeError, ValueError):
                fun = 0
            ch["fun"] = {"pass": fun >= config.FUN_MIN, "score": fun, "why": f"fun {fun}/10", "by": judge_model}
            if r["comparison"]:
                r["comparison_checked"] = bool(v.get("compare_ok"))
                if not r["comparison_checked"]:
                    r["comparison_dropped"] = r["comparison"]
                    r["comparison"] = None

    # 4. the New check, against this run and the catalogue
    passing = [r for r in records if all(r["checks"].get(k, {}).get("pass") for k in CHECK_ORDER if k != "new")]
    passing.sort(key=lambda r: (-r["checks"]["fun"]["score"], r["checks"]["age"]["grade"], len(r["text"])))
    vecs = llm.embed([r["text"] for r in passing], usage) if (use_embeddings and passing) else None
    kept: list[dict] = []
    for idx, r in enumerate(passing):
        r["embedding"] = vecs[idx] if vecs else None
        dup = None
        for k in kept + old:
            jac = jaccard(r["text"], k["text"])
            cos = cosine(r["embedding"] or [], k.get("embedding") or [])
            if jac >= config.DUP_JACCARD or cos >= config.DUP_COSINE:
                dup = (k, round(max(jac, cos), 2))
                break
        if not dup and near_dup:
            other = near_dup(r["text"])
            if other:
                dup = ({"text": other}, 0.6)
                old = old + [dup[0]]
        if dup:
            where = "in the catalogue" if dup[0] in old else "kept above"
            r["checks"]["new"] = {"pass": False, "why": f"near repeat ({dup[1]}) of a fact {where}: {dup[0]['text']}", "by": "embeddings + word overlap"}
        elif len(kept) >= config.MAX_KEPT:
            r["checks"]["new"] = {"pass": True, "why": "new", "by": "embeddings + word overlap"}
            r["over_limit"] = True
        else:
            r["checks"]["new"] = {"pass": True, "why": "not a repeat", "by": "embeddings + word overlap"}
            kept.append(r)

    # 5. final status, reasons and cost
    total = usage.cost_usd
    judged_n = max(1, len(to_judge))
    gen_share = gen_cost / max(1, len(records))
    judge_cost = sum(v["cost_usd"] for k, v in usage.by_step.items() if k.startswith("judge"))
    embed_cost = sum(v["cost_usd"] for k, v in usage.by_step.items() if k.startswith("embed"))
    rejected = []
    for r in records:
        r["cost_usd"] = round(gen_share + (judge_cost / judged_n if r in to_judge else 0)
                              + (embed_cost / max(1, len(passing)) if r in passing else 0), 7)
        if r in kept:
            r["status"] = "kept"
            r["rank"] = kept.index(r) + 1
            r["age_band"] = r["checks"]["age"]["band"]
            r["safety_level"] = r["checks"]["safe"]["level"]
            r["evidence"]["quote"] = r["checks"]["true"]["quote"]
            continue
        r["status"] = "rejected"
        if r.get("over_limit"):
            r["failed_check"], r["reason"] = "rank", f"passed every check but ranked below the top {config.MAX_KEPT}"
        else:
            for k in CHECK_ORDER:
                c = r["checks"].get(k)
                if c is None:
                    continue
                if not c["pass"]:
                    r["failed_check"], r["reason"] = k, c["why"]
                    break
            else:
                r["failed_check"], r["reason"] = "unknown", "did not pass"
        rejected.append(r)

    kept_n = len(kept)
    return {
        "topic": topic,
        "resolved": {"title": article.title, "description": article.description, "kind": article.kind,
                     "url": article.url, "revid": article.revid, "aliases": article.redirects[:40]},
        "alternatives": [{"title": s.title, "description": s.description} for s in senses_list if s.title != article.title],
        "models": {"generate": gen_model, "judge": judge_model, "embed": config.EMBED_MODEL if use_embeddings else None},
        "kept": kept,
        "rejected": rejected,
        "stats": {
            "candidates": len(records), "kept": kept_n, "rejected": len(rejected),
            "cost_usd": round(total, 7),
            "cost_per_1000_kept_usd": round(total / kept_n * 1000, 4) if kept_n else None,
            "seconds": round(time.monotonic() - t0, 2),
            "usage": usage.as_dict(),
        },
    }
