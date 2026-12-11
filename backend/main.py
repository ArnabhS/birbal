"""Birbal FastAPI app: serves the static frontend and the JSON/WebSocket API.

Keys are read from the environment at request time, never at import time, so the
app starts and the main screen works with no keys and no .env file.
"""

from __future__ import annotations

import asyncio
import base64
import collections
import copy
import hashlib
import hmac
import html
import json
import logging
import math
import os
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from pathlib import Path
from typing import NamedTuple, Protocol

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import agent, calculator, memory, notes, obs, phone, phone_bolna_call, phone_call, signing, whispers
from .adapters import llm
from .adapters import phone_bolna, phone_twilio, search_tavily, stt_elevenlabs, stt_wispr, tts_elevenlabs
from .graph import interim_highlights, public_deal, run_live
from .parser.text import detect_language
from .samples import load_scripts, load_seed_deals
from .store import RECEIPT_TERM_KEYS, get_store

log = logging.getLogger("birbal")
# Sign and share tokens and fingerprints are secrets in URL paths: uvicorn's access log
# shows "/sign/<token>", "/agreement/<token>" and "/check/<token>" instead.
signing.install_log_filter()

# The React app, built by the Dockerfile's Node stage (or `npm run build` in frontend/).
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"
MAX_UTTERANCE_CHARS = 500
_LANG_CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z]{4})?$")
_CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


OWNER_COOKIE = "birbal_owner"
# A deal being heard survives a reload or reconnect for this long.
LIVE_DEAL_KEPT = timedelta(hours=6)
# Turns of conversation the AI sees (in memory only, per connection; never saved).
# Longer-lived context is the AI's own notes (notes.py).
HISTORY_TURNS = 12


def owner_for(value: str) -> str | None:
    return value if _CLIENT_ID.match(value or "") else None


def ensure_demo_deals(owner: str) -> None:
    get_store().ensure_seeded(owner, list(load_seed_deals()), whispers.readback, memory.today_ist())

app = FastAPI(title="Birbal", docs_url=None, redoc_url=None, openapi_url=None)


@app.on_event("startup")
def say_where_to_open() -> None:
    # uvicorn prints 0.0.0.0, but browsers only allow the microphone on localhost or https.
    print("Birbal is ready: open http://localhost:3000 in Chrome", flush=True)
    check_public_url()
    removed = notes.sweep()  # notes older than NOTES_KEPT
    if removed:
        obs.event("notes.sweep", removed=removed)


def has_key(name: str) -> bool:
    """True when an env var holds a non-blank value. Never returns the value."""
    return bool(os.environ.get(name, "").strip())


def feature_config(public_base: str = "") -> dict:
    wispr = has_key("WISPR_API_KEY")
    scribe = stt_elevenlabs.configured()
    engine = "wispr" if wispr else "elevenlabs" if scribe else "browser"
    return {
        # Speech engines in the order the browser tries them; browser speech is last.
        "speech": {"engine": engine, "wispr": wispr, "elevenlabs": scribe},
        "voice": {"elevenlabs": tts_elevenlabs.configured()},
        # A provider counts only when both its key and its model name are set.
        "llm": {
            "provider": llm.provider_name(),
            "gemini": llm.gemini_configured(),
            "groq": llm.groq_configured(),
            "openrouter": llm.openrouter_configured(),
            # True when the agent saves any kind of deal (MONEY_KINDS=all): the non-loan demos need it.
            "all_kinds": agent.all_kinds_on(),
        },
        # The agent's web_search tool (Tavily), offered only with TAVILY_API_KEY.
        "search": {"enabled": search_tavily.configured()},
        # The "Call my phone" button: enabled, or the reason it is not.
        "phone": {**phone.status(), "provider": phone.provider()},
    }


# Pages for the other side and the public, and their API: a lender or a trusted contact opening
# a link gets no owner id of their own. Nor do a page's scripts, styles, fonts and images: the
# page itself (or an API call) sets it.
NO_OWNER_COOKIE_PATHS = ("/sign/", "/agreement/", "/check/", "/api/sign/", "/api/agreement/")
SUBRESOURCES = {"script", "style", "font", "image", "manifest"}


def wants_owner_cookie(request: Request) -> bool:
    path = request.url.path
    if path.startswith(NO_OWNER_COOKIE_PATHS) or path.startswith("/assets/") or path.startswith("/fonts/"):
        return False
    return request.headers.get("sec-fetch-dest", "") not in SUBRESOURCES


@app.middleware("http")
async def owner_cookie(request: Request, call_next):
    """Each browser gets a server-issued random owner id in an HttpOnly cookie, so
    deals stay private to that browser on a shared live link. Never in a URL."""
    response = await call_next(request)
    if not owner_for(request.cookies.get(OWNER_COOKIE, "")) and wants_owner_cookie(request):
        response.set_cookie(
            OWNER_COOKIE, secrets.token_urlsafe(24), max_age=365 * 24 * 3600,
            httponly=True, samesite="strict", secure=request.url.scheme == "https",
        )
    return response


@app.api_route("/api/health", methods=["GET", "HEAD"])  # uptime pingers often send HEAD
def health() -> dict:
    return {"status": "ok"}


# Free hosts (Render) put a service to sleep after ~15 minutes without incoming traffic.
# With KEEPALIVE_URL set to the app's own public health URL, the app calls it through
# the host's router every KEEPALIVE_SECONDS, which counts as traffic. Off by default.
KEEPALIVE_SECONDS = 600


async def keepalive(url: str, interval: float, client_factory=None, rounds: int | None = None) -> None:
    import httpx

    make = client_factory or (lambda: httpx.AsyncClient(timeout=10.0))
    done = 0
    while rounds is None or done < rounds:
        await asyncio.sleep(interval)
        try:
            async with make() as client:
                res = await client.get(url)
            obs.event("keepalive", status=res.status_code)
        except Exception as err:  # never let the pinger take the app down
            obs.event("keepalive", error=type(err).__name__)
        done += 1


@app.on_event("startup")
async def start_keepalive() -> None:
    url = os.environ.get("KEEPALIVE_URL", "").strip()
    if url.startswith("https://"):
        app.state.keepalive = asyncio.create_task(keepalive(url, KEEPALIVE_SECONDS))


@app.get("/api/config")
def config(request: Request) -> dict:
    return feature_config(signing.public_base(request.headers, str(request.base_url)))


@app.get("/api/deals")
def deals(request: Request) -> JSONResponse:
    """My deals and my repayment record, for one anonymous browser."""
    owner = owner_for(request.cookies.get(OWNER_COOKIE, ""))
    if owner is None:
        return JSONResponse({"deals": [], "record": memory.record_summary([])})
    ensure_demo_deals(owner)
    store, today = get_store(), memory.today_ist()
    base = signing.public_base(request.headers, str(request.base_url))  # absolute receipt links
    views = [memory.deal_view(store, d, today, base) for d in store.deals(owner)]
    return JSONResponse({"deals": views, "record": memory.record_summary(views)})


@app.post("/api/demo/reset")
def reset_demo(request: Request) -> JSONResponse:
    """Restore this browser's demo deals. Touches nobody else's. The SameSite=Strict
    cookie means another site can't trigger this."""
    owner = owner_for(request.cookies.get(OWNER_COOKIE, ""))
    if owner is None:
        return JSONResponse({"error": "no owner cookie"}, status_code=400)
    get_store().reset(owner, list(load_seed_deals()), whispers.readback, memory.today_ist())
    return JSONResponse({"ok": True})


@app.get("/api/samples")
def samples() -> list[dict]:
    return list(load_scripts())


_token_limiter = stt_wispr.RateLimiter(limit=10, window=60, global_limit=60)
# One Scribe token per connection; the browser reconnects after a quiet spell.
_scribe_limiter = stt_wispr.RateLimiter(limit=10, window=60, global_limit=60)
# ElevenLabs free credits are small: cap whispers per address, in total, and per day.
_tts_limiter = stt_wispr.RateLimiter(limit=30, window=60, global_limit=90)
_tts_budget = tts_elevenlabs.DailyBudget()
# Demo lines draw on their own daily budget, so playing demos can't use up Birbal's voice.
_demo_budget = tts_elevenlabs.DailyBudget(env="ELEVENLABS_DEMO_DAILY_CHARS", default=1000)
# /api/tts only speaks whispers the server wrote: each gets a single-use ticket.
_speech_tickets = tts_elevenlabs.SpeechTickets()
# Demo lines get their own store and limit, so asking for them in a loop can never push
# other people's whisper tickets out.
_demo_tickets = tts_elevenlabs.SpeechTickets(max_tickets=300)
_demo_limiter = stt_wispr.RateLimiter(limit=20, window=60, global_limit=120)


def client_ip(conn) -> str:
    """The visitor's address, for rate limits. Behind a host's proxy, set
    TRUSTED_PROXY_HOPS to the number of proxies in front of the app (Render: 1): the
    address is then the X-Forwarded-For entry that the outermost trusted proxy appended,
    counted from the right. Never the leftmost entry, which the visitor can write.
    Without it (local), the socket's peer address."""
    peer = conn.client.host if conn.client else "unknown"
    try:
        hops = int(os.environ.get("TRUSTED_PROXY_HOPS", "0") or 0)
    except ValueError:
        hops = 0
    if hops <= 0:
        return peer
    entries = [e.strip() for e in conn.headers.get("x-forwarded-for", "").split(",") if e.strip()]
    return entries[-hops] if len(entries) >= hops else peer


def _client_key(request: Request) -> str:
    return stt_wispr.client_key(client_ip(request))


def _public_key(conn) -> str:
    """The rate-limit key for the signing and public pages: IPv6 grouped by /48, so one
    site's allocation can't make a new key per address."""
    return stt_wispr.client_key(client_ip(conn), v6_prefix=48)


def _same_origin(request: Request) -> bool:
    """Refuse calls made from another website's page (paid services behind these)."""
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    origin = request.headers.get("origin")
    return not origin or urlparse(origin).netloc == request.headers.get("host")


