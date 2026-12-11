"""Whisper and question templates per language, and Indian money formatting.

Templates only place numbers that calculator.py computed (or terms the lender
said, echoed back for confirmation). They state facts and questions, never
"accept" or "reject". Each whisper has a display form (₹1,20,000) and a spoken
form ("1 lakh 20 hazaar rupaye").
"""

from __future__ import annotations

from .calculator import BANK_REFERENCE_RATE, PERIODS_PER_YEAR, counter_rate, round_rupees

FALLBACK_LANG = "en"  # Tier 2/3 languages get English whispers for now

_UNITS = {
    "hi-Latn": ("crore", "lakh", "hazaar", "rupaye"),
    "hi": ("करोड़", "लाख", "हज़ार", "रुपये"),
    "en": ("crore", "lakh", "thousand", "rupees"),
    "bn": ("কোটি", "লাখ", "হাজার", "টাকা"),
}

TEMPLATES: dict[str, dict[str, str]] = {
    "hi-Latn": {
        "headline": "{annual}% saal",
        "cost": "Yeh saal ka {annual}% hai. {months} mahine mein {interest} byaaj.",
        "cost_year": "Yeh saal ka {annual}% hai. Saal mein {interest} byaaj.",
        "rate_only": "Yeh saal ka {annual}% hai.",
        "compare": "Bank kisan loan pe lagbhag {bank_interest}.",
        "counter": "Bolo {lower} rupaye sainkda.",
        "counter_pct": "Bolo {lower} percent.",
        "counter_early": "Poochho: jaldi lautaya to kitna?",
        "below_bank": "Yeh bank ke {bank}% se kam hai. Theek lage to boliye: deal pakki.",
        "above_bank": "Bank ke {bank}% se {times} guna.",
        "close_deal": "Theek lage to boliye: deal pakki.",
        "too_high": "Saal ka {annual}%: bahut zyada. Woh kam nahi kar rahe. Ho sake to yeh loan mat lo; bank ya self-help group se poochho.",
        "received": "Haath mein {received} hi aayenge.",
        "instalment": "{count} kist mein {total} lautana. {extra} zyada.",
        "effective": "Saal ka lagbhag {effective}% padta hai.",
        "flat": "{extra} zyada lautana. Saal ka {annual}% hai.",
        "flat_no_months": "{extra} zyada lautana.",
        "ask_period": "Poochho: mahine ka ya saal ka?",
        "needs_ai": "Is tarah ki deal ke liye AI key chahiye",
        "kinds_off": "Is server par band hai",
        "ai_unavailable": "Birbal abhi hisaab nahi laga pa raha. Thodi der mein phir boliye.",
        "call_on": "Phone call chal rahi hai. Call khatam hone par yahan se boliye.",
        "call_over": "Yeh call khatam ho chuki hai. App se phir call kariye.",
        "searching": "Zara rukiye, main search karke abhi batata hoon.",
        "search_failed": "Abhi search se jawab nahi mila. Thodi der mein phir poochhiye.",
        "ask_amount": "Poochho: kul kitna dena hai?",
        "ask_principal": "Poochho: kitne paise milenge?",
        "ask_rate": "Poochho: byaaj kitna lagega?",
        "ask_deduction": "Poochho: kitna kaatoge?",
        "ask_count": "Poochho: kitni kist?",
        "ask_instalment_period": "Poochho: har hafte ya har mahine?",
        "ask_grams": "Poochho: kitne gram ka?",
        "confirm_rate": "Poochho: sach mein {rate_value} sainkda?",
        "confirm_principal": "Poochho: sach mein {principal}?",
        "confirm_instalment_count": "Poochho: sach mein {instalment_count} kist?",
        "confirm_deduction": "Poochho: kitna kaatoge, aur haath mein kitna?",
        "ask_language": "Is bhasha ke liye AI key chahiye.",
    },
    "hi": {
        "headline": "{annual}% सालाना",
        "cost": "यह साल का {annual}% है। {months} महीने में {interest} ब्याज।",
        "cost_year": "यह साल का {annual}% है। साल में {interest} ब्याज।",
        "rate_only": "यह साल का {annual}% है।",
        "compare": "बैंक किसान लोन पर लगभग {bank_interest}।",
        "counter": "बोलो {lower} रुपये सैकड़ा।",
        "counter_pct": "बोलो {lower} प्रतिशत।",
        "counter_early": "पूछो: जल्दी लौटाया तो कितना?",
        "below_bank": "यह बैंक के {bank}% से कम है। ठीक लगे तो बोलिए: डील पक्की।",
        "above_bank": "बैंक के {bank}% का {times} गुना।",
        "close_deal": "ठीक लगे तो बोलिए: डील पक्की।",
        "too_high": "साल का {annual}%: बहुत ज़्यादा। वो कम नहीं कर रहे। हो सके तो यह लोन मत लो; बैंक या स्वयं सहायता समूह से पूछो।",
        "received": "हाथ में {received} ही आएंगे।",
        "instalment": "{count} किस्त में {total} लौटाना। {extra} ज़्यादा।",
        "effective": "साल का लगभग {effective}% पड़ता है।",
        "flat": "{extra} ज़्यादा लौटाना। साल का {annual}% है।",
        "flat_no_months": "{extra} ज़्यादा लौटाना।",
        "ask_period": "पूछो: महीने का या साल का?",
        "needs_ai": "इस तरह की डील के लिए AI key चाहिए",
        "kinds_off": "इस सर्वर पर बंद है",
        "ai_unavailable": "बीरबल अभी हिसाब नहीं लगा पा रहा। थोड़ी देर में फिर बोलिए।",
        "call_on": "फ़ोन कॉल चल रही है। कॉल ख़त्म होने पर यहाँ से बोलिए।",
        "call_over": "यह कॉल ख़त्म हो चुकी है। ऐप से फिर कॉल कीजिए।",
        "searching": "ज़रा रुकिए, मैं सर्च करके अभी बताता हूँ।",
        "search_failed": "अभी सर्च से जवाब नहीं मिला। थोड़ी देर में फिर पूछिए।",
        "ask_amount": "पूछो: कुल कितना देना है?",
        "ask_principal": "पूछो: कितने पैसे मिलेंगे?",
        "ask_rate": "पूछो: ब्याज कितना लगेगा?",
        "ask_deduction": "पूछो: कितना काटोगे?",
        "ask_count": "पूछो: कितनी किस्त?",
        "ask_instalment_period": "पूछो: हर हफ्ते या हर महीने?",
        "ask_grams": "पूछो: कितने ग्राम का?",
        "confirm_rate": "पूछो: सच में {rate_value} सैकड़ा?",
        "confirm_principal": "पूछो: सच में {principal}?",
        "confirm_instalment_count": "पूछो: सच में {instalment_count} किस्त?",
        "confirm_deduction": "पूछो: कितना काटोगे, और हाथ में कितना?",
        "ask_language": "इस भाषा के लिए AI key चाहिए।",
    },
    "en": {
        "headline": "{annual}% a year",
        "cost": "That's {annual}% a year. {interest} interest in {months} months.",
        "cost_year": "That's {annual}% a year. {interest} interest a year.",
        "rate_only": "That's {annual}% a year.",
        "compare": "A bank farm loan costs about {bank_interest}.",
        "counter": "Say: {lower} per hundred.",
        "counter_pct": "Say: {lower} percent.",
        "counter_early": "Ask: how much if I repay early?",
        "below_bank": "That's below the bank's {bank}%. If it suits you, say: deal done.",
        "above_bank": "{times} times the bank's {bank}%.",
        "close_deal": "If it suits you, say: deal done.",
        "too_high": "{annual}% a year: far too high, and they won't come down. If you can, don't take this loan; ask a bank or a self-help group.",
        "received": "You only get {received} in hand.",
        "instalment": "{count} payments, {total} in all. {extra} extra.",
        "effective": "That's about {effective}% a year.",
        "flat": "{extra} extra to repay. That's {annual}% a year.",
        "flat_no_months": "{extra} extra to repay.",
        "ask_period": "Ask: per month or per year?",
        "needs_ai": "This kind of deal needs an AI key",
        "kinds_off": "Turned off on this server",
        "ai_unavailable": "Birbal can't work this out right now. Try again in a moment.",
        "call_on": "A phone call is on. Use this screen again when the call ends.",
        "call_over": "This call has ended. Call again from the app.",
        "searching": "One moment, let me search and tell you what I find.",
        "search_failed": "The search didn't give an answer in time. Ask again in a moment.",
        "ask_amount": "Ask: how much in total?",
        "ask_principal": "Ask: how much will I get?",
        "ask_rate": "Ask: how much interest?",
        "ask_deduction": "Ask: how much is cut?",
        "ask_count": "Ask: how many payments?",
        "ask_instalment_period": "Ask: every week or every month?",
        "ask_grams": "Ask: how many grams?",
        "confirm_rate": "Ask: really {rate_value} per hundred?",
        "confirm_principal": "Ask: really {principal}?",
        "confirm_instalment_count": "Ask: really {instalment_count} payments?",
        "confirm_deduction": "Ask: how much is cut, and how much in hand?",
        "ask_language": "This language needs an AI key.",
    },
    "bn": {
        "headline": "বছরে {annual}%",
        "cost": "এটা বছরে {annual}%। {months} মাসে {interest} সুদ।",
        "cost_year": "এটা বছরে {annual}%। বছরে {interest} সুদ।",
        "rate_only": "এটা বছরে {annual}%।",
        "compare": "ব্যাংকের কিষাণ লোনে প্রায় {bank_interest}।",
        "counter": "বলুন {lower} টাকা শতকরা।",
        "counter_pct": "বলুন {lower} শতাংশ।",
        "counter_early": "জিজ্ঞেস করুন: আগে শোধ করলে কত?",
        "below_bank": "এটা ব্যাংকের {bank}% এর চেয়ে কম। ঠিক মনে হলে বলুন: ডিল পাকা।",
        "above_bank": "ব্যাংকের {bank}% এর {times} গুণ।",
        "close_deal": "ঠিক মনে হলে বলুন: ডিল পাকা।",
        "too_high": "বছরে {annual}%: অনেক বেশি। ওরা কমাচ্ছে না। পারলে এই ঋণ নেবেন না; ব্যাংক বা স্বনির্ভর গোষ্ঠীতে জিজ্ঞেস করুন।",
        "received": "হাতে পাবেন মাত্র {received}।",
        "instalment": "{count}টা কিস্তিতে {total}। {extra} বেশি।",
        "effective": "বছরে প্রায় {effective}% পড়ে।",
        "flat": "{extra} বেশি ফেরত। বছরে {annual}%।",
        "flat_no_months": "{extra} বেশি ফেরত।",
        "ask_period": "জিজ্ঞেস করুন: মাসে না বছরে?",
        "needs_ai": "এই ধরনের ডিলের জন্য AI কী লাগবে",
        "kinds_off": "এই সার্ভারে বন্ধ",
        "ai_unavailable": "বীরবল এখন হিসাব করতে পারছে না। একটু পরে আবার বলুন।",
        "call_on": "ফোন কল চলছে। কল শেষ হলে আবার এখান থেকে বলুন।",
        "call_over": "এই কল শেষ হয়ে গেছে। অ্যাপ থেকে আবার কল করুন।",
        "searching": "একটু দাঁড়ান, আমি খুঁজে দেখে এখনই বলছি।",
        "search_failed": "এখন খুঁজে উত্তর পাওয়া গেল না। একটু পরে আবার জিজ্ঞেস করুন।",
        "ask_amount": "জিজ্ঞেস করুন: মোট কত দিতে হবে?",
        "ask_principal": "জিজ্ঞেস করুন: কত টাকা পাবেন?",
        "ask_rate": "জিজ্ঞেস করুন: সুদ কত?",
        "ask_deduction": "জিজ্ঞেস করুন: কত কাটবে?",
        "ask_count": "জিজ্ঞেস করুন: কটা কিস্তি?",
        "ask_instalment_period": "জিজ্ঞেস করুন: সপ্তাহে না মাসে?",
        "ask_grams": "জিজ্ঞেস করুন: কত গ্রাম?",
        "confirm_rate": "জিজ্ঞেস করুন: সত্যিই শতকরা {rate_value}?",
        "confirm_principal": "জিজ্ঞেস করুন: সত্যিই {principal}?",
        "confirm_instalment_count": "জিজ্ঞেস করুন: সত্যিই {instalment_count}টা কিস্তি?",
        "confirm_deduction": "জিজ্ঞেস করুন: কত কাটবে, হাতে কত?",
        "ask_language": "এই ভাষার জন্য AI key লাগবে।",
    },
}

