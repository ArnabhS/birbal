"""Text normalisation and tokenisation shared by the number and terms parsers.

The same `normalize` is applied to lexicon keys and to transcripts, so spelling
variants that differ only by nukta, chandrabindu or Latin diacritics match.
"""

from __future__ import annotations

import re
import unicodedata

_DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789")
_LATIN_DIACRITICS = re.compile("[̀-ͯ]")
_DIGIT_GROUPING = re.compile(r"(?<=\d),(?=\d)")
_FILLER_SOUNDS = re.compile(r"\b(?:u+m+|u+h+|h+m+|e+r+m+)\b")
_SPACES = re.compile(r"\s+")

PUNCT = ","

_TOKEN = re.compile(
    r"\d+(?:\.\d+)?"                 # 20000, 2.5
    r"|[%₹]"
    r"|[,.?!;:।॥]"         # punctuation incl. Devanagari danda
    r"|[a-z]+"
    r"|[ऀ-ॣ०-ॿ]+"  # Devanagari word (danda excluded)
    r"|[ঀ-৿]+"             # Bengali word
)


def normalize(text: str) -> str:
    """Lowercase, ASCII digits, drop digit grouping, unify spelling variants."""
    t = unicodedata.normalize("NFC", text).translate(_DIGITS).lower()
    t = _LATIN_DIACRITICS.sub("", unicodedata.normalize("NFD", t))
    t = unicodedata.normalize("NFC", t)
    # Nukta (ज़/ড়) is often dropped by speech engines; chandrabindu vs anusvara too.
    t = t.replace("़", "").replace("়", "").replace("ँ", "ं")
    t = _DIGIT_GROUPING.sub("", t)  # 1,20,000 -> 120000
    t = _FILLER_SOUNDS.sub(" ", t)
    return _SPACES.sub(" ", t).strip()


def tokenize(normalized: str) -> list[str]:
    """Split normalized text into tokens; every punctuation mark becomes PUNCT."""
    tokens = []
    for tok in _TOKEN.findall(normalized):
        tokens.append(PUNCT if tok in ",.?!;:।॥" else tok)
    return tokens


def is_digit_token(tok: str) -> bool:
    return bool(tok) and tok[0].isdigit()
