"""Deal memory: the spoken receipt, payments, balance, claims and the record.

Intents are matched by rules first (no LLM): phrases in Hinglish, Hindi, English
and Bengali. Every number spoken comes from calculator.py or from the receipt.

Session memory (per WebSocket connection):
    flow             the read-back waiting for the borrower's three taps: terms, read-back,
                     salt and fingerprint (the salt never leaves the server)
    pending_payment  a payment waiting for the lender's "haan"
    active_deal_id   the deal that payments, balance and claims refer to
    receipt_deal_id  a deal saved in this session; a receipt with changed terms adds a version
"""

from __future__ import annotations

import hmac
import urllib.parse
from datetime import date, datetime, timedelta, timezone

from . import calculator, whispers
from .parser import lexicon
from .parser.numbers import find_numbers, join_phrases
from .parser.terms import parse_terms
from .parser.text import normalize, tokenize
from .store import Store, new_fp_salt, now_iso, receipt_terms, terms_fingerprint

PHRASES: dict[str, list[str]] = {
    "make_receipt": [
        "deal pakki", "deal pakka", "pakki hai", "pakki", "save karo", "save kar do",
        "receipt banao", "rasid banao", "raseed banao", "deal done", "save the deal",
        "make receipt", "make a receipt", "डील पक्की", "पक्की", "सेव करो", "रसीद बनाओ",
        "ডিল পাকা", "পাকা", "সেভ করো", "রসিদ বানাও",
    ],
    "play_receipt": [
        "receipt sunao", "rasid sunao", "raseed sunao", "receipt padho", "rasid padho",
        "play receipt", "play the receipt", "read the receipt", "रसीद सुनाओ", "रसीद पढ़ो",
        "রসিদ শোনাও", "রসিদ পড়ো",
    ],
    "show_record": [
        "mera record", "record dikhao", "my record", "show my record", "मेरा रिकॉर्ड",
        "रिकॉर्ड दिखाओ", "আমার রেকর্ড", "রেকর্ড দেখাও",
    ],
    "get_balance": [
        "kitna baaki", "kitna baki", "baaki kitna", "baki kitna", "kitna bacha", "kitne baaki",
        "how much left", "how much is left", "how much do i owe", "balance", "कितना बाकी",
        "बाकी कितना", "कितना बचा", "কত বাকি", "kato baki", "koto baki",
    ],
    "claim": [
        "bol raha", "bol rahe", "bol rahi", "bola tha", "boli thi", "keh raha", "keh rahe",
        "kah raha", "kehta", "kehte", "says", "said", "is saying", "बोल रहा", "बोल रहे",
        "बोला था", "कह रहा", "कह रहे", "বলছে", "বলছেন", "বলেছিল", "বলেছিলেন", "বলেছিলাম", "বলেছি",
    ],
    "paid": [
        "diye", "de diye", "diya", "de diya", "chukaye", "chukaya", "jama kiye", "jama kiya",
        "bhar diye", "paid", "gave", "दिए", "दे दिए", "दिया", "चुकाए", "जमा", "দিলাম",
        "দিয়েছি", "জমা দিলাম", "dilam", "diyechi",
    ],
    "confirm": [
        "haan", "han", "haa", "haanji", "theek hai", "thik hai", "theek", "sahi hai", "mila",
        "mil gaya", "mil gaye", "yes", "yeah", "ok", "okay", "correct", "received", "हाँ",
        "हां", "ठीक है", "सही है", "मिला", "मिल गया", "হ্যাঁ", "হ্যা", "ঠিক আছে", "পেয়েছি",
        "পেলাম", "hya", "thik ache",
    ],
    # With a "no", these make a refusal to come down: "2% pe nahi maan raha".
    "budge": [
        "maan", "maanta", "maanti", "manta", "manega", "maanega", "maan raha", "maan rahe",
        "man raha", "kam", "agree", "agreeing", "agrees", "accept", "budge", "lower",
        "मान", "मानता", "मानेगा", "मान रहा", "मान रहे", "मानते", "कम", "মানছে", "মানবে",
        "মানছেন", "মানছে না", "রাজি", "কম",
    ],
    "reject": [
        "nahi", "nahin", "galat", "galat hai", "no", "wrong", "not received", "नहीं", "नही",
        "गलत", "না", "ভুল", "nai",
    ],
}

_PHRASE_TOKENS = {
    intent: [tuple(tokenize(normalize(p))) for p in phrases] for intent, phrases in PHRASES.items()
}


