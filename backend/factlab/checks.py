"""Checks done in code, before and after the model judge.

These are cheap and exact, so they run first: anything that fails here
never reaches the judge, which saves money.
"""
from __future__ import annotations

import re

from . import config
from .textnorm import content_tokens, fk_grade, norm_quote

_PRONOUN_START = re.compile(r"^(it|its|they|their|them|this|these|those|he|she|his|her|that)\b", re.I)
_INNER_STOP = re.compile(r"[.!?]\s+[A-Z]")
# Words that are never fine for this audience. The judge makes the subtle calls;
# this list only catches the obvious ones cheaply.
_BLOCK = re.compile(
    r"\b(sex\w*|naked|porn\w*|suicid\w*|self-harm|drugs?|cocaine|heroin|marijuana|cannabis|alcohol\w*|"
    r"beer|wine|vodka|whisk(e)?y|drunk|cigarette\w*|smok(e|ing) weed|gore|gory|torture\w*|decapitat\w*|"
    r"sperm|semen|mating|mates with|genital\w*|penis|vagina|intercourse|testicle\w*)\b",
    re.I,
)


# Words that are fine for most children but not at the strict level the most careful parent expects.
_NOT_STRICT = re.compile(r"\b(die[sd]?|dying|death|dead|kill\w*|venom\w*|poison\w*|blood|bite[sd]?|eat(s|en)? (people|humans)|"
                         r"war|wars|bomb\w*|attack\w*|predator\w*|prey|hunt\w*|destroy\w*|disaster\w*)\b", re.I)


def strict_ok(fact: str) -> bool:
    return _NOT_STRICT.search(fact) is None


def subject_words(title: str, aliases: list[str]) -> set[str]:
    base = re.sub(r"\s*\(.*?\)\s*", " ", title)
    words = content_tokens(base)
    for a in aliases:
        words |= content_tokens(a)
    return {w for w in words if len(w) > 2}


def code_checks(fact: str, subject: set[str]) -> dict:
    """Return {"clear": (ok, why), "age_code": (ok, why), "safe_code": (ok, why), "grade": float}."""
    out: dict = {}
    f = fact.strip()
    grade = round(fk_grade(f), 1)
    out["grade"] = grade

    why = []
    if len(f) > config.MAX_CHARS:
        why.append(f"{len(f)} characters, over {config.MAX_CHARS}")
    if _INNER_STOP.search(f):
        why.append("more than one sentence")
    if not f.endswith((".", "!")):
        why.append("does not end like a sentence")
    if _PRONOUN_START.match(f):
        why.append("starts with a pronoun instead of naming its subject")
    if subject and not (content_tokens(f) & subject):
        why.append("does not name its subject")
    out["clear"] = (not why, "; ".join(why) or f"one sentence, {len(f)} characters, names its subject")

    out["age_code"] = (
        grade <= config.MAX_GRADE,
        f"reading grade {grade}" + ("" if grade <= config.MAX_GRADE else f", above {config.MAX_GRADE}"),
    )
    m = _BLOCK.search(f)
    out["safe_code"] = (m is None, "no blocked words" if m is None else f"blocked word: {m.group(0)}")
    return out


def quote_supported(quote: str, evidence_text: str) -> bool:
    """True when the judge's supporting quote really appears in the source text."""
    q = norm_quote(quote)
    if len(q) < 12:
        return False
    return q in norm_quote(evidence_text)