QUESTION_KEYS = {
    "period": "ask_period",
    "principal": "ask_principal",
    "rate": "ask_rate",
    "deduction": "ask_deduction",
    "count": "ask_count",
    "instalment_period": "ask_instalment_period",
    "grams": "ask_grams",
    "amount": "ask_amount",
    "language": "ask_language",
    "confirm_rate": "confirm_rate",
    "confirm_principal": "confirm_principal",
    "confirm_instalment_count": "confirm_instalment_count",
    "confirm_deduction": "confirm_deduction",
}


def template_lang(lang: str) -> str:
    return lang if lang in TEMPLATES else FALLBACK_LANG


# --- formatting --------------------------------------------------------------


def indian_grouping(n: int) -> str:
    """1200000 -> '12,00,000'."""
    sign, s = ("-", str(-n)) if n < 0 else ("", str(n))
    if len(s) <= 3:
        return sign + s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join(groups + [tail])


def format_inr(amount: float) -> str:
    return "₹" + indian_grouping(round_rupees(amount))


def spoken_amount(amount: float, lang: str) -> str:
    """'1 lakh 20 hazaar rupaye' - the way people say money aloud."""
    crore_w, lakh_w, thousand_w, rupee_w = _UNITS[template_lang(lang)]
    n = round_rupees(amount)
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, rest = divmod(n, 1000)
    parts = [f"{v} {w}" for v, w in ((crore, crore_w), (lakh, lakh_w), (thousand, thousand_w)) if v]
    if rest or not parts:
        parts.append(str(rest))
    return " ".join(parts) + f" {rupee_w}"


