"""HTTP API (FastAPI). Runs on Vercel as a Python function."""
from __future__ import annotations

import dataclasses
import hmac
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import catalogue, config, db, llm, measure, pipeline, prompts, wiki
from .export import run_to_jsonl

app = FastAPI(title="Wow Facts", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["X-Catalogue-Tide", "Server-Timing"])

_ready = False


def ready() -> None:
    global _ready
    if not _ready:
        db.init_schema()
        _ready = True


@app.middleware("http")
async def tide_header(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/v1/fetch"):
        response.headers["X-Catalogue-Tide"] = "ebb"
    response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - t0) * 1000:.2f}"
    return response


def require_admin(token: str | None) -> None:
    if not config.ADMIN_TOKEN or not token or not hmac.compare_digest(token, config.ADMIN_TOKEN):
        raise HTTPException(status_code=403, detail="admin token needed")


_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, per_min: int = 8) -> None:
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0]
    q, now = _hits[ip], time.monotonic()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_min:
        raise HTTPException(status_code=429, detail="Too many new topics in a minute. Try again soon.")
    q.append(now)


@app.get("/")
def root():
    return {"name": "Wow Facts API", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health():
    keys = {p: bool(__import__("os").environ.get(v["key_env"])) for p, v in config.PROVIDERS.items()}
    try:
        ready()
        dbok, vec = True, db.HAS_VECTOR
    except Exception as e:  # noqa: BLE001
        dbok, vec = f"error: {type(e).__name__}", False
    return {"ok": dbok is True, "database": dbok, "pgvector": vec, "keys": keys,
            "models": {"generate": config.GEN_MODEL, "judge": config.JUDGE_MODEL}}


@app.get("/v1/models")
def models():
    return [dataclasses.asdict(m) for m in config.MODELS.values()]


@app.get("/v1/senses")
def get_senses(topic: str = Query(..., min_length=1, max_length=80)):
    return [dataclasses.asdict(s) for s in wiki.senses(topic)]


class GenerateIn(BaseModel):
    topic: str = Field(..., min_length=1, max_length=80)
    sense: str | None = None
    gen_model: str | None = None
    judge_model: str | None = None
    save: bool = True


def _article(title: str) -> wiki.Article | None:
    cached = catalogue.cached_article(title)
    if cached and len(cached.get("sentences") or []) >= 2:
        return wiki.Article(**cached)
    art = wiki.article(title)
    if art and len(art.sentences) >= 2:  # never cache an empty read, or the topic stays broken
        catalogue.cache_article(title, dataclasses.asdict(art))
    return art


def generate_topic(topic: str, sense: str | None, gen_model: str | None, judge_model: str | None, save: bool) -> dict:
    ready()
    for m in (gen_model, judge_model):
        if m and m not in config.MODELS:
            raise HTTPException(400, f"unknown model {m}")
    try:
        options = wiki.senses(topic)
    except wiki.WikiUnavailable as e:
        raise HTTPException(503, f"encyclopedia unreachable: {e}") from e
    if sense:
        options.sort(key=lambda s: 0 if s.title == sense else 1)
    art = None
    for opt in options:
        try:
            art = _article(opt.title)
        except wiki.WikiUnavailable as e:
            raise HTTPException(503, f"encyclopedia unreachable: {e}") from e
        if art and len(art.sentences) >= 2:
            break
        art = None
    if art is None:
        return {"topic": topic, "resolved": None, "alternatives": [], "kept": [], "rejected": [],
                "stats": {"candidates": 0, "kept": 0, "rejected": 0, "cost_usd": 0, "cost_per_1000_kept_usd": None},
                "note": "No Wikipedia article found for this topic, so there is nothing to check facts against."}
    try:
        result = pipeline.run(topic, gen_model=gen_model, judge_model=judge_model,
                              existing=catalogue.existing_for if save else None,
                              near_dup=(lambda t: catalogue.near_duplicate(t, art.title)) if save else None,
                              article=art, senses_list=options)
    except llm.LLMError as e:
        raise HTTPException(502, f"model call failed: {e}") from e
    if save:
        result["run_id"] = catalogue.store_run(result)
    for r in result["kept"] + result["rejected"]:
        r.pop("embedding", None)
    return result


@app.post("/v1/generate")
def generate(body: GenerateIn, request: Request, x_admin_token: str | None = Header(None)):
    if not (config.ADMIN_TOKEN and x_admin_token and hmac.compare_digest(x_admin_token, config.ADMIN_TOKEN)):
        rate_limit(request)
    return generate_topic(body.topic, body.sense, body.gen_model, body.judge_model, body.save)


@app.get("/v1/fetch")
def fetch(
    topic: str = Query(..., min_length=1, max_length=80),
    reader: str = Query(..., min_length=1, max_length=64),
    age: str = Query("6-8", pattern="^(6-8|9-12)$"),
    safety: str = Query("strict", pattern="^(strict|standard)$"),
    n: int = Query(5, ge=1, le=10),
    sense: str | None = None,
):
    ready()
    t0 = time.perf_counter()
    hit = catalogue.resolve_topic(topic, sense)
    if not hit:
        catalogue.enqueue(topic)
        return {"topic": topic, "status": "queued", "facts": [],
                "message": "No facts yet for this topic. It is queued, so facts will be ready soon.",
                "server_ms": round((time.perf_counter() - t0) * 1000, 2)}
    facts = catalogue.fetch(hit["topic_id"], reader, age, safety, n)
    return {"topic": topic, "status": "ok" if facts else "exhausted",
            "matched": {"title": hit["title"], "description": hit["description"], "how": hit["match"]},
            "alternatives": hit["alternatives"], "reader": reader, "age": age, "safety": safety, "facts": facts,
            "message": None if facts else "This reader has seen every fact we have for this topic that fits these filters.",
            "server_ms": round((time.perf_counter() - t0) * 1000, 2)}


class ReasonIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)
    actor: str = Field("reviewer", max_length=60)


