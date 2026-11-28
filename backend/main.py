"""Birbal FastAPI app: serves the static frontend and the JSON/WebSocket API.

Keys are read from the environment at request time, never at import time, so the
app starts and the main screen works with no keys and no .env file.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .adapters import stt_wispr
from .graph import interim_highlights, run_live
from .samples import load_scripts

log = logging.getLogger("birbal")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
MAX_UTTERANCE_CHARS = 500
_LANG_CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z]{4})?$")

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


@app.get("/api/samples")
def samples() -> list[dict]:
    return list(load_scripts())


_token_limiter = stt_wispr.RateLimiter(limit=10, window=60)


@app.post("/api/wispr-token")
def wispr_token(request: Request, client_id: str = "") -> JSONResponse:
    """A short-lived Wispr Flow client token. The org key never leaves the server."""
    if not stt_wispr.api_key():
        return JSONResponse({"enabled": False, "error": "key not set"}, status_code=503)
    if not stt_wispr.valid_client_id(client_id):
        client_id = uuid.uuid4().hex
    # Behind a proxy, request.client is the proxy unless uvicorn is started with
    # --proxy-headers and --forwarded-allow-ips set to that proxy only (see README).
    ip = request.client.host if request.client else "unknown"
    if not _token_limiter.allow(stt_wispr.client_key(ip)):
        return JSONResponse({"enabled": True, "error": "rate limited"}, status_code=429)
    try:
        token = stt_wispr.issue_client_token(f"birbal-{client_id}")
    except stt_wispr.WisprUnavailable:
        return JSONResponse({"enabled": True, "error": "wispr unavailable"}, status_code=502)
    return JSONResponse({"enabled": True, **token}, headers={"Cache-Control": "no-store"})


def handle_message(session: dict, msg: dict) -> dict | None:
    """One client message -> one reply (or None). Kept free of I/O for testing.

    Messages in:  {"type": "hello"|"lang", "lang": "hi-Latn"}
                  {"type": "interim", "text": "..."}      partial speech, highlights only
                  {"type": "utterance", "text": "...", "id": 7}   final phrase
                  {"type": "reset"}                        start a new deal
    """
    kind = msg.get("type")
    if kind in ("hello", "lang"):
        lang = str(msg.get("lang", ""))
        if _LANG_CODE.match(lang):
            session["lang"] = lang
        return {"type": "ready", "lang": session["lang"], "session_id": session["id"]}
    if kind == "reset":
        session["deal"] = {}
        return {"type": "reset"}
    text = str(msg.get("text", ""))[:MAX_UTTERANCE_CHARS].strip()
    if kind == "interim":
        return {"type": "highlight", "highlights": interim_highlights(text, session["lang"])} \
            if text else None
    if kind == "utterance" and text:
        reply = run_live(session, text)
        reply["id"] = msg.get("id")
        return reply
    return None


@app.websocket("/ws")
async def live_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    session = {"id": uuid.uuid4().hex, "lang": "hi-Latn", "deal": {}}
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
                if not isinstance(msg, dict):
                    raise ValueError("message must be an object")
            except ValueError:
                await websocket.send_json({"type": "error", "error": "bad message"})
                continue
            reply = handle_message(session, msg)
            if reply is not None:
                await websocket.send_json(reply)
    except WebSocketDisconnect:
        pass


# Mounted last so API routes win; html=True serves index.html at "/".
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