def fmt_pct(x: float) -> str:
    """36 -> '36', 1.5 -> '1.5', 5812.4 -> '5,812'."""
    if x >= 10:
        return indian_grouping(round_rupees(x))
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def fmt_num(x: float) -> str:
    """A term as spoken: 3 -> '3', 2.5 -> '2.5'."""
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def fmt_months(x: float) -> str:
    return fmt_num(round(x, 1))


# --- composition ---------------------------------------------------------------


def _fill(lang: str, key: str, money: dict[str, float], other: dict[str, str]) -> tuple[str, str]:
    """(display text, spoken text) for one template."""
    tpl = TEMPLATES[lang][key]
    display = tpl.format(**{k: format_inr(v) for k, v in money.items()}, **other)
    spoken = tpl.format(**{k: spoken_amount(v, lang) for k, v in money.items()}, **other)
    return display, spoken


def compose_whisper(result: dict, deal: dict, lang: str) -> dict:
    """The whisper card for a computed result."""
    lang = template_lang(lang)
    lines: list[tuple[str, str]] = []
    say: tuple[str, str] | None = None
    their_rate: float | None = None
    counter_annual: float | None = None
    kind = result["kind"]

    if kind in ("interest", "rate_only"):
        annual = result["annual_rate"]
        their_rate = result.get("effective_annual_rate", annual)
        pct = {"annual": fmt_pct(annual)}
        if kind == "rate_only":
            lines.append(_fill(lang, "rate_only", {}, pct))
        else:
            key = "cost_year" if result["months_assumed"] else "cost"
            lines.append(_fill(lang, key, {"interest": result["interest"]},
                               {**pct, "months": fmt_months(result["months"])}))
            if result["received"] < result["principal"]:
                lines.append(_fill(lang, "received", {"received": result["received"]}, {}))
            lines.append(_fill(lang, "compare", {"bank_interest": result["bank_interest"]}, {}))
        # One number to bargain towards, kept for the whole deal (deal["counter_annual"],
        # stored by the caller): asked again while they are above it; once the rate is
        # at or below it, there is nothing left to haggle over: offer to close.
        period = deal.get("rate_period")
        offered = deal.get("counter_annual")
        if offered is not None and period in PERIODS_PER_YEAR:
            if annual > offered + 1e-9:
                lower = offered / PERIODS_PER_YEAR[period]
            else:
                lower = None
                say = _fill(lang, "close_deal", {}, {})
        else:
            lower = counter_rate(deal["rate_value"], period) if "rate_value" in deal else None
            if lower is not None:
                counter_annual = round(lower * PERIODS_PER_YEAR[period], 4)
        if lower is not None:
            key = "counter_pct" if deal.get("rate_basis") == "percent" else "counter"
            say = _fill(lang, key, {}, {"lower": fmt_num(lower)})
        elif say is None:
            say = _fill(lang, "counter_early", {}, {})
        headline = TEMPLATES[lang]["headline"].format(annual=fmt_pct(their_rate))

    elif kind == "instalment":
        their_rate = result["effective_annual_rate"]
        lines.append(_fill(lang, "instalment", {"total": result["total"], "extra": result["extra"]},
                           {"count": str(result["count"])}))
        if result["received"] < result["principal"]:
            lines.append(_fill(lang, "received", {"received": result["received"]}, {}))
        lines.append(_fill(lang, "effective", {}, {"effective": fmt_pct(their_rate)}))
        lines.append(_fill(lang, "compare", {"bank_interest": result["bank_interest"]}, {}))
        say = _fill(lang, "counter_early", {}, {})
        headline = TEMPLATES[lang]["headline"].format(annual=fmt_pct(their_rate))

    else:  # flat
        if result.get("annual_rate") is not None:
            their_rate = result["annual_rate"]
            lines.append(_fill(lang, "flat", {"extra": result["extra"]},
                               {"annual": fmt_pct(their_rate)}))
            lines.append(_fill(lang, "compare", {"bank_interest": result["bank_interest"]}, {}))
            headline = TEMPLATES[lang]["headline"].format(annual=fmt_pct(their_rate))
        else:
            lines.append(_fill(lang, "flat_no_months", {"extra": result["extra"]}, {}))
            headline = format_inr(result["extra"])
        say = _fill(lang, "counter_early", {}, {})

    # Already at or below the bank's rate: no counter-offer to suggest. Say so, and
    # how to make the receipt if they want it (a fact and an option, not advice).
    if their_rate is not None and their_rate <= BANK_REFERENCE_RATE:
        say = _fill(lang, "below_bank", {}, {"bank": fmt_num(BANK_REFERENCE_RATE)})
    # Far above it: say how far, as plainly (twice the bank's rate or more).
    above = None
    if their_rate is not None and their_rate >= 2 * BANK_REFERENCE_RATE:
        times = their_rate / BANK_REFERENCE_RATE
        above = _fill(lang, "above_bank", {}, {
            "bank": fmt_num(BANK_REFERENCE_RATE),
            "times": fmt_num(round(times) if times >= 3 else round(times, 1))})
        lines.insert(1, above)

    # Spoken whisper stays short (about 15 words): the main line and what to say back;
    # far above the bank, the rate's first sentence, how far, and what to say back
    # (the interest amount stays on screen).
    main = _first_sentence(lines[0][1]) if above else lines[0][1]
    spoken = " ".join(s for s in (main, above[1] if above else "", say[1] if say else "") if s)
    card = {
        "type": "whisper",
        "lang": lang,
        "heard": deal.get("source_spans", {}).get("rate", ""),
        "headline": headline,
        "lines": [d for d, _ in lines],
        "say": say[0] if say else None,
        "speak": spoken,
        "bars": (
            {"their": round(their_rate, 1), "bank": BANK_REFERENCE_RATE}
            if their_rate is not None else None
        ),
    }
    if counter_annual is not None:
        card["counter_annual"] = counter_annual  # the caller keeps it on the deal
    return card