def _has(tokens: list[str], intent: str) -> bool:
    for phrase in _PHRASE_TOKENS[intent]:
        n = len(phrase)
        if any(tuple(tokens[i : i + n]) == phrase for i in range(len(tokens) - n + 1)):
            return True
    return False


def amounts(text: str, lang: str) -> list[float]:
    lex = lexicon.for_lang(lang) or lexicon.for_lang("en")
    tokens = join_phrases(tokenize(normalize(text)), lex)
    return [s.value for s in find_numbers(tokens, lex)]


def is_refusal(text: str, lang: str) -> bool:
    """The lender won't come down: a "no" with "maan", "kam", "agree"... ("2% pe nahi
    maan raha", "kam nahi karega", "দু শতাংশে মানছে না")."""
    tokens = tokenize(normalize(text))
    return _has(tokens, "reject") and _has(tokens, "budge")


def refused_counter(rate_value: float | None, deal: dict) -> bool:
    """Is this rate the counter-offer Birbal suggested (and the lender just refused)?"""
    from .calculator import PERIODS_PER_YEAR

    offered, period = deal.get("counter_annual"), deal.get("rate_period")
    if rate_value is None or offered is None or period not in PERIODS_PER_YEAR:
        return False
    return abs(rate_value * PERIODS_PER_YEAR[period] - offered) < 1e-6


def detect_intent(text: str, lang: str, memory: dict, live_terms: bool = False) -> str | None:
    """A deal-memory intent, or None for the live path. `live_terms`: a deal is being
    negotiated right now, so "woh 3 rupaye bol raha hai" is the lender's offer, not a
    claim against a saved receipt."""
    tokens = tokenize(normalize(text))
    if memory.get("flow"):
        return "receipt_confirming"
    if _has(tokens, "make_receipt"):
        return "make_receipt"
    if _has(tokens, "play_receipt"):
        return "play_receipt"
    if _has(tokens, "show_record"):
        return "show_record"
    has_number = bool(amounts(text, lang))
    if _has(tokens, "claim") and has_number and not (live_terms and not memory.get("receipt_deal_id")):
        return "check_claim"
    if _has(tokens, "paid") and has_number:
        return "log_payment"
    if _has(tokens, "get_balance"):
        return "get_balance"
    if memory.get("pending_payment") and (_has(tokens, "confirm") or _has(tokens, "reject")):
        return "payment_reply"
    return None


def _only(tokens: list[str], intents: tuple[str, ...]) -> bool:
    """Every word belongs to one of these intents' phrases: a bare "haan, sahi hai"."""
    covered = [False] * len(tokens)
    for intent in intents:
        for phrase in _PHRASE_TOKENS[intent]:
            n = len(phrase)
            for i in range(len(tokens) - n + 1):
                if tuple(tokens[i : i + n]) == phrase:
                    covered[i : i + n] = [True] * n
    words = [c for t, c in zip(tokens, covered) if any(ch.isalnum() for ch in t)]  # not "," or "।"
    return bool(words) and all(words)


def answers_waiting_question(text: str, lang: str, memory: dict, ai: bool = False) -> bool:
    """A yes, a no, or a changed number while Birbal waits for one (the receipt
    read-back, or "Lender se poochho: mila?"). Answered by fixed rules even when the
    AI is on: deciding what "haan" means here needs no model, and must not fail.
    With the AI (`ai`), a reply to the read-back that is more than a bare yes or no is
    the AI's to understand ("rehne do, theek hai" means cancel; decided 8 Dec 2026); a
    changed number still goes to the rules, which read numbers exactly. A spoken yes
    never confirms either way."""
    tokens = tokenize(normalize(text))
    yes_or_no = _has(tokens, "confirm") or _has(tokens, "reject")
    if memory.get("flow"):
        return bool(parse_terms(text, lang)) or (yes_or_no and (not ai or _only(tokens, ("confirm", "reject"))))
    return bool(memory.get("pending_payment")) and yes_or_no


# --- views -----------------------------------------------------------------------------


# Users are in India: dates are shown and "today" is decided in IST (no DST).
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts).astimezone(IST)


def balance_terms(terms: dict, start: date) -> dict:
    principal = calculator.principal_of(terms) or 0.0
    count = calculator.instalment_count_of(terms)
    if "instalment" in terms and count:
        return {"principal": principal, "instalment": terms["instalment"], "instalment_count": count}
    if "total_repayable" in terms:
        return {"principal": principal, "total_repayable": terms["total_repayable"]}
    if "rate_value" in terms and terms.get("rate_period") in calculator.PERIODS_PER_YEAR:
        return {"principal": principal, "start_date": start,
                "annual_rate": calculator.annual_rate(terms["rate_value"], terms["rate_period"])}
    return {"principal": principal}


