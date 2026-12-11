"""Receipt versions, signatures and single-use sign tokens (storage layer)."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from backend import store as store_mod

TERMS = {"principal": 20000, "rate_value": 2, "rate_basis": "per_hundred", "rate_period": "month",
         "duration_months": 10}

# A frozen copy of the schema before signing existed, so the migration stays proven.
OLD_SCHEMA = """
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


def test_user_signed_receipt_then_other_side_signs(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "Toh tay hua...", "hi-Latn", salt=store_mod.new_fp_salt())
    assert r["status"] == "borrower_only" and r["terms_fingerprint"] == store_mod.terms_fingerprint(
        TERMS, "Toh tay hua...", "hi-Latn", r["fp_salt"])
    assert r["share_token"] and r["kind"] == "loan" and r["user_confirmed_at"] and r["fingerprint"]
    signed = fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "Ramesh", "")
    assert signed["status"] == "signed_both"
    assert [s["side"] for s in signed["signatures"]] == ["user", "other"]
    assert signed["signatures"][0]["method"] == "triple_tap"


def test_refusal_sets_lender_refused(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt())
    assert fresh_store.sign_other(r["id"], r["terms_fingerprint"], "no", "R", "")["status"] == "lender_refused"


def test_wrong_fingerprint_or_second_signature_is_refused(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt())
    with pytest.raises(ValueError):
        fresh_store.sign_other(r["id"], "0" * 64, "yes", "R", "")
    fresh_store.sign_other(r["id"], r["terms_fingerprint"], "no", "R", "")
    with pytest.raises(ValueError):
        fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "R", "")


def test_a_superseded_version_is_refused(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    old = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt())
    fresh_store.save_user_signed(deal, {**TERMS, "rate_value": 3}, "y", "hi-Latn", salt=store_mod.new_fp_salt())
    with pytest.raises(ValueError):
        fresh_store.sign_other(old["id"], old["terms_fingerprint"], "yes", "R", "")
    assert fresh_store.receipts(deal)[0]["status"] == "borrower_only"
    assert [s["side"] for s in fresh_store.signatures(old["id"])] == ["user"]


def test_sign_token_is_single_use_and_expires(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt())
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"], now=now)
    assert fresh_store.peek_sign_token(tok, now=now + timedelta(seconds=119))
    assert fresh_store.peek_sign_token(tok, now=now + timedelta(seconds=121)) is None
    assert fresh_store.use_sign_token(tok, now=now) and fresh_store.use_sign_token(tok, now=now) is None
    assert fresh_store.peek_sign_token(tok, now=now) is None


def test_lookups_and_owner(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt())
    assert fresh_store.receipt_by_fingerprint(r["terms_fingerprint"])["id"] == r["id"]
    assert fresh_store.receipt_by_share_token(r["share_token"])["id"] == r["id"]
    assert fresh_store.receipt_by_fingerprint("nope") is None
    assert fresh_store.receipt_by_share_token("") is None
    assert fresh_store.owner_of_receipt(r["id"]) == "o1" and fresh_store.owner_of_receipt(999) is None


def test_new_version_keeps_the_old_one(fresh_store):
    deal = fresh_store.create_deal("o1", "", "en")
    a = fresh_store.save_user_signed(deal, TERMS, "x", "en", salt=store_mod.new_fp_salt())
    b = fresh_store.save_user_signed(deal, {**TERMS, "rate_value": 3}, "x", "en", salt=store_mod.new_fp_salt())
    assert (a["version"], b["version"]) == (1, 2) and a["terms_fingerprint"] != b["terms_fingerprint"]
    assert len(fresh_store.receipts(deal)) == 2


def test_legacy_receipts_stay_legacy(fresh_store):
    deal = fresh_store.create_deal("o1", "", "en")
    r = fresh_store.add_receipt(deal, TERMS, "x", "en", "", "t")
    assert r["status"] == "legacy" and r["terms_fingerprint"] == "" and r["signatures"] == []


def test_old_databases_get_the_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.executescript(OLD_SCHEMA)
    conn.execute("INSERT INTO deals (owner, lang, created_at) VALUES ('o', 'en', 't')")
    conn.execute("INSERT INTO receipts (deal_id, version, terms_json, readback_text, lang,"
                 " lender_confirmed_at, user_confirmed_at, fingerprint, created_at)"
                 " VALUES (1, 1, '{}', 'x', 'en', '', 't', 'f', 't')")
    conn.commit()
    conn.close()
    s = store_mod.Store(path)
    assert s.receipts(1)[0]["status"] == "legacy"
    deal = s.create_deal("o", "", "en")
    assert s.save_user_signed(deal, TERMS, "x", "en", salt=store_mod.new_fp_salt())["status"] == "borrower_only"


def test_salt_changes_the_fingerprint_and_is_deterministic():
    f = store_mod.terms_fingerprint
    assert f(TERMS, "x", "en", "a") != f(TERMS, "x", "en", "b")
    assert f(TERMS, "x", "en", "a") == f(TERMS, "x", "en", "a")