def compose_caution(result: dict, deal: dict, lang: str) -> dict:
    """The whisper card, with the line to say replaced by plain advice: at 15% a month
    or more and the lender won't come down, avoid the loan if possible."""
    card = compose_whisper(result, deal, lang)
    card.pop("counter_annual", None)
    annual = result.get("effective_annual_rate") or result.get("annual_rate")
    display, spoken = _fill(template_lang(lang), "too_high", {}, {"annual": fmt_pct(annual)})
    card.update(say=display, speak=spoken, caution=True)
    return card


def _first_sentence(text: str) -> str:
    """'Yeh saal ka 36% hai. 12 mahine mein ...' -> 'Yeh saal ka 36% hai.'"""
    for i, ch in enumerate(text):
        if ch in ".।" and (i + 1 == len(text) or text[i + 1] == " ") and not text[max(0, i - 1)].isdigit():
            return text[: i + 1]
    return text


def compose_question(missing: str, deal: dict, lang: str) -> dict:
    """An 'ask the lender' card. Shows no computed number."""
    lang = template_lang(lang)
    key = QUESTION_KEYS[missing]
    money = {"principal": deal["principal"]} if key == "confirm_principal" else {}
    other = {}
    if key == "confirm_rate":
        other["rate_value"] = fmt_num(deal["rate_value"])
    if key == "confirm_instalment_count":
        other["instalment_count"] = str(deal["instalment_count"])
    display, spoken = _fill(lang, key, money, other)
    return {
        "type": "question",
        "lang": lang,
        "missing": missing,
        "heard": deal.get("source_spans", {}).get("rate", ""),
        "headline": display,
        "lines": [],
        "say": None,
        "speak": spoken,
        "bars": None,
    }


def compose_notice(event: str, lang: str) -> dict:
    """A calm card with one fixed line and no figure: `needs_ai`, `kinds_off` or
    `ai_unavailable` (the AI failed on a deal the rules can't read, one that isn't a loan)."""
    lang = template_lang(lang)
    display, spoken = _fill(lang, event, {}, {})
    return {"type": "question", "event": event, "lang": lang, "missing": None, "heard": "",
            "headline": display, "lines": [], "say": None, "speak": spoken, "bars": None}


def compose_needs_ai(lang: str, kinds_off: bool = False) -> dict:
    """The card for a demo that only the AI can run (a deal that is not a loan): it needs
    an AI key, or, with a key set, MONEY_KINDS=all on this server (`kinds_off`)."""
    card = compose_notice("kinds_off" if kinds_off else "needs_ai", lang)
    card["event"] = "needs_ai"
    card["reason"] = "kinds_off" if kinds_off else "no_key"
    return card


# --- deal memory: receipts, payments, balance, claims -------------------------------

MONTHS = {
    "hi-Latn": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर",
           "अक्टूबर", "नवंबर", "दिसंबर"],
    "bn": ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট",
           "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"],
}

# Words used when reading terms back: (per hundred, percent, per month, per year,
# per week, per day, months, instalments)
_TERM_WORDS = {
    "hi-Latn": ("rupaye sainkda", "percent", "mahina", "saal", "har hafte", "roz", "mahine", "kist"),
    "hi": ("रुपये सैकड़ा", "प्रतिशत", "महीना", "सालाना", "हर हफ्ते", "रोज़", "महीने", "किस्त"),
    "en": ("per hundred", "percent", "a month", "a year", "every week", "a day", "months", "payments"),
    "bn": ("টাকা শতকরা", "শতাংশ", "মাসে", "বছরে", "প্রতি সপ্তাহে", "রোজ", "মাস", "কিস্তি"),
}
# "Every three months", in each language (its own table: _TERM_WORDS is unpacked by position).
_PER_QUARTER = {"hi-Latn": "timahi", "hi": "तिमाही", "en": "a quarter", "bn": "ত্রৈমাসিক"}
_PER_HALF_YEAR = {"hi-Latn": "chhamahi", "hi": "छमाही", "en": "every six months", "bn": "ছয় মাসে"}