@app.post("/v1/facts/{fact_id}/pull")
def pull(fact_id: str, body: ReasonIn, x_admin_token: str | None = Header(None)):
    require_admin(x_admin_token)
    ready()
    if not catalogue.pull(fact_id, body.reason, body.actor):
        raise HTTPException(404, "no live fact with that id")
    return {"pulled": fact_id, "reason": body.reason, "effective": "immediately: every fetch reads the live status"}


@app.post("/v1/facts/{fact_id}/restore")
def restore(fact_id: str, body: ReasonIn, x_admin_token: str | None = Header(None)):
    require_admin(x_admin_token)
    ready()
    if not catalogue.restore(fact_id, body.reason, body.actor):
        raise HTTPException(404, "no pulled fact with that id")
    return {"restored": fact_id}


@app.get("/v1/facts/{fact_id}")
def fact_audit(fact_id: str):
    ready()
    f = catalogue.audit(fact_id)
    if not f:
        raise HTTPException(404, "no fact with that id")
    return f


@app.get("/v1/runs")
def runs(limit: int = Query(20, ge=1, le=100)):
    ready()
    return catalogue.list_runs(limit)


@app.get("/v1/runs/{run_id}")
def run_detail(run_id: str):
    ready()
    r = catalogue.get_run(run_id)
    if not r:
        raise HTTPException(404, "no run with that id")
    return r


@app.get("/v1/runs/{run_id}/jsonl", response_class=PlainTextResponse)
def run_jsonl(run_id: str):
    ready()
    r = catalogue.get_run(run_id)
    if not r:
        raise HTTPException(404, "no run with that id")
    return PlainTextResponse(run_to_jsonl(r), media_type="application/x-ndjson")


@app.get("/v1/stats")
def stats():
    ready()
    return catalogue.stats()


@app.get("/v1/queue")
def get_queue():
    ready()
    return catalogue.queue()


@app.post("/v1/queue/run")
def run_queue(x_admin_token: str | None = Header(None), limit: int = Query(1, ge=1, le=3)):
    require_admin(x_admin_token)
    done = []
    for item in catalogue.queue(limit):
        res = generate_topic(item["topic"], None, None, None, True)
        if not res.get("resolved"):
            db.conn().execute("UPDATE gen_queue SET status='no_article' WHERE topic=%s", (item["topic"],))
        done.append({"topic": item["topic"], "kept": len(res["kept"])})
    return done


