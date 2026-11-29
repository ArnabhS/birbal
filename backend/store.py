"""SQLite store for deals, spoken receipts and payments. Text only: never audio.

Every deal belongs to an anonymous owner id (one per browser), so visitors to a
shared live link see only their own deals. Receipts are versioned: an edit adds
a new version and keeps the old one.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DB_PATH = "/data/birbal.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    counterparty TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'          -- open | closed
);
CREATE INDEX IF NOT EXISTS deals_owner ON deals(owner);
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY,
    deal_id INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    terms_json TEXT NOT NULL,
    readback_text TEXT NOT NULL,
    lang TEXT NOT NULL,
    lender_confirmed_at TEXT NOT NULL,
    user_confirmed_at TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (deal_id, version)
);
-- The deal being heard right now, per browser, so a reload or reconnect keeps it.
-- Extracted terms and receipt-flow state only; never audio or what was said.
CREATE TABLE IF NOT EXISTS live_sessions (
    owner TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    deal_id INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    amount REAL NOT NULL,
    paid_on TEXT NOT NULL,
    confirmed_by_lender INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""

# Terms worth keeping on a receipt (not parser bookkeeping like source spans).
RECEIPT_TERM_KEYS = (
    "principal", "rate_value", "rate_basis", "rate_period", "instalment", "instalment_period",
    "instalment_count", "duration_months", "deduction", "deduction_percent", "price_per_gram",
    "grams", "total_repayable",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def receipt_terms(terms: dict) -> dict:
    return {k: terms[k] for k in RECEIPT_TERM_KEYS if k in terms}


def fingerprint(terms: dict, readback: str, lender_at: str, user_at: str,
                created_at: str, lang: str) -> str:
    """SHA-256 over everything the receipt says, so any change is detectable."""
    canonical = json.dumps(
        {"terms": receipt_terms(terms), "readback": readback, "lender_confirmed_at": lender_at,
         "user_confirmed_at": user_at, "created_at": created_at, "lang": lang},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)

    # --- deals ----------------------------------------------------------------

    def create_deal(self, owner: str, counterparty: str, lang: str, created_at: str | None = None) -> int:
        with self.lock, self.conn:
            cur = self.conn.execute(
                "INSERT INTO deals (owner, counterparty, lang, created_at) VALUES (?, ?, ?, ?)",
                (owner, counterparty[:40], lang, created_at or now_iso()),
            )
            return int(cur.lastrowid)

    def deal(self, owner: str, deal_id: int) -> dict | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM deals WHERE id = ? AND owner = ?", (deal_id, owner)
            ).fetchone()
        return dict(row) if row else None

    def deals(self, owner: str) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM deals WHERE owner = ? ORDER BY created_at DESC, id DESC", (owner,)
            ).fetchall()
        return [dict(r) for r in rows]

    def latest_deal(self, owner: str) -> dict | None:
        found = self.deals(owner)
        return found[0] if found else None

    # --- receipts -----------------------------------------------------------------

    def add_receipt(self, deal_id: int, terms: dict, readback: str, lang: str,
                    lender_at: str, user_at: str, created_at: str | None = None) -> dict:
        created = created_at or now_iso()
        kept = receipt_terms(terms)
        fp = fingerprint(kept, readback, lender_at, user_at, created, lang)
        with self.lock, self.conn:
            version = self.conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 FROM receipts WHERE deal_id = ?", (deal_id,)
            ).fetchone()[0]
            cur = self.conn.execute(
                """INSERT INTO receipts (deal_id, version, terms_json, readback_text, lang,
                   lender_confirmed_at, user_confirmed_at, fingerprint, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (deal_id, version, json.dumps(kept, ensure_ascii=False), readback, lang,
                 lender_at, user_at, fp, created),
            )
            rid = cur.lastrowid
        return self._receipt_by_id(rid)

    def _receipt_by_id(self, rid: int) -> dict:
        with self.lock:
            row = self.conn.execute("SELECT * FROM receipts WHERE id = ?", (rid,)).fetchone()
        return _receipt(row)

    def receipts(self, deal_id: int) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM receipts WHERE deal_id = ? ORDER BY version", (deal_id,)
            ).fetchall()
        return [_receipt(r) for r in rows]

    def latest_receipt(self, deal_id: int) -> dict | None:
        found = self.receipts(deal_id)
        return found[-1] if found else None

    # --- payments -------------------------------------------------------------------

    def add_payment(self, deal_id: int, amount: float, paid_on: date,
                    confirmed_by_lender: bool = False) -> int:
        with self.lock, self.conn:
            cur = self.conn.execute(
                """INSERT INTO payments (deal_id, amount, paid_on, confirmed_by_lender, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (deal_id, float(amount), paid_on.isoformat(), int(confirmed_by_lender), now_iso()),
            )
            return int(cur.lastrowid)

    def confirm_payment(self, payment_id: int) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE payments SET confirmed_by_lender = 1 WHERE id = ?", (payment_id,)
            )

    def payments(self, deal_id: int) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM payments WHERE deal_id = ? ORDER BY paid_on, id", (deal_id,)
            ).fetchall()
        return [
            {"id": r["id"], "amount": r["amount"], "paid_on": date.fromisoformat(r["paid_on"]),
             "confirmed_by_lender": bool(r["confirmed_by_lender"])}
            for r in rows
        ]

    # --- the live deal, kept across reconnects -----------------------------------------

    def save_live(self, owner: str, state: dict) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO live_sessions (owner, state_json, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(owner) DO UPDATE SET state_json = excluded.state_json, "
                "updated_at = excluded.updated_at",
                (owner, json.dumps(state, ensure_ascii=False), now_iso()))

    def load_live(self, owner: str, max_age: timedelta) -> dict | None:
        """The live deal saved for this owner, if it was touched within max_age."""
        with self.lock:
            row = self.conn.execute("SELECT state_json, updated_at FROM live_sessions WHERE owner = ?",
                                    (owner,)).fetchone()
        if row is None:
            return None
        if datetime.now(timezone.utc) - datetime.fromisoformat(row["updated_at"]) > max_age:
            return None
        try:
            state = json.loads(row["state_json"])
        except ValueError:
            return None
        return state if isinstance(state, dict) else None

    # --- demo data --------------------------------------------------------------------

    def delete_owner(self, owner: str) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM deals WHERE owner = ?", (owner,))

    def seed(self, owner: str, seed_deals: list[dict], readback, today: date) -> None:
        """Load fictional demo deals for an owner. `readback(terms, lang)` -> text.

        Payment dates are given relative to the deal: `after_months` (on that monthly
        due date) and/or `after_days`, so seeded payments line up with their schedule."""
        from .calculator import add_months

        ist = timezone(timedelta(hours=5, minutes=30))
        for d in seed_deals:
            start = today - timedelta(days=d["days_ago"])
            created = datetime(start.year, start.month, start.day, 11, 0, tzinfo=ist).isoformat()
            deal_id = self.create_deal(owner, d["counterparty"], d["lang"], created)
            self.add_receipt(deal_id, d["terms"], readback(d["terms"], d["lang"]), d["lang"],
                             created, created, created)
            for p in d.get("payments", []):
                paid_on = add_months(start, p.get("after_months", 0)) + timedelta(
                    days=p.get("after_days", 0))
                if paid_on <= today:
                    self.add_payment(deal_id, p["amount"], paid_on, p.get("confirmed_by_lender", False))

    def ensure_seeded(self, owner: str, seed_deals: list[dict], readback, today: date) -> None:
        if not self.deals(owner):
            self.seed(owner, seed_deals, readback, today)

    def reset(self, owner: str, seed_deals: list[dict], readback, today: date) -> None:
        self.delete_owner(owner)
        self.seed(owner, seed_deals, readback, today)


def _receipt(row: sqlite3.Row) -> dict:
    r = dict(row)
    r["terms"] = json.loads(r.pop("terms_json"))
    return r


_store: Store | None = None
_store_lock = threading.Lock()


def get_store() -> Store:
    """The one DB connection (created on first use, never at import time)."""
    global _store
    with _store_lock:
        if _store is None:
            _store = Store(os.environ.get("DB_PATH", "").strip() or DEFAULT_DB_PATH)
        return _store


def reset_store_for_tests(path: str) -> Store:
    global _store
    with _store_lock:
        _store = Store(path)
        return _store
