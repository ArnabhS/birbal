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


# Auto language: the language each phrase is in, so Birbal answers in it.
_SCRIPTS = (
    ((0x0980, 0x09FF), "bn"), ((0x0B80, 0x0BFF), "ta"), ((0x0C00, 0x0C7F), "te"),
    ((0x0C80, 0x0CFF), "kn"), ((0x0D00, 0x0D7F), "ml"), ((0x0A80, 0x0AFF), "gu"),
    ((0x0A00, 0x0A7F), "pa"), ((0x0900, 0x097F), "hi"), ((0x0600, 0x06FF), "arab"),
)
# Words that make Latin-script speech Hinglish rather than English.
_HINGLISH = frozenset("""
hai hain ho tha thi ka ki ke ko se mein me pe par le lo de do dunga denge dena diya diye
nahi nahin na haan han ji kitna kitne kitni kya kab kaise kyun agar toh to aur ya yeh ye
woh wo bhai theek thik accha achha chalo pakki pakka baaki baki chahiye lena dena wala
rupaye rupaiya rupay sainkda saikda sekda hazaar hajar lakh crore mahina mahine saal sal
byaaj byaj sood kist hafta hafte din roz bolo poochho suno
""".split())


def detect_language(text: str, current: str) -> str:
    """With Auto picked: the language to reply in, from what was heard. Indian scripts
    by script (Devanagari is Hindi); Latin text is Hinglish if it has Hinglish words,
    English otherwise. Too little to go on (a stray word, "ok") keeps the language,
    and so does Urdu script, which speech engines sometimes write for short Hindi."""
    counts: dict[str, int] = {}
    for ch in text:
        code = ord(ch)
        # Every character of an Indian script counts, vowel signs included (they are not
        # "letters" to isalpha); Latin counts letters only.
        script = next((lang for (lo, hi), lang in _SCRIPTS if lo <= code <= hi), None)
        if script is None and code < 0x0250 and ch.isalpha():
            script = "latin"
        if script:
            counts[script] = counts.get(script, 0) + 1
    if not counts:
        return current
    script, n = max(counts.items(), key=lambda kv: kv[1])
    if script == "arab" or n < 3:
        return current
    if script != "latin":
        return script
    words = re.findall(r"[a-z]+", text.lower())
    if any(w in _HINGLISH for w in words):
        return "hi-Latn"
    return "en" if len(words) >= 3 else current
