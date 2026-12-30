"""Shared helpers for the scripts that drive the deployed API."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time

import httpx

BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
TOKEN = os.environ.get("ADMIN_TOKEN", "")
ROOT = pathlib.Path(__file__).resolve().parents[2]

# Ten topics, picked to cover the hard cases in the brief.
TOPICS = [
    "octopus",              # easy, rich source
    "volcanoes",            # plural
    "the moon",             # leading article
    "Mercury",              # ambiguous name: planet, element, god
    "godzilla",             # fiction
    "cows",                 # everyday name for Cattle
    "Ganesha",              # beliefs must stay beliefs
    "Sachin Tendulkar",     # living person
    "Mysore Palace",        # place
    "pygmy three-toed sloth",  # little written about it
]

client = httpx.Client(timeout=float(os.environ.get("CLIENT_TIMEOUT", "120")), headers={"X-Admin-Token": TOKEN} if TOKEN else {})


def post(path: str, body: dict, tries: int = 4) -> dict:
    for i in range(tries):
        r = client.post(BASE + path, json=body)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(10 * (i + 1))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    return {}


def get(path: str, **params):
    r = client.get(BASE + path, params=params)
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    return r.json() if ctype.startswith("application/json") else r.text


def write_json(rel: str, data) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, default=str))
    print(f"wrote {p}", file=sys.stderr)