def test_same_terms_for_two_owners_get_different_fingerprints_and_unique_lookup(fresh_store):
    a = fresh_store.save_user_signed(fresh_store.create_deal("o1", "", "en"), TERMS, "x", "en", salt=store_mod.new_fp_salt())
    b = fresh_store.save_user_signed(fresh_store.create_deal("o2", "", "en"), TERMS, "x", "en", salt=store_mod.new_fp_salt())
    assert a["terms_fingerprint"] != b["terms_fingerprint"] and a["fp_salt"] != b["fp_salt"]
    assert fresh_store.receipt_by_fingerprint(a["terms_fingerprint"])["id"] == a["id"]
    assert fresh_store.owner_of_receipt(
        fresh_store.receipt_by_fingerprint(b["terms_fingerprint"])["id"]) == "o2"


def test_a_given_salt_is_kept_and_reproduces_the_fingerprint(fresh_store):
    deal = fresh_store.create_deal("o1", "", "en")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "en", salt="s" * 32)
    assert r["fp_salt"] == "s" * 32
    assert r["terms_fingerprint"] == store_mod.terms_fingerprint(store_mod.receipt_terms(TERMS), "x", "en", "s" * 32)


def test_unique_index_rejects_a_duplicate_fingerprint(fresh_store):
    deal = fresh_store.create_deal("o1", "", "en")
    fresh_store.save_user_signed(deal, TERMS, "x", "en", salt="same")
    with pytest.raises(sqlite3.IntegrityError):
        fresh_store.save_user_signed(deal, TERMS, "x", "en", salt="same")


def test_legacy_rows_with_empty_fingerprints_do_not_collide(fresh_store):
    deal = fresh_store.create_deal("o1", "", "en")
    fresh_store.add_receipt(deal, TERMS, "x", "en", "", "t", "2026-01-01T00:00:00+00:00")
    fresh_store.add_receipt(deal, TERMS, "y", "en", "", "t", "2026-01-02T00:00:00+00:00")
    assert fresh_store.receipt_by_fingerprint("") is None


def test_a_receipt_cannot_be_saved_without_the_read_backs_salt(fresh_store):
    deal = fresh_store.create_deal("o", "", "en")
    with pytest.raises(TypeError):
        fresh_store.save_user_signed(deal, TERMS, "x", "en")


def test_signatures_from_before_the_language_column_gain_it(tmp_path):
    path = str(tmp_path / "t3.db")
    conn = sqlite3.connect(path)
    conn.executescript(OLD_SCHEMA + """
        ALTER TABLE receipts ADD COLUMN status TEXT NOT NULL DEFAULT 'legacy';
        CREATE TABLE signatures (id INTEGER PRIMARY KEY, receipt_id INTEGER NOT NULL, side TEXT NOT NULL,
            method TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
            answer TEXT NOT NULL DEFAULT 'yes', signed_at TEXT NOT NULL);
        INSERT INTO signatures (receipt_id, side, method, signed_at) VALUES (1, 'user', 'triple_tap', 'x');""")
    conn.commit()
    conn.close()
    s = store_mod.Store(path)
    assert s.signatures(1)[0]["lang"] == ""
    deal = s.create_deal("o1", "", "hi-Latn")
    r = s.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt())
    signed = s.sign_other(r["id"], r["terms_fingerprint"], "yes", "R", "", "bn")
    assert signed["signatures"][-1]["lang"] == "bn"


def test_save_user_signed_records_keypad_method(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn", salt=store_mod.new_fp_salt(), method="keypad")
    assert fresh_store.signatures(r["id"])[0]["method"] == "keypad"
    with pytest.raises(ValueError):
        fresh_store.save_user_signed(deal, TERMS, "y", "hi-Latn", salt=store_mod.new_fp_salt(), method="voice")


# --- the deal's recording fingerprint (the audio stays on the person's phone) -----------------

def test_recording_fingerprint_set_once(fresh_store):
    deal = fresh_store.create_deal("o1", "Ramesh", "hi-Latn")
    fp = "a" * 64
    assert fresh_store.set_recording("o1", deal, fp, 600) is True
    assert fresh_store.set_recording("o1", deal, "b" * 64, 700) is False  # never replaced
    row = fresh_store.deal("o1", deal)
    assert (row["recording_sha256"], row["recording_seconds"]) == (fp, 600)
    assert row["recording_added_at"]


def test_recording_fingerprint_only_for_the_owner(fresh_store):
    deal = fresh_store.create_deal("o1", "Ramesh", "hi-Latn")
    assert fresh_store.set_recording("o2", deal, "a" * 64, 60) is False
    assert fresh_store.deal("o1", deal)["recording_sha256"] == ""


def test_old_database_gets_recording_columns(tmp_path):
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.executescript(OLD_SCHEMA)
    conn.execute("INSERT INTO deals (owner, lang, created_at) VALUES ('o', 'en', 't')")
    conn.commit()
    conn.close()
    s = store_mod.Store(path)
    row = s.deal("o", 1)
    assert (row["recording_sha256"], row["recording_seconds"], row["recording_added_at"]) == ("", 0, "")
    assert s.set_recording("o", 1, "c" * 64, 5) is True
