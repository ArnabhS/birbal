"""Run docs/eval/phrases.json as typed text through the live rules graph.

This is the baseline for the spoken test: it shows what the parser does when the
words arrive perfectly. Spoken results can only be worse (speech-to-text errors).
Usage: python scripts/eval_baseline.py   (inside the container or a venv with the app's requirements)
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.graph import run_live  # noqa: E402

data = json.loads((ROOT / "docs/eval/phrases.json").read_text(encoding="utf-8"))
counts = {"right": 0, "asked": 0, "wrong_silent": 0, "missed": 0, "asked_unexpectedly": 0}
for p in data["phrases"]:
    s = {"id": f"eval{p['id']}", "lang": p["lang"], "deal": {}}
    out = run_live(s, p["text"])
    w = out["whisper"] or {}
    asked = w.get("type") == "question"
    d, e = s["deal"], p["expected"]
    got = {"principal": d.get("principal"), "rate_value": d.get("rate_value"), "rate_period": d.get("rate_period")}
    if e["ask"]:
        verdict = "asked" if asked else ("missed" if got["rate_value"] is None else "wrong_silent")
    elif asked:
        verdict = "asked_unexpectedly"
    else:
        ok = (got["principal"] == e["principal"] and got["rate_value"] == e["rate_value"]
              and got["rate_period"] == e["rate_period"])
        # "missed": nothing extracted, nothing shown (no wrong number). "wrong_silent": a wrong value kept.
        verdict = "right" if ok else ("missed" if got["rate_value"] is None and got["principal"] is None else "wrong_silent")
    counts[verdict] += 1
    print(f"{p['id']:>2} {verdict:<18} got={got} missing={w.get('missing')}")
print(counts)
