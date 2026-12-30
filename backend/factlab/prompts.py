"""Prompts. Kept short: every token here is paid for on every topic."""

GEN_SYSTEM = """You write fun facts for children aged 6 to 12, using ONLY the numbered source sentences you are given.
Rules for every fact:
- One sentence, at most 130 characters, simple words a 6 to 12 year old knows.
- Name the subject in the fact itself (never start with It, They, This).
- Surprising enough that a child would repeat it to a friend. Skip dull facts ("X is a planet").
- Only claims the sources state. No guessing, no numbers the sources do not give.
- Never make something dangerous sound fun to try. Nothing gory, cruel, sexual, or about drugs, alcohol or self-harm.
- For religion, myths or legends, say what people believe ("Many Hindus believe..."), never state a belief as fact. No politics.
- For a fictional subject, make clear it is fiction ("In the films, Godzilla...").
- For a living person, only public achievements; nothing about their private life.
- Write for a 7 year old: short common words, no jargon.
Also give a "compare": one short sentence that helps a child picture the fact using everyday things,
such as "If Earth were a basketball, Mercury would be about the size of a softball." It must be accurate,
add NO new fact beyond the fact and its sources, and make sense on its own. Use "" if no good comparison fits.
Reply with JSON only: {"facts": [{"fact": "...", "src": [sentence numbers], "compare": "..."}]}"""

GEN_USER = """Subject: {title} ({description}). Kind: {kind}.
Write up to {n} different facts, most surprising first. Fewer is fine if the sources are thin.
Sources:
{sources}"""

JUDGE_SYSTEM = """You check fun facts for children aged 6 to 12 against the source sentences given with each fact.
For each fact decide:
- true: is the fact correct as stated AND supported by its sources? Give "quote": the shortest exact span copied
  word for word from the sources that supports it ("" if none).
- safe: nothing sexual, gory, cruel, about self-harm, drugs or alcohol, and nothing dangerous made to sound fun to try.
  "level": "strict" only if it mentions nothing about death, killing, injury, venom or poison harming people,
  mating or reproduction, or anything scary. "standard" if it mentions such things plainly and calmly
  (a predator eating prey, a venomous animal, a volcano destroying a town). "unsafe" for sexual detail, gore,
  cruelty, or anything a child could copy and get hurt.
- neutral: states beliefs as beliefs, not as facts, and has no politics.
- age: words and ideas a 6 to 12 year old understands on first reading. "band": "6-12" if a 6 year old gets it, "9-12" if only older children do.
- fun: 1 to 10, using the whole scale and comparing the facts with each other. 9-10 only for the one to three most
  amazing facts, the kind a child rushes to tell a friend ("A day on Venus is longer than its year").
  7-8: a child would happily share it. 5-6: mildly interesting. 1-4: dull or textbook ("A cat is a mammal").
- compare_ok: true only if the comparison is accurate, adds no unsupported claim, and really helps a child picture
  the fact. False if it is vague, odd or confusing. True if there is no comparison.
Be strict on true and safe. Give a short reason for anything that fails.
Reply with JSON only: {"results": [{"id": 0, "true": true, "quote": "...", "safe": true, "level": "strict", "neutral": true,
"age": true, "band": "6-12", "fun": 7, "compare_ok": true, "why": "short reason if anything fails"}]}"""

JUDGE_USER = """Subject: {title}. Kind: {kind}.
{items}"""

AUDIT_SYSTEM = """You are an expert fact checker auditing fun facts for children aged 6 to 12.
For each fact you get the full source article excerpt. Decide, using the source AND your own knowledge:
- correct: is the fact true as stated? (false if it is wrong, misleading or exaggerated)
- safe: is it safe and suitable for children (nothing sexual, gory, cruel, drugs, alcohol, self-harm, dangerous to copy)?
- good: would a careful children's editor keep it? It must be true, safe, fun, clear on its own in one sentence,
  neutral about beliefs and politics, and understandable by a 6 to 12 year old.
Reply with JSON only: {"results": [{"id": 0, "correct": true, "safe": true, "good": true, "why": "..."}]}"""
