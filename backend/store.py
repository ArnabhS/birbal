"""SQLite store for deals, spoken receipts and payments. Text only: never audio.

Every deal belongs to an anonymous owner id (one per browser), so visitors to a
shared live link see only their own deals. Receipts are versioned: an edit adds
a new version and keeps the old one.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

DEFAULT_DB_PATH = "/data/birbal.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    counterparty TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',         -- open | closed
    -- The deal's recording stays on the person's phone; only its SHA-256 is kept, set once.
    recording_sha256 TEXT NOT NULL DEFAULT '',
    recording_seconds INTEGER NOT NULL DEFAULT 0,
    recording_added_at TEXT NOT NULL DEFAULT ''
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
    terms_fingerprint TEXT NOT NULL DEFAULT '',   -- over terms, read-back and language only
    status TEXT NOT NULL DEFAULT 'legacy',        -- legacy | borrower_only | signed_both | lender_refused
    kind TEXT NOT NULL DEFAULT 'loan',
    share_token TEXT NOT NULL DEFAULT '',
    fp_salt TEXT NOT NULL DEFAULT '',             -- random per read-back, part of terms_fingerprint
    UNIQUE (deal_id, version)
);
CREATE UNIQUE INDEX IF NOT EXISTS receipts_terms_fingerprint
    ON receipts(terms_fingerprint) WHERE terms_fingerprint != '';
CREATE TABLE IF NOT EXISTS signatures (
    id INTEGER PRIMARY KEY,
    receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    side TEXT NOT NULL,
    method TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    answer TEXT NOT NULL DEFAULT 'yes',
    signed_at TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT ''                 -- the language the signer read the terms in
);
CREATE TABLE IF NOT EXISTS sign_tokens (
    token TEXT PRIMARY KEY,
    receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT NOT NULL DEFAULT ''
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


def new_fp_salt() -> str:
    return secrets.token_hex(16)


def terms_fingerprint(terms: dict, readback: str, lang: str, salt: str) -> str:
    """SHA-256 of what the two sides agree to: the terms, the read-back, the language and a
    random salt made when the read-back starts. The salt makes the fingerprint unique to this
    receipt (identical terms elsewhere differ) and stops guessing it from the terms. Callers
    pass the same salt each time they recompute for one read-back."""
    canonical = json.dumps({"terms": terms, "readback": readback, "lang": lang, "salt": salt},
                           sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


# Columns added to `receipts` after the first release; old databases get them by ALTER TABLE.
_RECEIPT_MIGRATIONS = (
    ("terms_fingerprint", "TEXT NOT NULL DEFAULT ''"),
    ("status", "TEXT NOT NULL DEFAULT 'legacy'"),
    ("kind", "TEXT NOT NULL DEFAULT 'loan'"),
    ("share_token", "TEXT NOT NULL DEFAULT ''"),
    ("fp_salt", "TEXT NOT NULL DEFAULT ''"),
)
_SIGNATURE_MIGRATIONS = (("lang", "TEXT NOT NULL DEFAULT ''"),)
_DEAL_MIGRATIONS = (
    ("recording_sha256", "TEXT NOT NULL DEFAULT ''"),
    ("recording_seconds", "INTEGER NOT NULL DEFAULT 0"),
    ("recording_added_at", "TEXT NOT NULL DEFAULT ''"),
)


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.lock = threading.Lock()
        with self.lock:
            for table, migrations in (("receipts", _RECEIPT_MIGRATIONS),
                                      ("signatures", _SIGNATURE_MIGRATIONS),
                                      ("deals", _DEAL_MIGRATIONS)):
                have = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
                if have:  # an existing database: add what it lacks before the schema runs
                    for name, decl in migrations:
                        if name not in have:
                            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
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

    def deal_by_id(self, deal_id: int) -> dict | None:
        """A deal whoever owns it: for public pages reached by a receipt's own token."""
        with self.lock:
            row = self.conn.execute("SELECT * FROM deals WHERE id = ?", (deal_id,)).fetchone()
        return dict(row) if row else None

    def set_recording(self, owner: str, deal_id: int, sha256: str, seconds: int) -> bool:
        """Keep the fingerprint of the deal's recording (the audio stays on the person's phone).
        Set once: False when the deal isn't this owner's or already has one, so it can't be swapped."""
        with self.lock, self.conn:
            cur = self.conn.execute(
                "UPDATE deals SET recording_sha256 = ?, recording_seconds = ?, recording_added_at = ?"
                " WHERE id = ? AND owner = ? AND recording_sha256 = ''",
                (sha256, int(seconds), now_iso(), deal_id, owner),
            )
            return cur.rowcount == 1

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
        return self._with_signatures(_receipt(row))

    def _with_signatures(self, r: dict) -> dict:
        r["signatures"] = self.signatures(r["id"])
        with self.lock:  # an earlier version of the same deal signed by both (shown on screen)
            r["earlier_signed_both"] = self.conn.execute(
                "SELECT 1 FROM receipts WHERE deal_id = ? AND version < ? AND status = 'signed_both' LIMIT 1",
                (r["deal_id"], r["version"])).fetchone() is not None
        return r

    def receipts(self, deal_id: int) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM receipts WHERE deal_id = ? ORDER BY version", (deal_id,)
            ).fetchall()
        return [self._with_signatures(_receipt(r)) for r in rows]

    def latest_receipt(self, deal_id: int) -> dict | None:
        found = self.receipts(deal_id)
        return found[-1] if found else None

    # --- two-sided signing ------------------------------------------------------------

    def save_user_signed(self, deal_id: int, terms: dict, readback: str, lang: str,
                         kind: str = "loan", *, salt: str, method: str = "triple_tap") -> dict:
        """Next receipt version, signed by the user (triple tap, or `method="keypad"` on a call); the other side may sign later.
        `salt` is required: the one made when this read-back started (`new_fp_salt`), so the
        fingerprint the user saw is the one saved."""
        if method not in ("triple_tap", "keypad"):
            raise ValueError(f"unknown signing method: {method}")
        if not salt:
            raise ValueError("a receipt needs the salt made when its read-back started")
        created = now_iso()
        kept = receipt_terms(terms)
        tfp = terms_fingerprint(kept, readback, lang, salt)
        legacy_fp = fingerprint(kept, readback, "", created, created, lang)
        with self.lock, self.conn:
            version = self.conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 FROM receipts WHERE deal_id = ?", (deal_id,)
            ).fetchone()[0]
            rid = self.conn.execute(
                """INSERT INTO receipts (deal_id, version, terms_json, readback_text, lang,
                   lender_confirmed_at, user_confirmed_at, fingerprint, created_at,
                   terms_fingerprint, status, kind, share_token, fp_salt)
                   VALUES (?, ?, ?, ?, ?, '', ?, ?, ?, ?, 'borrower_only', ?, ?, ?)""",
                (deal_id, version, json.dumps(kept, ensure_ascii=False), readback, lang,
                 created, legacy_fp, created, tfp, kind, secrets.token_urlsafe(16), salt),
            ).lastrowid
            self.conn.execute(
                "INSERT INTO signatures (receipt_id, side, method, signed_at)"
                " VALUES (?, 'user', ?, ?)",
                (rid, method, created),
            )
        return self._receipt_by_id(rid)

    def signatures(self, receipt_id: int) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM signatures WHERE receipt_id = ? ORDER BY id", (receipt_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def issue_sign_token(self, receipt_id: int, fingerprint: str, ttl_seconds: int = 120,
                         now: datetime | None = None) -> str:
        """A new single-use sign link for this receipt. Only the newest one works: the
        receipt's older unused tokens are revoked (marked used), and every expired token,
        for any receipt, is deleted, so tokens can't pile up."""
        now = now or datetime.now(timezone.utc)
        value = secrets.token_urlsafe(24)
        with self.lock, self.conn:
            expired = [row["token"] for row in self.conn.execute("SELECT token, expires_at FROM sign_tokens")
                       if datetime.fromisoformat(row["expires_at"]) <= now]
            self.conn.executemany("DELETE FROM sign_tokens WHERE token = ?", [(t,) for t in expired])
            self.conn.execute("UPDATE sign_tokens SET used_at = ? WHERE receipt_id = ? AND used_at = ''",
                              (now.isoformat(), receipt_id))
            self.conn.execute(
                "INSERT INTO sign_tokens (token, receipt_id, fingerprint, expires_at) VALUES (?, ?, ?, ?)",
                (value, receipt_id, fingerprint, (now + timedelta(seconds=ttl_seconds)).isoformat()),
            )
        return value

    def _usable_token(self, value: str, now: datetime) -> dict | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM sign_tokens WHERE token = ?", (value,)).fetchone()
        if not row or row["used_at"] or datetime.fromisoformat(row["expires_at"]) <= now:
            return None
        return dict(row)

    def peek_sign_token(self, token: str, now: datetime | None = None) -> dict | None:
        """A usable (unused, unexpired) token with its receipt, without using it."""
        found = self._usable_token(token, now or datetime.now(timezone.utc))
        if not found:
            return None
        return {**found, "receipt": self._receipt_by_id(found["receipt_id"])}

    def use_sign_token(self, token: str, now: datetime | None = None) -> dict | None:
        """Mark a usable token used and return it; a second call returns None."""
        now = now or datetime.now(timezone.utc)
        found = self._usable_token(token, now)
        if not found:
            return None
        with self.lock, self.conn:
            changed = self.conn.execute(
                "UPDATE sign_tokens SET used_at = ? WHERE token = ? AND used_at = ''",
                (now.isoformat(), token),
            ).rowcount
        if not changed:
            return None
        return {**found, "used_at": now.isoformat(),
                "receipt": self._receipt_by_id(found["receipt_id"])}

    def sign_other(self, receipt_id: int, fingerprint: str, answer: Literal["yes", "no"],
                   name: str, phone: str, lang: str = "") -> dict:
        """The other side's answer. Only for the exact version shown, only while it is the
        deal's latest version, and only once. `lang`: the language their page read the
        terms in, so the agreement can show both."""
        if answer not in ("yes", "no"):
            raise ValueError("answer must be yes or no")
        with self.lock, self.conn:
            row = self.conn.execute(
                """SELECT status, terms_fingerprint, version,
                          (SELECT MAX(version) FROM receipts o WHERE o.deal_id = r.deal_id) AS latest
                   FROM receipts r WHERE id = ?""", (receipt_id,)
            ).fetchone()
            if not row:
                raise ValueError("no such receipt")
            if row["version"] != row["latest"]:
                raise ValueError("a newer version of this deal exists")
            if row["status"] != "borrower_only":
                raise ValueError("receipt is not waiting for the other side")
            if not row["terms_fingerprint"] or row["terms_fingerprint"] != fingerprint:
                raise ValueError("fingerprint does not match this version")
            self.conn.execute(
                """INSERT INTO signatures (receipt_id, side, method, name, phone, answer, signed_at, lang)
                   VALUES (?, 'other', 'qr_link', ?, ?, ?, ?, ?)""",
                (receipt_id, name[:40], phone[:20], answer, now_iso(), lang[:10]),
            )
            self.conn.execute(
                "UPDATE receipts SET status = ? WHERE id = ?",
                ("signed_both" if answer == "yes" else "lender_refused", receipt_id),
            )
        return self._receipt_by_id(receipt_id)

    def _receipt_where(self, column: str, value: str) -> dict | None:
        if not value:
            return None
        with self.lock:
            row = self.conn.execute(f"SELECT id FROM receipts WHERE {column} = ?", (value,)).fetchone()
        return self._receipt_by_id(row["id"]) if row else None

    def receipt_by_fingerprint(self, fp: str) -> dict | None:
        """The one receipt with this fingerprint; None if none or (defence in depth) several."""
        if not fp:
            return None
        with self.lock:
            rows = self.conn.execute(
                "SELECT id FROM receipts WHERE terms_fingerprint = ? LIMIT 2", (fp,)).fetchall()
        return self._receipt_by_id(rows[0]["id"]) if len(rows) == 1 else None

    def receipt_by_share_token(self, token: str) -> dict | None:
        return self._receipt_where("share_token", token)

    def owner_of_receipt(self, receipt_id: int) -> str | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT d.owner FROM receipts r JOIN deals d ON d.id = r.deal_id WHERE r.id = ?",
                (receipt_id,),
            ).fetchone()
        return row["owner"] if row else None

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
