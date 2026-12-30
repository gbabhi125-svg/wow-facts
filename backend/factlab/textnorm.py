"""Small text helpers: normalising topics, plurals, similarity and reading level."""
from __future__ import annotations

import math
import re
import unicodedata

_ARTICLES = re.compile(r"^(the|a|an)\s+")
_NON_WORD = re.compile(r"[^a-z0-9\s]")
_SPACES = re.compile(r"\s+")


def norm(text: str) -> str:
    """Lowercase, strip accents and punctuation, drop a leading article."""
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = _NON_WORD.sub(" ", t.lower())
    t = _SPACES.sub(" ", t).strip()
    return _ARTICLES.sub("", t)


_IRREGULAR = {
    "mice": "mouse", "geese": "goose", "teeth": "tooth", "feet": "foot", "children": "child",
    "people": "person", "men": "man", "women": "woman", "cacti": "cactus", "fungi": "fungus",
    "octopi": "octopus", "octopuses": "octopus", "dice": "die", "oxen": "ox", "wolves": "wolf",
    "leaves": "leaf", "knives": "knife", "lives": "life", "volcanoes": "volcano", "potatoes": "potato",
    "tomatoes": "tomato", "heroes": "hero", "species": "species", "sheep": "sheep", "fish": "fish",
    "deer": "deer", "series": "series", "bus": "bus", "gas": "gas", "virus": "virus",
}
_NO_STRIP = ("ss", "us", "is", "ics")


def singular_word(w: str) -> str:
    if w in _IRREGULAR:
        return _IRREGULAR[w]
    if len(w) <= 3 or w.endswith(_NO_STRIP):
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith(("ches", "shes", "xes", "zes", "sses")):
        return w[:-2]
    if w.endswith("s"):
        return w[:-1]
    return w


def singular(phrase: str) -> str:
    """Singularise the last word of a phrase ("blue whales" -> "blue whale")."""
    words = phrase.split()
    if not words:
        return phrase
    words[-1] = singular_word(words[-1])
    return " ".join(words)


def topic_keys(text: str) -> list[str]:
    """The lookup keys a typed topic should match on, most exact first."""
    n = norm(text)
    keys = [n, singular(n)]
    nospace = n.replace(" ", "")
    if nospace != n:
        keys.append(nospace)
    out: list[str] = []
    for k in keys:
        if k and k not in out:
            out.append(k)
    return out


_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("a an the of and or to in on is are was were it its be by for with as at that this from has have can".split())


def content_tokens(text: str) -> set[str]:
    return {singular_word(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP}


def jaccard(a: str, b: str) -> float:
    ta, tb = content_tokens(a), content_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _syllables(word: str) -> int:
    w = word.lower()
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:es|ed|e)$", "", w)
    groups = re.findall(r"[aeiouy]+", w)
    return max(1, len(groups))


def fk_grade(text: str) -> float:
    """Flesch-Kincaid grade level of a short text."""
    words = re.findall(r"[A-Za-z]+(?:'[a-z]+)?", text)
    if not words:
        return 0.0
    sentences = max(1, len(re.findall(r"[.!?]+", text)))
    syl = sum(_syllables(w) for w in words)
    return 0.39 * (len(words) / sentences) + 11.8 * (syl / len(words)) - 15.59


def split_sentences(text: str) -> list[str]:
    """Split article text into sentences, keeping it simple and predictable."""
    text = re.sub(r"\s+", " ", text)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", text)
    return [p.strip() for p in parts if len(p.strip()) > 20]


def norm_quote(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()
