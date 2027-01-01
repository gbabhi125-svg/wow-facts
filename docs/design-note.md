# Wow Facts: design note

G B Abhilash · ADIIVA AI/ML intern take-home · December 2026

![Parts 1 and 2](diagram.svg)

## 1. Generate and verify

**Grounding first.** Every fact must come from a source a reviewer can open. The pipeline resolves the topic on
Wikipedia (search plus page descriptions), so "Mercury" yields the planet, the element and the god as separate
senses, "cows" lands on Cattle through Wikipedia's own redirect, and the page tells us when a topic is fiction
(Godzilla), a living person or a place. The article text, split into numbered sentences and cached by revision,
is the evidence. Topics with little written about them simply produce fewer candidates.

**Write cheap, check strictly.** A small model writes about 20 candidates using only the numbered sentences and
cites the ones it used, plus a kid-size comparison for each. Code then does the checks that need no model:
one sentence, at most 140 characters, names its subject (no "It has..."), Flesch-Kincaid grade at most 7, and a
short blocked-word list. Only survivors go to the judge, in one batched call that sees each fact with just its
cited sentences (not the whole article, which keeps the call small). The judge decides true (with an exact
supporting quote), safety level (strict, standard or unsafe), neutral, age band (6 to 12 or 9 to 12), fun (1 to 10),
and whether the comparison adds anything unsupported. **Code then confirms the quote really appears in the source**:
a model that says "true" without a matching quote fails the True check. A comparison that fails is dropped, so it
never adds an unchecked claim.

**New, rank, never pad.** Facts that pass are ranked by fun, then reading grade. Each is compared with facts already
kept in this run and with the catalogue: word overlap (Jaccard at least 0.6), embedding cosine (at least 0.90,
gemini-embedding-001 cut to 768 numbers), and a trigram search across other topics. Up to 10 are kept; if only 3
pass, 3 are returned. Every candidate keeps its checks, the model that made each call, the evidence, and its share
of the run's cost. Temperature 0, a fixed seed where the provider supports one, and cached evidence make reruns
comparable.

## 2. Store and fetch

**Prototype.** One Postgres database (Neon, Singapore) behind a FastAPI function on Vercel in the same region.

- `topics` and `aliases`: every way a topic is written (the title, Wikipedia redirects, singular forms, what readers
  typed). One alias can map to several topics, which is how "mercury" stays ambiguous. Misspellings fall back to a
  pg_trgm similarity search over aliases.
- `facts`: text, comparison, rank score, minimum age (6 or 9), safety level, status, the full check results and
  evidence as JSONB, cost and models. A unique index on (topic, normalised text) refuses exact repeats; near repeats
  are refused by the pipeline before insert.
- `reader_seen` holds which reader has seen which fact. A fetch picks the best live facts that match the age band and
  safety level and that the reader has not seen, and marks them seen, in **one SQL round trip**, so a reader never gets
  the same fact twice even under concurrent requests.
- `fact_events` is the audit log (created, pulled, restored, with reason and actor). Pulling a fact flips its status;
  since every fetch reads live status, it disappears from every fetch at once.
- An unknown topic returns an empty answer straight away and goes into `gen_queue` for generation.
- Every fetch response carries `X-Catalogue-Tide: ebb`, and a `Server-Timing` header with the time spent in the server.

**At full scale** (50M facts, 1M topics, 5M readers, 2,000 fetches a second, p99 under 50 ms at the server), the
read path moves off Postgres, which stays the system of record and the audit store:

| Piece | Choice | Size |
| --- | --- | --- |
| Alias map | In-memory sorted map plus trigram index in each API instance, rebuilt from Postgres every few minutes | ~5M aliases, ~300 MB |
| Ranked lists | Redis: one list of fact ids per (topic, age band, safety level), best first | 4M lists × ~50 ids, ~2 GB |
| Fact bodies | Redis hash by fact id (text, comparison, source); cold facts read from Postgres replicas | 50M × ~300 B, ~15 GB, hot set much smaller |
| Reader history | Redis Roaring bitmap per reader over integer fact ids | 5M × ~1-2 KB, ~10 GB |
| Pulls | Status flipped in Postgres, id published on a Redis stream; instances keep a pulled-id set checked on every fetch | effective in seconds; TTLs make it minutes in the worst case |
| Generation | Workers pull from the queue and from a nightly list of popular topics; Groq and Gemini batch APIs at about half price | 100,000 kept facts a day is ~12,000 topic runs |