MEMORY_TEMPLATES: dict[str, dict[str, str]] = {
    "hi-Latn": {
        "announce": "Main yeh deal record kar raha hoon.",
        "readback": "Toh tay hua: {terms}.",
        "ask_user": "Sahi hai toh teen baar tap kariye.",
        "nothing_to_confirm": "Abhi pakki karne ke liye koi rasid nahi hai.",
        "tap_needed": "Sahi hai toh teen baar tap kariye.",
        "stale_version": "Naya version: phir teen baar tap kariye.",
        "stale_version_phone": "Naya version: phir 1 teen baar dabaiye, phir hash.",
        "ask_user_phone": "Sahi hai toh 1 teen baar dabaiye, phir hash.",
        "tap_needed_phone": "Sahi hai toh 1 teen baar dabaiye, phir hash.",
        "share_confirmed_keypad": "Udhaar lene wale ne phone par 1 teen baar dabakar pakka kiya.",
        "user_signed": "Aapne pakka kiya. Ab lender apne phone se QR scan karein.",
        "signed_both": "Dono ne sign kiya. Rasid pakki.",
        "lender_refused": "Lender ne mana kiya. Rasid sirf aapke sign se saved hai. Terms badalne par naya version banega.",
        "qr_wait": "Thoda ruk kar naya QR banaiye.",
        "sign_qr": "Naya QR. Lender se kahiye: apne phone ke camera se scan karein.",
        "nothing_to_sign": "Abhi lender ke sign ke liye koi rasid nahi hai.",
        "already_saved": "Yeh deal pehle se pakki hai (version {version}, {status}).",
        "status_signed_both": "dono ne sign kiya",
        "status_borrower_only": "sirf aapka sign",
        "status_lender_refused": "lender ne mana kiya",
        "status_legacy": "purani rasid",
        "new_version_signed": "Naya version banega; pichla version dono ne sign kiya tha.",
        "balance_signed": "Dono ke sign wale version {signed} ke hisaab se {balance} baaki hai.",
        "mismatch_signed": "Woh {claimed} bol rahe hain. Dono ke sign wale version {signed} ke hisaab se {balance}.",
        "mismatch_rate_signed": "Woh {claimed} sainkda bol rahe hain. Dono ke sign wale version {signed} ({date}): {agreed} sainkda.",
        "claim_matches_signed": "Dono ke sign wale version {signed} mein bhi yahi hai.",
        "newer_unsigned": "Version {newer} par dono ke sign nahi hain.",
        "editing": "Theek hai, sahi terms boliye.",
        "cancelled": "Theek hai, rasid rehne dete hain.",
        "need_terms": "Pehle deal ki baat boliye.",
        "receipt_loans_only": "Rasid abhi sirf loan ke liye banti hai.",
        "payment_ask": "{amount} likh liya. Lender se poochho: mila?",
        "payment_confirmed": "Lender ne haan kaha. {amount} pakka.",
        "no_deal": "Pehle ek deal save kariye.",
        "balance": "Aapke hisaab se {balance} baaki hai.",
        "mismatch": "Woh {claimed} bol rahe hain. Aapke hisaab se {balance}.",
        "mismatch_rate": "Woh {claimed} sainkda bol rahe hain. Rasid {date}: {agreed} sainkda.",
        "claim_matches": "Rasid mein bhi yahi hai.",
        "play_receipt": "Rasid, {date}. {readback}",
        "show_record": "Aapka record dikha raha hoon.",
        "payment_unconfirmed": "Theek hai, sirf aapki taraf se likha.",
        "share_title": "Birbal rasid",
        "share_confirmed": "Udhaar lene wale ne teen baar tap karke pakka kiya.",
        "share_signed_both": "Lender ne bhi QR link se haan kaha.",
        "share_refused": "Lender ne mana kiya.",
        "share_legacy": "Purani rasid: bolkar haan kaha gaya.",
        "share_trusted": "Meri deal ki rasid. Sambhal kar rakhiye.",
        "share_link": "Poori rasid: {url}",
        "share_check": "Jaanch (bina naam ya raqam): {url}",
    },
    "hi": {
        "announce": "मैं यह डील रिकॉर्ड कर रहा हूँ।",
        "readback": "तो तय हुआ: {terms}।",
        "ask_user": "सही है तो तीन बार टैप कीजिए।",
        "nothing_to_confirm": "अभी पक्की करने के लिए कोई रसीद नहीं है।",
        "tap_needed": "सही है तो तीन बार टैप कीजिए।",
        "stale_version": "नया वर्शन: फिर तीन बार टैप कीजिए।",
        "stale_version_phone": "नया वर्ज़न: फिर 1 तीन बार दबाइए, फिर हैश।",
        "ask_user_phone": "सही है तो 1 तीन बार दबाइए, फिर हैश।",
        "tap_needed_phone": "सही है तो 1 तीन बार दबाइए, फिर हैश।",
        "share_confirmed_keypad": "उधार लेने वाले ने फ़ोन पर 1 तीन बार दबाकर पक्का किया।",
        "user_signed": "आपने पक्का किया। अब लेनदार अपने फ़ोन से QR स्कैन करें।",
        "signed_both": "दोनों ने साइन किया। रसीद पक्की।",
        "lender_refused": "लेनदार ने मना किया। रसीद सिर्फ़ आपके साइन से सेव है। शर्तें बदलने पर नया वर्शन बनेगा।",
        "qr_wait": "थोड़ा रुककर नया QR बनाइए।",
        "sign_qr": "नया QR। लेनदार से कहिए: अपने फ़ोन के कैमरे से स्कैन करें।",
        "nothing_to_sign": "अभी लेनदार के साइन के लिए कोई रसीद नहीं है।",
        "already_saved": "यह डील पहले से पक्की है (वर्शन {version}, {status})।",
        "status_signed_both": "दोनों ने साइन किया",
        "status_borrower_only": "सिर्फ़ आपका साइन",
        "status_lender_refused": "लेनदार ने मना किया",
        "status_legacy": "पुरानी रसीद",
        "new_version_signed": "नया वर्शन बनेगा; पिछला वर्शन दोनों ने साइन किया था।",
        "balance_signed": "दोनों के साइन वाले वर्शन {signed} के हिसाब से {balance} बाकी है।",
        "mismatch_signed": "वो {claimed} बोल रहे हैं। दोनों के साइन वाले वर्शन {signed} के हिसाब से {balance}।",
        "mismatch_rate_signed": "वो {claimed} सैकड़ा बोल रहे हैं। दोनों के साइन वाले वर्शन {signed} ({date}): {agreed} सैकड़ा।",
        "claim_matches_signed": "दोनों के साइन वाले वर्शन {signed} में भी यही है।",
        "newer_unsigned": "वर्शन {newer} पर दोनों के साइन नहीं हैं।",
        "editing": "ठीक है, सही शर्तें बोलिए।",
        "cancelled": "ठीक है, रसीद रहने देते हैं।",
        "need_terms": "पहले डील की बात बोलिए।",
        "receipt_loans_only": "रसीद अभी सिर्फ़ लोन के लिए बनती है।",
        "payment_ask": "{amount} लिख लिया। लेनदार से पूछो: मिला?",
        "payment_confirmed": "लेनदार ने माना। {amount} पक्का।",
        "no_deal": "पहले एक डील सेव कीजिए।",
        "balance": "आपके हिसाब से {balance} बाकी है।",
        "mismatch": "वो {claimed} बोल रहे हैं। आपके हिसाब से {balance}।",
        "mismatch_rate": "वो {claimed} सैकड़ा बोल रहे हैं। रसीद {date}: {agreed} सैकड़ा।",
        "claim_matches": "रसीद में भी यही है।",
        "play_receipt": "रसीद, {date}। {readback}",
        "show_record": "आपका रिकॉर्ड दिखा रहा हूँ।",
        "payment_unconfirmed": "ठीक है, सिर्फ़ आपकी तरफ़ से लिखा।",
        "share_title": "Birbal रसीद",
        "share_confirmed": "उधार लेने वाले ने तीन बार टैप करके पक्का किया।",
        "share_signed_both": "लेनदार ने भी QR लिंक से हाँ कहा।",
        "share_refused": "लेनदार ने मना किया।",
        "share_legacy": "पुरानी रसीद: बोलकर हाँ कहा गया।",
        "share_trusted": "मेरी डील की रसीद। सँभालकर रखिए।",
        "share_link": "पूरी रसीद: {url}",
        "share_check": "जाँच (बिना नाम या रकम): {url}",
    },
    "en": {
        "announce": "I'm recording this deal.",
        "readback": "So it's agreed: {terms}.",
        "ask_user": "If this is right, tap three times.",
        "nothing_to_confirm": "There is no receipt waiting to be confirmed.",
        "tap_needed": "If this is right, tap three times.",
        "stale_version": "New version: tap three times again.",
        "stale_version_phone": "New version: press 1 three times again, then hash.",
        "ask_user_phone": "If this is right, press 1 three times, then hash.",
        "tap_needed_phone": "If this is right, press 1 three times, then hash.",
        "share_confirmed_keypad": "The borrower confirmed by pressing 1 three times on a phone call.",
        "user_signed": "You confirmed. Now the lender scans the QR code with their phone.",
        "signed_both": "Both of you signed. The receipt is complete.",
        "lender_refused": "The lender said no. The receipt stays saved with your confirmation only. Changing the terms makes a new version.",
        "qr_wait": "Wait a moment, then make a new QR code.",
        "sign_qr": "New QR code. Ask the lender to scan it with their phone camera.",
        "nothing_to_sign": "There is no receipt waiting for the lender to sign.",
        "already_saved": "This deal is already saved (version {version}, {status}).",
        "status_signed_both": "signed by both",
        "status_borrower_only": "signed by you only",
        "status_lender_refused": "the lender said no",
        "status_legacy": "older receipt",
        "new_version_signed": "This makes a new version; the earlier version was signed by both.",
        "balance_signed": "By version {signed}, signed by both, {balance} is left.",
        "mismatch_signed": "They say {claimed}. Version {signed}, signed by both, says {balance}.",
        "mismatch_rate_signed": "They say {claimed} per hundred. Version {signed}, signed by both ({date}): {agreed}.",
        "claim_matches_signed": "Version {signed}, signed by both, says the same.",
        "newer_unsigned": "Version {newer} is not signed by both.",
        "editing": "OK, say the right terms.",
        "cancelled": "Okay, let's drop the receipt.",
        "need_terms": "Say the deal terms first.",
        "receipt_loans_only": "Receipts work for loans for now.",
        "payment_ask": "Noted {amount}. Ask the lender: received?",
        "payment_confirmed": "Lender confirmed {amount}.",
        "no_deal": "Save a deal first.",
        "balance": "By your record, {balance} is left.",
        "mismatch": "They say {claimed}. Your record says {balance}.",
        "mismatch_rate": "They say {claimed} per hundred. Receipt of {date}: {agreed}.",
        "claim_matches": "The receipt says the same.",
        "play_receipt": "Receipt of {date}. {readback}",
        "show_record": "Showing your record.",
        "payment_unconfirmed": "OK, noted as logged by you only.",
        "share_title": "Birbal receipt",
        "share_confirmed": "The borrower confirmed with three taps.",
        "share_signed_both": "The lender also said yes through the QR link.",
        "share_refused": "The lender said no.",
        "share_legacy": "An older receipt, confirmed aloud.",
        "share_trusted": "A receipt of my deal, for you to keep.",
        "share_link": "Full receipt: {url}",
        "share_check": "Check (no names or amounts): {url}",
    },
    "bn": {
        "announce": "আমি এই ডিলটা রেকর্ড করছি।",
        "readback": "তাহলে ঠিক হলো: {terms}।",
        "ask_user": "সব ঠিক থাকলে তিন বার ট্যাপ করুন।",
        "nothing_to_confirm": "এখন পাকা করার মতো কোনো রসিদ নেই।",
        "tap_needed": "সব ঠিক থাকলে তিন বার ট্যাপ করুন।",
        "stale_version": "নতুন সংস্করণ: আবার তিন বার ট্যাপ করুন।",
        "stale_version_phone": "নতুন ভার্সন: আবার ১ তিন বার টিপুন, তারপর হ্যাশ।",
        "ask_user_phone": "সব ঠিক থাকলে ১ তিন বার টিপুন, তারপর হ্যাশ।",
        "tap_needed_phone": "সব ঠিক থাকলে ১ তিন বার টিপুন, তারপর হ্যাশ।",
        "share_confirmed_keypad": "ঋণ নেওয়া মানুষটি ফোনে ১ তিন বার টিপে পাকা করেছেন।",
        "user_signed": "আপনি পাকা করেছেন। এবার মহাজন নিজের ফোনে QR স্ক্যান করুন।",
        "signed_both": "দুজনেই সই করেছেন। রসিদ পাকা।",
        "lender_refused": "মহাজন না বলেছেন। রসিদ শুধু আপনার সইয়ে সেভ আছে। শর্ত বদলালে নতুন সংস্করণ হবে।",
        "qr_wait": "একটু পরে নতুন QR বানান।",
        "sign_qr": "নতুন QR। মহাজনকে বলুন: নিজের ফোনের ক্যামেরায় স্ক্যান করুন।",
        "nothing_to_sign": "এখন মহাজনের সইয়ের জন্য কোনো রসিদ নেই।",
        "already_saved": "এই ডিল আগেই পাকা হয়েছে (সংস্করণ {version}, {status})।",
        "status_signed_both": "দুজনেই সই করেছেন",
        "status_borrower_only": "শুধু আপনার সই",
        "status_lender_refused": "মহাজন না বলেছেন",
        "status_legacy": "পুরনো রসিদ",
        "new_version_signed": "নতুন সংস্করণ হবে; আগের সংস্করণে দুজনেই সই করেছিলেন।",
        "balance_signed": "দুজনের সই করা সংস্করণ {signed} অনুযায়ী {balance} বাকি।",
        "mismatch_signed": "উনি {claimed} বলছেন। দুজনের সই করা সংস্করণ {signed} অনুযায়ী {balance}।",
        "mismatch_rate_signed": "উনি শতকরা {claimed} বলছেন। দুজনের সই করা সংস্করণ {signed} ({date}): শতকরা {agreed}।",
        "claim_matches_signed": "দুজনের সই করা সংস্করণ {signed}-এও তাই আছে।",
        "newer_unsigned": "সংস্করণ {newer}-এ দুজনের সই নেই।",
        "editing": "ঠিক আছে, সঠিক শর্ত বলুন।",
        "cancelled": "ঠিক আছে, রসিদ থাক।",
        "need_terms": "আগে ডিলের শর্ত বলুন।",
        "receipt_loans_only": "রসিদ এখন শুধু লোনের জন্য হয়।",
        "payment_ask": "{amount} লিখে নিলাম। মহাজনকে জিজ্ঞেস করুন: পেয়েছেন?",
        "payment_confirmed": "মহাজন মানলেন। {amount} পাকা।",
        "no_deal": "আগে একটা ডিল সেভ করুন।",
        "balance": "আপনার হিসাবে {balance} বাকি।",
        "mismatch": "উনি {claimed} বলছেন। আপনার হিসাবে {balance}।",
        "mismatch_rate": "উনি শতকরা {claimed} বলছেন। রসিদ {date}: শতকরা {agreed}।",
        "claim_matches": "রসিদেও তাই আছে।",
        "play_receipt": "রসিদ, {date}। {readback}",
        "show_record": "আপনার রেকর্ড দেখাচ্ছি।",
        "payment_unconfirmed": "ঠিক আছে, শুধু আপনার তরফে লেখা হলো।",
        "share_title": "Birbal রসিদ",
        "share_confirmed": "ঋণ নেওয়া মানুষটি তিন বার ট্যাপ করে পাকা করেছেন।",
        "share_signed_both": "মহাজনও QR লিঙ্কে হ্যাঁ বলেছেন।",
        "share_refused": "মহাজন না বলেছেন।",
        "share_legacy": "পুরনো রসিদ: মুখে হ্যাঁ বলা হয়েছিল।",
        "share_trusted": "আমার ডিলের রসিদ। রেখে দিন।",
        "share_link": "পুরো রসিদ: {url}",
        "share_check": "যাচাই (নাম বা টাকার অঙ্ক ছাড়া): {url}",
    },
}