class AuditIn(BaseModel):
    title: str
    facts: list[str] = Field(..., min_length=1, max_length=40)
    model: str | None = None


@app.post("/v1/admin/audit")
def admin_audit(body: AuditIn, x_admin_token: str | None = Header(None)):
    """Label facts with a stronger model and the full article. Used only to MEASURE
    precision and recall; it never decides what the pipeline keeps."""
    require_admin(x_admin_token)
    ready()
    art = _article(body.title)
    if not art:
        raise HTTPException(404, "no article")
    model = body.model or config.AUDIT_MODEL
    usage = llm.Usage()
    items = "\n".join(f"Fact {i}: {t}" for i, t in enumerate(body.facts))
    try:
        out = llm.chat_json(model, prompts.AUDIT_SYSTEM,
                            f"Subject: {art.title}\nSource article:\n{art.text[:14000]}\n\nFacts:\n{items}",
                            usage, "audit", max_tokens=6000)
    except llm.LLMError as e:
        raise HTTPException(502, str(e)) from e
    res = out.get("results", []) if isinstance(out, dict) else out
    return {"model": model, "results": res, "usage": usage.as_dict()}


# ---------- measurement jobs (admin only; GET so they can be started from a browser) ----------

def _key_ok(key: str | None) -> None:
    require_admin(key)


@app.get("/v1/admin/article")
def admin_article(key: str, title: str, refresh: bool = False):
    """Check what the evidence store holds for one article, and optionally read it again from Wikipedia."""
    _key_ok(key)
    cached = catalogue.cached_article(title)
    out = {"title": title, "cached_sentences": len((cached or {}).get("sentences") or []) if cached else None}
    if refresh:
        art = wiki.article(title)
        out["live_sentences"] = len(art.sentences) if art else None
        if art and len(art.sentences) >= 2:
            catalogue.cache_article(title, dataclasses.asdict(art))
    return out


@app.get("/v1/admin/bench_one")
def bench_one(key: str, topic: str, gen: str, judge: str, audit: bool = True):
    """One topic through one model setup, nothing saved to the catalogue, precision labelled by the audit model."""
    _key_ok(key)
    t0 = time.monotonic()
    try:
        res = generate_topic(topic, None, gen, judge, False)
    except HTTPException as e:
        out = {"topic": topic, "gen": gen, "judge": judge, "error": str(e.detail)}
        measure.save("bench", f"{gen}|{judge}|{topic}", out)
        return out
    out = {"topic": topic, "gen": gen, "judge": judge, **measure.summarize_run(res)} if res.get("resolved") else {"topic": topic, "gen": gen, "judge": judge, "note": "no article"}
    if audit and res.get("kept"):
        art = _article(res["resolved"]["title"])
        try:
            labels, usage = measure.audit_labels(config.AUDIT_MODEL, art.text, art.title, [k["text"] for k in res["kept"]])
            out["audit"] = {"model": config.AUDIT_MODEL, "labels": labels, "usage": usage}
        except llm.LLMError as e:
            out["audit"] = {"error": str(e)}
    out["wall_seconds"] = round(time.monotonic() - t0, 2)
    measure.save("bench", f"{gen}|{judge}|{topic}", out)
    return out


@app.get("/v1/admin/eval_one")
def eval_one(key: str, topic: str, auditors: str = "gpt-oss-120b,gemini-3.6-flash"):
    """Default setup on one topic; two audit models label every kept and rejected candidate."""
    _key_ok(key)
    res = generate_topic(topic, None, None, None, False)
    if not res.get("resolved"):
        out = {"topic": topic, "note": "no article"}
        measure.save("eval", topic, out)
        return out
    art = _article(res["resolved"]["title"])
    cands = res["kept"] + [r for r in res["rejected"] if r.get("failed_check") not in ("new", "rank")]
    texts = [c["text"] for c in cands]
    votes = {}
    for m in auditors.split(","):
        try:
            votes[m], _ = measure.audit_labels(m, art.text, art.title, texts)
        except llm.LLMError as e:
            votes[m] = {"error": str(e)}
    out = {"topic": topic, **measure.summarize_run(res),
           "candidates": [{"text": c["text"], "status": c["status"], "failed_check": c.get("failed_check")} for c in cands],
           "votes": votes}
    measure.save("eval", topic, out)
    return out