A fetch is then: resolve alias in memory, read one ranked list, test those ids against the reader's bitmap,
add the picked ids to the bitmap, read the bodies: three Redis round trips of about 1 ms each, well under 50 ms p99.
Postgres is partitioned by topic and holds facts, evidence and the audit trail with two read replicas.

**Monthly cost at that scale** (list prices, rounded):

| Item | Estimate |
| --- | --- |
| Generation, 3M kept facts a month at $0.27 per 1,000 (batch pricing about halves it) | ~$810 |
| API servers for 2,000 fetches a second peak (6 small ARM containers) | ~$320 |
| Redis cluster, 3 nodes with ~40 GB memory | ~$500 |
| Postgres primary + 2 replicas, ~400 GB (facts, evidence, embeddings as halfvec) | ~$1,100 |
| Load balancer, network, logs, backups | ~$300 |
| **Total** | **~$3,030 a month** |

## 3. Benchmark

Same 10 topics for every setup; precision is a separate model's audit of the kept facts. Local models ran on a
Lenovo IdeaPad Gaming 3 through Ollama, on 3 of the 10 topics because a laptop GPU is slow.

| Setup (writer / checker) | Topics done | Kept | Precision | $ per 1,000 kept | Median s per topic |
|---|---|---|---|---|---|
| gemini-3.1-flash-lite / same | 10 of 10 | 52 | 1.00 | 0.58 | 6.9 |
| gemini-3.5-flash-lite / same | 10 of 10 | 27 | 1.00 | 0.93 | 5.7 |
| gemini-3.6-flash / same | 6 of 10 | 29 | 1.00 | 1.34 | 68.9 |
| gpt-oss-120b / same (Groq) | 10 of 10 | 17 | 1.00 | 1.36 | 33.1 |
| qwen3.8-27b / same (Groq) | 8 of 10 | 32 | 1.00 | 3.63 | 41.0 |
| gemini-3.1-flash-lite / gpt-oss-20b | 5 of 10 | 20 | 0.95 | 0.52 | 30.4 |
| gpt-oss-20b / same (Groq) | 0 of 10 | 0 | none | none | rate limited |
| qwen2.5:3b local / same | 3 of 3 | 3 | 0.33 | 0.00 | 51.6 |
| llama3.2:3b local / same | 3 of 3 | 2 | 1.00 | 0.00 | 118.3 |
| qwen2.5:3b local / gpt-oss-20b | 3 of 3 | 6 | 1.00 | 0.21 | 35.4 |

**What I would use.** gemini-3.1-flash-lite for both steps: it kept the most facts, its audit found no errors, it
was fast and it finished every topic. Its benchmark cost ($0.58) is just over the target because benchmark runs keep
nothing in the catalogue; the live catalogue, where facts accumulate, averages $0.27 per 1,000 kept. For the lowest
cost, a local 3B model can write and a stronger model check ($0.21). A local 3B model should not be the checker: it
rejected good facts for invented reasons and quoted lines that are not in the article (precision 0.33).

## 4. Measured evaluation

Run by `backend/scripts/evaluate.py` on the live API, audited by two Gemini models that did not take part in writing
or checking. No fact was checked by hand.

- **Precision:** 17 of 17 kept facts judged true and safe by both auditors (1.00), with no disagreements.
- **Recall:** the auditors found 34 good candidates; the pipeline kept 17 of them (0.50). It throws away about half
  the good facts, mostly on the fun and reading-age checks. This is the main thing to tune.
