"""Settings and the model registry.

Prices are list prices in USD per 1M tokens, used to compute what each fact
would cost on a paid plan. The free tiers we actually run on cost $0, so the
cost numbers we report are what the same run would cost at list price.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    key: str          # our short name, used in the API and the benchmark
    provider: str     # "groq" or "gemini"
    model_id: str     # the provider's model id
    price_in: float   # USD per 1M input tokens
    price_out: float  # USD per 1M output tokens
    json_mode: bool = True
    extra: tuple = ()  # extra request fields, as (name, value) pairs


PROVIDERS = {
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "key_env": "GEMINI_API_KEY"},
    # Open source models run on your own machine with Ollama (free, no key needed).
    "ollama": {"base_url": os.environ.get("OLLAMA_URL", "http://localhost:11434/v1"), "key_env": "OLLAMA_API_KEY"},
}

# Default registry. Override any of it with the MODELS_JSON env var
# (a JSON list of objects with the same fields) when a provider renames a model.
_DEFAULT_MODELS = [
    # Groq free tier (what this account can use as of Dec 2026)
    Model("gpt-oss-20b", "groq", "openai/gpt-oss-20b", 0.17, 0.36, extra=(("reasoning_effort", "low"),)),
    Model("gpt-oss-120b", "groq", "openai/gpt-oss-120b", 0.33, 0.71, extra=(("reasoning_effort", "low"),)),
    Model("qwen3.8-27b", "groq", "qwen/qwen3.8-27b", 0.80, 4.00, extra=(("reasoning_effort", "none"),)),
    # Google Gemini API free tier
    Model("gemini-3.5-flash-lite", "gemini", "gemini-3.5-flash-lite", 0.30, 2.50, extra=(("reasoning_effort", "low"),)),
    Model("gemini-3.1-flash-lite", "gemini", "gemini-3.1-flash-lite", 0.25, 1.50, extra=(("reasoning_effort", "low"),)),
    Model("gemini-3.6-flash", "gemini", "gemini-3.6-flash", 0.75, 3.75, extra=(("reasoning_effort", "low"),)),
    # Open source models on local hardware through Ollama. Cost is $0: no API bill.
    Model("qwen2.5-3b-local", "ollama", os.environ.get("OLLAMA_QWEN", "qwen2.5:3b"), 0.0, 0.0),
    Model("llama3.2-3b-local", "ollama", os.environ.get("OLLAMA_LLAMA", "llama3.2:3b"), 0.0, 0.0),
]


def _load_models() -> dict[str, Model]:
    raw = os.environ.get("MODELS_JSON")
    models = list(_DEFAULT_MODELS)
    if raw:
        models = [Model(**{**m, "extra": tuple(tuple(x) for x in m.get("extra", []))}) for m in json.loads(raw)]
    return {m.key: m for m in models}


MODELS = _load_models()

EMBED_MODEL = os.environ.get("EMBED_MODEL", "gemini-embedding-001")
EMBED_PRICE_IN = 0.15  # USD per 1M input tokens, list price
EMBED_DIMS = 768

# Which model does which job by default (picked from the benchmark).
GEN_MODEL = os.environ.get("GEN_MODEL", "gpt-oss-20b")
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "gpt-oss-20b")
# The stronger model used only to measure precision and recall, never to keep facts.
AUDIT_MODEL = os.environ.get("AUDIT_MODEL", "gpt-oss-120b")

DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
CACHE_TTL_S = float(os.environ.get("CACHE_TTL_S", "30"))

MAX_KEPT = 10
N_CANDIDATES = 20
FUN_MIN = 7            # a fact must score at least this on fun (1 to 10)
MAX_CHARS = 140
MAX_GRADE = 9.0        # Flesch-Kincaid grade ceiling for ages 6 to 12
YOUNG_GRADE = 4.5      # at or below this, a fact also suits ages 6 to 8
DUP_JACCARD = 0.6
DUP_COSINE = 0.90
EVIDENCE_CHARS = 9000  # how much article text the generator sees

USER_AGENT = os.environ.get("WIKI_USER_AGENT", "WowFacts/1.0 (take-home prototype)")

# The 10 sample topics, picked to cover the hard cases in the brief.
SAMPLE_TOPICS = [
    "octopus", "volcanoes", "the moon", "Mercury", "godzilla", "cows",
    "Ganesha", "Sachin Tendulkar", "Mysore Palace", "pygmy three-toed sloth",
]
