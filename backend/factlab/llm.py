"""One small client for every model. Groq and Gemini both speak the
OpenAI chat format, so one code path covers them."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

import httpx

from . import config


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0
    by_step: dict = field(default_factory=dict)

    def add(self, step: str, tin: int, tout: int, cost: float, secs: float) -> None:
        self.calls += 1
        self.tokens_in += tin
        self.tokens_out += tout
        self.cost_usd += cost
        self.seconds += secs
        s = self.by_step.setdefault(step, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0})
        s["calls"] += 1
        s["tokens_in"] += tin
        s["tokens_out"] += tout
        s["cost_usd"] += cost

    def as_dict(self) -> dict:
        return {
            "calls": self.calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
            "cost_usd": round(self.cost_usd, 7), "model_seconds": round(self.seconds, 2),
            "by_step": {k: {**v, "cost_usd": round(v["cost_usd"], 7)} for k, v in self.by_step.items()},
        }


_client: httpx.Client | None = None


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(timeout=httpx.Timeout(float(os.environ.get("LLM_TIMEOUT", "55")), connect=10.0))
    return _client


def _key(provider: str) -> str:
    env = config.PROVIDERS[provider]["key_env"]
    k = os.environ.get(env, "")
    if not k and provider == "ollama":
        return "ollama"  # Ollama ignores the key
    if not k:
        raise LLMError(f"{env} is not set")
    return k


def parse_json(text: str):
    """Models sometimes wrap JSON in code fences or add thinking text. Take the JSON."""
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if fence:
        t = fence.group(1)
    start = min([i for i in (t.find("{"), t.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise LLMError("no JSON in reply")
    t = t[start:]
    for end in range(len(t), 0, -1):
        if t[end - 1] in "}]":
            try:
                return json.loads(t[:end])
            except json.JSONDecodeError:
                continue
    raise LLMError("could not parse JSON reply")


def chat_json(model_key: str, system: str, user: str, usage: Usage, step: str, max_tokens: int = 4000):
    m = config.MODELS[model_key]
    url = config.PROVIDERS[m.provider]["base_url"] + "/chat/completions"
    body = {
        "model": m.model_id,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if m.provider == "groq":
        body["seed"] = 7
    for k, v in m.extra:
        body[k] = v
    if m.json_mode:
        body["response_format"] = {"type": "json_object"}
    last = None
    waited = 0.0
    for attempt in range(7):
        t0 = time.monotonic()
        try:
            r = client().post(url, json=body, headers={"Authorization": f"Bearer {_key(m.provider)}"})
        except httpx.HTTPError as e:
            last = str(e)
            time.sleep(1.5 * (attempt + 1))
            continue
        secs = time.monotonic() - t0
        if r.status_code == 429 or r.status_code >= 500:
            last = f"{r.status_code} {r.text[:200]}"
            wait = float(r.headers.get("retry-after", 0) or 0)
            m_wait = re.search(r"try again in ([\d.]+)(ms|s)", r.text)
            if m_wait:
                wait = float(m_wait.group(1)) / (1000 if m_wait.group(2) == "ms" else 1)
            wait = min(max(wait, 2.0 * (attempt + 1)), 30.0)
            if waited + wait > 90:  # free-tier limits: give up rather than run past the function's time limit
                break
            waited += wait
            time.sleep(wait)
            continue
        if r.status_code == 400 and "reasoning_effort" in body and "reasoning" in r.text.lower():
            body.pop("reasoning_effort")  # this model does not take a reasoning setting
            continue
        if r.status_code == 400 and "response_format" in body:
            body.pop("response_format")  # some models refuse JSON mode; the prompt still asks for JSON
            continue
        if r.status_code >= 400:
            raise LLMError(f"{m.key}: {r.status_code} {r.text[:300]}")
        data = r.json()
        u = data.get("usage") or {}
        tin, tout = int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))
        cost = (tin * m.price_in + tout * m.price_out) / 1_000_000
        usage.add(f"{step}:{m.key}", tin, tout, cost, secs)
        content = data["choices"][0]["message"].get("content") or ""
        try:
            return parse_json(content)
        except LLMError as e:
            last = str(e)
            continue
    raise LLMError(f"{m.key}: gave up after retries ({last})")


def embed(texts: list[str], usage: Usage) -> list[list[float]] | None:
    """Embeddings from Gemini's free tier, cut to 768 numbers. None when no key is set."""
    if not texts or not os.environ.get("GEMINI_API_KEY"):
        return None
    url = config.PROVIDERS["gemini"]["base_url"] + "/embeddings"
    t0 = time.monotonic()
    try:
        r = client().post(url, json={"model": config.EMBED_MODEL, "input": texts},
                          headers={"Authorization": f"Bearer {_key('gemini')}"})
        r.raise_for_status()
    except httpx.HTTPError:
        return None
    try:
        data = r.json()
        items = data["data"]
        items = sorted(items, key=lambda d: d["index"]) if all("index" in d for d in items) else items
        if len(items) != len(texts):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    vecs = []
    for item in items:
        v = item["embedding"][: config.EMBED_DIMS]
        n = sum(x * x for x in v) ** 0.5 or 1.0
        vecs.append([x / n for x in v])
    tin = int((data.get("usage") or {}).get("prompt_tokens") or sum(len(t) // 4 for t in texts))
    usage.add("embed:gemini-embedding", tin, 0, tin * config.EMBED_PRICE_IN / 1_000_000, time.monotonic() - t0)
    return vecs