def schedule_period(terms: dict) -> str | None:
    if "instalment" in terms:
        return terms.get("instalment_period") if terms.get("instalment_period") != "unknown" else None
    if "rate_value" in terms:
        return "month"  # interest is due monthly
    return None


# What the WhatsApp text says about who has signed, by receipt status. Each line stays true
# whatever happens later: "borrower_only" says only what the borrower did.
_SHARE_STATUS = {"signed_both": ("share_confirmed", "share_signed_both"),
                 "lender_refused": ("share_confirmed", "share_refused"),
                 "borrower_only": ("share_confirmed",),
                 "legacy": ("share_legacy",)}


def receipt_links(receipt: dict, base: str = "") -> tuple[str | None, str | None]:
    """(agreement_url, check_url) for a receipt: absolute with `base` (signing.public_base),
    else paths on this site. None for an older receipt that has no share link or no
    salted fingerprint."""
    token, tfp = receipt.get("share_token") or "", receipt.get("terms_fingerprint") or ""
    return (f"{base}/agreement/{token}" if token else None, f"{base}/check/{tfp}" if tfp else None)


def share_text(receipt: dict, lang: str, base: str = "", trusted: bool = False) -> str:
    """The WhatsApp message: the read-back, who has signed (in step with the status), and
    the agreement and check links when they are absolute. No names or numbers of either
    side. For the other side, or (`trusted`) for someone the user trusts."""
    lang = whispers.template_lang(lang)
    lines = whispers.MEMORY_TEMPLATES[lang]
    created = _parse_iso(receipt["created_at"]).date()
    status = receipt.get("status") or "legacy"
    shown_fp = receipt.get("terms_fingerprint") or receipt["fingerprint"]
    parts = [lines["share_trusted"]] if trusted else []
    parts += [f"{lines['share_title']}, {whispers.format_date(created, lang)}", receipt["readback_text"]]
    by_keypad = any(sig.get("side") == "user" and sig.get("method") == "keypad"
                    for sig in receipt.get("signatures") or [])
    parts += [lines["share_confirmed_keypad" if by_keypad and key == "share_confirmed" else key]
              for key in _SHARE_STATUS.get(status, ("share_legacy",))]
    agreement_url, check_url = receipt_links(receipt, base)
    if base:  # a path alone can't be opened from WhatsApp
        if agreement_url:
            parts.append(lines["share_link"].format(url=agreement_url))
        if check_url:
            parts.append(lines["share_check"].format(url=check_url))
    parts.append(f"Fingerprint: {shown_fp[:8]}")
    return "\n".join(parts)


def whatsapp_url(text: str) -> str:
    """A wa.me link: the user picks who gets it in WhatsApp; Birbal stores no contact."""
    return "https://wa.me/?text=" + urllib.parse.quote(text)


def receipt_view(receipt: dict, lang: str | None = None, base: str = "") -> dict:
    """The receipt as the owner's screen shows it: named fields only (never the salt, the
    share token on its own, or the other side's name and number). `base` makes the links
    absolute (signing.public_base); without it they are paths on this site."""
    lang = whispers.template_lang(lang or receipt["lang"])
    created = _parse_iso(receipt["created_at"]).date()
    date_text = whispers.format_date(created, lang)
    shown_fp = receipt.get("terms_fingerprint") or receipt["fingerprint"]
    agreement_url, check_url = receipt_links(receipt, base)
    other = share_text(receipt, lang, base)
    return {
        "id": receipt["id"],
        "deal_id": receipt["deal_id"],
        "version": receipt["version"],
        "terms": receipt["terms"],
        "readback": receipt["readback_text"],
        "lang": receipt["lang"],
        "lender_confirmed_at": receipt["lender_confirmed_at"],
        "user_confirmed_at": receipt["user_confirmed_at"],
        "created_at": receipt["created_at"],
        "date_text": date_text,
        "fingerprint": shown_fp,
        "fingerprint_short": shown_fp[:8],
        "status": receipt.get("status", "legacy"),
        # An earlier version of this deal was signed by both (the store works it out).
        "earlier_signed_both": bool(receipt.get("earlier_signed_both")),
        "share_text": other,
        "agreement_url": agreement_url,
        "check_url": check_url,
        "whatsapp_other_url": whatsapp_url(other),
        "whatsapp_trusted_url": whatsapp_url(share_text(receipt, lang, base, trusted=True)),
    }