# --- the public check page (/check/<fingerprint>): version, status and date only -----------

CHECK_PAGE: dict[str, dict[str, str]] = {
    "hi-Latn": {
        "title": "Rasid ki jaanch",
        "version": "Version {version}",
        "signed_both": "Dono ne sign kiya",
        "borrower_only": "Sirf borrower ne",
        "lender_refused": "Lender ne mana kiya",
        "legacy": "Purani rasid: bolkar pakki ki gayi",
        "unchanged": "Badla nahi gaya: {date}",
        "note": "Yeh page naam, raqam ya terms nahi dikhata.",
        "not_found": "Is fingerprint ki koi rasid nahi mili.",
        "busy": "Bahut baar dekha gaya. Ek minute baad phir kholiye.",
        "recording_yes": "Recording ka fingerprint rakha gaya hai",
        "recording_no": "Recording ka fingerprint nahi hai",
    },
    "hi": {
        "title": "रसीद की जाँच",
        "version": "वर्शन {version}",
        "signed_both": "दोनों ने साइन किया",
        "borrower_only": "सिर्फ़ उधार लेने वाले ने",
        "lender_refused": "लेनदार ने मना किया",
        "legacy": "पुरानी रसीद: बोलकर पक्की की गई",
        "unchanged": "बदला नहीं गया: {date}",
        "note": "यह पेज नाम, रकम या शर्तें नहीं दिखाता।",
        "not_found": "इस फ़िंगरप्रिंट की कोई रसीद नहीं मिली।",
        "busy": "बहुत बार देखा गया। एक मिनट बाद फिर खोलिए।",
        "recording_yes": "रिकॉर्डिंग का फ़िंगरप्रिंट रखा गया है",
        "recording_no": "रिकॉर्डिंग का फ़िंगरप्रिंट नहीं है",
    },
    "en": {
        "title": "Receipt check",
        "version": "Version {version}",
        "signed_both": "Signed by both",
        "borrower_only": "Borrower only",
        "lender_refused": "The lender said no",
        "legacy": "Older receipt, confirmed aloud",
        "unchanged": "Unchanged since {date}",
        "note": "This page shows no names, amounts or terms.",
        "not_found": "No receipt has this fingerprint.",
        "busy": "Opened too many times. Try again in a minute.",
        "recording_yes": "Recording fingerprint on file",
        "recording_no": "No recording fingerprint on file",
    },
    "bn": {
        "title": "রসিদ যাচাই",
        "version": "সংস্করণ {version}",
        "signed_both": "দুজনেই সই করেছেন",
        "borrower_only": "শুধু ঋণ নেওয়া মানুষটি",
        "lender_refused": "মহাজন না বলেছেন",
        "legacy": "পুরনো রসিদ: মুখে বলে পাকা করা",
        "unchanged": "বদলানো হয়নি: {date}",
        "note": "এই পাতায় নাম, টাকার অঙ্ক বা শর্ত দেখানো হয় না।",
        "not_found": "এই ফিঙ্গারপ্রিন্টের কোনো রসিদ পাওয়া যায়নি।",
        "busy": "অনেকবার খোলা হয়েছে। এক মিনিট পরে আবার খুলুন।",
        "recording_yes": "রেকর্ডিংয়ের ফিঙ্গারপ্রিন্ট রাখা আছে",
        "recording_no": "রেকর্ডিংয়ের কোনো ফিঙ্গারপ্রিন্ট নেই",
    },
}


