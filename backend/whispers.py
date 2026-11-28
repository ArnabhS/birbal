"""Whisper and question templates per language, and Indian money formatting.

Templates only place numbers that calculator.py computed (or terms the lender
said, echoed back for confirmation). They state facts and questions, never
"accept" or "reject". Each whisper has a display form (₹1,20,000) and a spoken
form ("1 lakh 20 hazaar rupaye").
"""

from __future__ import annotations

from .calculator import BANK_REFERENCE_RATE, counter_rate, round_rupees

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
        "received": "Haath mein {received} hi aayenge.",
        "instalment": "{count} kist mein {total} lautana. {extra} zyada.",
        "effective": "Saal ka lagbhag {effective}% padta hai.",
        "flat": "{extra} zyada lautana. Saal ka {annual}% hai.",
        "flat_no_months": "{extra} zyada lautana.",
        "ask_period": "Poochho: mahine ka ya saal ka?",
        "ask_amount": "Poochho: kul kitna dena hai?",
        "ask_principal": "Poochho: kitne paise milenge?",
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
        "received": "हाथ में {received} ही आएंगे।",
        "instalment": "{count} किस्त में {total} लौटाना। {extra} ज़्यादा।",
        "effective": "साल का लगभग {effective}% पड़ता है।",
        "flat": "{extra} ज़्यादा लौटाना। साल का {annual}% है।",
        "flat_no_months": "{extra} ज़्यादा लौटाना।",
        "ask_period": "पूछो: महीने का या साल का?",
        "ask_amount": "पूछो: कुल कितना देना है?",
        "ask_principal": "पूछो: कितने पैसे मिलेंगे?",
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
        "received": "You only get {received} in hand.",
        "instalment": "{count} payments, {total} in all. {extra} extra.",
        "effective": "That's about {effective}% a year.",
        "flat": "{extra} extra to repay. That's {annual}% a year.",
        "flat_no_months": "{extra} extra to repay.",
        "ask_period": "Ask: per month or per year?",
        "ask_amount": "Ask: how much in total?",
        "ask_principal": "Ask: how much will I get?",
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
        "received": "হাতে পাবেন মাত্র {received}।",
        "instalment": "{count}টা কিস্তিতে {total}। {extra} বেশি।",
        "effective": "বছরে প্রায় {effective}% পড়ে।",
        "flat": "{extra} বেশি ফেরত। বছরে {annual}%।",
        "flat_no_months": "{extra} বেশি ফেরত।",
        "ask_period": "জিজ্ঞেস করুন: মাসে না বছরে?",
        "ask_amount": "জিজ্ঞেস করুন: মোট কত দিতে হবে?",
        "ask_principal": "জিজ্ঞেস করুন: কত টাকা পাবেন?",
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
        lower = result.get("counter_rate") if kind == "interest" else None
        if lower is None and "rate_value" in deal:
            lower = counter_rate(deal["rate_value"])
        if lower is not None:
            key = "counter_pct" if deal.get("rate_basis") == "percent" else "counter"
            say = _fill(lang, key, {}, {"lower": fmt_num(lower)})
        else:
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

    # Spoken whisper stays short: the main line plus what to say back.
    spoken = " ".join(s for s in (lines[0][1], say[1] if say else "") if s)
    return {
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