def agreed_receipt(store: Store, deal_id: int) -> tuple[dict | None, dict | None]:
    """(basis, latest): balance and claims follow the latest version signed by both, if
    any, else the latest saved version (ruling S16). The screen shows the latest."""
    versions = store.receipts(deal_id)
    if not versions:
        return None, None
    signed = [r for r in versions if r.get("status") == "signed_both"]
    return (signed[-1] if signed else versions[-1]), versions[-1]


def newer_unsigned(basis: dict | None, latest: dict | None) -> dict | None:
    """The newer version not signed by both whose terms differ from the basis: the whisper
    then names both versions."""
    if not basis or not latest or basis["id"] == latest["id"] or basis["terms"] == latest["terms"]:
        return None
    return latest


def recording_view(deal: dict | None) -> dict | None:
    """The fingerprint of the deal's recording (the audio stays on the person's phone), or None."""
    if not deal or not deal.get("recording_sha256"):
        return None
    return {"sha256": deal["recording_sha256"], "seconds": int(deal["recording_seconds"]),
            "added_at": deal["recording_added_at"]}


def deal_view(store: Store, deal: dict, today: date, base: str = "") -> dict:
    basis, receipt = agreed_receipt(store, deal["id"])
    payments = store.payments(deal["id"])
    start = _parse_iso(deal["created_at"]).date()
    terms = basis["terms"] if basis else {}
    bal = calculator.balance(balance_terms(terms, start), payments, today) if terms else None
    made, counted = calculator.on_time(payments, start, schedule_period(terms))
    return {
        "id": deal["id"],
        "counterparty": deal["counterparty"],
        "lang": deal["lang"],
        "status": deal["status"],
        "created_at": deal["created_at"],
        "date_text": whispers.format_date(start, deal["lang"]),
        "receipt": receipt_view(receipt, base=base) if receipt else None,
        "versions": len(store.receipts(deal["id"])),
        "payments": [
            {**p, "paid_on": p["paid_on"].isoformat(),
             "date_text": whispers.format_date(p["paid_on"], deal["lang"])}
            for p in payments
        ],
        "paid": sum(p["amount"] for p in payments),
        "balance": round(bal["total"], 2) if bal else None,
        "on_time": {"made": made, "counted": counted},
        "recording": recording_view(deal),
    }


def record_summary(views: list[dict]) -> dict:
    """'Your repayment record' across all deals (never called a credit score)."""
    payments = [p for v in views for p in v["payments"]]
    made = sum(v["on_time"]["made"] for v in views)
    counted = sum(v["on_time"]["counted"] for v in views)
    return {
        "receipts": sum(1 for v in views if v["receipt"]),
        "payments": len(payments),
        "lender_confirmed": sum(1 for p in payments if p["confirmed_by_lender"]),
        "on_time_rate": round(made / counted * 100) if counted else None,
        "total_repaid": sum(p["amount"] for p in payments),
    }


# --- handlers -----------------------------------------------------------------------------


def _card(event: str, lang: str, display: str, spoken: str, **extra) -> dict:
    return {"type": "memory", "event": event, "lang": whispers.template_lang(lang),
            "headline": display, "lines": [], "say": None, "speak": spoken, "bars": None, **extra}


def _line_card(event: str, key: str, lang: str, money: dict | None = None, **extra) -> dict:
    display, spoken = whispers.memory_line(key, lang, money)
    return _card(event, lang, display, spoken, **extra)


def _active_deal(store: Store, session: dict) -> dict | None:
    deal_id = session["memory"].get("active_deal_id")
    if deal_id:
        found = store.deal(session["owner"], deal_id)
        if found:
            return found
    return store.latest_deal(session["owner"])