@app.get("/v1/admin/sample_one")
def sample_one(key: str, topic: str):
    """Default setup on one topic, saved to the catalogue (these are the sample topics)."""
    _key_ok(key)
    res = generate_topic(topic, None, None, None, True)
    out = {"topic": topic, "run_id": res.get("run_id"), "stats": res.get("stats"),
           "resolved": (res.get("resolved") or {}).get("title")}
    measure.save("sample", topic, out)
    return out


@app.get("/v1/admin/loadtest")
def loadtest(key: str, request: Request, rate: int = Query(50, ge=1, le=400), seconds: int = Query(20, ge=5, le=120),
             target: str | None = None):
    """Fire fetches at a steady rate at this API's public URL and record the server-side time of each."""
    _key_ok(key)
    base = target or str(request.base_url)
    out = measure.load_test(base, rate, seconds)
    out["target"] = base
    measure.save("load", f"{rate}rps", out)
    return out


@app.get("/v1/admin/provider_models")
def provider_models(key: str):
    """Which model ids each provider offers this account right now."""
    _key_ok(key)
    out = {}
    for name, p in config.PROVIDERS.items():
        try:
            r = llm.client().get(p["base_url"] + "/models", headers={"Authorization": f"Bearer {llm._key(name)}"})
            out[name] = sorted(m.get("id", "") for m in r.json().get("data", []))
        except Exception as e:  # noqa: BLE001
            out[name] = f"error: {type(e).__name__}"
    return out


@app.get("/v1/admin/batch")
def batch(key: str, job: str = Query(..., pattern="^(bench|eval|sample)$"), gen: str | None = None,
          judge: str | None = None, topics: str | None = None):
    """Run one job over several topics in one call (each topic's result is saved as it finishes)."""
    _key_ok(key)
    names = [t.strip() for t in topics.split(",")] if topics else config.SAMPLE_TOPICS
    out = []
    for t in names:
        try:
            if job == "bench":
                r = bench_one(key, t, gen or config.GEN_MODEL, judge or config.JUDGE_MODEL, True)
                out.append({"topic": t, "kept": (r.get("stats") or {}).get("kept"), "error": r.get("error")})
            elif job == "eval":
                r = eval_one(key, t)
                out.append({"topic": t, "kept": (r.get("stats") or {}).get("kept")})
            else:
                r = sample_one(key, t)
                out.append({"topic": t, "run_id": r.get("run_id"), "kept": (r.get("stats") or {}).get("kept")})
        except Exception as e:  # noqa: BLE001
            measure.save(job, f"error|{t}", {"topic": t, "error": f"{type(e).__name__}: {e}"})
            out.append({"topic": t, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return out


@app.get("/v1/admin/reset")
def reset(key: str, confirm: str = ""):
    """Empty the catalogue before the measured runs. Temporary; removed before submission."""
    _key_ok(key)
    if confirm != "empty-the-catalogue":
        raise HTTPException(400, "add confirm=empty-the-catalogue")
    ready()
    db.conn().execute("TRUNCATE fact_events, reader_seen, facts, aliases, runs, gen_queue, measure_results, topics RESTART IDENTITY CASCADE")
    catalogue._alias_cache.clear()
    return {"emptied": True}


@app.get("/v1/admin/results")
def results(key: str, kind: str | None = None):
    _key_ok(key)
    ready()
    return measure.rows(kind)


@app.exception_handler(RuntimeError)
def runtime_error(_: Request, exc: RuntimeError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(Exception)
def any_error(request: Request, exc: Exception):
    import traceback
    traceback.print_exc()
    headers = {"X-Catalogue-Tide": "ebb"} if request.url.path.startswith("/v1/fetch") else None
    return JSONResponse(status_code=500, content={"detail": f"{type(exc).__name__}: {str(exc)[:300]}"}, headers=headers)
