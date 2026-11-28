"""Birbal FastAPI app: serves the static frontend and the JSON/WebSocket API.

Keys are read from the environment at request time, never at import time, so the
app starts and the main screen works with no keys and no .env file.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Birbal", docs_url=None, redoc_url=None, openapi_url=None)


def has_key(name: str) -> bool:
    """True when an env var holds a non-blank value. Never returns the value."""
    return bool(os.environ.get(name, "").strip())


def llm_provider() -> str | None:
    groq, openrouter = has_key("GROQ_API_KEY"), has_key("OPENROUTER_API_KEY")
    if groq and openrouter:
        return "groq+openrouter"
    if groq:
        return "groq"
    if openrouter:
        return "openrouter"
    return None


def feature_config() -> dict:
    wispr = has_key("WISPR_API_KEY")
    return {
        "speech": {"engine": "wispr" if wispr else "browser", "wispr": wispr},
        "llm": {
            "provider": llm_provider(),
            "groq": has_key("GROQ_API_KEY"),
            "openrouter": has_key("OPENROUTER_API_KEY"),
        },
        "sarvam": has_key("SARVAM_API_KEY"),
    }


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/config")
def config() -> dict:
    return feature_config()


# Mounted last so API routes win; html=True serves index.html at "/".
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