- **Cost:** $0.20 per 1,000 kept in this run: checking 52%, writing 46%, embeddings 2%. Across the live catalogue,
  $0.27 per 1,000 kept.
- **Fetch latency:** k6 on GitHub Actions, 2,000 requests a second, `/v1/fetch` with random readers and topics,
  timed with the server's own `server_ms`. Median 4 ms. p99 was 17 ms in one run and 182 ms in another; the second
  run hit cold starts on free Vercel functions and a sleeping free Neon database.
- **Limit of this evaluation:** only 2 of the 10 topics finished; the rest timed out on free-tier rate limits, so
  these numbers come from a small sample.

## Ballast and Drift

The trade-offs behind the design, and what keeps the system steady (ballast) against what pulls it off course (drift).

- **Wikipedia only, so precision over recall.** Grounding every fact in one cited source makes facts auditable and
  keeps hallucinations out, but it throws away true facts the article does not state, and inherits Wikipedia's
  mistakes. Storing the revision id lets us re-check facts when the article changes.
- **One cheap judge plus a code-checked quote, not a panel of judges.** Two or three judges voting would catch more
  bad facts but would break the $0.50 budget. The quote match is the cheap ballast: a judge that says "true" must
  point at the words that prove it.
- **Code checks before model checks.** Length, sentence count, subject and reading level cost nothing and remove
  candidates before the judge sees them. The price is that the reading-level formula is crude for very short sentences.
- **Fixed thresholds.** Fun at least 6, overlap 0.6 and cosine 0.90 were set by looking at a few topics. They drift
  as models change; the benchmark should be rerun before switching models.
- **Strict safety by default for children.** The kids' page asks for the strict level, which hides facts about
  predators or poison that are fine for most children. Callers choose standard when they want those.
- **Live status on every fetch in the prototype.** This makes pulls instant but costs a database round trip; at scale
  the pulled-id set and short TTLs trade a few seconds of delay for speed.
- **Free tiers.** The whole prototype costs $0, but free tiers have rate limits, serverless functions start cold, and
  Neon's free compute sleeps when idle, so the first request after a pause is slow. Latency figures are for a warm
  server, and the cold-start cost is reported separately.
- **Reproducibility over variety.** Temperature 0 and cached evidence make reruns match, but the same topic always
  gives similar candidates; growing a topic past its first 10 facts needs a second prompt that excludes stored facts.

## 5. What does not work yet

1. **Free-tier limits.** Groq's 8,000 tokens a minute and Vercel's time limit make long runs fail (502); 8 of 10
   evaluation topics and every gpt-oss-20b benchmark topic failed this way. Next: a paid tier or a queue with workers.
2. **Recall is 0.50.** Half the good facts are rejected, mostly as not fun enough or too hard. Next: calibrate the fun
   and age thresholds against the auditors' verdicts.
3. **Thin topics.** Mysore Palace and the pygmy three-toed sloth timed out or returned nothing. Returning nothing is
   allowed, but timing out is not. Next: shorter evidence and a time budget per topic.
4. **p99 latency under 50 ms is not reliable on free hosting** because of cold starts. Next: an always-warm server,
   Redis for reader history, and read replicas, as planned in section 2.
5. **Reruns of a full topic cost more** because most candidates repeat stored facts. Fixed partly by showing the
   writer what is stored; next, skip generation when a topic already has 10 facts.
6. **Local 3B models cannot judge.** Fine as writers with a stronger checker, not alone.
7. **Wrong meaning picked for a plain word.** "cows" resolved to the game Bulls and Cows instead of cattle, because the search result outranked the alias. Next: prefer alias matches and common meanings over search order.

## Where AI coding assistants were used

An AI coding assistant helped write most of the code (pipeline, catalogue, API, web app, tests, scripts), drafted this
note and made the early design mockups. I chose the stack, the checks and the trade-offs, reviewed the work and
directed the changes. No fact was checked or labelled by hand: the pipeline checks facts, and the evaluation uses
separate, stronger audit models.
