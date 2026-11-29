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


# Indian scripts and the language Birbal replies in when a phrase is written in one.
# Devanagari covers Hindi and Hinglish (and Marathi), so it never moves between them;
# Latin text could be English or Hinglish, and Urdu script is what speech engines
# sometimes produce for short Hindi phrases, so neither switches the language.
_SCRIPTS = (
    ((0x0980, 0x09FF), "bn"), ((0x0B80, 0x0BFF), "ta"), ((0x0C00, 0x0C7F), "te"),
    ((0x0C80, 0x0CFF), "kn"), ((0x0D00, 0x0D7F), "ml"), ((0x0A80, 0x0AFF), "gu"),
    ((0x0A00, 0x0A7F), "pa"), ((0x0900, 0x097F), "deva"),
)
_DEVANAGARI_LANGS = {"hi", "hi-Latn", "mr"}


def script_language(text: str, current: str) -> str:
    """The language to reply in, from the script of what was heard: a Bengali phrase
    gets a Bengali reply even if the picker says Hinglish."""
    counts: dict[str, int] = {}
    letters = 0
    for ch in text:
        if not ch.isalpha():
            continue
        letters += 1
        code = ord(ch)
        for (lo, hi), lang in _SCRIPTS:
            if lo <= code <= hi:
                counts[lang] = counts.get(lang, 0) + 1
                break
    if not counts:
        return current
    lang, n = max(counts.items(), key=lambda kv: kv[1])
    if n < 3 or n * 2 < letters:  # mostly Latin, or a stray word: keep the language
        return current
    if lang == "deva":
        return current if current in _DEVANAGARI_LANGS else "hi"
    return lang
