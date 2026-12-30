"""Part 2: the catalogue. Stores checked facts and serves them to readers."""
from __future__ import annotations

import json
import time
import uuid

from . import config, db
from .textnorm import norm, singular, topic_keys

_alias_cache: dict[str, tuple[float, list[dict]]] = {}


def _vec_param(v):
    if v is None:
        return None
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]" if db.HAS_VECTOR else list(v)


def _vec_read(v):
    if v is None:
        return None
    if isinstance(v, str):
        return [float(x) for x in v.strip("[]").split(",") if x]
    return list(v)


# ---------- writing ----------

def upsert_topic(resolved: dict, typed: str) -> int:
    c = db.conn()
    row = c.execute(
        """INSERT INTO topics (title, description, kind, source_url, revid) VALUES (%s,%s,%s,%s,%s)
           ON CONFLICT (title) DO UPDATE SET description=EXCLUDED.description, kind=EXCLUDED.kind,
             source_url=EXCLUDED.source_url, revid=EXCLUDED.revid RETURNING id""",
        (resolved["title"], resolved.get("description"), resolved.get("kind", "general"),
         resolved.get("url"), resolved.get("revid")),
    ).fetchone()
    tid = row["id"]
    names = {("title", resolved["title"]), ("typed", typed)}
    base = resolved["title"].split(" (")[0]
    names.add(("title", base))
    for r in resolved.get("aliases", []):
        names.add(("redirect", r))
    rows = set()
    for src, name in names:
        n = norm(name)
        if not n:
            continue
        rows.add((n, src))
        rows.add((singular(n), "plural"))
    with c.cursor() as cur:
        cur.executemany(
            "INSERT INTO aliases (alias, topic_id, source) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            [(a, tid, s) for a, s in rows],
        )
    _alias_cache.clear()
    return tid


def existing_for(title: str) -> list[dict]:
    rows = db.conn().execute(
        "SELECT f.id, f.text, f.embedding FROM facts f JOIN topics t ON t.id=f.topic_id WHERE t.title=%s",
        (title,),
    ).fetchall()
    return [{"id": r["id"], "text": r["text"], "embedding": _vec_read(r["embedding"])} for r in rows]


def near_duplicate(text: str, exclude_title: str) -> str | None:
    """A near repeat stored under a different topic ("octopus" vs "cephalopod")."""
    row = db.conn().execute(
        """SELECT f.text, similarity(f.text_norm, %s) AS sim FROM facts f JOIN topics t ON t.id=f.topic_id
           WHERE t.title <> %s AND f.text_norm %% %s ORDER BY sim DESC LIMIT 1""",
        (norm(text), exclude_title, norm(text)),
    ).fetchone()
    return row["text"] if row and row["sim"] >= 0.6 else None


def _strip(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k != "embedding"}


def store_run(result: dict) -> str:
    run_id = "run_" + uuid.uuid4().hex[:12]
    tid = upsert_topic(result["resolved"], result["topic"])
    c = db.conn()
    for r in result["kept"]:
        min_age = 6 if r.get("age_band") == "6-12" else 9
        safety = "strict" if r.get("safety_level") == "strict" else "standard"
        score = r["checks"]["fun"]["score"] * 10 - r["rank"] * 0.1
        ins = c.execute(
            """INSERT INTO facts (id, topic_id, text, text_norm, comparison, rank_score, fun, min_age, safety,
                 checks, evidence, cost_usd, models, run_id, embedding)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,""" + ("%s::vector" if db.HAS_VECTOR else "%s") + """)
               ON CONFLICT DO NOTHING RETURNING id""",
            (r["id"], tid, r["text"], norm(r["text"]), r.get("comparison"), score, r["checks"]["fun"]["score"],
             min_age, safety, json.dumps(r["checks"]), json.dumps(r["evidence"]), r["cost_usd"],
             json.dumps(result["models"]), run_id, _vec_param(r.get("embedding"))),
        ).fetchone()
        if ins:
            c.execute("INSERT INTO fact_events (fact_id, event, reason, actor) VALUES (%s,'created',%s,'pipeline')",
                      (r["id"], f"kept at rank {r['rank']} in {run_id}"))
            r["stored"] = True
        else:
            r["stored"] = False
    slim = {**result, "kept": [_strip(r) for r in result["kept"]], "rejected": [_strip(r) for r in result["rejected"]]}
    c.execute("INSERT INTO runs (id, topic, topic_id, result, cost_usd, kept) VALUES (%s,%s,%s,%s,%s,%s)",
              (run_id, result["topic"], tid, json.dumps(slim), result["stats"]["cost_usd"], len(result["kept"])))
    c.execute("DELETE FROM gen_queue WHERE topic=%s", (norm(result["topic"]),))
    return run_id


