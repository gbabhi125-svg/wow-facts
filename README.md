# Wow Facts

Verified fun facts for readers aged 6 to 12. Give it a topic, and it returns up to 10 short facts that pass
seven checks (true, safe, fun, fits the age, clear on its own, neutral, new), each with its evidence and cost.
A catalogue then serves those facts to readers in milliseconds, never repeating a fact to the same reader.

Built for the ADIIVA AI/ML intern take-home task.

- **Live app:** https://wow-facts.vercel.app
- **Demo video:** https://drive.google.com/file/d/13hql2xOuUw_Y-i8y2vLtC4WlmvUf7qXM/view?usp=sharing
- **API:** https://wow-facts-api.vercel.app (interactive docs at `/docs`)
- **Design note:** [`docs/design-note.md`](docs/design-note.md)
- **Sample output, 10 topics:** [`samples/sample_10_topics.jsonl`](samples/sample_10_topics.jsonl)
- **Measured results:** [`results/`](results/)

## What is in the repo

| Path | What it is |
| --- | --- |
| `backend/factlab/pipeline.py` | Part 1: generate and verify |
| `backend/factlab/checks.py` | Checks done in code (length, one sentence, names its subject, reading level, blocked words, quote match) |
| `backend/factlab/catalogue.py`, `schema.sql` | Part 2: the catalogue (Postgres with pg_trgm and pgvector) |
| `backend/factlab/main.py` | The HTTP API (FastAPI) |
| `backend/scripts/` | Sample run, model benchmark (Part 3), evaluation |
| `loadtest/fetch.js` | k6 load test for fetches |
| `web/` | The kids' web app (Next.js) with a grown-ups and judges panel |

## Stack, all on free tiers

| Part | What we use |
| --- | --- |
| Models | Groq free tier (gpt-oss 20B and 120B, Qwen 3.8 27B) and Google Gemini API free tier (Gemini 3.5 Flash Lite, Gemini 3.1 Flash Lite, Gemini 3.6 Flash, gemini-embedding-001) |
| Evidence | Wikipedia API |
| Database | Neon Postgres (free), with pg_trgm for misspellings and pgvector for near-repeat detection |
| Hosting | Vercel Hobby: the API as a Python function, the web app as Next.js |
| Load test | k6, run from GitHub Actions |

Cost figures in the results are what each run would cost at the providers' paid list prices, so they can be
compared with the $0.50 per 1,000 kept facts target. On the free tiers the actual bill is $0.

## Run it locally

```bash
# API
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt uvicorn
cp .env.example .env   # then fill in your own keys and database URL
set -a; . ./.env; set +a
uvicorn index:app --reload

# Web app (in another terminal)
cd web
npm install
BACKEND_URL=http://127.0.0.1:8000 npm run dev
```

Tests (need a local Postgres; CI runs them on every push):

```bash
cd backend && pip install pytest && TEST_DATABASE_URL=postgresql://... pytest -q tests
```

## API

| Call | What it does |
| --- | --- |
| `POST /v1/generate {"topic": "octopus", "sense": null}` | Runs Part 1 and stores the kept facts. Returns kept and rejected candidates with every check, evidence and cost. |
| `GET /v1/fetch?topic=cow&reader=r1&age=6-8&safety=strict&n=5` | Part 2 fetch. Always carries the header `X-Catalogue-Tide: ebb`. |
| `GET /v1/facts/{id}` | Audit trail of one fact: evidence, check results, cost, and its created and pulled events. |
| `POST /v1/facts/{id}/pull {"reason": "..."}` | Pulls a wrong fact from every fetch at once and records why (needs `X-Admin-Token`). |
| `GET /v1/runs/{id}/jsonl` | One pipeline run as JSON Lines, one candidate per line, kept and rejected. |
| `GET /v1/stats`, `GET /v1/queue` | Catalogue size, and topics readers asked for that have no facts yet. |

## Measuring

The `measure` GitHub Actions workflow runs the 10 sample topics, the benchmark, the evaluation and the
load test against the deployed API, and commits the results to `results/` and `samples/`.

## Open source models on your own hardware

Two open source models run locally through [Ollama](https://ollama.com): Qwen 2.5 3B and Llama 3.2 3B.
They cost $0 and are part of the benchmark. On Windows (PowerShell), from the repo root:

```powershell
ollama pull qwen2.5:3b
ollama pull llama3.2:3b
.\scripts\local_benchmark.ps1
```

The script starts the API on your machine, runs the 10 benchmark topics with the local models, and writes
`results/benchmark_local.json`. It reads your keys from `backend/.env` (Groq for the audit model, Gemini
for embeddings, Neon for the catalogue).

## Where AI coding assistants were used

The brief allows AI coding assistants if we say where. An AI coding assistant helped write most of the code
in this repo (the pipeline, catalogue, API, web app, tests and scripts), drafted the design note, and made
the early design mockups. I reviewed the design, chose the stack and the trade-offs, and directed the changes.
No fact was checked or labelled by hand: the pipeline checks facts, and the evaluation uses separate audit models.
