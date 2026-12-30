"""Prepare popular topics ahead of time, so the first child who taps them gets facts at once."""
from __future__ import annotations

import os

from common import post

SEED = os.environ.get("SEED_TOPICS", "Solar System,Dinosaurs,Volcanoes,Insects,elephant,cats,dogs,the sun,sharks,lions").split(",")
for t in SEED:
    try:
        r = post("/v1/generate", {"topic": t.strip(), "save": True})
        print(f"{t}: kept {r['stats']['kept']}")
    except Exception as e:  # keep going: one bad topic should not stop the rest
        print(f"{t}: failed {e}")