def handle(intent: str, text: str, session: dict, store: Store, today: date | None = None, *,
           amount: float | None = None, rate: float | None = None,
           yes: bool | None = None, again: bool = False,
           fingerprint: str | None = None, method: str = "triple_tap") -> dict | None:
    """Run one deal-memory intent. Mutates session["memory"] / session["deal"].
    Returns a whisper-like card (type "memory" or "question"), or None.

    The rules path passes the phrase as `text`; the AI passes what it understood as
    `amount`, `rate` and `yes` instead."""
    today = today or today_ist()
    session.setdefault("memory", {})
    mem = session["memory"]
    lang = session["lang"]
    base = session.get("public_base") or ""  # makes the receipt's links absolute
    if intent != "payment_reply":
        mem.pop("pending_payment", None)

    if intent == "make_receipt":
        return _start_receipt(session, store, again)
    if intent == "receipt_confirming":
        return _confirming(text, session, store)
    if intent == "receipt_cancel":  # the AI heard them drop the receipt: keep the terms
        if not mem.pop("flow", None):
            return None
        return _line_card("receipt_cancelled", "cancelled", lang)
    if intent == "receipt_answer":  # the AI heard a yes or a no to the read-back
        flow = mem.get("flow")
        if not flow:
            return None
        if not yes:
            mem.pop("flow", None)
            return _line_card("receipt_editing", "editing", lang)
        return _tap_needed(session, store)  # a spoken yes never confirms
    if intent == "tap_user":
        return _sign_by_tap(session, store, fingerprint, method)
    if intent == "show_record":
        return _line_card("show_record", "show_record", lang)

    deal = _active_deal(store, session)
    if deal is None:
        return _line_card("no_deal", "no_deal", lang)

    if intent == "log_payment":
        amount = amount or max(amounts(text, lang), default=0)
        if amount <= 0:
            return None
        pid = store.add_payment(deal["id"], amount, today, confirmed_by_lender=False)
        mem["pending_payment"] = {"id": pid, "amount": amount, "deal_id": deal["id"]}
        return _line_card("payment_logged", "payment_ask", lang, {"amount": amount},
                          deal=deal_view(store, deal, today, base))
    if intent == "payment_reply":
        pending = mem.pop("pending_payment")
        rejected = (yes is False) if yes is not None else _has(tokenize(normalize(text)), "reject")
        if rejected:
            return _line_card("payment_unconfirmed", "payment_unconfirmed", lang,
                              deal=deal_view(store, deal, today, base))
        store.confirm_payment(pending["id"])
        return _line_card("payment_confirmed", "payment_confirmed", lang,
                          {"amount": pending["amount"]}, deal=deal_view(store, deal, today, base))

    view = deal_view(store, deal, today, base)
    basis, receipt = agreed_receipt(store, deal["id"])
    newer = newer_unsigned(basis, receipt)
    if intent == "get_balance":
        balance = {"balance": view["balance"] or 0}
        if newer:
            card = _basis_card("balance", "balance_signed", lang, basis, newer, balance, deal=view)
        else:
            card = _line_card("balance", "balance", lang, balance, deal=view)
        card["figure"] = whispers.format_inr(view["balance"] or 0)
        return card
    if intent == "play_receipt":
        return _play_receipt(receipt, lang, view, base)
    if intent == "check_claim":
        return _check_claim(text, lang, view, basis, rate=rate, amount=amount, base=base, newer=newer)
    return None


def _basis_card(event: str, key: str, lang: str, basis: dict, newer: dict,
                money: dict | None = None, fields: dict | None = None, extra_spoken: str = "",
                **extra) -> dict:
    """A balance or claim line that follows the version both signed, naming it and the
    newer version that isn't signed by both (ruling S16). `fields` fill the template;
    `extra` goes on the card."""
    display, spoken = whispers.memory_line(key, lang, money, signed=str(basis["version"]), **(fields or {}))
    note, _ = whispers.memory_line("newer_unsigned", lang, newer=str(newer["version"]))
    spoken_all = " ".join(p for p in (spoken, extra_spoken, note) if p)
    return _card(event, lang, f"{display} {note}", spoken_all, **extra)


def _start_receipt(session: dict, store: Store, again: bool = False) -> dict | None:
    """Read the terms back for the borrower to confirm with three taps. A repeated "deal
    pakki" while a read-back is open shows that read-back again, with its tap button
    (`again`, from the button, reads it back afresh). Terms the deal's latest saved version
    already has start nothing: a calm card names that version and its status (ruling
    S15). Receipts are for loans only for now: a deal of another kind gets a calm card
    saying so."""
    from .graph import compute_result, missing_terms  # local: graph imports this module

    from .agent import is_loan_kind

    lang, deal = session["lang"], session.get("deal") or {}
    if not is_loan_kind(deal.get("kind")):  # the button, the AI and the rules all come here
        return _line_card("receipt_loans_only", "receipt_loans_only", lang)
    missing = missing_terms(deal)
    if missing:
        return whispers.compose_question(missing[0], deal, lang)
    if compute_result(deal) is None:
        return _line_card("need_terms", "need_terms", lang)
    if not calculator.principal_of(deal):  # a receipt without the amount means nothing
        return whispers.compose_question("principal", deal, lang)
    terms = receipt_terms(deal)
    versions = _session_versions(session, store)
    if versions and versions[-1]["terms"] == terms:  # signed means locked: nothing new to sign
        session["memory"].pop("flow", None)
        return _already_saved(versions[-1], lang, session.get("public_base") or "")
    flow = session["memory"].get("flow")
    if flow and flow["terms"] == terms and not again:
        return _tap_needed(session, store)  # the same read-back, with its button (after a reload too)
    display = whispers.readback(terms, lang)
    spoken_readback = whispers.readback(terms, lang, spoken=True)
    templates = whispers.MEMORY_TEMPLATES[whispers.template_lang(lang)]
    ask_display, ask_spoken = whispers.tap_line("ask_user", lang, session.get("channel", "screen"))
    # A new version of a deal both signed: say so before the read-back.
    warn = templates["new_version_signed"] + " " \
        if any(r.get("status") == "signed_both" for r in versions) else ""
    # Each read-back has its own random salt, kept only server-side with the pending
    # receipt; the fingerprint shown is what the borrower's three taps must carry.
    salt = new_fp_salt()
    fingerprint = terms_fingerprint(terms, display, lang, salt)
    session["memory"]["flow"] = {
        "terms": terms, "readback": display, "counterparty": deal.get("counterparty", ""),
        # Every loan kind ("gold loan", "karz", "ऋण") is saved as "loan": receipts are for loans.
        "lang": lang, "kind": "loan", "salt": salt, "fingerprint": fingerprint,
    }
    return _card(
        "receipt_readback", lang, display,
        f"{warn}{templates['announce']} {spoken_readback} {ask_spoken}",
        receipt=_readback_receipt(session, store),
        lines=[f"{warn}{templates['announce']}", ask_display],
    )


