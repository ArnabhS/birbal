"""Extract loan terms from one utterance with keyword-anchored rules.

The parser never guesses. A rate whose period is not said stays "unknown" so the
confidence gate asks the user to check; a deduction without an amount is marked
as mentioned, not invented.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TypedDict

from . import lexicon as lx
from .numbers import NumberSpan, find_numbers, join_phrases
from .text import PUNCT, normalize, tokenize


class Terms(TypedDict, total=False):
    principal: float           # rupees
    rate_value: float          # as spoken, e.g. 3
    rate_basis: str            # "per_hundred" | "percent"
    rate_period: str           # "month" | "quarter" | "year" | "week" | "day" | "unknown"
    instalment: float
    instalment_period: str     # "day" | "week" | "month" | "unknown"
    instalment_count: int
    duration_months: float
    deduction: float           # advance cut, processing fee, purity cut (rupees)
    deduction_percent: float   # "15% katega"
    deduction_mentioned: bool  # a cut was mentioned without an amount: ask
    price_per_gram: float      # gold loan: rupees per gram
    grams: float
    total_repayable: float     # "kul 12,000 lautana"
    counterparty: str          # first name only
    source_spans: dict         # which words produced which term


_MONTHS_PER = {"month": 1.0, "quarter": 3.0, "half_year": 6.0, "year": 12.0, "week": 12 / 52, "day": 1 / 30}
_FEE_WORDS = {"fee", "fees", "charge", "charges"}
# "100 din" is a duration; "roz 100" or "100 rupaye roz" is a daily instalment.
_PLAIN_DAY_WORDS = {"din", "dino", "dinon", "day", "days", "दिन", "दिनों", "দিন"}
_HONORIFIC = re.compile(
    r"\b([A-Z][a-z]{2,})\s+(?:bhai|bhaiya|ji|seth|sethji|sahab|saheb|da|dada|chacha|kaka|mama|bhau)\b"
)
# An amount in another currency is never a rupee amount: the span next to one of these
# words is set aside (the AI path keeps it as a money term with its code). "taka" is not
# here: in Bengali it means rupees.
_FOREIGN_CURRENCY_WORDS = (
    "dollar dollars doller dolar dalar usd euro euros eur pound pounds gbp sterling dirham dirhams aed riyal "
    "riyals sar yen jpy yuan cny rmb dinar dinars kwd ringgit myr sgd cad aud "
    "डॉलर डालर यूरो पाउंड पौंड दिरहम रियाल येन दीनार "
    "ডলার ইউরো পাউন্ড দিরহাম রিয়াল ইয়েন দিনার"
).split()
_CURRENCY_SIGNS = {"$": " dollar ", "€": " euro ", "£": " pound ", "¥": " yen "}
# Rupee amounts a phrase in another currency never sets (fail closed: the dollar word may
# be anywhere, "one million US dollars", "bees hazaar chahiye, dollar mein"). The rate,
# periods and counts are still read.
_RUPEE_AMOUNT_KEYS = ("principal", "instalment", "instalment_period", "deduction",
                      "total_repayable", "price_per_gram")
# Also a Hindi word ("sar pe karz"): set aside only right next to a number.
_ONLY_NEXT_TO_A_NUMBER = {"sar"}
_NOT_NAMES = {"Haan", "Han", "Theek", "Thik", "Accha", "Achha", "Acha", "Nahi", "Nahin", "Bhai",
              "Arre", "Are", "Okay", "Sahi", "Bilkul", "Chalo", "Dekho", "Suno", "Aap", "Main"}


@dataclass
class _Utterance:
    tokens: list[str]
    lex: lx.Lexicon
    spans: list[NumberSpan]
    used_spans: set[int] = field(default_factory=set)      # span start indices
    used_tokens: set[int] = field(default_factory=set)

    def tag(self, i: int | None) -> str | None:
        if i is None or not 0 <= i < len(self.tokens):
            return None
        return self.lex.concepts.get(self.tokens[i])

    def number_ends_at(self, i: int) -> bool:
        return any(s.end == i + 1 for s in self.spans)

    def _skippable(self, i: int, skip_tags: set[str], cross_punct: bool) -> bool:
        """Filler words are skipped; punctuation ends a clause unless cross_punct."""
        tok = self.tokens[i]
        if tok == PUNCT:
            return cross_punct
        if self.number_covering(i) is not None:
            return False
        tag = self.tag(i)
        return tag in skip_tags or (tok in self.lex.filler and tag in (None, lx.EVERY))

    def number_covering(self, i: int) -> NumberSpan | None:
        for s in self.spans:
            if s.start <= i < s.end:
                return s
        return None

    def next_sig(
        self, i: int, skip_tags: set[str] = frozenset(), cross_punct: bool = False
    ) -> int | None:
        j = i + 1
        while j < len(self.tokens) and self._skippable(j, skip_tags, cross_punct):
            j += 1
        return j if j < len(self.tokens) else None

    def prev_sig(
        self, i: int, skip_tags: set[str] = frozenset(), cross_punct: bool = False
    ) -> int | None:
        j = i - 1
        while j >= 0 and self._skippable(j, skip_tags, cross_punct):
            j -= 1
        return j if j >= 0 else None

    def tags_between(self, a: int, b: int) -> set[str | None]:
        return {self.tag(k) for k in range(a, b)}

    def text(self, a: int, b: int) -> str:
        return " ".join(t for t in self.tokens[a:b] if t != PUNCT)

    def free_period(self, i: int | None) -> str | None:
        """Unclaimed period word at i that is not itself a duration ("ek saal")."""
        if (
            i is None
            or i in self.used_tokens
            or self.tag(i) not in lx.PERIOD_TAGS
            or self.number_ends_at(i - 1)
        ):
            return None
        return lx.PERIOD_TAGS[self.tag(i)]

    def claim(self, span: NumberSpan, *token_idx: int | None) -> None:
        self.used_spans.add(span.start)
        self.used_tokens.update(range(span.start, span.end))
        self.used_tokens.update(k for k in token_idx if k is not None)


def parse_terms(text: str, lang: str) -> Terms | None:
    """Terms found in one utterance, or None if `lang` has no offline parser."""
    lex = lx.for_lang(lang)
    if lex is None:
        return None
    for sign, word in _CURRENCY_SIGNS.items():
        text = text.replace(sign, word)
    tokens = join_phrases(tokenize(normalize(text)), lex)
    u = _Utterance(tokens, lex, find_numbers(tokens, lex))
    _set_aside_foreign_amounts(u)
    terms: Terms = {}
    spans_out: dict[str, str] = {}

    for rule in (_deduction, _rate, _gram, _instalment_or_duration, _total):
        for span in u.spans:
            if span.start not in u.used_spans:
                rule(u, span, terms, spans_out)

    _principal(u, terms, spans_out)
    _free_period(u, terms, spans_out, is_question="?" in text)

    if any(u.tag(i) == lx.DEDUCT and i not in u.used_tokens for i in range(len(tokens))):
        if "deduction" not in terms and "deduction_percent" not in terms:
            terms["deduction_mentioned"] = True

    for m in _HONORIFIC.finditer(text):
        if m.group(1) not in _NOT_NAMES:
            terms["counterparty"] = m.group(1)
            break

    if _mentions_foreign_currency(tokens):
        for key in _RUPEE_AMOUNT_KEYS:
            terms.pop(key, None)  # type: ignore[misc]
            spans_out.pop(key, None)

    if spans_out:
        terms["source_spans"] = spans_out
    return terms


def _foreign_words() -> set[str]:
    return {normalize(w) for w in _FOREIGN_CURRENCY_WORDS}


def _mentions_foreign_currency(tokens: list[str]) -> bool:
    """A foreign currency word anywhere in the phrase, with an Indian case ending too
    ("डॉलरों", "ডলারে", "দিরহামের")."""
    foreign = _foreign_words() - _ONLY_NEXT_TO_A_NUMBER
    indian = [w for w in foreign if not w.isascii()]
    return any(t in foreign or (not t.isascii() and any(t.startswith(w) for w in indian))
               for t in tokens)


def _set_aside_foreign_amounts(u: _Utterance) -> None:
    """A number with a foreign currency word right before or after it ("one million
    dollars", "USD 500", "বিশ হাজার ডলার") is claimed here, so no rule reads it as rupees."""
    foreign = _foreign_words()
    for span in u.spans:
        before, after = span.start - 1, span.end
        if after < len(u.tokens) and u.tokens[after] in foreign:
            u.used_spans.add(span.start)
        elif before >= 0 and u.tokens[before] in foreign:
            # "dollar teen rupaye sainkda": a rate after the currency word is still a rate.
            if u.tag(u.next_sig(span.end - 1, {lx.CUR})) not in (lx.PH, lx.PCT, lx.INTEREST):
                u.used_spans.add(span.start)


# --- rules -----------------------------------------------------------------


def _deduction(u: _Utterance, span: NumberSpan, terms: Terms, out: dict) -> None:
    after = u.next_sig(span.end - 1, {lx.CUR, lx.PCT})
    if u.tag(after) == lx.DEDUCT:
        if lx.PCT in u.tags_between(span.end, after):
            terms["deduction_percent"] = span.value
        else:
            terms["deduction"] = span.value
        out["deduction"] = u.text(span.start, after + 1)
        u.claim(span, after)
        return
    before = u.prev_sig(span.start)
    if before is not None and u.tokens[before] in _FEE_WORDS:
        terms["deduction"] = span.value
        out["deduction"] = u.text(before, span.end)
        u.claim(span, before)


def _rate(u: _Utterance, span: NumberSpan, terms: Terms, out: dict) -> None:
    if "rate_value" in terms:
        return
    after = u.next_sig(span.end - 1, {lx.CUR})
    tag_after = u.tag(after)
    start, end = span.start, span.end
    if tag_after in (lx.PH, lx.PCT) and span.value <= 100:
        basis = "per_hundred" if tag_after == lx.PH else "percent"
        end = after + 1
    elif tag_after == lx.INTEREST and span.value <= 10:  # "3 ka byaj"
        basis = "per_hundred"
        end = after + 1
    else:
        before = u.prev_sig(span.start)
        if u.tag(before) != lx.PH or u.number_ends_at(before - 1) or span.value > 100:
            return
        basis, start = "per_hundred", before  # "sainkda teen rupaye", "sau pe teen"
        while end < len(u.tokens) and u.tag(end) == lx.CUR:
            end += 1

    skip = {lx.CUR, lx.INTEREST, lx.EVERY, lx.PH}
    period_idx = u.next_sig(end - 1, skip, cross_punct=True)
    period = u.free_period(period_idx)
    if period is None:
        period_idx = u.prev_sig(start, skip, cross_punct=True)
        period = u.free_period(period_idx)
    if period is None:
        period_idx = None

    terms["rate_value"] = span.value
    terms["rate_basis"] = basis
    terms["rate_period"] = period or "unknown"
    lo = min(start, period_idx) if period_idx is not None else start
    hi = max(end, period_idx + 1) if period_idx is not None else end
    out["rate"] = u.text(lo, hi)
    u.claim(span, *range(start, end), period_idx)


def _gram(u: _Utterance, span: NumberSpan, terms: Terms, out: dict) -> None:
    after = u.next_sig(span.end - 1, {lx.CUR, lx.EVERY})
    if u.tag(after) == lx.GRAM:
        between = u.tags_between(span.end, after)
        if lx.EVERY in between or lx.CUR in between:  # "5,000 per gram"
            terms["price_per_gram"] = span.value
            out["price_per_gram"] = u.text(span.start, after + 1)
        else:  # "20 gram"
            terms["grams"] = span.value
            out["grams"] = u.text(span.start, after + 1)
        u.claim(span, after)
        return
    before = u.prev_sig(span.start)
    if u.tag(before) == lx.GRAM and not u.number_ends_at(before - 1):  # "per gram 5,000"
        terms["price_per_gram"] = span.value
        out["price_per_gram"] = u.text(before, span.end)
        u.claim(span, before)


def _total(u: _Utterance, span: NumberSpan, terms: Terms, out: dict) -> None:
    after = u.next_sig(span.end - 1, {lx.CUR})
    before = u.prev_sig(span.start)
    for idx in (before, after):
        if u.tag(idx) == lx.TOTAL and span.value >= 100:
            terms["total_repayable"] = span.value
            lo, hi = min(idx, span.start), max(idx + 1, span.end)
            out["total_repayable"] = u.text(lo, hi)
            u.claim(span, idx)
            return


def _instalment_or_duration(u: _Utterance, span: NumberSpan, terms: Terms, out: dict) -> None:
    value = span.value
    after = u.next_sig(span.end - 1, {lx.CUR, lx.EVERY})
    tag_after = u.tag(after)
    between = u.tags_between(span.end, after or span.end)
    money_like = value >= 100 or lx.CUR in between
    if after is not None and u.tokens[after] in _PLAIN_DAY_WORDS:
        money_like = lx.CUR in between or lx.EVERY in between

    if tag_after in lx.PERIOD_TAGS and after not in u.used_tokens:
        period = lx.PERIOD_TAGS[tag_after]
        if money_like:  # "1,500 har hafte"
            _set_instalment(terms, out, value, period, u.text(span.start, after + 1))
        else:  # "das hafte", "ek saal"
            terms["duration_months"] = round(value * _MONTHS_PER[period], 4)
            if period in ("week", "day"):
                terms["instalment_count"] = int(value)
            out["duration"] = u.text(span.start, after + 1)
        u.claim(span, after)
        return

    if tag_after == lx.INSTAL:  # "12 kist", "1,500 ki kist", "har mahine 2,000 ki kist"
        if money_like:
            period = "month" if u.tokens[after] in ("emi", "emis") else None
            before = u.prev_sig(span.start, {lx.EVERY})
            if period is None and (period := u.free_period(before)):
                u.used_tokens.add(before)
            _set_instalment(terms, out, value, period, u.text(span.start, after + 1))
        else:
            terms["instalment_count"] = int(value)
            out["instalment_count"] = u.text(span.start, after + 1)
        u.claim(span, after)
        return

    before = u.prev_sig(span.start, {lx.EVERY})
    if not money_like or before is None:
        return
    if u.free_period(before):  # "har hafte 1,500", "weekly 1500"
        _set_instalment(terms, out, value, u.free_period(before), u.text(before, span.end))
        u.claim(span, before)
    elif u.tag(before) == lx.INSTAL:  # "EMI 2,000"
        period = "month" if u.tokens[before] in ("emi", "emis") else None
        _set_instalment(terms, out, value, period, u.text(before, span.end))
        u.claim(span, before)


def _set_instalment(terms: Terms, out: dict, value: float, period: str | None, src: str) -> None:
    terms["instalment"] = value
    terms["instalment_period"] = period or terms.get("instalment_period", "unknown")
    out["instalment"] = src


def _principal(u: _Utterance, terms: Terms, out: dict) -> None:
    candidates = [s for s in u.spans if s.start not in u.used_spans and s.value >= 100]
    if not candidates:
        return
    best = max(candidates, key=lambda s: s.value)
    terms["principal"] = best.value
    out["principal"] = u.text(best.start, best.end)
    u.claim(best)


def _free_period(u: _Utterance, terms: Terms, out: dict, is_question: bool) -> None:
    """A lone "mahine ka" answers the period question for a rate heard earlier."""
    if is_question:
        return
    free = {
        i: u.free_period(i)
        for i in range(len(u.tokens))
        if i not in u.used_tokens and u.free_period(i) in ("month", "quarter", "half_year", "year")
    }
    if len(set(free.values())) != 1:  # none, or "mahine ka ya saal ka?"
        return
    idx, period = next(iter(free.items()))
    if terms.get("rate_period", "unknown") == "unknown":
        terms["rate_period"] = period
        out["rate_period"] = u.tokens[idx]