def format_date(d, lang: str) -> str:
    lang = template_lang(lang)
    return f"{d.day} {MONTHS[lang][d.month - 1]} {d.year}"


def _terms_phrase(terms: dict, lang: str, spoken: bool) -> str:
    lang = template_lang(lang)
    ph, pct, per_month, per_year, per_week, per_day, months_w, kist_w = _TERM_WORDS[lang]
    money = (lambda v: spoken_amount(v, lang)) if spoken else format_inr
    per = {"month": per_month, "year": per_year, "week": per_week, "day": per_day,
           "quarter": _PER_QUARTER[lang], "half_year": _PER_HALF_YEAR[lang]}
    parts = []
    if "principal" in terms:
        parts.append(money(terms["principal"]))
    if "rate_value" in terms:
        basis = ph if terms.get("rate_basis") == "per_hundred" else pct
        rate = f"{fmt_num(terms['rate_value'])} {basis}"
        if terms.get("rate_period") in per:
            rate += f" {per[terms['rate_period']]}"
        parts.append(rate)
    if "instalment" in terms:
        inst = money(terms["instalment"])
        if terms.get("instalment_period") in per:
            inst += f" {per[terms['instalment_period']]}"
        parts.append(inst)
        if "instalment_count" in terms:
            parts.append(f"{terms['instalment_count']} {kist_w}")
    elif "duration_months" in terms:
        parts.append(f"{fmt_months(terms['duration_months'])} {months_w}")
    if "total_repayable" in terms:
        parts.append(money(terms["total_repayable"]))
    return ", ".join(parts)