def _session_versions(session: dict, store: Store) -> list[dict]:
    """The saved versions of the deal this session saved a receipt for (oldest first)."""
    deal_id = session["memory"].get("receipt_deal_id")
    if not deal_id or not store.deal(session["owner"], deal_id):
        return []
    return store.receipts(deal_id)


def _already_saved(receipt: dict, lang: str, base: str = "") -> dict:
    """"Deal pakki" again with the terms already saved: which version, and who signed it.
    The card shows that receipt (with "Naya QR" while it waits for the other side)."""
    tl = whispers.template_lang(lang)
    status = receipt.get("status") or "legacy"
    words = whispers.MEMORY_TEMPLATES[tl].get(f"status_{status}") or whispers.MEMORY_TEMPLATES[tl]["status_legacy"]
    display, spoken = whispers.memory_line("already_saved", lang, version=str(receipt["version"]), status=words)
    return _card("receipt_already_saved", lang, display, spoken, receipt=receipt_view(receipt, lang, base))


def _next_version(session: dict, store: Store) -> int:
    deal_id = session["memory"].get("receipt_deal_id")
    if not deal_id or not store.deal(session["owner"], deal_id):
        return 1
    return max((r["version"] for r in store.receipts(deal_id)), default=0) + 1


def _confirming(text: str, session: dict, store: Store) -> dict | None:
    from .graph import merge_terms

    lang, mem = session["lang"], session["memory"]
    tokens = tokenize(normalize(text))
    terms = parse_terms(text, lang) or {}
    merged, changed = merge_terms(session.get("deal") or {}, terms)
    if [k for k in changed if k not in ("counterparty", "deduction_mentioned")]:
        # A changed number: back to the terms, then read them again.
        session["deal"] = merged
        mem.pop("flow", None)
        return _start_receipt(session, store)
    if _has(tokens, "reject"):
        mem.pop("flow", None)
        return _line_card("receipt_editing", "editing", lang)
    if _has(tokens, "confirm") or _has(tokens, "make_receipt"):
        # A spoken yes never confirms; "deal pakki" again (after a reload, say) shows the
        # read-back again with its tap button.
        return _tap_needed(session, store)
    return None


def _readback_receipt(session: dict, store: Store) -> dict:
    """The pending read-back as the screen shows it (named fields only: never the salt)."""
    flow = session["memory"]["flow"]
    return {"terms": flow["terms"], "readback": flow["readback"], "fingerprint": flow["fingerprint"],
            "version": _next_version(session, store), "tap": True}


def _tap_needed(session: dict, store: Store) -> dict:
    """"Haan" is not enough: the borrower confirms with three taps on the screen. The card
    carries the read-back again, so the tap button stays on screen."""
    extra = {"receipt": _readback_receipt(session, store)} if session["memory"].get("flow") else {}
    display, spoken = whispers.tap_line("tap_needed", session["lang"], session.get("channel", "screen"))
    return _card("receipt_tap_needed", session["lang"], display, spoken, **extra)


def open_readback_card(session: dict, store: Store) -> dict | None:
    """The read-back still waiting for the three taps (after a reload, say), with its tap
    button; None when none is open or the deal no longer says what it read back."""
    close_stale_flow(session)
    return _tap_needed(session, store) if (session.get("memory") or {}).get("flow") else None


