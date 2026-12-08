"""Request lifecycle logging: one line per step, so a phrase can be followed from
arrival to whisper.

    birbal 14:02:11.482 utterance.in   s=3f9a1c u=7 lang=hi-Latn chars=38
    birbal 14:02:11.497 utterance.out  s=3f9a1c u=7 intent=- confidence=ask whisper=- ms=14.2

Lines carry ids, decisions, sizes, status codes and timings. Never keys or audio.
What was said (and Birbal's answer) is added only when LOG_TRANSCRIPTS=1, for
local debugging; never set it on the live link.
"""

from __future__ import annotations

import logging
import os
import re
import sys

MAX_VALUE_CHARS = 200
# Control characters, including \r, tabs and Unicode line/paragraph separators:
# a value can never start a new (forged) log line.
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")

_logger = logging.getLogger("birbal.events")


def _configure() -> None:
    if _logger.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("birbal %(asctime)s.%(msecs)03d %(message)s", "%H:%M:%S"))
    _logger.addHandler(handler)
    _logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
    _logger.propagate = False


_configure()


def include_text() -> bool:
    return os.environ.get("LOG_TRANSCRIPTS", "").strip() in ("1", "true", "yes")


def short(session_id: str | None) -> str:
    return (session_id or "-")[:6]


def _value(v) -> str:
    if v is None or v == "" or v == []:
        return "-"
    if isinstance(v, float):
        return f"{v:.1f}"
    if isinstance(v, (list, tuple, set)):
        return ",".join(_value(x) for x in v)
    text = _CONTROL.sub(" ", str(v))[:MAX_VALUE_CHARS]
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"' if " " in text or "=" in text or '"' in str(v) else text


def safe_id(v) -> str:
    """A client-sent message id: logged only if it is a small integer, or a phone call's
    own id ("b12")."""
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10**9:
        return str(v)
    return v if isinstance(v, str) and re.fullmatch(r"b\d{1,9}", v) else "?"


def one_of(v, allowed) -> str:
    """A client-sent value: logged only if it is one we know."""
    return v if isinstance(v, str) and v in allowed else "?"


def event(name: str, *, text: str | None = None, **fields) -> None:
    """Log one lifecycle step. `text` (what was said or answered) is logged only
    when LOG_TRANSCRIPTS=1."""
    parts = [f"{name:<16}"] + [f"{k}={_value(v)}" for k, v in fields.items()]
    if text is not None and include_text():
        parts.append(f"text={_value(text)}")
    _logger.info(" ".join(parts))