def with_speech_ticket(payload: dict | None) -> dict | None:
    """Give a whisper (or AI sentence) a ticket for the ElevenLabs voice, if set up."""
    if payload and payload.get("speak") and tts_elevenlabs.configured():
        payload["speak_id"] = _speech_tickets.issue(payload["speak"], payload.get("lang") or "")
    return payload


# Who speaks in a demo script unless it says otherwise: a woman lender, a man borrower.
DEMO_VOICES = {"lender": "female", "user": "male"}


def demo_voice(script: dict, speaker: str) -> str:
    return {**DEMO_VOICES, **(script.get("voices") or {})}.get(speaker, "female")


@app.post("/api/demo-speech")
async def demo_speech(request: Request) -> JSONResponse:
    """A ticket for /api/tts to speak one line of a demo script in its person's voice
    (a woman's or a man's, never Birbal's). Only the scripts' own lines can be spoken."""
    if not tts_elevenlabs.configured():
        return JSONResponse({"error": "key not set"}, status_code=503)
    if not _same_origin(request):
        return JSONResponse({"error": "cross-site request"}, status_code=403)
    try:
        body = await request.json()
        script = next(s for s in load_scripts() if s["id"] == str(body.get("script")))
        turn = script["turns"][int(body.get("turn"))]
    except (ValueError, TypeError, AttributeError, StopIteration, IndexError, KeyError):
        return JSONResponse({"error": "unknown demo line"}, status_code=404)
    if not _demo_limiter.allow(_client_key(request)):
        obs.event("demo_speech.refused", reason="rate limited")
        return JSONResponse({"error": "rate limited"}, status_code=429)
    if not isinstance(turn.get("text"), str):  # a tap has no words to speak
        return JSONResponse({"error": "unknown demo line"}, status_code=404)
    gender = demo_voice(script, turn["speaker"])
    ticket = _demo_tickets.issue(turn["text"], script["lang"], gender)
    return JSONResponse({"speak_id": ticket, "gender": gender}, headers={"Cache-Control": "no-store"})