def close_stale_flow(session: dict) -> None:
    """The deal's terms changed while a read-back was open (the AI heard a correction):
    that read-back is no longer what the deal says, so it is closed."""
    mem = session.get("memory") or {}
    flow = mem.get("flow")
    if flow and receipt_terms(session.get("deal") or {}) != flow.get("terms"):
        mem.pop("flow", None)


def _sign_by_tap(session: dict, store: Store, fingerprint: str | None,
                 method: str = "triple_tap") -> dict | None:
    """The borrower's three taps. They must carry the fingerprint of the read-back showing
    now, and that read-back must still match the deal. A tap on an older read-back gets
    the current one again (same salt); a deal that changed since gets a new read-back.
    Nothing is saved in either case. The lender signs later, on their own phone."""
    mem, lang = session["memory"], session["lang"]
    flow = mem.get("flow")
    if not flow:  # a late tap on a card whose read-back is already signed or closed
        return _line_card("receipt_nothing_to_confirm", "nothing_to_confirm", lang)
    channel = session.get("channel", "screen")
    display, spoken = whispers.tap_line("stale_version", lang, channel)
    current = terms_fingerprint(receipt_terms(session.get("deal") or {}), flow["readback"],
                                flow["lang"], flow["salt"])
    if not hmac.compare_digest(current.encode(), str(flow.get("fingerprint", "")).encode()):
        again = _start_receipt(session, store, again=True)  # the deal changed: read it again
        if again is not None and again.get("event") == "receipt_already_saved":
            return again  # changed back to the terms already saved: nothing new to sign
        if again is None or again.get("event") != "receipt_readback":
            mem.pop("flow", None)
            return _card("receipt_stale", lang, display, spoken)
        return _card("receipt_stale", lang, display, f"{spoken} {again['speak']}",
                     receipt=again["receipt"], lines=again["lines"])
    if not isinstance(fingerprint, str) or not hmac.compare_digest(
            fingerprint.encode(), current.encode()):
        # An older card: show the current read-back again; its salt and fingerprint stay.
        templates = whispers.MEMORY_TEMPLATES[whispers.template_lang(lang)]
        return _card("receipt_stale", lang, display,
                     f"{spoken} {whispers.readback(flow['terms'], lang, spoken=True)}",
                     receipt=_readback_receipt(session, store),
                     lines=[templates["announce"], whispers.tap_line("ask_user", lang, channel)[0]])
    deal_id = mem.get("receipt_deal_id")
    if not deal_id or not store.deal(session["owner"], deal_id):
        deal_id = store.create_deal(session["owner"], flow["counterparty"], flow["lang"])
    receipt = store.save_user_signed(deal_id, flow["terms"], flow["readback"], flow["lang"],
                                     kind=flow["kind"], salt=flow["salt"], method=method)
    mem.pop("flow", None)
    mem["receipt_deal_id"] = mem["active_deal_id"] = deal_id
    waiting = mem.pop("recording", None)  # the deal's recording ended before its receipt
    if isinstance(waiting, dict):
        store.set_recording(session["owner"], deal_id, waiting["sha256"], waiting["seconds"])
    display, spoken = whispers.memory_line("user_signed", lang)
    return _card("receipt_user_signed", lang, display, spoken,
                 receipt=receipt_view(receipt, lang, session.get("public_base") or ""))


# --- the other side signs on their own phone ------------------------------------------------


def receipt_awaiting_other(store: Store, session: dict, deal_id: int | None = None) -> dict | None:
    """The receipt a new QR is for: the latest version of the deal asked about (or the
    deal just signed here), if it is waiting for the other side; else the owner's newest
    deal whose latest version is. A refused or superseded version never is."""
    owner, mem = session["owner"], session.get("memory") or {}
    chosen = deal_id or mem.get("receipt_deal_id")
    if chosen:
        candidates = [d for d in [store.deal(owner, chosen)] if d]
    else:
        candidates = store.deals(owner)
    for deal in candidates:
        latest = store.latest_receipt(deal["id"])
        if latest and latest.get("status") == "borrower_only":
            return latest
    return None


def sign_qr_card(session: dict, store: Store, deal_id: int | None = None) -> dict:
    """"Naya QR": the receipt waiting for the other side (main.py adds the QR and link),
    or a calm line when nothing is waiting."""
    lang = session["lang"]
    receipt = receipt_awaiting_other(store, session, deal_id)
    if receipt is None:
        return _line_card("receipt_nothing_to_sign", "nothing_to_sign", lang)
    display, spoken = whispers.memory_line("sign_qr", lang)
    return _card("receipt_sign_qr", lang, display, spoken,
                 receipt=receipt_view(receipt, lang, session.get("public_base") or ""))