def cached_article(title: str):
    row = db.conn().execute("SELECT article FROM evidence_cache WHERE title=%s", (title,)).fetchone()
    return row["article"] if row else None


def cache_article(title: str, art: dict) -> None:
    db.conn().execute(
        "INSERT INTO evidence_cache (title, article) VALUES (%s,%s) ON CONFLICT (title) DO UPDATE SET article=EXCLUDED.article, fetched_at=now()",
        (title, json.dumps(art)),
    )


# ---------- reading ----------

def resolve_topic(q: str, sense: str | None = None) -> dict | None:
    keys = topic_keys(q)
    ck = "|".join(keys)
    hit = _alias_cache.get(ck)
    if hit and time.monotonic() - hit[0] < config.CACHE_TTL_S:
        rows = hit[1]
    else:
        c = db.conn()
        rows = c.execute(
            """SELECT t.id, t.title, t.description, t.kind, 'name' AS how, 1.0::real AS sim,
                 (SELECT count(*) FROM facts f WHERE f.topic_id=t.id AND f.status='live') AS n
               FROM topics t WHERE t.id IN (SELECT topic_id FROM aliases WHERE alias = ANY(%s))
               ORDER BY n DESC""",
            (keys,),
        ).fetchall()
        if not rows:
            rows = c.execute(
                """SELECT t.id, t.title, t.description, t.kind, 'spelling' AS how, m.sim,
                     (SELECT count(*) FROM facts f WHERE f.topic_id=t.id AND f.status='live') AS n
                   FROM (SELECT topic_id, max(similarity(alias, %s)) AS sim FROM aliases
                         WHERE alias %% %s GROUP BY topic_id) m JOIN topics t ON t.id=m.topic_id
                   WHERE m.sim >= 0.35 ORDER BY m.sim DESC, n DESC LIMIT 5""",
                (keys[0], keys[0]),
            ).fetchall()
        rows = [dict(r) for r in rows]
        _alias_cache[ck] = (time.monotonic(), rows)
    if not rows:
        return None
    if sense:
        rows = sorted(rows, key=lambda r: 0 if r["title"] == sense else 1)
    best = rows[0]
    return {"topic_id": best["id"], "title": best["title"], "description": best["description"], "kind": best["kind"],
            "match": best["how"], "alternatives": [{"title": r["title"], "description": r["description"]} for r in rows[1:]]}


def fetch(topic_id: int, reader: str, age: str, safety: str, n: int) -> list[dict]:
    """Best facts first that this reader has not seen, and mark them seen, in one round trip."""
    age_min = 6 if age == "6-8" else 9
    rows = db.conn().execute(
        """WITH picked AS (
             SELECT f.id, f.text, f.comparison, f.rank_score, f.min_age, f.safety, f.fun,
                    f.evidence->>'source' AS source, f.evidence->>'quote' AS quote
             FROM facts f
             WHERE f.topic_id=%(t)s AND f.status='live' AND f.min_age <= %(a)s
               AND (%(strict)s = false OR f.safety='strict')
               AND NOT EXISTS (SELECT 1 FROM reader_seen s WHERE s.reader_id=%(r)s AND s.fact_id=f.id)
             ORDER BY f.rank_score DESC LIMIT %(n)s),
           ins AS (INSERT INTO reader_seen (reader_id, fact_id) SELECT %(r)s, id FROM picked ON CONFLICT DO NOTHING)
           SELECT * FROM picked ORDER BY rank_score DESC""",
        {"t": topic_id, "a": age_min, "strict": safety == "strict", "r": reader, "n": n},
    ).fetchall()
    return [{"id": r["id"], "text": r["text"], "comparison": r["comparison"], "fun": r["fun"],
             "age_band": "6-12" if r["min_age"] == 6 else "9-12", "safety": r["safety"], "source": r["source"], "quote": r["quote"]}
            for r in rows]