def readback(terms: dict, lang: str, spoken: bool = False) -> str:
    """'Toh tay hua: ₹20,000, 3 rupaye sainkda mahina, 12 mahine.'"""
    lang = template_lang(lang)
    return MEMORY_TEMPLATES[lang]["readback"].format(terms=_terms_phrase(terms, lang, spoken))


def tap_line(key: str, lang: str, channel: str) -> tuple[str, str]:
    """(display, spoken) for the borrower's yes line: three taps on a screen, or 1 pressed
    three times on a phone call. `key` is ask_user, tap_needed or stale_version."""
    if key not in ("ask_user", "tap_needed", "stale_version"):
        raise ValueError(f"not a tap line: {key}")
    return memory_line(f"{key}_phone" if channel == "phone" else key, lang)


def memory_line(key: str, lang: str, money: dict | None = None, **other: str) -> tuple[str, str]:
    """(display, spoken) for one deal-memory template."""
    lang = template_lang(lang)
    money = money or {}
    tpl = MEMORY_TEMPLATES[lang][key]
    display = tpl.format(**{k: format_inr(v) for k, v in money.items()}, **other)
    spoken = tpl.format(**{k: spoken_amount(v, lang) for k, v in money.items()}, **other)
    return display, spoken


# --- "heard so far": a quiet line showing what Birbal has understood -------------------

HEARD = {
    "hi-Latn": {"prefix": "Suna", "no_rate": "Byaaj abhi nahi suna.", "no_amount": "Raqam abhi nahi suni."},
    "hi": {"prefix": "सुना", "no_rate": "ब्याज अभी नहीं सुना।", "no_amount": "रकम अभी नहीं सुनी।"},
    "en": {"prefix": "Heard", "no_rate": "No rate heard yet.", "no_amount": "No amount heard yet."},
    "bn": {"prefix": "শুনলাম", "no_rate": "সুদ এখনও শুনিনি।", "no_amount": "টাকার অঙ্ক এখনও শুনিনি।"},
}


def heard_summary(deal: dict, lang: str) -> str | None:
    """'Suna: ₹20,000. Byaaj abhi nahi suna.' or None when nothing is understood yet."""
    lang = template_lang(lang)
    phrase = _terms_phrase(deal, lang, spoken=False)
    if not phrase:
        return None
    words = HEARD[lang]
    notes = []
    if not any(k in deal for k in ("rate_value", "instalment", "total_repayable")):
        notes.append(words["no_rate"])
    if "principal" not in deal and not ("price_per_gram" in deal and "grams" in deal):
        notes.append(words["no_amount"])
    end = "।" if lang in ("hi", "bn") else "."
    return f"{words['prefix']}: {phrase}{end}" + (" " + " ".join(notes) if notes else "")
