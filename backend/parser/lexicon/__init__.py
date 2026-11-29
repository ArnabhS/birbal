"""Per-language word lists, combined per user language.

Each language module defines plain dicts and sets; `for_lang` normalises and
merges them. Every Tier 1 language understands all four word lists, because
people mix them ("bees hazaar per month") and browser speech writes English
words in Devanagari ("पर मंथ"). Earlier modules win on conflicts, so the user's
own language comes first.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from types import ModuleType

from ..text import normalize, tokenize
from . import bn, en, hi, hinglish

# Concept tags
CUR = "CUR"            # rupaye, taka, ₹
PH = "PH"              # per hundred: sainkda
PCT = "PCT"            # percent
MONTH = "MONTH"
YEAR = "YEAR"
WEEK = "WEEK"
DAY = "DAY"
QUARTER = "QUARTER"    # quarterly, timahi, traimasik
HALF_YEAR = "HALF_YEAR"  # half-yearly, chhamahi
INTEREST = "INTEREST"  # byaj, sood
INSTAL = "INSTAL"      # kist, EMI
EVERY = "EVERY"        # har, every, per
DEDUCT = "DEDUCT"      # kaat ke, katega, fee
GRAM = "GRAM"
TOTAL = "TOTAL"

PERIOD_TAGS = {MONTH: "month", YEAR: "year", WEEK: "week", DAY: "day", QUARTER: "quarter",
               HALF_YEAR: "half_year"}

TIER1 = ("hi", "hi-Latn", "en", "bn")

_MODULES: dict[str, tuple[ModuleType, ...]] = {
    "hi-Latn": (hinglish, hi, en, bn),
    "hi": (hi, hinglish, en, bn),
    "en": (en, hinglish, hi, bn),
    "bn": (bn, en, hinglish, hi),
}


@dataclass(frozen=True)
class Lexicon:
    numbers: dict[str, float]
    tens: frozenset[str]
    multipliers: dict[str, float]
    fractions: dict[str, float]
    modifiers: dict[str, float]
    ambiguous: frozenset[str]
    concepts: dict[str, str]
    phrases: dict[tuple[str, ...], str]
    filler: frozenset[str]

    def is_numberish(self, tok: str) -> bool:
        return (
            tok[:1].isdigit()
            or tok in self.numbers
            or tok in self.multipliers
            or tok in self.fractions
            or tok in self.modifiers
        )


def _key(word: str) -> str:
    return normalize(word)


def _merge_dicts(mods: tuple[ModuleType, ...], attr: str) -> dict:
    merged: dict = {}
    for mod in reversed(mods):  # earlier modules win
        merged.update({_key(k): v for k, v in getattr(mod, attr, {}).items()})
    return merged


def _merge_sets(mods: tuple[ModuleType, ...], attr: str) -> frozenset[str]:
    return frozenset(_key(w) for mod in mods for w in getattr(mod, attr, ()))


def _merge_concepts(mods: tuple[ModuleType, ...]) -> dict[str, str]:
    merged: dict[str, str] = {}
    for mod in reversed(mods):
        for tag, words in getattr(mod, "CONCEPTS", {}).items():
            merged.update({_key(w): tag for w in words})
    return merged


def _merge_phrases(mods: tuple[ModuleType, ...]) -> dict[tuple[str, ...], str]:
    merged: dict[tuple[str, ...], str] = {}
    for mod in reversed(mods):
        for canonical, phrases in getattr(mod, "PHRASES", {}).items():
            for phrase in phrases:
                merged[tuple(tokenize(normalize(phrase)))] = canonical
    return merged


@lru_cache(maxsize=None)
def for_lang(lang: str) -> Lexicon | None:
    """The combined lexicon for a Tier 1 language, or None if unsupported offline."""
    mods = _MODULES.get(lang)
    if mods is None:
        return None
    concepts = _merge_concepts(mods)
    # Canonical tokens produced by phrase joining carry their own tags.
    concepts.update({"per_hundred": PH, "kaatke": DEDUCT, "per_annum": YEAR})
    return Lexicon(
        numbers=_merge_dicts(mods, "NUMBERS"),
        tens=_merge_sets(mods, "TENS"),
        multipliers=_merge_dicts(mods, "MULTIPLIERS"),
        fractions=_merge_dicts(mods, "FRACTIONS"),
        modifiers=_merge_dicts(mods, "MODIFIERS"),
        ambiguous=_merge_sets(mods, "AMBIGUOUS"),
        concepts=concepts,
        phrases=_merge_phrases(mods),
        filler=_merge_sets(mods, "FILLER"),
    )