@app.get("/api/tts")
async def tts(request: Request, id: str = ""):
    """A whisper spoken by ElevenLabs, streamed as MP3 while it is generated. Only
    whispers the server wrote can be spoken: `id` is their single-use ticket."""
    if not tts_elevenlabs.configured():
        return JSONResponse({"error": "key not set"}, status_code=503)
    if not _same_origin(request):
        return JSONResponse({"error": "cross-site request"}, status_code=403)
    found, budget = _speech_tickets.redeem(id), _tts_budget
    if found is None:
        found, budget = _demo_tickets.redeem(id), _demo_budget
    if found is None:
        obs.event("tts.refused", reason="unknown or used ticket")
        return JSONResponse({"error": "unknown or used whisper"}, status_code=404)
    text, lang, gender = found
    if not _tts_limiter.allow(_client_key(request)):
        obs.event("tts.refused", reason="rate limit", chars=len(text))
        return JSONResponse({"error": "rate limited"}, status_code=429)
    if not budget.spend(len(text)):
        obs.event("tts.refused", reason="daily budget", budget="demo" if budget is _demo_budget else "whisper",
                  chars=len(text))
        return JSONResponse({"error": "daily voice budget used"}, status_code=429)
    started = time.perf_counter()
    obs.event("tts.in", chars=len(text), lang=lang, voice=gender or "birbal", text=text)
    try:
        client, res = await asyncio.to_thread(tts_elevenlabs.open_stream, text, lang, gender)
    except tts_elevenlabs.Unavailable as err:
        obs.event("tts.error", reason=str(err))
        return JSONResponse({"error": "voice service unavailable"}, status_code=502)

    def logged_audio():
        first, size = None, 0
        try:
            for chunk in tts_elevenlabs.audio_chunks(client, res):
                if first is None:
                    first = round((time.perf_counter() - started) * 1000)
                size += len(chunk)
                yield chunk
        finally:
            obs.event("tts.out", first_audio_ms=first, bytes=size,
                      ms=round((time.perf_counter() - started) * 1000))

    return StreamingResponse(logged_audio(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/wispr-token")
def wispr_token(request: Request, client_id: str = "") -> JSONResponse:
    """A short-lived Wispr Flow client token. The org key never leaves the server."""
    if not stt_wispr.api_key():
        return JSONResponse({"enabled": False, "error": "key not set"}, status_code=503)
    if not stt_wispr.valid_client_id(client_id):
        client_id = uuid.uuid4().hex
    if not _token_limiter.allow(_client_key(request)):  # behind a proxy: TRUSTED_PROXY_HOPS
        return JSONResponse({"enabled": True, "error": "rate limited"}, status_code=429)
    try:
        token = stt_wispr.issue_client_token(f"birbal-{client_id}")
    except stt_wispr.WisprUnavailable:
        return JSONResponse({"enabled": True, "error": "wispr unavailable"}, status_code=502)
    return JSONResponse({"enabled": True, **token}, headers={"Cache-Control": "no-store"})


@app.post("/api/scribe-token")
async def scribe_token(request: Request) -> JSONResponse:
    """A single-use token for one ElevenLabs Scribe realtime connection. The browser
    streams speech straight to ElevenLabs with it; the key never leaves the server."""
    if not stt_elevenlabs.configured():
        return JSONResponse({"error": "key not set"}, status_code=503)
    if not _same_origin(request):
        return JSONResponse({"error": "cross-site request"}, status_code=403)
    if not _scribe_limiter.allow(_client_key(request)):
        obs.event("scribe.refused", reason="rate limited")
        return JSONResponse({"error": "rate limited"}, status_code=429)
    started = time.perf_counter()
    try:
        token = await asyncio.to_thread(stt_elevenlabs.issue_token)
    except stt_elevenlabs.Unavailable as err:
        obs.event("scribe.error", reason=str(err))
        return JSONResponse({"error": "speech service unavailable"}, status_code=502)
    obs.event("scribe.token", ms=round((time.perf_counter() - started) * 1000))
    return JSONResponse(token, headers={"Cache-Control": "no-store"})


# --- Birbal calls a phone ---------------------------------------------------------------------
#
# The call button asks for a call to an allowed number. Twilio dials it and connects the call's
# audio to our stream. The number is never logged. One call per browser at a time, daily caps.

_call_address_limiter = stt_wispr.RateLimiter(limit=3, window=600, global_limit=None, evict_when_full=True)
_call_owner_limiter = stt_wispr.RateLimiter(limit=3, window=600, global_limit=None, evict_when_full=True)


_call_watches: set[asyncio.Task] = set()


async def watch_unconnected(ticket: str) -> None:
    """If the phone never connects its audio, free the browser and tell its screen."""
    wait = phone.ticket_window()
    await asyncio.sleep(wait)
    sid = phone.calls.sid_of(ticket)
    owner = phone.calls.cancel(ticket, charge=min(wait, phone.settings().ticket_s))
    if owner:
        if sid and phone.provider() == "twilio":  # hang up so a phone that rings late is not billed
            # and does not connect. Bolna has no hang-up API: its agent's own limits end the call.
            try:
                await asyncio.to_thread(phone_twilio.end_call, sid)
            except phone_twilio.Unavailable:
                pass
        obs.event("phone.call", placed=False, reason="not connected")
        signing.notify(owner, {"type": "call_ended", "reason": "not_connected", "via": "phone"})


@app.post("/api/call")
async def place_call(request: Request) -> JSONResponse:
    state = phone.status()
    if not state["enabled"]:
        return JSONResponse({"error": state["reason"]}, status_code=503)
    owner = owner_for(request.cookies.get(OWNER_COOKIE, ""))
    if not owner or not _same_origin(request):
        return JSONResponse({"error": "no owner"}, status_code=403)
    if not (_call_address_limiter.allow(_client_key(request)) and _call_owner_limiter.allow(owner)):
        obs.event("phone.call", placed=False, reason="rate limited")
        return JSONResponse({"error": "try again later"}, status_code=429)
    try:
        body = await request.json()
        number = phone_twilio.normalise_number(str(body.get("phone", "")))
        lang = str(body.get("lang") or "")
        if lang != "auto" and not _LANG_CODE.match(lang):
            lang = "hi-Latn"
    except (ValueError, AttributeError, TypeError):
        number, lang = None, "hi-Latn"
    if number is None or number not in phone.allowed_numbers():
        obs.event("phone.call", placed=False, reason="number not allowed")
        return JSONResponse({"error": "number not allowed"}, status_code=400)
    try:
        base = signing.public_base(request.headers, str(request.base_url))  # for the screen's links
        ticket = phone.calls.issue(owner, lang, base, window=phone.ticket_window())
    except phone.CallRefused as refused:
        obs.event("phone.call", placed=False, reason=refused.reason)
        return JSONResponse({"error": refused.reason},
                            status_code=409 if refused.reason == "call already on" else 429)
    try:
        if phone.provider() == "bolna":
            sid = await asyncio.to_thread(phone_bolna.create_call, number, ticket)
        else:
            sid = await asyncio.to_thread(
                phone_twilio.create_call, number,
                phone_twilio.twiml(phone.stream_url(signing.public_https_base()), ticket),
                phone.settings().max_minutes * 60)
    except (phone_twilio.Unavailable, phone_bolna.Unavailable):
        phone.calls.cancel(ticket)
        obs.event("phone.call", placed=False, reason="call failed")
        return JSONResponse({"error": "call failed"}, status_code=502)
    phone.calls.attach_sid(ticket, sid)
    obs.event("phone.call", placed=True, reason="")
    task = asyncio.create_task(watch_unconnected(ticket))
    _call_watches.add(task)  # the loop keeps only a weak reference
    task.add_done_callback(_call_watches.discard)
    return JSONResponse({"status": "calling"})


@app.websocket("/phone/stream")
async def phone_stream(websocket: WebSocket) -> None:
    """Twilio's media stream for a call we placed. Its ticket (in the start frame) proves
    that; a missing, expired or used one closes the socket. Audio stays in memory."""
    await websocket.accept()
    if not phone.status()["enabled"] or phone.provider() != "twilio":
        obs.event("phone.stream", state="refused", reason="turned off")
        await websocket.close(code=1008)
        return
    start = await phone_call.wait_for_start(websocket)
    ticket = phone.calls.redeem(start["ticket"]) if start else None
    if ticket is None:
        obs.event("phone.stream", state="refused", reason="no ticket" if start is None else "bad ticket")
        try:
            await websocket.close(code=1008)
        except RuntimeError:  # Twilio already went
            pass
        return
    await phone_call.PhoneCall(websocket, ticket, start["stream_sid"], start["call_sid"], _phone_hooks()).run()


def _phone_hooks() -> phone_call.Hooks:
    return phone_call.Hooks(
        converse, new_session, save_session, budget=_tts_budget,
        # Read-only: it runs on the event loop while a worker may be changing this session.
        # A stale read-back is refused when the press is handled.
        readback_fingerprint=lambda session: ((session.get("memory") or {}).get("flow") or {}).get("fingerprint"))


MAX_BOLNA_BODY = 256 * 1024


@app.post("/bolna/v1/chat/completions")
@app.post("/v1/chat/completions")
async def bolna_chat(request: Request):
    """Bolna's agent asks us what to say (we are its "Custom LLM"). Our reply is spoken
    word for word. Also at /v1/..., since Bolna may keep only the host of its Endpoint URL. Needs BOLNA_LLM_KEY as its Bearer key; the call is named by the ticket
    in the agent's system prompt (`call:{ticket}`)."""
    if not phone.status()["enabled"] or phone.provider() != "bolna":
        return JSONResponse({"error": "phone calls off"}, status_code=503)
    if not phone_bolna.llm_key_ok(phone_bolna.bearer(request.headers.get("authorization"))):
        obs.event("bolna.request", ok=False, reason="bad key")
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    raw = await request.body()
    if len(raw) > MAX_BOLNA_BODY:
        return JSONResponse({"error": "too large"}, status_code=413)
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    req = phone_bolna_call.read_request(body)
    heard, digits = phone_bolna_call.split_keys(req["trailing"])
    obs.event("bolna.request", ok=True, fields=sorted(body)[:40] if isinstance(body, dict) else [],
              messages=len(body.get("messages") or []) if isinstance(body, dict) and isinstance(body.get("messages"), list) else 0,
              users=len(req["users"]), ticket=bool(req["ticket"]), digits=digits is not None, chars=len(heard),
              stream=req["stream"], text=heard)
    call = await phone_bolna_call.call_for(req["ticket"], _phone_hooks())
    if call is None:
        lang = (phone.calls.lang_of(req["ticket"]) if req["ticket"] else None) or "hi-Latn"
        line = phone_bolna_call.over_line(lang)

        async def pieces():
            yield line
    else:
        pieces = lambda: call.reply(req["users"], req["trailing"])  # noqa: E731
    if not req["stream"]:
        said = [p async for p in pieces()]
        return JSONResponse(phone_bolna_call.whole(" ".join(said)))

    async def events():
        yield phone_bolna_call.chunk("", role=True)
        async for piece in pieces():
            yield phone_bolna_call.chunk(piece + " ")
        yield phone_bolna_call.chunk(None, "stop")
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/bolna/events")
async def bolna_events(request: Request) -> JSONResponse:
    """Bolna's webhook (?key=BOLNA_WEBHOOK_KEY, its own key: a URL can leak, and the access
    log shows it as key=<key>): a call that ended or never connected."""
    if not phone_bolna.webhook_key_ok(request.query_params.get("key")):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    raw = await request.body()
    try:
        body = json.loads(raw) if len(raw) <= MAX_BOLNA_BODY else None
    except ValueError:
        body = None
    outcome = await phone_bolna_call.on_event(body)
    status = (body.get("status") if isinstance(body, dict) else None)
    obs.event("bolna.event", fields=sorted(body)[:40] if isinstance(body, dict) else [], outcome=outcome,
              status=obs.one_of(status, phone_bolna_call.TERMINAL | {"queued", "initiated", "ringing", "in-progress"}))
    return JSONResponse({"ok": True})


# --- the other side signs on their own phone ---------------------------------------------------
#
# The borrower's card shows a QR holding https://<host>/sign/<token>. The token works once,
# for 2 minutes, for one receipt version. The lender's phone opens the page, reads the terms
# and answers; the borrower's open screen hears it over /ws. Responses are built from named
# fields only: a receipt carries its salt, share token and the lender's number.

SIGN_TOKEN_SECONDS = 120
SIGN_LANGS = ("hi-Latn", "hi", "en", "bn")
SIGN_PAGE = FRONTEND_DIR / "sign.html"
GONE = {"error": "expired or used"}
NO_STORE = {"Cache-Control": "no-store"}
# The page's address holds the token: never cached, never sent on as a referrer, never indexed.
PRIVATE_PAGE = {**NO_STORE, "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"}
# Per address only, with no shared cap (ruling S8): signing has no paid quota to protect, and a
# shared cap would let a few addresses sending made-up tokens lock every lender out.
SIGN_POSTS_PER_MINUTE = 10
SIGN_VIEWS_PER_MINUTE = 30
# "Naya QR": each one stores a token and draws a QR. Limited per owner and per address, with
# no shared cap: owner ids are free to make, so a shared cap would let one script block every
# borrower. Counted only when a receipt is waiting (asking with nothing to sign costs nothing).
SIGN_QR_PER_MINUTE = 6       # per owner (browser)
SIGN_QR_PER_ADDRESS = 20     # per client address, however many owners it makes
# The signing and public-page limiters are made in one place: make_public_limiters(), below.
RETRY_AFTER = {"Retry-After": "60"}  # every limit here counts a 60-second window


def check_public_url() -> None:
    """Say once, at startup, when PUBLIC_URL is set but unusable (the sign QR then falls back to
    the address the browser used). Never logs the value."""
    if signing.public_url_invalid():
        obs.event("config.public_url", valid=False)


def attach_sign_qr(session: dict, card: dict) -> None:
    """Give a receipt card waiting for the other side a fresh single-use sign link and its
    QR code. No usable public address (see signing.public_base): no QR."""
    receipt = card.get("receipt") or {}
    base = session.get("public_base") or signing.public_base({}, "")
    if not base or not receipt.get("id") or receipt.get("status") != "borrower_only":
        obs.event("sign.qr", made=False, base=bool(base))
        return
    token = get_store().issue_sign_token(receipt["id"], receipt["fingerprint"], ttl_seconds=SIGN_TOKEN_SECONDS)
    url = f"{base}/sign/{token}"
    card["sign_url"] = url
    card["sign_qr_svg"] = signing.qr_svg(url)
    card["sign_expires_in"] = SIGN_TOKEN_SECONDS
    obs.event("sign.qr", made=True, receipt=receipt["id"], version=receipt.get("version"))


def sign_problem(store, found: dict, fingerprint: str | None = None) -> str | None:
    """Why a usable token still can't be signed: its receipt, the version it was issued
    for and the posted fingerprint must be one and the same, that version must still be
    the deal's latest, and it must be waiting for the other side."""
    receipt = found["receipt"]
    own = str(receipt.get("terms_fingerprint") or "")
    if not own or not hmac.compare_digest(str(found.get("fingerprint") or "").encode(), own.encode()):
        return "fingerprint mismatch"
    if fingerprint is not None and not hmac.compare_digest(fingerprint.encode(), own.encode()):
        return "fingerprint mismatch"
    latest = store.latest_receipt(receipt["deal_id"])
    if not latest or latest["id"] != receipt["id"]:
        return "superseded"
    if receipt.get("status") != "borrower_only":
        return "already answered"
    return None


def receipt_kind(receipt: dict) -> str:
    """"loan" for every loan kind ("gold loan", "karz", "ऋण"), so rows saved before kinds
    were normalised still get the loan's figures and translation."""
    kind = receipt.get("kind") or "loan"
    return "loan" if agent.is_loan_kind(kind) else kind


def sign_view(token: str, lang: str) -> tuple[int, dict]:
    """What the lender's page shows: exactly these fields, never the stored receipt."""
    if not signing.valid_token(token):
        return 410, GONE
    store, now = get_store(), datetime.now(timezone.utc)
    found = store.peek_sign_token(token, now)
    if not found:
        return 410, GONE
    problem = sign_problem(store, found)
    if problem:
        return 409, {"error": problem}
    receipt = found["receipt"]
    kind = receipt_kind(receipt)
    shown_lang, readback = receipt["lang"], receipt["readback_text"]
    if lang in SIGN_LANGS and lang != shown_lang and kind == "loan":
        # The same terms read in the lender's language; the fingerprint stays the version's own.
        shown_lang, readback = lang, whispers.readback(receipt["terms"], lang)
    left = (datetime.fromisoformat(found["expires_at"]) - now).total_seconds()
    return 200, {"version": receipt["version"], "fingerprint": receipt["terms_fingerprint"], "kind": kind,
                 "readback": readback, "lang": shown_lang, "expires_in": max(0, int(left))}


def sign_form(data) -> tuple[dict | None, str | None]:
    """The lender's answer, checked: (form, None) or (None, what was wrong). The error
    never repeats what was typed."""
    if not isinstance(data, dict):
        return None, "bad body"
    fingerprint = clean_fingerprint(data.get("fingerprint"))
    if not fingerprint:
        return None, "bad fingerprint"
    answer = data.get("answer")
    if not isinstance(answer, str) or answer not in ("yes", "no"):
        return None, "bad answer"
    raw_name = data.get("name")
    name = signing.clean_name(raw_name)
    if name is None and answer == "no" and (raw_name is None or (
            isinstance(raw_name, str) and len(raw_name) <= signing.NAME_MAX)):
        name = ""  # ruling S7: saying no needs no name; a name given is still checked
    if name is None:
        return None, "bad name"
    phone = data.get("phone", "")
    if not signing.valid_phone(phone):
        return None, "bad phone"
    # The language the page read the terms in (optional; anything else is ignored), so the
    # agreement can show both languages.
    lang = data.get("lang")
    lang = lang if isinstance(lang, str) and lang in SIGN_LANGS else ""
    return {"fingerprint": fingerprint, "answer": answer, "name": name, "phone": phone, "lang": lang}, None


def sign_with_token(token: str, fingerprint: str, answer: str, name: str, phone: str,
                    caller: str | None = None, lang: str = "") -> tuple[int, dict, dict | None]:
    """Use the token up and save the other side's answer: (status code, body, saved receipt).
    `caller` is the poster's owner cookie: the borrower's own browser can't answer for the
    other side (the token stays usable for the other person's phone)."""
    if not signing.valid_token(token):
        return 410, GONE, None
    store = get_store()
    found = store.peek_sign_token(token)
    if not found:
        return 410, GONE, None
    problem = sign_problem(store, found, fingerprint)
    if problem:
        return 409, {"error": problem}, None
    if caller and caller == store.owner_of_receipt(found["receipt"]["id"]):
        return 403, {"error": "same browser"}, None
    if store.use_sign_token(token) is None:  # another tap got there first
        return 410, GONE, None
    try:
        signed = store.sign_other(found["receipt"]["id"], fingerprint, answer, name, phone, lang)
    except ValueError:  # answered or replaced in the moment since the check
        return 409, {"error": sign_problem(store, store.peek_sign_token(token) or found) or "already answered"}, None
    body = {"status": signed["status"]}
    if signed["status"] == "signed_both" and signed.get("share_token"):
        # The lender goes on to the same agreement page the borrower opens (its own link, not the sign token).
        body["agreement"] = f"/agreement/{signed['share_token']}"
    return 200, body, signed


@app.get("/sign/{token}")
@app.get("/sign/{token}/")
def sign_page(token: str):
    """The other side's signing page. It reads the token from its own address; nothing
    is checked or used up by opening it."""
    if not SIGN_PAGE.is_file():
        return HTMLResponse("<!doctype html><title>Birbal</title><p>The frontend is not built.</p>",
                            status_code=503, headers=PRIVATE_PAGE)
    return FileResponse(SIGN_PAGE, media_type="text/html", headers=PRIVATE_PAGE)


@app.get("/api/sign/{token}")
async def sign_details(request: Request, token: str, lang: str = "") -> JSONResponse:
    """The terms to sign, for the lender's page. Looking doesn't use the token up."""
    if not signing.valid_token(token):  # can't be ours: answered before any limit is spent
        return JSONResponse(GONE, status_code=410, headers=NO_STORE)
    if not _sign_peek_limiter.allow(_public_key(request)):
        obs.event("sign.refused", step="view", reason="rate limited")
        return JSONResponse({"error": "rate limited"}, status_code=429, headers={**NO_STORE, **RETRY_AFTER})
    status, payload = await asyncio.to_thread(sign_view, token, lang)
    obs.event("sign.view", status=status, reason=payload.get("error"))
    return JSONResponse(payload, status_code=status, headers=NO_STORE)


@app.post("/api/sign/{token}")
async def sign_answer(request: Request, token: str) -> JSONResponse:
    """The other side's yes or no, from their own phone. Uses the token up, saves the
    signature, and tells the borrower's open screens (only that they answered)."""
    if not _same_origin(request):
        return JSONResponse({"error": "cross-site request"}, status_code=403, headers=NO_STORE)
    if not signing.valid_token(token):  # can't be ours: answered before any limit is spent
        return JSONResponse(GONE, status_code=410, headers=NO_STORE)
    if not _sign_limiter.allow(_public_key(request)):
        obs.event("sign.refused", step="answer", reason="rate limited")
        return JSONResponse({"error": "rate limited"}, status_code=429, headers={**NO_STORE, **RETRY_AFTER})
    try:
        data = await request.json()
    except ValueError:
        data = None
    form, error = sign_form(data)
    if error:
        obs.event("sign.refused", step="answer", reason=error)
        return JSONResponse({"error": error}, status_code=400, headers=NO_STORE)
    caller = owner_for(request.cookies.get(OWNER_COOKIE, ""))
    status, payload, signed = await asyncio.to_thread(sign_with_token, token, **form, caller=caller)
    obs.event("sign.answer", status=status, reason=payload.get("error"),
              answer=form["answer"] if signed else None, number_given=bool(form["phone"]))
    if signed is not None:
        owner = await asyncio.to_thread(get_store().owner_of_receipt, signed["id"])
        if owner:
            # Links in the card use each borrower screen's own address, else PUBLIC_URL, else
            # paths: never this request's Host, which the signer's phone chose.
            fallback = signing.public_base({}, "")

            def card_for(base: str) -> dict:
                card = with_speech_ticket(memory.other_side_card(signed, base or fallback))
                return {"type": "result", "confidence": "memory", "whisper": card}

            screens = signing.notify(owner, card_for)
            obs.event("sign.notified", receipt=signed["id"], screens=screens)
    return JSONResponse(payload, status_code=status, headers=NO_STORE)


# --- the agreement page and the public check page -------------------------------------------------
#
# The agreement (/agreement/<share token>) is for the two sides: the borrower's card links to it
# and WhatsApp carries it to the other side. The check page (/check/<fingerprint>) is for anyone:
# it confirms a version by its fingerprint and shows nothing private. Both are built from named
# fields only: a stored receipt carries its salt, share token and the other side's number.

AGREEMENT_PAGE = FRONTEND_DIR / "agreement.html"
NOT_FOUND = {"error": "not found"}
FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
# Per address, with no shared cap: share tokens and fingerprints can't be guessed, so a shared
# cap would only let one visitor lock everyone else out.
PUBLIC_PAGE_PER_MINUTE = 30


def _public_limiter(limit: int, max_keys: int = 10_000) -> stt_wispr.RateLimiter:
    """A limit for the signing and public pages (no paid quota behind them): keyed per address
    with IPv6 grouped by /48 (`_public_key`), no shared cap, and a full table drops the least
    recently seen address rather than refusing every new visitor."""
    return stt_wispr.RateLimiter(limit=limit, window=60, global_limit=None, max_keys=max_keys,
                                 evict_when_full=True)


def make_public_limiters() -> dict[str, stt_wispr.RateLimiter]:
    """Every signing and public-page limiter, by its name in this module (tests make fresh ones)."""
    return {
        "_sign_limiter": _public_limiter(SIGN_POSTS_PER_MINUTE),
        "_sign_peek_limiter": _public_limiter(SIGN_VIEWS_PER_MINUTE),
        "_sign_qr_owner_limiter": _public_limiter(SIGN_QR_PER_MINUTE),
        "_sign_qr_address_limiter": _public_limiter(SIGN_QR_PER_ADDRESS),
        "_agreement_limiter": _public_limiter(PUBLIC_PAGE_PER_MINUTE),
        "_check_limiter": _public_limiter(PUBLIC_PAGE_PER_MINUTE),
    }


_limiters = make_public_limiters()
_sign_limiter = _limiters["_sign_limiter"]
_sign_peek_limiter = _limiters["_sign_peek_limiter"]
_sign_qr_owner_limiter = _limiters["_sign_qr_owner_limiter"]
_sign_qr_address_limiter = _limiters["_sign_qr_address_limiter"]
_agreement_limiter = _limiters["_agreement_limiter"]
_check_limiter = _limiters["_check_limiter"]
# The agreement page loads its own script, styles and fonts and fetches its own API only.
AGREEMENT_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                 "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
                 "form-action 'none'; frame-ancestors 'none'")
SIGNATURE_FIELDS = ("side", "name", "method", "signed_at", "answer")
# Coaching for the borrower, not part of the record both sides hold: the rate to bargain for.
COACHING_FIGURES = {"counter_rate"}


def _finite(value):
    """A figure safe for JSON: no infinities or NaN (shown as not worked out)."""
    return None if isinstance(value, float) and not math.isfinite(value) else value


def agreement_figures(receipt: dict) -> dict:
    """The real cost, from the calculator exactly (loans), and the payment schedule: the first
    and last due dates, counted from the day the version was made. Other kinds of deal would
    show their saved results; receipts are for loans only for now, so they get none."""
    if receipt_kind(receipt) != "loan":
        return {}
    terms = receipt["terms"]
    cost = calculator.deal_cost(terms) or {}
    figures = {k: _finite(v) for k, v in cost.items() if k not in COACHING_FIGURES}
    start = datetime.fromisoformat(receipt["created_at"]).astimezone(memory.IST).date()
    try:
        if cost.get("kind") == "instalment":
            count, period = int(cost["count"]), cost["instalment_period"]
            # Past the calculator's plausibility cap there is no schedule to print.
            if 0 < count <= calculator.MAX_INSTALMENT_COUNT:
                first, last = (calculator.nth_due_date(start, period, k) for k in (1, count))
                if first and last:
                    figures.update(first_due=first.isoformat(), last_due=last.isoformat())
        elif cost.get("kind") == "interest" and not cost.get("months_assumed"):
            months = cost.get("months")
            if isinstance(months, (int, float)) and float(months).is_integer() and 0 < months <= 600:
                figures["repay_by"] = calculator.add_months(start, int(months)).isoformat()
    except (OverflowError, ValueError):  # a date past year 9999: the dates are left out
        pass
    return figures


def agreement_view(receipt: dict, base: str, deal: dict | None = None) -> dict:
    """What the agreement page shows: exactly these fields. The other side's name is here
    (both sides hold this link), their number never is."""
    kind = receipt_kind(receipt)
    lang = receipt["lang"]
    signatures = [{k: s.get(k, "") for k in SIGNATURE_FIELDS} for s in receipt.get("signatures", [])]
    other_lang = next((s.get("lang") for s in receipt.get("signatures", [])
                       if s.get("side") == "other" and s.get("lang")), "")
    both = kind == "loan" and other_lang in SIGN_LANGS and other_lang != lang
    tfp = receipt.get("terms_fingerprint") or ""
    return {
        "version": receipt["version"],
        "status": receipt.get("status") or "legacy",
        "kind": kind,
        "lang": lang,
        "readback": receipt["readback_text"],
        "terms": {k: receipt["terms"][k] for k in RECEIPT_TERM_KEYS if k in receipt["terms"]},
        "figures": agreement_figures(receipt),
        "signatures": signatures,
        "check_url": f"{base}/check/{tfp}" if tfp else None,
        "created_at": receipt["created_at"],
        # Both languages when the other side's page read the terms in another one.
        "other_lang": other_lang if both else None,
        "other_readback": whispers.readback(receipt["terms"], other_lang) if both else None,
        # Added from the borrower's phone after the fact; not part of what was signed.
        "recording": memory.recording_view(deal),
    }


@app.get("/agreement/{share_token}")
@app.get("/agreement/{share_token}/")
def agreement_page(share_token: str):
    """The agreement page. It reads the share token from its own address and asks the API."""
    if not AGREEMENT_PAGE.is_file():
        return HTMLResponse("<!doctype html><title>Birbal</title><p>The frontend is not built.</p>",
                            status_code=503, headers=PRIVATE_PAGE)
    return FileResponse(AGREEMENT_PAGE, media_type="text/html",
                        headers={**PRIVATE_PAGE, "Content-Security-Policy": AGREEMENT_CSP,
                                 "X-Content-Type-Options": "nosniff"})


@app.get("/api/agreement/{share_token}")
async def agreement_details(request: Request, share_token: str) -> JSONResponse:
    """The agreed version, for the agreement page: anyone holding the share link."""
    if not signing.valid_token(share_token):  # can't be ours: answered before any limit is spent
        return JSONResponse(NOT_FOUND, status_code=404, headers=PRIVATE_PAGE)
    if not _agreement_limiter.allow(_public_key(request)):
        obs.event("agreement.view", status=429)
        return JSONResponse({"error": "rate limited"}, status_code=429, headers={**PRIVATE_PAGE, **RETRY_AFTER})
    receipt = await asyncio.to_thread(get_store().receipt_by_share_token, share_token)
    if receipt is None:
        obs.event("agreement.view", status=404)
        return JSONResponse(NOT_FOUND, status_code=404, headers=PRIVATE_PAGE)
    obs.event("agreement.view", status=200, version=receipt["version"], state=receipt.get("status"))
    deal = await asyncio.to_thread(get_store().deal_by_id, receipt["deal_id"])
    view = agreement_view(receipt, signing.public_base(request.headers, str(request.base_url)), deal)
    return JSONResponse(view, headers=PRIVATE_PAGE)


# The check page's look: the poster's navy on cream, its condensed face for the status.
CHECK_STYLE = (
    "@font-face{font-family:Anton;src:url(/fonts/Anton.woff2) format('woff2');unicode-range:U+0000-024F}"
    "@font-face{font-family:Hind;src:url(/fonts/Hind-Regular.woff2) format('woff2')}"
    "@font-face{font-family:'Hind Siliguri';src:url(/fonts/HindSiliguri-Regular.woff2) format('woff2');"
    "unicode-range:U+0980-09FF,U+200C-200D,U+25CC}"
    "html{background:#F3EEE3;color:#22285A;font:18px/1.5 Hind,'Hind Siliguri',system-ui,sans-serif}"
    "body{margin:0}main{max-width:480px;margin:0 auto;padding:24px 16px 48px}"
    ".mark{font:34px/1 Anton,Impact,sans-serif;text-transform:uppercase;margin:0}"
    ".stop{display:inline-block;width:.2em;height:.2em;background:#B9423A;margin-left:.06em}"
    ".label{font:600 12px/1.4 ui-monospace,monospace;letter-spacing:.14em;text-transform:uppercase;"
    "color:#565C7E;margin:20px 0 4px}"
    ".card{background:#FCFAF5;border:1px solid #D9D1BE;border-radius:10px;box-shadow:4px 5px 0 0 rgba(34,40,90,.14);"
    "padding:16px;margin-top:12px}"
    ".status{font:32px/1.1 Anton,'Baloo 2',Hind,'Hind Siliguri',Impact,sans-serif;text-transform:uppercase;margin:4px 0}"
    ".both{color:#2E7A4E}.refused{color:#B9423A}.one,.old{color:#22285A}"
    "p{margin:0}.en{color:#565C7E;font-size:16px;margin-top:2px}.note{margin-top:16px;color:#565C7E;font-size:16px}"
)
CHECK_STYLE_HASH = base64.b64encode(hashlib.sha256(CHECK_STYLE.encode()).digest()).decode()
CHECK_CSP = (f"default-src 'none'; style-src 'sha256-{CHECK_STYLE_HASH}'; font-src 'self'; "
             "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
CHECK_HEADERS = {**PRIVATE_PAGE, "Content-Security-Policy": CHECK_CSP, "X-Content-Type-Options": "nosniff"}
CHECK_TONE = {"signed_both": "both", "lender_refused": "refused", "borrower_only": "one", "legacy": "old"}


def check_page_lines(status: str, lang: str) -> dict | None:
    """The check page's words for a status, in one language; None for a status it doesn't know."""
    lines = whispers.CHECK_PAGE[whispers.template_lang(lang)]
    return {**lines, "status": lines[status]} if status in CHECK_TONE else None


def _check_html(lang: str, body: str) -> str:
    lang = whispers.template_lang(lang)
    title = whispers.CHECK_PAGE[lang]["title"]
    return (f'<!doctype html><html lang="{html.escape(lang)}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="robots" content="noindex, nofollow"><meta name="referrer" content="no-referrer">'
            f"<title>Birbal: {html.escape(title)}</title><style>{CHECK_STYLE}</style></head>"
            '<body><main><p class="mark">Birbal<span class="stop"></span></p>'
            f"{body}</main></body></html>")


def _check_message(key: str, status_code: int) -> HTMLResponse:
    """A not-found or busy page, in Hinglish and English. It never repeats the address."""
    lines = [whispers.CHECK_PAGE["hi-Latn"][key], whispers.CHECK_PAGE["en"][key]]
    body = (f'<p class="label">{html.escape(whispers.CHECK_PAGE["hi-Latn"]["title"])}</p>'
            f'<div class="card"><p>{html.escape(lines[0])}</p><p class="en" lang="en">{html.escape(lines[1])}</p></div>')
    headers = {**CHECK_HEADERS, **RETRY_AFTER} if status_code == 429 else CHECK_HEADERS
    return HTMLResponse(_check_html("hi-Latn", body), status_code=status_code, headers=headers)


def check_page_html(receipt: dict, recording: bool = False) -> str | None:
    """Version, status and date: nothing else of the receipt. In its language, with English
    underneath. Every value is escaped."""
    status = receipt.get("status") or "legacy"
    lang = whispers.template_lang(receipt["lang"])
    shown = check_page_lines(status, lang)
    if shown is None:
        return None
    made = datetime.fromisoformat(receipt["created_at"]).astimezone(memory.IST).date()
    version = str(int(receipt["version"]))

    def lines(code: str) -> list[str]:
        words = check_page_lines(status, code)
        return [words["version"].format(version=version), words["status"],
                words["unchanged"].format(date=whispers.format_date(made, code)), words["note"],
                words["recording_yes" if recording else "recording_no"]]

    own = lines(lang)
    english = lines("en") if lang != "en" else None

    def sub(i: int) -> str:  # the English line, unless it reads the same ("Version 1")
        if not english or english[i] == own[i]:
            return ""
        return f'<p class="en" lang="en">{html.escape(english[i])}</p>'

    body = (f'<p class="label">{html.escape(shown["title"])}</p>'
            f'<div class="card"><p class="label">{html.escape(own[0])}</p>{sub(0)}'
            f'<p class="status {CHECK_TONE[status]}">{html.escape(own[1])}</p>{sub(1)}'
            f"<p>{html.escape(own[2])}</p>{sub(2)}<p>{html.escape(own[4])}</p>{sub(4)}</div>"
            f'<p class="note">{html.escape(own[3])}</p>{sub(3)}')
    return _check_html(lang, body)


@app.get("/check/{fingerprint}")
@app.get("/check/{fingerprint}/")
async def check_page(request: Request, fingerprint: str) -> HTMLResponse:
    """Anyone can confirm a version by its fingerprint: its number, who has signed, and the
    date since which it is unchanged. No name, number, amount or other term."""
    if not FINGERPRINT.fullmatch(fingerprint):  # 404 before any lookup or limit
        return _check_message("not_found", 404)
    if not _check_limiter.allow(_public_key(request)):
        obs.event("check.view", status=429)
        return _check_message("busy", 429)
    receipt = await asyncio.to_thread(get_store().receipt_by_fingerprint, fingerprint)
    deal = await asyncio.to_thread(get_store().deal_by_id, receipt["deal_id"]) if receipt else None
    page = check_page_html(receipt, bool(deal and deal.get("recording_sha256"))) if receipt else None
    if page is None:
        obs.event("check.view", status=404)
        return _check_message("not_found", 404)
    obs.event("check.view", status=200, version=receipt["version"], state=receipt.get("status"))
    return HTMLResponse(page, headers=CHECK_HEADERS)


def without_quotes(deal: dict) -> dict:
    """The deal without any term's `quote` (heard words), which is never kept."""
    if not isinstance(deal.get("terms"), list):
        return deal
    return {**deal, "terms": [{k: v for k, v in t.items() if k != "quote"} if isinstance(t, dict) else t
                              for t in deal["terms"]]}


def new_session(owner: str | None) -> dict:
    """A live session; with an owner cookie, the deal heard so far is restored."""
    sid = uuid.uuid4().hex
    session = {"id": sid, "owner": owner or sid, "has_owner_cookie": bool(owner),
               "lang": "hi-Latn", "deal": {}, "memory": {}, "history": []}
    saved = get_store().load_live(owner, LIVE_DEAL_KEPT) if owner else None
    if saved:
        session["deal"] = without_quotes(saved["deal"]) if isinstance(saved.get("deal"), dict) else {}
        session["memory"] = saved.get("memory") if isinstance(saved.get("memory"), dict) else {}
    return session


def save_session(session: dict) -> None:
    """Keep the deal heard so far (terms and receipt-flow state, never words)."""
    if session.get("has_owner_cookie"):
        deal = without_quotes({k: v for k, v in (session.get("deal") or {}).items() if k != "source_spans"})
        get_store().save_live(session["owner"], {"deal": deal, "memory": session.get("memory") or {}})


def ai_turn(session: dict, text: str) -> dict:
    """The phrase as heard; the agent's answer and cards follow over the socket."""
    return {"type": "result", "transcript": text,
            "highlights": interim_highlights(text, session["lang"]),
            "deal": public_deal(session.get("deal") or {}), "confidence": "ask",
            "whisper": None, "timings": {}, "server_ms": 0}


CALL_LOCKED = {"utterance", "receipt", "confirm", "sign_qr", "ask", "reset", "lang", "focus", "recording"}


def handle_and_save(session: dict, msg: dict) -> dict | None:
    """Handle a message, and save the deal before the reply goes out, so a reload
    straight after a whisper still finds it. While this owner has a live phone call, a screen
    never changes the deal (the call owns it): it gets a calm notice and nothing is saved."""
    if (msg.get("type") in CALL_LOCKED and session.get("channel") != "phone"
            and phone.calls.live(session["owner"])):
        if msg.get("type") == "recording":  # answered as a recording, so the app stops resending it
            return {"type": "recording", "id": msg.get("id"), "status": "refused"}
        return {"type": "result", "id": msg.get("id"), "transcript": "", "highlights": [],
                "deal": public_deal(session.get("deal") or {}), "confidence": "call_on",
                "whisper": whispers.compose_notice("call_on", session["lang"]), "timings": {}, "server_ms": 0}
    reply = handle_message(session, msg)
    if msg.get("type") not in ("hello", "lang", "interim"):
        save_session(session)
    return reply


def clean_fingerprint(value) -> str | None:
    """A fingerprint as the client sent it: lowercased, and only if it is 64 hex characters."""
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    return value if len(value) == 64 and all(c in "0123456789abcdef" for c in value) else None


def remember(session: dict, role: str, text: str | None) -> None:
    """Recent turns for the AI, so it doesn't ask what was already answered. Any
    "[event ...]" in heard words is cut out: only the app writes events (`note_event`)."""
    _append_history(session, role, notes.strip_event_marker(text or ""))


def _append_history(session: dict, role: str, text: str) -> None:
    if text and text.strip():
        history = session.setdefault("history", [])
        history.append((role, text.strip()[:MAX_UTTERANCE_CHARS]))
        del history[:-2 * HISTORY_TURNS]


EVENT_MARK = notes.EVENT_MARK


def note_event(session: dict, text: str) -> None:
    """Tell the AI something that happened on the screen (not said aloud), as a line in
    the recent turns, e.g. that the user confirmed the receipt with three taps."""
    _append_history(session, "user", f"{EVENT_MARK} {text}")


_SHA256 = re.compile(r"[0-9a-f]{64}")


def recording_fingerprint(session: dict, msg: dict) -> str:
    """The fingerprint of the deal's recording: on the saved deal ("saved"), or held with the
    session until the borrower's taps save it ("waiting"). Set once, never replaced ("refused");
    the same hash sent again (its answer was lost) gets the same answer."""
    sha, seconds = msg.get("sha256"), msg.get("seconds")
    mem = session.setdefault("memory", {})
    status = "refused"
    if (isinstance(sha, str) and _SHA256.fullmatch(sha) and type(seconds) is int
            and 1 <= seconds <= 3600):
        deal_id = mem.get("receipt_deal_id")
        deal = get_store().deal(session["owner"], deal_id) if deal_id else None
        if deal:
            same = deal.get("recording_sha256") == sha
            status = "saved" if same or get_store().set_recording(session["owner"], deal_id, sha, seconds) else "refused"
        elif (mem.get("recording") or {}).get("sha256") == sha:
            status = "waiting"
        elif not mem.get("recording"):
            mem["recording"] = {"sha256": sha, "seconds": seconds}
            status = "waiting"
    obs.event("recording.in", s=obs.safe_id(session.get("id")), status=status,
              fp=sha[:8] if isinstance(sha, str) and _SHA256.fullmatch(sha) else "?")
    return status


def handle_message(session: dict, msg: dict) -> dict | None:
    """One client message -> one reply (or None). Kept free of I/O for testing.

    Messages in:  {"type": "hello"|"lang", "lang": "hi-Latn"}
                  {"type": "interim", "text": "..."}      partial speech, highlights only
                  {"type": "utterance", "text": "...", "id": 7}   final phrase
                  {"type": "receipt"}                      "Make receipt" button
                  {"type": "confirm", "who": "user", "method": "triple_tap", "fingerprint": "<64 hex>"}
                                                       the borrower's three taps on the read-back
                                                       (on a phone call: "method": "keypad", 1 pressed three times)
                  {"type": "sign_qr", "deal_id": 3}        a new QR for the other side to sign
                  {"type": "focus", "deal_id": 3}          payments/balance refer to this deal
                  {"type": "reset"}                        start a new deal
                  {"type": "recording", "sha256": "<64 hex>", "seconds": 600}
                                                       the fingerprint of the deal's recording (the
                                                       Android app; the audio stays on the phone)
    """
    kind = msg.get("type")
    if kind in ("hello", "lang"):
        lang = str(msg.get("lang", ""))
        if lang == "auto":  # reply in whichever language each phrase is spoken in
            session["auto"] = True
        elif _LANG_CODE.match(lang):
            session["lang"] = lang
            session["auto"] = False
        if kind == "hello" and session.get("has_owner_cookie"):
            ensure_demo_deals(session["owner"])
        ready = {"type": "ready", "lang": session["lang"], "auto": bool(session.get("auto")),
                 "session_id": session["id"]}
        if kind == "hello":  # a screen opened or reloaded mid-call must lock itself
            ready["call"] = phone.calls.live(session["owner"]) and session.get("channel") != "phone"
        if kind == "hello" and session.get("deal"):  # a deal restored after a reload
            ready["deal"] = public_deal(session["deal"])
            ready["heard"] = whisper_heard(session)
        if kind == "hello":
            # A read-back was open before the reload: show it again with its tap button
            # (its fingerprint only; the salt stays here), without speaking it again.
            card = memory.open_readback_card(session, get_store())
            if card:
                ready["readback"] = {**card, "speak": None}
        return ready
    if kind == "reset":
        session["deal"] = {}
        session["memory"] = {}
        session["history"] = []
        notes.clear(session["owner"])
        return {"type": "reset"}
    if kind in ("receipt", "confirm"):
        # The borrower's yes: three taps on a screen, or 1 pressed three times on a call (never
        # the other way round). The lender signs elsewhere.
        method = msg.get("method")
        on_phone = session.get("channel") == "phone"
        if kind == "confirm" and (msg.get("who") != "user"
                                  or method != ("keypad" if on_phone else "triple_tap")):
            return None
        intent = "make_receipt" if kind == "receipt" else "tap_user"
        session.setdefault("memory", {})
        card = memory.handle(intent, "", session, get_store(), again=kind == "receipt",
                             fingerprint=msg.get("fingerprint"),
                             method="keypad" if kind == "confirm" and on_phone else "triple_tap")
        if card and card.get("event") == "receipt_user_signed":
            how = "by pressing 1 three times on the call" if on_phone else "with three taps"
            note_event(session, f"The user confirmed version {card['receipt']['version']} {how}.")
            attach_sign_qr(session, card)
        return {"type": "result", "id": msg.get("id"), "transcript": "", "highlights": [],
                "deal": public_deal(session.get("deal", {})), "confidence": "memory",
                "whisper": card, "timings": {}, "server_ms": 0}
    if kind == "recording":
        return {"type": "recording", "id": msg.get("id"), "status": recording_fingerprint(session, msg)}
    if kind == "sign_qr":  # "Naya QR": a fresh link for the receipt waiting for the other side
        try:
            deal_id = int(msg["deal_id"]) if "deal_id" in msg else None
        except (TypeError, ValueError):
            deal_id = None
        session.setdefault("memory", {})
        card = memory.sign_qr_card(session, get_store(), deal_id)
        if card.get("event") == "receipt_sign_qr":
            # The address first, so made-up owners can't fill the per-owner table from one address.
            if (_sign_qr_address_limiter.allow(session.get("client_key") or "unknown")
                    and _sign_qr_owner_limiter.allow(session["owner"])):
                attach_sign_qr(session, card)
            else:
                obs.event("sign.qr", made=False, reason="rate limited")
                card = memory.qr_wait_card(session)
        return {"type": "result", "id": msg.get("id"), "transcript": "", "highlights": [],
                "deal": public_deal(session.get("deal", {})), "confidence": "memory",
                "whisper": card, "timings": {}, "server_ms": 0}
    if kind == "ask":  # My deals buttons: "Kitna baaki?" / "Play receipt" for one deal
        intent = msg.get("intent")
        if intent not in ("get_balance", "play_receipt"):
            return None
        try:
            deal_id = int(msg.get("deal_id"))
        except (TypeError, ValueError):
            return None
        session.setdefault("memory", {})
        if get_store().deal(session["owner"], deal_id):
            session["memory"]["active_deal_id"] = deal_id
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
    text = notes.strip_event_marker(str(msg.get("text", ""))[:MAX_UTTERANCE_CHARS]).strip()
    if kind == "interim":
        return {"type": "highlight", "highlights": interim_highlights(text, session["lang"])} \
            if text else None
    if kind == "utterance" and text:
        # With an AI key the agent hears every phrase (main.py streams its answer);
        # without one, the rules and templates do the job. A yes or no to what Birbal
        # is waiting for (receipt read-back, payment received?) always goes to the rules.
        # With Auto picked, reply in the language that was spoken; a picked language is kept.
        heard_lang = detect_language(text, session["lang"]) if session.get("auto") else session["lang"]
        switched = heard_lang != session["lang"]
        session["lang"] = heard_lang
        waiting = memory.answers_waiting_question(text, session["lang"], session.get("memory") or {},
                                                  ai=agent.available())
        # Demo script lines go to the rules: they play exactly as written and tested. The
        # non-loan demos (`demo_ai`) are the exception: only the AI can run them, so without
        # an AI key (or MONEY_KINDS=all) they get a "needs an AI key" card.
        if msg.get("demo") and msg.get("demo_ai") and not (agent.available() and agent.all_kinds_on()):
            # With a key but MONEY_KINDS not "all", the card says it is off on this server.
            card = whispers.compose_needs_ai(session["lang"], kinds_off=agent.available())
            return {"type": "result", "id": msg.get("id"), "transcript": text, "highlights": [],
                    "deal": public_deal(session.get("deal") or {}), "confidence": "needs_ai",
                    "whisper": card, "timings": {}, "server_ms": 0}
        use_ai = agent.available() and not waiting and (not msg.get("demo") or bool(msg.get("demo_ai")))
        reply = None
        if (use_ai and session.get("channel") == "phone" and not (session.get("memory") or {}).get("flow")
                and agent.is_loan_kind((session.get("deal") or {}).get("kind"))):
            # On a call a slow answer is dead air (decided 8 Dec 2026): the rules answer at
            # once when they have something to say; the AI hears only the rest, with the
            # deal as it was before the rules looked.
            before = copy.deepcopy({"deal": session.get("deal") or {}, "memory": session.get("memory") or {}})
            reply = run_live(session, text)
            if reply.get("whisper"):
                use_ai = False
            else:
                session["deal"], session["memory"], reply = before["deal"], before["memory"], None
        if reply is None:
            reply = ai_turn(session, text) if use_ai else run_live(session, text)
        reply["id"] = msg.get("id")
        if switched:
            reply["lang"] = heard_lang  # the browser switches its picker and voice too
        return reply
    return None


# AI questions cost money: per address and in total, like the Wispr tokens.
_ask_limiter = stt_wispr.RateLimiter(limit=20, window=60, global_limit=120)


def whisper_heard(session: dict) -> str | None:
    return whispers.heard_summary(session["deal"], session["lang"])


async def stream_ask(transport: "Transport", session: dict, text: str, msg_id, ai_only: bool = False,
                     followup: dict | None = None) -> str:
    """Stream the agent's answer token by token. The cards its tools showed go out
    just before the answer ends. If no AI provider answers (rate limit, outage), the
    rules handle the phrase instead, so Birbal never goes silent. The rules read only
    loans: for a deal of another kind (or a non-loan demo line, `ai_only`) a calm
    "can't work this out right now" card is sent instead. `followup`: a web search that
    came back, answered with its results; if that fails, Birbal says no answer came.
    Returns what it said."""
    s, u = obs.short(session["id"]), obs.safe_id(msg_id)
    ip = transport.client_ip
    said, failed = "", True
    if _ask_limiter.allow(stt_wispr.client_key(ip)):
        async for event in agent.stream_answer(session, text, get_store(), log_id=(s, u), followup=followup):
            if event["type"] == "ask_sentence":
                event = with_speech_ticket({**event, "lang": session["lang"]})
            if event["type"] != "ask_end":
                await transport.send_json({**event, "id": msg_id})
                continue
            if event.get("error"):
                break
            failed = False
            spoken = [event.get("text") or ""]
            for card in event.pop("cards", []):
                spoken.append(card.get("speak") or "")
                await transport.send_json(card_result(session, card, msg_id, event.get("ms", 0)))
            said = " ".join(x for x in spoken if x)
            await transport.send_json({**event, "id": msg_id})
    else:
        obs.event("ask.limited", s=s, u=u)
    if failed and (followup is not None or ai_only
                   or not agent.is_loan_kind((session.get("deal") or {}).get("kind"))):
        obs.event("ask.unavailable", s=s, u=u)
        event = "search_failed" if followup is not None else "ai_unavailable"
        reply = {"type": "result", "id": msg_id, "transcript": "", "highlights": [],
                 "deal": public_deal(session.get("deal") or {}), "confidence": "ai_unavailable",
                 "whisper": with_speech_ticket(whispers.compose_notice(event, session["lang"])),
                 "timings": {}, "server_ms": 0}
        await transport.send_json(reply)
        await transport.send_json({"type": "ask_end", "id": msg_id, "text": "", "provider": None,
                                   "error": "ai unavailable", "cards": []})
        said = reply["whisper"]["speak"]
    elif failed:
        obs.event("ask.rules_fallback", s=s, u=u)
        reply = await asyncio.to_thread(run_live, session, text)
        reply["id"] = msg_id
        w = reply.get("whisper") or {}
        obs.event("rules.out", s=s, u=u, confidence=reply.get("confidence"),
                  card=w.get("event") or w.get("type"), missing=w.get("missing"),
                  deal=[k for k in reply.get("deal", {}) if k != "source_spans"], text=w.get("headline"))
        with_speech_ticket(reply.get("whisper"))
        await transport.send_json(reply)
        await transport.send_json({"type": "ask_end", "id": msg_id, "text": "", "provider": None,
                                   "error": "ai unavailable", "cards": []})
        said = (reply.get("whisper") or {}).get("speak") or ""
    return said


def card_result(session: dict, card: dict, msg_id, ms) -> dict:
    """A card a tool showed, sent like a rules-path result."""
    return {"type": "result", "id": msg_id, "transcript": "", "highlights": [],
            "deal": public_deal(session.get("deal") or {}), "confidence": "sure",
            "whisper": with_speech_ticket(card), "heard": whisper_heard(session),
            "timings": {}, "server_ms": ms}


def phrase_key(text: str) -> str:
    """Two phrases are the same if they read the same after normalising (case,
    punctuation, Indian digits): "Kitna baaki hai?" and "kitna baaki hai"."""
    from .parser.text import normalize, tokenize

    return " ".join(t for t in tokenize(normalize(str(text))) if any(c.isalnum() for c in t))


class Pushed(NamedTuple):
    """A message for this screen from elsewhere (the other side signing), not from the client."""
    message: dict


class SearchBack(NamedTuple):
    """A web search started in the background came back: answer its question now."""
    job: dict


MAX_MERGED_PHRASES = 3   # distinct phrases sent to the AI together
MAX_GROUP = 10           # utterances taken from the queue at once; the rest wait
MAX_INBOX = 64           # messages queued while an answer streams; the reader waits beyond
MAX_MESSAGE_CHARS = 8192  # one client message; a real phrase is well under 2,000


def take_waiting_utterances(first: dict, backlog: "collections.deque") -> list[dict]:
    """The utterance being handled plus those that queued up behind it (said while the
    AI was still answering), up to the next non-utterance message. Interim (partial)
    text in between is stale and dropped."""
    group = [first]
    while backlog and len(group) < MAX_GROUP:
        nxt = backlog[0]
        if nxt.get("type") == "interim":
            backlog.popleft()
        elif nxt.get("type") == "utterance":
            group.append(backlog.popleft())
        else:
            break
    return group


def plan_group(group: list[dict], last_key: str | None) -> tuple[dict | None, str, list[dict]]:
    """For utterances that queued up while the AI was busy: (the one to answer, the text
    the AI gets, the rest to acknowledge without an answer). Repeats of a phrase are
    dropped (one answer, not one per repeat); repeats of the phrase just answered get
    no new answer at all; distinct phrases go to the AI together."""
    distinct: list[dict] = []
    seen = {last_key} if last_key else set()
    for m in group:
        key = m.get("_key") or phrase_key(m.get("text", ""))
        if key and key not in seen:
            seen.add(key)
            distinct.append(m)
    if not distinct:
        return None, "", group
    main = distinct[-1]
    texts = [str(m.get("text", ""))[:MAX_UTTERANCE_CHARS].strip() for m in distinct[-MAX_MERGED_PHRASES:]]
    rest = [m for m in group if m is not main]
    return main, " … ".join(t for t in texts if t)[: MAX_UTTERANCE_CHARS * MAX_MERGED_PHRASES], rest


@app.websocket("/ws")
async def live_socket(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    if origin and urlparse(origin).netloc != websocket.headers.get("host"):
        await websocket.close(code=1008)  # another site's page can't drive this socket
        return
    await websocket.accept()
    owner = owner_for(websocket.cookies.get(OWNER_COOKIE, ""))
    session = await asyncio.to_thread(new_session, owner)
    # Where the other side's phone will reach this app, for the sign link in the QR.
    session["public_base"] = signing.public_base(websocket.headers, str(websocket.base_url))
    session["client_key"] = _public_key(websocket)  # for the new-QR limit
    s = obs.short(session["id"])
    obs.event("ws.connect", s=s, returning=bool(owner),
              restored=[k for k in session["deal"] if k != "source_spans"])
    await converse(WebSocketTransport(websocket), session, screen=True)


class Transport(Protocol):
    """What the conversation loop talks through: a browser's WebSocket or a phone call."""
    client_ip: str

    async def receive(self) -> str | None:
        """The next client message as text; None when closed. A binary frame is ""."""

    async def send_json(self, message: dict) -> None: ...


class WebSocketTransport:
    """The browser's /ws as a Transport."""

    def __init__(self, websocket: WebSocket) -> None:
        self.websocket = websocket
        self.client_ip = client_ip(websocket)

    async def receive(self) -> str | None:
        event = await self.websocket.receive()
        if event["type"] == "websocket.disconnect":
            return None
        text = event.get("text")
        return text if isinstance(text, str) else ""  # binary frame: a bad message

    async def send_json(self, message: dict) -> None:
        try:
            await self.websocket.send_json(message)
        except (RuntimeError, OSError) as err:  # the page closed or reloaded mid-answer
            raise WebSocketDisconnect() from err


async def converse(transport: Transport, session: dict, *, screen: bool) -> None:
    """The conversation loop, shared by the browser (/ws, `screen=True`) and the phone
    call (`screen=False`: no screen to push the other side's signature to)."""
    s = obs.short(session["id"])
    count = 0
    # A reader task keeps taking messages while an AI answer streams, so phrases said in
    # the meantime queue up here and are handled together, not one AI call each.
    inbox: asyncio.Queue = asyncio.Queue(maxsize=MAX_INBOX)  # bounded: the reader waits when full
    backlog: collections.deque = collections.deque()
    closed = asyncio.Event()  # set when the socket ends, whatever the reason
    # The other side answering on their phone (POST /api/sign) arrives here for this owner.
    outbox: asyncio.Queue = asyncio.Queue(maxsize=16)
    pushes: collections.deque = collections.deque()
    # This screen's own address: links in what it is told later point here (never at the
    # address the other side's phone used).
    # A phone call has no screen (screen=False): it neither registers nor handles pushes.
    stop_hearing = (signing.register(session["owner"], outbox, session.get("public_base") or "")
                    if screen else (lambda: None))
    # Web searches run in the background (agent.start_search); each one that comes back
    # waits here and is answered in turn, never over an answer being given.
    followups: asyncio.Queue = asyncio.Queue()
    session["followups"] = followups
    searches_answered = 0

    async def reader() -> None:
        try:
            while True:
                text = await transport.receive()
                if text is None:  # closed
                    break
                await inbox.put(text)  # a binary frame arrives as "": a bad message
        except Exception:  # never leave the handler waiting on a reader that died
            pass
        finally:
            closed.set()

    def parsed(raw: str) -> dict | None:
        """A client message cut down to the fields we use, each bounded, so what waits
        in the queue stays small whatever a client sends."""
        if len(raw) > MAX_MESSAGE_CHARS:  # far beyond any real phrase: a bad message
            return None
        try:
            raw_msg = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(raw_msg, dict):
            return None
        msg = {}
        for field in ("type", "lang", "intent", "who", "method"):
            if isinstance(raw_msg.get(field), str):
                msg[field] = raw_msg[field][:32]
        if raw_msg.get("demo") is True:  # a demo script line: answered by the rules
            msg["demo"] = True
            if raw_msg.get("demo_ai") is True:  # a non-loan demo: the AI answers it
                msg["demo_ai"] = True
        for field in ("id", "deal_id"):
            value = raw_msg.get(field)
            if isinstance(value, (int, str)) and not isinstance(value, bool):
                msg[field] = value if isinstance(value, int) else value[:32]
        fp = clean_fingerprint(raw_msg.get("fingerprint"))
        if fp:
            msg["fingerprint"] = fp  # the read-back's fingerprint a triple tap carries
        if isinstance(raw_msg.get("sha256"), str):  # a recording's fingerprint, checked later
            msg["sha256"] = raw_msg["sha256"][:65]
        seconds = raw_msg.get("seconds")
        if type(seconds) is int:
            msg["seconds"] = seconds
        if "text" in raw_msg:  # bounded once, before anything compares or merges it
            # An "[event ...]" in heard words is cut out here, once, before any consumer
            # (rules, AI, history, logs) sees the phrase: only the app writes events.
            msg["text"] = notes.strip_event_marker(str(raw_msg["text"])[:MAX_UTTERANCE_CHARS])
            msg["_key"] = phrase_key(msg["text"])
        return msg

    async def next_message() -> dict | Pushed | SearchBack | str | None:
        if pushes:
            return Pushed(pushes.popleft())
        if not outbox.empty():
            return Pushed(outbox.get_nowait())
        if not followups.empty():
            return SearchBack(followups.get_nowait())
        if backlog:
            item = backlog.popleft()
            return "bad" if item.get("type") == "_bad" else item
        while inbox.empty():
            if closed.is_set():
                return None
            getter = asyncio.ensure_future(inbox.get())
            pushed = asyncio.ensure_future(outbox.get())
            back = asyncio.ensure_future(followups.get())
            ended = asyncio.ensure_future(closed.wait())
            done, _ = await asyncio.wait({getter, pushed, back, ended}, return_when=asyncio.FIRST_COMPLETED)
            ended.cancel()
            if pushed in done:
                pushes.append(pushed.result())
            else:
                pushed.cancel()  # a cancelled Queue.get leaves its item in the queue
            if back in done:
                if getter in done:  # keep the phrase: it is handled next
                    backlog.append(parsed(getter.result()) or {"type": "_bad"})
                else:
                    getter.cancel()
                return SearchBack(back.result())
            back.cancel()
            if getter in done:
                return parsed(getter.result()) or "bad"
            getter.cancel()
            if pushes:
                return Pushed(pushes.popleft())
        return parsed(inbox.get_nowait()) or "bad"

    async def send_pushed(message: dict) -> None:
        """The other side answered on their phone: show it, and tell the AI as an event."""
        if message.get("via") == "phone":  # the call's own messages: show them, nothing more
            if message.get("type") == "call_ended":
                # The call owned the deal: take its copy, so this screen's older one can't be saved over it.
                fresh = await asyncio.to_thread(new_session, session["owner"] if session.get("has_owner_cookie") else None)
                session["deal"], session["memory"] = fresh["deal"], fresh["memory"]
            await transport.send_json(message)
            return
        w = message.get("whisper") or {}
        version = (w.get("receipt") or {}).get("version")
        if w.get("event") == "receipt_signed_both":
            note_event(session, f"The other side signed version {version} on their own phone.")
        elif w.get("event") == "receipt_lender_refused":
            note_event(session, f"The other side said no to version {version} on their own phone; "
                                "the receipt stays saved with the user's confirmation only.")
        obs.event("sign.pushed", s=s, card=w.get("event"))
        await transport.send_json(message)

    reader_task = asyncio.create_task(reader())
    last_key: str | None = None  # the phrase last answered, so its repeats aren't answered again
    try:
        while True:
            msg = await next_message()
            if msg is None:
                raise WebSocketDisconnect()
            if isinstance(msg, Pushed):
                await send_pushed(msg.message)
                continue
            if isinstance(msg, SearchBack):
                searches_answered += 1
                try:
                    said = await stream_ask(transport, session, msg.job["question"], f"w{searches_answered}",
                                            followup=msg.job)
                finally:
                    session["searches_open"] = max(0, agent.searches_open(session) - 1)
                remember(session, "assistant", said)
                await asyncio.to_thread(save_session, session)  # a result worked out from the web
                continue
            if msg == "bad":
                await transport.send_json({"type": "error", "error": "bad message"})
                continue
            kind = msg.get("type")
            ai_text = None
            if kind == "utterance" and agent.available() and (not msg.get("demo") or (msg.get("demo_ai") and agent.all_kinds_on())):
                # What arrived while we were busy, up to MAX_INBOX in all: the queue and
                # this backlog together stay bounded (the reader waits when the queue fills).
                while not inbox.empty() and len(backlog) < MAX_INBOX:
                    item = parsed(inbox.get_nowait())
                    backlog.append(item if item is not None else {"type": "_bad"})
                group = take_waiting_utterances(msg, backlog)
                main, ai_text, _ = plan_group(group, last_key)
                for i, other in enumerate(group):  # acknowledged, so screen and demo never wait
                    if other is main:
                        continue
                    key = other.get("_key", "")
                    # Show a skipped phrase once: never a repeat of what was or is being answered.
                    answered = {last_key, main.get("_key") if main else None}
                    shown = key not in answered and all(m.get("_key") != key for m in group[i + 1:])
                    await transport.send_json({
                        "type": "result", "id": other.get("id"), "confidence": "merged",
                        "transcript": str(other.get("text", ""))[:MAX_UTTERANCE_CHARS] if shown else "",
                        "highlights": [], "deal": public_deal(session.get("deal") or {}),
                        "whisper": None, "timings": {}, "server_ms": 0})
                if len(group) > 1:
                    obs.event("utterance.merged", s=s, phrases=len(group), answered=bool(main))
                if main is None:
                    continue
                msg = main
                if len(group) == 1:
                    ai_text = None
            if kind == "utterance":
                count += 1
                text = str(msg.get("text", ""))
                obs.event("utterance.in", s=s, u=obs.safe_id(msg.get("id")), lang=session["lang"],
                          chars=len(text), demo=bool(msg.get("demo")), text=text)
            elif kind in ("hello", "lang"):
                lang = msg.get("lang")
                obs.event(f"ws.{kind}", s=s, lang=lang if isinstance(lang, str) and (
                    lang == "auto" or _LANG_CODE.match(lang)) else "?")
            elif kind != "interim":
                obs.event("control.in", s=s, u=obs.safe_id(msg.get("id")),
                          type=obs.one_of(kind, {"receipt", "confirm", "sign_qr", "ask", "focus", "reset", "recording"}),
                          intent=obs.one_of(msg.get("intent"), {"get_balance", "play_receipt"}),
                          who=obs.one_of(msg.get("who"), {"user"}))
            # The live path is fast, plain Python; run it off the event loop anyway.
            reply = await asyncio.to_thread(handle_and_save, session, msg)
            if reply is not None and reply.get("type") == "reset":  # New deal: a search's answer would be about the old one
                agent.drop_searches(session)
            if reply is not None and reply.get("whisper"):
                with_speech_ticket(reply["whisper"])
            if reply is not None:
                await transport.send_json(reply)
            if reply and reply.get("type") == "result":
                w = reply.get("whisper") or {}
                obs.event("utterance.out", s=s, u=obs.safe_id(reply.get("id")), confidence=reply.get("confidence"),
                          card=w.get("event") or w.get("type"), missing=w.get("missing"),
                          deal=[k for k in reply.get("deal", {}) if k != "source_spans"],
                          voice_ticket=bool(w.get("speak_id")), ms=reply.get("server_ms"),
                          text=w.get("headline"))
            said = None
            if reply and reply.get("type") == "result" and reply.get("confidence") == "ask":
                said = await stream_ask(transport, session, ai_text or reply["transcript"], reply.get("id"),
                                        ai_only=bool(msg.get("demo_ai")))
            elif reply and reply.get("type") == "result":
                said = (reply.get("whisper") or {}).get("speak")
            if (kind == "utterance" and reply and reply.get("type") == "result"
                    and reply.get("confidence") != "call_on"):  # a refused phrase leaves no trace
                remember(session, "user", ai_text or reply.get("transcript"))
                remember(session, "assistant", said)
                last_key = msg.get("_key") or phrase_key(msg.get("text", ""))
            if reply and reply.get("confidence") == "ask":  # the AI may have recorded terms
                await asyncio.to_thread(save_session, session)
    except WebSocketDisconnect:
        obs.event("ws.close", s=s, utterances=count)
    finally:
        stop_hearing()
        reader_task.cancel()
        agent.drop_searches(session)
        session.pop("followups", None)


# Mounted last so API routes win; html=True serves index.html at "/".
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
else:  # source checkout without a build: say how to get one rather than a 404

    @app.get("/", response_class=HTMLResponse)
    def frontend_not_built() -> str:
        return ("<!doctype html><title>Birbal</title><p>The frontend is not built. "
                "Run <code>docker compose up --build</code>, or <code>npm run build</code> in frontend/.</p>")
