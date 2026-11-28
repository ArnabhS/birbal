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

from . import memory, whispers
from .adapters import stt_wispr
from .graph import interim_highlights, public_deal, run_live
from .samples import load_scripts, load_seed_deals
from .store import get_store

log = logging.getLogger("birbal")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
MAX_UTTERANCE_CHARS = 500
_LANG_CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z]{4})?$")
_CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def owner_for(client_id: str) -> str | None:
    return client_id if _CLIENT_ID.match(client_id or "") else None


def ensure_demo_deals(owner: str) -> None:
    get_store().ensure_seeded(owner, list(load_seed_deals()), whispers.readback, memory.today_utc())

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


@app.get("/api/deals")
def deals(client_id: str = "") -> JSONResponse:
    """My deals and my repayment record, for one anonymous browser."""
    owner = owner_for(client_id)
    if owner is None:
        return JSONResponse({"error": "client_id required"}, status_code=400)
    ensure_demo_deals(owner)
    store, today = get_store(), memory.today_utc()
    views = [memory.deal_view(store, d, today) for d in store.deals(owner)]
    return JSONResponse({"deals": views, "record": memory.record_summary(views)})


@app.post("/api/demo/reset")
def reset_demo(client_id: str = "") -> JSONResponse:
    """Restore this browser's demo deals. Touches nobody else's."""
    owner = owner_for(client_id)
    if owner is None:
        return JSONResponse({"error": "client_id required"}, status_code=400)
    get_store().reset(owner, list(load_seed_deals()), whispers.readback, memory.today_utc())
    return JSONResponse({"ok": True})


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

    Messages in:  {"type": "hello"|"lang", "lang": "hi-Latn", "client_id": "..."}
                  {"type": "interim", "text": "..."}      partial speech, highlights only
                  {"type": "utterance", "text": "...", "id": 7}   final phrase
                  {"type": "receipt"}                      "Make receipt" button
                  {"type": "confirm", "who": "lender"|"user"}   a tapped confirmation
                  {"type": "focus", "deal_id": 3}          payments/balance refer to this deal
                  {"type": "reset"}                        start a new deal
    """
    kind = msg.get("type")
    if kind in ("hello", "lang"):
        lang = str(msg.get("lang", ""))
        if _LANG_CODE.match(lang):
            session["lang"] = lang
        owner = owner_for(str(msg.get("client_id", "")))
        if owner and kind == "hello":
            session["owner"] = owner
            ensure_demo_deals(owner)
        return {"type": "ready", "lang": session["lang"], "session_id": session["id"]}
    if kind == "reset":
        session["deal"] = {}
        session["memory"] = {}
        return {"type": "reset"}
    if kind in ("receipt", "confirm"):
        intent = "make_receipt" if kind == "receipt" else (
            "tap_lender" if msg.get("who") == "lender" else "tap_user")
        session.setdefault("memory", {})
        card = memory.handle(intent, "", session, get_store())
        return {"type": "result", "id": msg.get("id"), "transcript": "", "highlights": [],
                "deal": public_deal(session.get("deal", {})), "confidence": "memory",
                "whisper": card, "timings": {}, "server_ms": 0}
    if kind == "focus":
        try:
            deal_id = int(msg.get("deal_id"))
        except (TypeError, ValueError):
            return None
        if get_store().deal(session["owner"], deal_id):
            session.setdefault("memory", {})["active_deal_id"] = deal_id
        return {"type": "focused", "deal_id": session["memory"].get("active_deal_id")}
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
    sid = uuid.uuid4().hex
    session = {"id": sid, "owner": sid, "lang": "hi-Latn", "deal": {}, "memory": {}}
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