def qr_wait_card(session: dict) -> dict:
    """Too many new QR codes in a minute: a calm line, no QR."""
    return _line_card("receipt_qr_wait", "qr_wait", session["lang"])


def other_side_card(receipt: dict, base: str = "") -> dict:
    """What the owner's screen shows when the other side answers on their phone: signed
    by both, or refused (the receipt stays saved as the borrower's alone). No name or
    number of the other side: only that they answered."""
    lang = receipt["lang"]
    key = "signed_both" if receipt.get("status") == "signed_both" else "lender_refused"
    display, spoken = whispers.memory_line(key, lang)
    return _card(f"receipt_{key}", lang, display, spoken, receipt=receipt_view(receipt, lang, base))


def _play_receipt(receipt: dict | None, lang: str, view: dict, base: str = "") -> dict:
    if receipt is None:
        return _line_card("no_deal", "no_deal", lang)
    rv = receipt_view(receipt, lang, base)
    spoken_rb = whispers.readback(receipt["terms"], lang, spoken=True)
    display, _ = whispers.memory_line("play_receipt", lang, date=rv["date_text"],
                                      readback=receipt["readback_text"])
    _, spoken = whispers.memory_line("play_receipt", lang, date=rv["date_text"], readback=spoken_rb)
    return _card("play_receipt", lang, display, spoken, receipt=rv, deal=view)


def _check_claim(text: str, lang: str, view: dict, receipt: dict | None,
                 rate: float | None = None, amount: float | None = None, base: str = "",
                 newer: dict | None = None) -> dict | None:
    """Compare the other side's figure with `receipt`: the version both signed, else the
    latest. `newer`: a newer version not signed by both, named in the whisper too."""
    receipt_rate = receipt["terms"].get("rate_value") if receipt else None
    if rate is not None or amount is not None:  # from the AI
        claimed_terms = {"rate_value": rate} if rate is not None else {}
        small = []
    else:
        claimed_terms = parse_terms(text, lang) or {}
        small = [a for a in amounts(text, lang) if a <= 10]
    if "rate_value" not in claimed_terms and receipt_rate is not None and small:
        # "3 rupaye bola tha": about a deal with a rate, a figure this small is the rate.
        claimed_terms = {"rate_value": small[0]}
    if "rate_value" in claimed_terms and receipt_rate is not None:
        agreed = receipt["terms"]["rate_value"]
        claimed = claimed_terms["rate_value"]
        rv = receipt_view(receipt, lang, base)
        if claimed == agreed:
            if newer:
                return _basis_card("claim_matches", "claim_matches_signed", lang, receipt, newer, receipt=rv)
            return _line_card("claim_matches", "claim_matches", lang, receipt=rv)
        spoken_rb = whispers.readback(receipt["terms"], lang, spoken=True)
        figures = {"claimed": whispers.fmt_num(claimed), "agreed": whispers.fmt_num(agreed),
                   "date": rv["date_text"]}
        if newer:
            return _basis_card("mismatch", "mismatch_rate_signed", lang, receipt, newer, fields=figures,
                               extra_spoken=spoken_rb, receipt=rv, theirs=figures["claimed"],
                               yours=figures["agreed"], unit="rate", deal=view)
        display, spoken = whispers.memory_line("mismatch_rate", lang, **figures)
        return _card("mismatch", lang, display, f"{spoken} {spoken_rb}", receipt=rv,
                     theirs=whispers.fmt_num(claimed), yours=whispers.fmt_num(agreed),
                     unit="rate", deal=view)
    claimed_amount = amount if amount is not None else max(amounts(text, lang), default=0)
    if not claimed_amount:
        return None
    balance = view["balance"] or 0
    if calculator.round_rupees(claimed_amount) == calculator.round_rupees(balance):
        if newer and receipt:
            return _basis_card("claim_matches", "claim_matches_signed", lang, receipt, newer, deal=view)
        return _line_card("claim_matches", "claim_matches", lang, deal=view)
    money = {"claimed": claimed_amount, "balance": balance}
    if newer and receipt:
        card = _basis_card("mismatch", "mismatch_signed", lang, receipt, newer, money, deal=view)
    else:
        card = _line_card("mismatch", "mismatch", lang, money, deal=view)
    card.update(theirs=whispers.format_inr(claimed_amount), yours=whispers.format_inr(balance),
                unit="amount")
    return card


def today_ist() -> date:
    return datetime.now(IST).date()
