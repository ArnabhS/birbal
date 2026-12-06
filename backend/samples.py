"""Demo data: scripted sample conversations (and, from step 7, seed deals).

Scripts live in demo/scripts/*.json and are committed to the repo, so the demo
works with no mic, no keys and no network.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent.parent / "demo"
SPEAKERS = {"lender", "user"}
ACTIONS = {"triple_tap"}  # a line with no words: the borrower taps the screen three times


def _valid(script: dict) -> bool:
    return (
        isinstance(script.get("id"), str)
        and isinstance(script.get("lang"), str)
        and isinstance(script.get("title"), str)
        and isinstance(script.get("turns"), list)
        and all(
            isinstance(t, dict) and t.get("speaker") in SPEAKERS
            and (isinstance(t.get("text"), str) or t.get("action") in ACTIONS)
            for t in script["turns"]
        )
    )


@lru_cache(maxsize=1)
def load_scripts() -> tuple[dict, ...]:
    """All sample conversations, sorted by file name. Invalid files are skipped."""
    scripts = []
    for path in sorted((DEMO_DIR / "scripts").glob("*.json")):
        try:
            script = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if _valid(script):
            scripts.append(script)
    return tuple(scripts)


@lru_cache(maxsize=1)
def load_seed_deals() -> tuple[dict, ...]:
    """Fictional demo deals (first names only), loaded for each new visitor."""
    try:
        data = json.loads((DEMO_DIR / "seed_deals.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    return tuple(data.get("deals", []))
