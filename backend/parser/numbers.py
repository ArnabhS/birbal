"""Read spoken numbers out of a token list, per language.

Handles digits (20,000 / २०००० / ২০০০০ after normalisation), number words in the
Indian system (bees hazaar paanch sau = 20,500; do lakh = 2,00,000), English
compounds (twenty five thousand) and the fraction words people use with money:
dedh (1.5), dhai (2.5), saade X (X + 0.5), sava X (X + 0.25), paune X (X - 0.25).
"""

from __future__ import annotations

from dataclasses import dataclass

from .lexicon import CUR, DAY, GRAM, INSTAL, INTEREST, MONTH, PCT, PH, WEEK, YEAR, Lexicon
from .text import is_digit_token

# A word like "do" (two / give) counts as a number only before one of these.
_CONTEXT_TAGS = {CUR, PH, PCT, MONTH, YEAR, WEEK, DAY, GRAM, INSTAL, INTEREST}


@dataclass(frozen=True)
class NumberSpan:
    start: int   # first token index
    end: int     # one past the last token index
    value: float


def join_phrases(tokens: list[str], lex: Lexicon) -> list[str]:
    """Replace known multi-word phrases ("sau pe", "per hundred") with one token.

    A phrase that starts with a number ("sau pe") is not joined when a number
    comes right before it ("do sau pe" is 200, not "per hundred").
    """
    if not lex.phrases:
        return list(tokens)
    longest = max(len(p) for p in lex.phrases)
    out: list[str] = []
    i = 0
    while i < len(tokens):
        for size in range(min(longest, len(tokens) - i), 0, -1):
            key = tuple(tokens[i : i + size])
            canonical = lex.phrases.get(key)
            if canonical is None:
                continue
            if lex.is_numberish(key[0]) and out and lex.is_numberish(out[-1]):
                continue
            out.append(canonical)
            i += size
            break
        else:
            out.append(tokens[i])
            i += 1
    return out


def find_numbers(tokens: list[str], lex: Lexicon) -> list[NumberSpan]:
    spans: list[NumberSpan] = []
    i = 0
    while i < len(tokens):
        span = _read_number(tokens, i, lex)
        if span is None:
            i += 1
        else:
            spans.append(span)
            i = span.end
    return spans


def parse_number(text_tokens: list[str], lex: Lexicon) -> float | None:
    """Value of the first number in the tokens, for tests and simple lookups."""
    spans = find_numbers(join_phrases(text_tokens, lex), lex)
    return spans[0].value if spans else None


def _unit_value(tok: str, lex: Lexicon) -> float | None:
    if is_digit_token(tok):
        return float(tok)
    if tok in lex.numbers:
        return float(lex.numbers[tok])
    if tok in lex.fractions:
        return float(lex.fractions[tok])
    return None


def _context_ok(tokens: list[str], j: int, lex: Lexicon) -> bool:
    nxt = tokens[j + 1] if j + 1 < len(tokens) else None
    if tokens[j + 1 : j + 4] == ["and", "a", "half"]:  # "one and a half"
        return True
    return nxt is not None and (nxt in lex.multipliers or lex.concepts.get(nxt) in _CONTEXT_TAGS)


def _leads_to_multiplier(tokens: list[str], j: int, lex: Lexicon) -> bool:
    """After "bees hazaar", is "paanch" the start of "paanch sau" (part of the
    same amount) rather than a new number ("teen rupaye sainkda")?"""
    for k in range(j + 1, min(j + 3, len(tokens))):
        if tokens[k] in lex.multipliers:
            return True
        if _unit_value(tokens[k], lex) is None:
            return False
    return False


def _read_number(tokens: list[str], i: int, lex: Lexicon) -> NumberSpan | None:
    total = 0.0      # completed groups (thousands, lakhs, crores)
    current = 0.0    # the group being built
    last: str | None = None  # "unit" | "small" (sau) | "big" (hazaar and up)
    modifier: float | None = None
    prev_tens = False
    has_value = False
    j = i
    n = len(tokens)

    while j < n:
        tok = tokens[j]
        value = _unit_value(tok, lex)

        if value is not None:
            if tok in lex.ambiguous and modifier is None and not _context_ok(tokens, j, lex):
                break
            if last == "unit" and not (
                prev_tens and tok in lex.numbers and value < 10 and not is_digit_token(tok)
            ):
                break
            if last == "big" and value < 100 and not _leads_to_multiplier(tokens, j, lex):
                break
            if modifier is not None:
                if tok in lex.fractions:
                    break
                value += modifier
                modifier = None
            current += value
            last, prev_tens, has_value = "unit", tok in lex.tens, True
            j += 1
            continue

        if tok in lex.modifiers:
            if modifier is not None or last == "unit":
                break
            modifier = lex.modifiers[tok]
            j += 1
            continue

        if tok in lex.multipliers:
            if not has_value and modifier is None and tok == "k":
                break
            if modifier is not None:  # "sava sau" = 125
                current, modifier = 1 + modifier, None
            mult = lex.multipliers[tok]
            base = current or 1.0
            if mult >= 1000:
                total += base * mult
                current, last = 0.0, "big"
            else:
                current, last = base * mult, "small"
            prev_tens, has_value = False, True
            j += 1
            continue

        if tok == "and" and last in ("small", "big", "unit") and j + 1 < n:
            if tokens[j + 1] == "a" and j + 2 < n and tokens[j + 2] == "half":
                current += 0.5
                j += 3
                continue
            if last != "unit" and _unit_value(tokens[j + 1], lex) is not None:
                j += 1
                continue
        break

    if modifier is not None:  # a dangling "saade" is not part of the number
        j -= 1
    if not has_value:
        return None
    return NumberSpan(i, j, total + current)
