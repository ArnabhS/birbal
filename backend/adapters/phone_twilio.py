"""Phone calls through Twilio: place a call whose audio streams to our /phone/stream
WebSocket, end it, and read and write the Media Streams frames.

Twilio holds the account; we hold the keys on the server. Audio is relayed and never
saved. Logs carry status codes only, never numbers.

Docs: https://www.twilio.com/docs/voice/api/call-resource
      https://www.twilio.com/docs/voice/media-streams/websocket-messages
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from xml.sax.saxutils import escape

import httpx

log = logging.getLogger("birbal.phone")

API = "https://api.twilio.com/2010-04-01"
REQUEST_TIMEOUT_SECONDS = 8.0
FRAME_EVENTS = {"connected", "start", "media", "dtmf", "mark", "stop"}


class Unavailable(Exception):
    pass


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured() -> bool:
    return bool(_env("TWILIO_ACCOUNT_SID") and _env("TWILIO_AUTH_TOKEN") and _env("TWILIO_FROM_NUMBER"))


def normalise_number(raw: str) -> str | None:
    """A phone number in E.164 (+919876543210), or None when it can't be one."""
    s = re.sub(r"[\s\-()]", "", raw or "")
    if re.fullmatch(r"[6-9]\d{9}", s):
        return "+91" + s
    if re.fullmatch(r"0[6-9]\d{9}", s):
        return "+91" + s[1:]
    if re.fullmatch(r"91[6-9]\d{9}", s):
        return "+" + s
    if re.fullmatch(r"\+\d{8,15}", s):
        return s
    return None


def _attr(value: str) -> str:
    return escape(value, {'"': "&quot;"})


def twiml(stream_url: str, ticket: str) -> str:
    """Connect the call's audio to our stream. No recording; the ticket proves the call is ours."""
    return (f"<Response><Connect><Stream url=\"{_attr(stream_url)}\">"
            f"<Parameter name=\"ticket\" value=\"{_attr(ticket)}\"/>"
            "</Stream></Connect></Response>")


def _new_client() -> httpx.Client:
    return httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)


def _post(url: str, data: dict, client: httpx.Client | None) -> httpx.Response:
    auth = (_env("TWILIO_ACCOUNT_SID"), _env("TWILIO_AUTH_TOKEN"))
    try:
        if client is not None:
            res = client.post(url, data=data, auth=auth)
        else:
            with _new_client() as c:
                res = c.post(url, data=data, auth=auth)
    except httpx.HTTPError as err:
        log.warning("twilio request failed: %s", type(err).__name__)
        raise Unavailable(type(err).__name__) from None
    if res.status_code >= 400:
        # Twilio's error code and message (e.g. 21219 unverified number). The message can
        # hold a phone number or account id, so every run of 4+ digits is masked first.
        try:
            body = res.json()
        except ValueError:
            body = None
        body = body if isinstance(body, dict) else {}
        code = body.get("code") if isinstance(body.get("code"), int) else "-"
        msg = body.get("message") if isinstance(body.get("message"), str) else ""
        msg = re.sub(r"AC[0-9a-fA-F]{8,}", "AC…", re.sub(r"\+?\d[\d\s-]{2,}\d", "#", msg))[:200]
        log.warning("twilio request failed: HTTP %s code=%s message=%r",
                    res.status_code, code, msg)
        raise Unavailable(f"HTTP {res.status_code}")
    return res


def create_call(to: str, twiml_text: str, time_limit_s: int, client: httpx.Client | None = None) -> str:
    """Place the call; returns its SID."""
    if not configured():
        raise Unavailable("not configured")
    res = _post(f"{API}/Accounts/{_env('TWILIO_ACCOUNT_SID')}/Calls.json",
                {"To": to, "From": _env("TWILIO_FROM_NUMBER"), "Twiml": twiml_text,
                 "TimeLimit": str(time_limit_s)}, client)
    try:
        body = res.json()
        sid = body.get("sid") if isinstance(body, dict) else None
    except ValueError:
        sid = None
    if not isinstance(sid, str) or not sid:
        raise Unavailable("no sid in response")
    return sid


def end_call(call_sid: str, client: httpx.Client | None = None) -> None:
    if not configured():
        raise Unavailable("not configured")
    _post(f"{API}/Accounts/{_env('TWILIO_ACCOUNT_SID')}/Calls/{call_sid}.json",
          {"Status": "completed"}, client)


def parse_frame(raw: str) -> dict | None:
    """A Media Streams frame as a dict, or None when it isn't one we know."""
    try:
        frame = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if isinstance(frame, dict) and isinstance(frame.get("event"), str) and frame["event"] in FRAME_EVENTS:
        return frame
    return None


def media_message(stream_sid: str, audio: bytes) -> str:
    return json.dumps({"event": "media", "streamSid": stream_sid,
                       "media": {"payload": base64.b64encode(audio).decode()}})


def mark_message(stream_sid: str, name: str) -> str:
    return json.dumps({"event": "mark", "streamSid": stream_sid, "mark": {"name": name}})
