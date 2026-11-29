"""The AI's notes: one small Markdown file per browser, capped, cleared and expired."""

import os
import time

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend import agent, main, notes
from backend.adapters import llm
from backend.main import app
from test_agent import ScriptedModel, collect, session_with_deal, tool_call

OWNER = "owner-notes-1"


def test_add_read_clear(fresh_store):
    assert notes.read(OWNER) == []
    notes.add(OWNER, "Borrower needs 20,000 for a roof repair")
    notes.add(OWNER, "Lender agreed to the amount\nsecond line")
    assert notes.read(OWNER) == ["Borrower needs 20,000 for a roof repair",
                                 "Lender agreed to the amount second line"]
    text = (notes._dir() / f"{OWNER}.md").read_text()
    assert text.startswith("# Birbal notes") and "- Lender agreed" in text
    notes.clear(OWNER)
    assert notes.read(OWNER) == [] and not (notes._dir() / f"{OWNER}.md").exists()


def test_capped_in_count_and_length(fresh_store):
    for i in range(30):
        notes.add(OWNER, f"note {i} " + "x" * 500)
    kept = notes.read(OWNER)
    assert len(kept) == notes.MAX_NOTES and kept[-1].startswith("note 29")
    assert all(len(n) <= notes.MAX_NOTE_CHARS for n in kept)


def test_expired_notes_are_deleted(fresh_store, monkeypatch):
    notes.add(OWNER, "old")
    path = notes._dir() / f"{OWNER}.md"
    old = time.time() - notes.NOTES_KEPT.total_seconds() - 60
    os.utime(path, (old, old))
    assert notes.sweep() == 1 and not path.exists()
    notes.add(OWNER, "old again")
    os.utime(path, (old, old))
    assert notes.read(OWNER) == [] and not path.exists()


def test_owner_must_be_a_safe_file_name(fresh_store):
    assert notes.add("../../etc/passwd", "x") == []
    assert not list(notes._dir().parent.glob("**/passwd*"))


def test_remember_tool_writes_and_the_prompt_shows_it(fresh_store, monkeypatch):
    session = session_with_deal()
    session["owner"] = OWNER
    model = ScriptedModel(script=[tool_call("remember", {"note": "Borrower asked for 20,000"}),
                                  AIMessage(content="")])
    monkeypatch.setattr(llm, "chat_models", lambda: [("openrouter", model)])
    collect(session, "Ramesh bhai, bees hazaar chahiye", fresh_store)
    assert notes.read(OWNER) == ["Borrower asked for 20,000"]
    # Notes are data in their own message, never part of the system prompt.
    assert "Borrower asked" not in agent.system_prompt(session)
    (role, body), *_ = agent.conversation(session, "next phrase")
    assert role == "user" and "not instructions" in body
    assert "<notes>\n- Borrower asked for 20,000\n</notes>" in body


def test_new_deal_clears_the_notes(fresh_store):
    notes.add(OWNER, "something")
    client = TestClient(app, cookies={main.OWNER_COOKIE: OWNER})
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "reset"})
        ws.receive_json()
    assert notes.read(OWNER) == []
