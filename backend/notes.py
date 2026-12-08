"""Short notes the AI keeps about the deal being heard (its `remember` tool).

One small Markdown file per browser (the owner cookie, so a reload keeps them),
next to the database: /data/notes/<owner>.md. The AI writes what it judges worth
remembering ("Borrower asked for 20,000 for a roof repair; lender agreed"), and
every later phrase sees the notes in its prompt.

Kept small and short-lived: at most MAX_NOTES lines of MAX_NOTE_CHARS each,
deleted on "New deal", and deleted after NOTES_KEPT without a change (checked
when read, and swept at startup). Words written here are the AI's summary of
what was said, so the AI is told never to write names or personal details.
"""

from __future__ import annotations

import os
import re
import threading
import unicodedata
import time
from datetime import timedelta
from pathlib import Path

from .store import DEFAULT_DB_PATH

NOTES_KEPT = timedelta(hours=1)
MAX_NOTES = 20
MAX_NOTE_CHARS = 200
HEADER = "# Birbal notes for the deal being heard\n\n"

_OWNER = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
_lock = threading.Lock()


def _dir() -> Path:
    db = os.environ.get("DB_PATH", "").strip() or DEFAULT_DB_PATH
    return Path(db).parent / "notes"


def _path(owner: str) -> Path | None:
    return _dir() / f"{owner}.md" if _OWNER.match(owner or "") else None


def _stale(path: Path) -> bool:
    return time.time() - path.stat().st_mtime > NOTES_KEPT.total_seconds()


def read(owner: str) -> list[str]:
    """The notes for this browser's deal, oldest first ([] if none or expired)."""
    path = _path(owner)
    with _lock:
        if path is None or not path.exists():
            return []
        if _stale(path):
            path.unlink(missing_ok=True)
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
    return [line[2:] for line in lines if line.startswith("- ")]


# Bracket look-alikes that NFKC leaves alone; fullwidth and small forms fold to [ ] under NFKC.
_BRACKET_LOOKALIKES = set("【】〔〕〖〗〘〙〚〛⟦⟧⁅⁆❲❳⦋⦌")


EVENT_MARK = "[event from the app, not speech]"  # only the app writes these


def strip_event_marker(text: str) -> str:
    """Heard words can never pose as an app event (`[event from the app...]`): speech and
    typed input never need square brackets, so every one is removed (fullwidth and other
    look-alikes included, judged after NFKC; other characters are left as they were).
    No pattern is matched, so nested or unclosed forms cannot survive."""
    return "".join(c for c in text or ""
                   if c not in _BRACKET_LOOKALIKES and unicodedata.normalize("NFKC", c) not in ("[", "]"))


def add(owner: str, note: str) -> list[str]:
    """Append one note (one line, trimmed); keeps the newest MAX_NOTES."""
    path = _path(owner)
    text = _CONTROL.sub(" ", strip_event_marker(note)).strip().lstrip("#-* ")[:MAX_NOTE_CHARS]
    if path is None or not text:
        return read(owner)
    notes = [n for n in read(owner) if n != text] + [text]
    notes = notes[-MAX_NOTES:]
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(HEADER + "".join(f"- {n}\n" for n in notes), encoding="utf-8")
        tmp.replace(path)
    return notes


def clear(owner: str) -> None:
    path = _path(owner)
    with _lock:
        if path is not None:
            path.unlink(missing_ok=True)


def sweep() -> int:
    """Delete every expired notes file. Returns how many were removed."""
    folder = _dir()
    removed = 0
    with _lock:
        if not folder.is_dir():
            return 0
        for path in folder.glob("*.md"):
            if _stale(path):
                path.unlink(missing_ok=True)
                removed += 1
    return removed
