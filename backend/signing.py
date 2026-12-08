"""The other side signs on their own phone: the QR code for the sign link, the public
base URL that link starts with, the check on what the lender types, and the
registry of open borrower screens to tell when the lender answers.

The sign token is a secret in a URL path, so it is never logged: `RedactSignTokens`
takes it out of uvicorn's access log, and our own events never carry it. The same goes
for the agreement page's share token and the check page's fingerprint.
"""

from __future__ import annotations

import asyncio
import io
import ipaddress
import logging
import os
import re
import threading
import unicodedata
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

# A sign token as the store makes it (secrets.token_urlsafe(24): 32 characters).
TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
# "" or 10 to 13 ASCII digits with an optional leading +; nothing else (no spaces).
PHONE = re.compile(r"^(?:\+?[0-9]{10,13})?$")
NAME_MAX = 40
# A host as a browser would send it: a name or IPv4 address, or [IPv6], and a port.
_HOST = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]+\])(?::[0-9]{1,5})?$")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}
# Counted as private by Python but never a computer on the local network: benchmarking
# (198.18.0.0/15) and documentation (2001:db8::/32) ranges.
_NOT_A_LAN = (ipaddress.ip_network("198.18.0.0/15"), ipaddress.ip_network("2001:db8::/32"))
# Direction marks that could reorder how a name reads (RLO and friends), and line breaks.
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069\u2028\u2029]")


# --- the lender's name and number ----------------------------------------------------------


def clean_name(value) -> str | None:
    """The first name the other side typed: control characters and direction overrides
    removed, spaces collapsed; None unless 1 to 40 characters remain. Joiners (ZWJ, ZWNJ)
    stay: Hindi and Bengali spelling needs them. Shown as text only, never as HTML."""
    if not isinstance(value, str):
        return None
    kept = "".join(c for c in value if unicodedata.category(c) != "Cc")
    kept = " ".join(_BIDI.sub("", kept).split())
    return kept if 1 <= len(kept) <= NAME_MAX else None


def valid_phone(value) -> bool:
    return isinstance(value, str) and bool(PHONE.fullmatch(value))


def valid_token(value) -> bool:
    return isinstance(value, str) and bool(TOKEN.fullmatch(value))


# --- the link in the QR --------------------------------------------------------------------


def _local_http_host(host: str) -> bool:
    """A host plain http is allowed for: this computer, or one on the local network (a
    private IP address or a .local name), so a phone on the same Wi-Fi can open the link."""
    if host in _LOCAL_HOSTS or host.endswith(".local"):
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    if addr.is_unspecified or any(addr in net for net in _NOT_A_LAN if net.version == addr.version):
        return False
    return addr.is_private or addr.is_loopback or addr.is_link_local


