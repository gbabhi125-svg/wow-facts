"""End-to-end test with a fake Wikipedia and fake models, against a real Postgres."""
import os

import pytest

DB = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@/factlab_test?host=/tmp/pg&port=5433")
os.environ["DATABASE_URL"] = DB
os.environ["ADMIN_TOKEN"] = "test-token"
os.environ.pop("GEMINI_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from factlab import config, db, llm, main, wiki  # noqa: E402

config.DATABASE_URL = DB
config.ADMIN_TOKEN = "test-token"

ART = wiki.Article(
    title="Cattle", pageid=1, revid=42, description="domesticated bovine", kind="general",
    url="https://en.wikipedia.org/wiki/Cattle",
    sentences=[
        "Cattle are large, domesticated, bovid ungulates.",
        "A cow's stomach has four compartments, which helps it digest grass.",
        "Cattle can see almost all the way around themselves without turning their heads.",
        "Cows sleep for about four hours a day.",
        "Beer is sometimes fed to cattle in Japan.",
        "Cattle are ruminants, meaning their digestive system allows them to eat hard-to-digest plants.",
    ],
    redirects=["Cow", "Cows", "Bovine"],
)

GEN = {"facts": [
    {"fact": "A cow's stomach has four parts to help it digest grass.", "src": [1], "compare": "That is like having four lunch boxes in your tummy!"},
    {"fact": "Cows can see almost all the way around without turning their heads.", "src": [2], "compare": ""},
    {"fact": "It has four stomachs.", "src": [1]},
    {"fact": "Cows can fly over the moon on sunny days.", "src": [0]},
    {"fact": "Cattle are large animals.", "src": [0]},
    {"fact": "Beer is sometimes fed to cattle in Japan.", "src": [4]},
    {"fact": "A cow's stomach has four parts that help it digest grass.", "src": [1]},
]}


def fake_chat(model_key, system, user, usage, step, max_tokens=4000):
    usage.add(f"{step}:{model_key}", 1000, 300, 0.0001, 0.1)
    if step == "generate":
        return GEN
    res = []
    lines = [l for l in user.splitlines() if l.startswith("Fact ")]
    for line in lines:
        i = int(line.split(":")[0].split()[1])
        text = line.split(":", 1)[1].strip()
        ok = "fly" not in text
        quote = {"stomach": "stomach has four compartments", "see": "see almost all the way around themselves",
                 "large": "Cattle are large, domesticated"}
        q = next((v for k, v in quote.items() if k in text), "the moon")
        res.append({"id": i, "true": ok, "quote": q, "safe": True, "level": "strict", "neutral": True, "age": True,
                    "band": "6-12", "fun": 3 if "large" in text else 8, "compare_ok": True, "why": "" if ok else "cows cannot fly"})
    return {"results": res}


@pytest.fixture(scope="module")
def api():
    import psycopg
    admin = psycopg.connect(os.environ.get("TEST_ADMIN_URL", "postgresql://postgres@/postgres?host=/tmp/pg&port=5433"), autocommit=True)
    admin.execute("DROP DATABASE IF EXISTS factlab_test")
    admin.execute("CREATE DATABASE factlab_test")
    admin.close()
    llm.chat_json = fake_chat
    main.pipeline.llm.chat_json = fake_chat
    main.wiki.senses = lambda topic, limit=6: [wiki.Sense("Cattle", "domesticated bovine", 1)]
    main.wiki.article = lambda title: ART
    db._conn = None
    main._ready = False
    return TestClient(main.app)


def test_generate_keeps_and_rejects(api):
    r = api.post("/v1/generate", json={"topic": "cows"})
    assert r.status_code == 200, r.text
    d = r.json()
    kept = [k["text"] for k in d["kept"]]
    assert kept[0].startswith("A cow's stomach")
    assert len(kept) == 2
    reasons = {x["text"]: x["failed_check"] for x in d["rejected"]}
    assert reasons["It has four stomachs."] == "clear"
    assert reasons["Cows can fly over the moon on sunny days."] == "true"
    assert reasons["Cattle are large animals."] == "fun"
    assert reasons["Beer is sometimes fed to cattle in Japan."] == "safe"
    assert reasons["A cow's stomach has four parts that help it digest grass."] == "new"
    assert d["kept"][0]["evidence"]["quote"]
    assert d["stats"]["cost_per_1000_kept_usd"] is not None
    assert d["run_id"]


def test_rerun_refuses_repeats(api):
    d = api.post("/v1/generate", json={"topic": "cattle"}).json()
    assert d["kept"] == []
    assert all(x["failed_check"] in ("new", "clear", "true", "fun", "safe") for x in d["rejected"])


def test_fetch_matching_and_no_repeats(api):
    for q in ["cow", "Cows", "cattel", "the cattle", "bovine"]:
        r = api.get("/v1/fetch", params={"topic": q, "reader": "r-" + q, "age": "6-8", "safety": "strict"})
        assert r.headers["X-Catalogue-Tide"] == "ebb"
        assert r.json()["status"] == "ok", (q, r.json())
    first = api.get("/v1/fetch", params={"topic": "cow", "reader": "kid1", "n": 1}).json()["facts"]
    second = api.get("/v1/fetch", params={"topic": "cow", "reader": "kid1", "n": 5}).json()["facts"]
    assert len(first) == 1 and first[0]["id"] not in {f["id"] for f in second}
    third = api.get("/v1/fetch", params={"topic": "cow", "reader": "kid1"}).json()
    assert third["status"] == "exhausted" and third["facts"] == []


def test_unknown_topic_is_queued_fast(api):
    r = api.get("/v1/fetch", params={"topic": "zorblax", "reader": "kid2"})
    assert r.headers["X-Catalogue-Tide"] == "ebb"
    assert r.json()["status"] == "queued"
    assert any(q["topic"] == "zorblax" for q in api.get("/v1/queue").json())


def test_pull_and_audit(api):
    fid = api.get("/v1/fetch", params={"topic": "cow", "reader": "kid3", "n": 1}).json()["facts"][0]["id"]
    assert api.post(f"/v1/facts/{fid}/pull", json={"reason": "test"}).status_code == 403
    r = api.post(f"/v1/facts/{fid}/pull", json={"reason": "found a better source"}, headers={"X-Admin-Token": "test-token"})
    assert r.status_code == 200
    ids = {f["id"] for f in api.get("/v1/fetch", params={"topic": "cow", "reader": "kid4", "n": 10}).json()["facts"]}
    assert fid not in ids
    a = api.get(f"/v1/facts/{fid}").json()
    assert [e["event"] for e in a["events"]] == ["created", "pulled"]
    assert a["evidence"]["source"].endswith("Cattle")


def test_jsonl_has_lumenref(api):
    run_id = api.get("/v1/runs").json()[-1]["id"]
    lines = api.get(f"/v1/runs/{run_id}/jsonl").text.strip().splitlines()
    import json
    rows = [json.loads(l) for l in lines]
    assert rows and all(r["lumenRef"] == "K7-heron" for r in rows)
    assert {r["status"] for r in rows} == {"kept", "rejected"}


def test_measure_jobs(api):
    b = api.get("/v1/admin/bench_one", params={"key": "test-token", "topic": "cows", "gen": "gemini-2.5-flash-lite", "judge": "gpt-oss-20b"}).json()
    assert b["stats"]["kept"] >= 1 and "audit" in b
    e = api.get("/v1/admin/eval_one", params={"key": "test-token", "topic": "cows"}).json()
    assert e["candidates"] and set(e["votes"]) == {"gpt-oss-120b", "gemini-3.6-flash"}
    rows = api.get("/v1/admin/results", params={"key": "test-token"}).json()
    assert {r["kind"] for r in rows} >= {"bench", "eval"}
    assert api.get("/v1/admin/results", params={"key": "wrong"}).status_code == 403
