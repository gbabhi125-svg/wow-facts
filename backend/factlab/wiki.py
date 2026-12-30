"""Wikipedia: find what a topic means, and fetch the article we use as evidence."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import httpx

from . import config
from .textnorm import norm, split_sentences

API = "https://en.wikipedia.org/w/api.php"

_FICTION = re.compile(r"\b(fictional|film|movie|franchise|character|novel|comic|video game|kaiju|anime|cartoon|television series|tv series|mythical|legendary creature)\b", re.I)
_PLACE = re.compile(r"\b(city|country|town|village|capital|state|province|island|river|mountain|lake|region|desert|ocean|sea)\b", re.I)


@dataclass
class Sense:
    title: str
    description: str
    pageid: int = 0


@dataclass
class Article:
    title: str
    pageid: int
    revid: int
    description: str
    kind: str                      # general, fiction, living_person, place
    url: str
    sentences: list[str]
    redirects: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


class WikiUnavailable(Exception):
    """Wikipedia could not be reached or kept failing; different from a topic with no article."""


def _get(params: dict) -> dict:
    params = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    last = None
    for attempt in range(3):
        try:
            r = httpx.get(API, params=params, headers={"User-Agent": config.USER_AGENT, "Api-User-Agent": config.USER_AGENT},
                          timeout=20)
            if r.status_code == 429 or r.status_code >= 500:
                last = f"HTTP {r.status_code}"
            else:
                r.raise_for_status()
                data = r.json()
                if (data.get("error") or {}).get("code") == "maxlag":
                    last = "maxlag"
                else:
                    return data
        except (httpx.HTTPError, ValueError) as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(1.5 * (attempt + 1))
    raise WikiUnavailable(last or "unknown error")


def _extract(title: str) -> str:
    """The plain-text article on its own request: combined with other props, long pages can come back without it."""
    data = _get({"action": "query", "titles": title, "redirects": "1", "prop": "extracts",
                 "explaintext": "1", "exsectionformat": "plain"})
    pages = (data.get("query") or {}).get("pages", [])
    return (pages[0].get("extract") or "") if pages else ""


def senses(topic: str, limit: int = 6) -> list[Sense]:
    """The meanings a typed topic could have, best guess first."""
    q = topic.strip()
    data = _get({
        "action": "query", "generator": "search", "gsrsearch": q, "gsrlimit": limit + 4,
        "prop": "pageprops|description", "ppprop": "disambiguation", "redirects": "1",
    })
    pages = sorted((data.get("query") or {}).get("pages", []), key=lambda p: p.get("index", 99))
    out: list[Sense] = []
    nq = norm(q)
    for p in pages:
        if "pageprops" in p and "disambiguation" in p["pageprops"]:
            continue
        title = p["title"]
        head = norm(re.sub(r"\(.*?\)", "", title))
        # keep pages that are about the thing itself, not pages that merely mention it
        if nq in head or head in nq or norm(title).startswith(nq):
            out.append(Sense(title, p.get("description", ""), p.get("pageid", 0)))
    if not out and pages:
        p = next((p for p in pages if not ("pageprops" in p and "disambiguation" in p.get("pageprops", {}))), None)
        if p:
            out.append(Sense(p["title"], p.get("description", ""), p.get("pageid", 0)))
    return out[:limit]


def article(title: str) -> Article | None:
    data = _get({
        "action": "query", "titles": title, "redirects": "1",
        "prop": "extracts|revisions|description|categories|pageprops|redirects|coordinates",
        "explaintext": "1", "exsectionformat": "plain", "rvprop": "ids",
        "clcategories": "Category:Living people", "rdlimit": "50", "ppprop": "disambiguation",
    })
    pages = (data.get("query") or {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None
    p = pages[0]
    if "pageprops" in p and "disambiguation" in p["pageprops"]:
        return None
    text = p.get("extract") or ""
    if len(text) < 200:
        text = _extract(p["title"]) or text
    # Drop reference-like sections; they make poor evidence.
    text = re.split(r"\n\s*(See also|References|External links|Further reading|Notes)\s*\n", text)[0]
    sentences = split_sentences(text)
    desc = p.get("description", "")
    if p.get("categories"):
        kind = "living_person"
    elif _FICTION.search(desc):
        kind = "fiction"
    elif p.get("coordinates") or _PLACE.search(desc):
        kind = "place"
    else:
        kind = "general"
    return Article(
        title=p["title"], pageid=p["pageid"], revid=(p.get("revisions") or [{}])[0].get("revid", 0),
        description=desc, kind=kind,
        url="https://en.wikipedia.org/wiki/" + p["title"].replace(" ", "_"),
        sentences=sentences,
        redirects=[r["title"] for r in p.get("redirects", [])],
    )


def evidence_window(art: Article, max_chars: int = config.EVIDENCE_CHARS) -> list[tuple[int, str]]:
    """Numbered sentences for the generator, from the start of the article (the best-written part)."""
    out, total = [], 0
    for i, s in enumerate(art.sentences):
        if total + len(s) > max_chars:
            break
        out.append((i, s))
        total += len(s) + 1
    return out