def _public_url() -> str:
    """PUBLIC_URL if it is a usable base: https, or http on this computer or the local
    network only; no user, path, query or fragment. Otherwise empty."""
    raw = os.environ.get("PUBLIC_URL", "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        host = parts.hostname or ""
    except ValueError:
        return ""
    if parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
        return ""
    if not _HOST.fullmatch(parts.netloc or ""):
        return ""
    if parts.scheme == "https" or (parts.scheme == "http" and _local_http_host(host)):
        return f"{parts.scheme}://{parts.netloc}"
    return ""


def public_url_invalid() -> bool:
    """PUBLIC_URL is set but can't be used (see _public_url)."""
    return bool(os.environ.get("PUBLIC_URL", "").strip()) and not _public_url()


def public_https_base() -> str:
    """The configured PUBLIC_URL when it is usable and https, else "". Never built from a
    request: the phone line's audio stream goes only where the operator said."""
    url = _public_url()
    return url if url.startswith("https://") else ""


def _proxy_hops() -> int:
    try:
        return max(0, int(os.environ.get("TRUSTED_PROXY_HOPS", "0") or 0))
    except ValueError:
        return 0


def public_base(headers: Mapping[str, str], fallback: str) -> str:
    """Where the lender's phone reaches this app: PUBLIC_URL when set and valid; else
    the scheme and host of the request as Starlette saw it (`fallback`), with
    X-Forwarded-Proto honoured only behind a trusted proxy (TRUSTED_PROXY_HOPS), taken
    from the same position as the client address. A host that isn't a plain host name
    gives "" (no link) rather than a link built from odd text."""
    configured = _public_url()
    if configured:
        return configured
    try:
        parts = urlsplit(fallback)
    except ValueError:
        return ""
    scheme = {"http": "http", "ws": "http", "https": "https", "wss": "https"}.get(parts.scheme)
    if not scheme or not parts.netloc or "@" in parts.netloc or not _HOST.fullmatch(parts.netloc):
        return ""
    hops = _proxy_hops()
    if hops:
        entries = [e.strip().lower() for e in str(headers.get("x-forwarded-proto", "")).split(",") if e.strip()]
        forwarded = entries[-hops] if len(entries) >= hops else ""
        if forwarded in ("http", "https"):
            scheme = forwarded
    return f"{scheme}://{parts.netloc}"


def qr_svg(url: str) -> str:
    """The sign link as an SVG QR code (navy on card white), sized by its viewBox.
    Only the drawing: the link's text is not written into the SVG."""
    import segno  # imported on use, so a broken install can't stop the app starting

    out = io.BytesIO()
    segno.make(url, error="m").save(
        out, kind="svg", scale=1, border=2, dark="#22285A", light="#FCFAF5",
        xmldecl=False, svgns=True, nl=False, omitsize=True, svgclass=None, lineclass=None)
    return out.getvalue().decode("ascii")


# --- the borrower's open screens -------------------------------------------------------------

_lock = threading.Lock()
_screens: dict[str, list[tuple[asyncio.Queue, asyncio.AbstractEventLoop | None, str]]] = {}


def register(owner: str, queue: asyncio.Queue, base: str = "") -> Callable[[], None]:
    """An open /ws connection for `owner` wants to hear when the other side answers.
    `base`: that screen's own public address (`public_base` when it connected), so links
    in what it is sent point where the owner reaches the app, never where the other side
    did. Returns the function that unregisters it (call it on disconnect)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    entry = (queue, loop, base)
    with _lock:
        _screens.setdefault(owner, []).append(entry)

    def unregister() -> None:
        with _lock:
            found = _screens.get(owner, [])
            if entry in found:
                found.remove(entry)
            if not found:
                _screens.pop(owner, None)

    return unregister


def _put(queue: asyncio.Queue, message: dict) -> None:
    try:
        queue.put_nowait(message)
    except asyncio.QueueFull:  # a stuck screen: it sees the status in My deals instead
        if message.get("type") != "call_ended":
            return
        try:  # the end of a call must get through: make room by dropping the oldest item
            queue.get_nowait()
            queue.put_nowait(message)
        except (asyncio.QueueEmpty, asyncio.QueueFull):
            pass


def notify(owner: str, message: dict | Callable[[str], dict]) -> int:
    """Hand `message` to each open screen of `owner`; returns how many there were.
    `message` may be a function of the screen's own base address, called once per
    screen. Safe from any thread: a queue owned by another event loop gets it on that loop."""
    with _lock:
        targets = list(_screens.get(owner, []))
    try:
        here = asyncio.get_running_loop()
    except RuntimeError:
        here = None
    sent = 0
    for queue, loop, base in targets:
        local = loop is None or loop is here
        payload = message(base) if callable(message) else message
        full_ok = isinstance(payload, dict) and payload.get("type") == "call_ended"  # _put makes room
        if (local and queue.full() and not full_ok) or (not local and loop.is_closed()):
            continue
        if local:
            _put(queue, payload)
        else:
            loop.call_soon_threadsafe(_put, queue, payload)
        sent += 1
    return sent


# --- logs: the token never shows -------------------------------------------------------------

# Sign tokens, share tokens (/agreement/) and fingerprints (/check/) are all secrets in a path.
_TOKEN_IN_PATH = re.compile(r"(/(?:sign|agreement|check)/)[^\s/?#\"]+")


# A key in a query string (the Bolna webhook's ?key=) is a secret too.
_KEY_IN_QUERY = re.compile(r"([?&]key=)[^&\s\"#]+")


def redact(text: str) -> str:
    return _KEY_IN_QUERY.sub(r"\1<key>", _TOKEN_IN_PATH.sub(r"\1<token>", text))


class RedactSignTokens(logging.Filter):
    """Takes sign tokens, share tokens and fingerprints out of log lines (uvicorn's access
    log shows each request path)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and record.args:
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        return True


def install_log_filter() -> None:
    """Add the filter to uvicorn's access logger once (uvicorn configures logging
    before it imports the app, so the filter stays in place)."""
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactSignTokens) for f in access.filters):
        access.addFilter(RedactSignTokens())