def enqueue(topic: str) -> None:
    db.conn().execute(
        """INSERT INTO gen_queue (topic) VALUES (%s)
           ON CONFLICT (topic) DO UPDATE SET requests = gen_queue.requests + 1""",
        (norm(topic),),
    )


def queue(limit: int = 20) -> list[dict]:
    return [dict(r) for r in db.conn().execute(
        "SELECT topic, requests, status, requested_at FROM gen_queue ORDER BY requests DESC, requested_at LIMIT %s",
        (limit,)).fetchall()]


def pull(fact_id: str, reason: str, actor: str) -> bool:
    c = db.conn()
    row = c.execute("UPDATE facts SET status='pulled' WHERE id=%s AND status='live' RETURNING id", (fact_id,)).fetchone()
    if row:
        c.execute("INSERT INTO fact_events (fact_id, event, reason, actor) VALUES (%s,'pulled',%s,%s)", (fact_id, reason, actor))
    return bool(row)


def restore(fact_id: str, reason: str, actor: str) -> bool:
    c = db.conn()
    row = c.execute("UPDATE facts SET status='live' WHERE id=%s AND status='pulled' RETURNING id", (fact_id,)).fetchone()
    if row:
        c.execute("INSERT INTO fact_events (fact_id, event, reason, actor) VALUES (%s,'restored',%s,%s)", (fact_id, reason, actor))
    return bool(row)


def audit(fact_id: str) -> dict | None:
    c = db.conn()
    f = c.execute(
        """SELECT f.id, f.text, f.comparison, f.status, f.fun, f.min_age, f.safety, f.checks, f.evidence, f.cost_usd,
                  f.models, f.run_id, f.created_at, t.title AS topic FROM facts f JOIN topics t ON t.id=f.topic_id WHERE f.id=%s""",
        (fact_id,),
    ).fetchone()
    if not f:
        return None
    events = c.execute("SELECT event, reason, actor, at FROM fact_events WHERE fact_id=%s ORDER BY at", (fact_id,)).fetchall()
    return {**dict(f), "events": [dict(e) for e in events]}


def get_run(run_id: str) -> dict | None:
    row = db.conn().execute("SELECT id, result, created_at FROM runs WHERE id=%s", (run_id,)).fetchone()
    return {"run_id": row["id"], "created_at": row["created_at"], **row["result"]} if row else None


def list_runs(limit: int = 20) -> list[dict]:
    return [dict(r) for r in db.conn().execute(
        "SELECT id, topic, kept, cost_usd, created_at FROM runs ORDER BY created_at DESC LIMIT %s", (limit,)).fetchall()]


def stats() -> dict:
    c = db.conn()
    row = c.execute(
        """SELECT (SELECT count(*) FROM facts WHERE status='live') AS live_facts,
                  (SELECT count(*) FROM facts WHERE status='pulled') AS pulled_facts,
                  (SELECT count(*) FROM topics) AS topics,
                  (SELECT count(*) FROM aliases) AS aliases,
                  (SELECT count(DISTINCT reader_id) FROM reader_seen) AS readers,
                  (SELECT count(*) FROM runs) AS runs,
                  (SELECT coalesce(sum(cost_usd),0) FROM runs) AS total_cost_usd,
                  (SELECT coalesce(sum(kept),0) FROM runs) AS total_kept""").fetchone()
    d = dict(row)
    d["cost_per_1000_kept_usd"] = round(d["total_cost_usd"] / d["total_kept"] * 1000, 4) if d["total_kept"] else None
    return d
