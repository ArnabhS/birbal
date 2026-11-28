import pytest

from backend.parser import lexicon
from backend.parser.numbers import find_numbers, join_phrases, parse_number
from backend.parser.text import normalize, tokenize


def num(text: str, lang: str) -> float | None:
    return parse_number(tokenize(normalize(text)), lexicon.for_lang(lang))


def all_numbers(text: str, lang: str) -> list[float]:
    lex = lexicon.for_lang(lang)
    return [s.value for s in find_numbers(join_phrases(tokenize(normalize(text)), lex), lex)]


@pytest.mark.parametrize(
    "text,lang,expected",
    [
        # Digits and separators
        ("20,000", "hi-Latn", 20000), ("20000", "hi-Latn", 20000), ("2.5", "en", 2.5),
        ("1,20,000", "hi-Latn", 120000), ("२०,०००", "hi", 20000), ("২০০০০", "bn", 20000),
        ("₹20,000", "en", 20000), ("20k", "en", 20000),
        # Hinglish words
        ("bees hazaar", "hi-Latn", 20000), ("bees hajar", "hi-Latn", 20000),
        ("ek lakh bees hazaar", "hi-Latn", 120000), ("dedh lakh", "hi-Latn", 150000),
        ("dhai sau", "hi-Latn", 250), ("saade teen", "hi-Latn", 3.5),
        ("saade teen hazaar", "hi-Latn", 3500), ("sava sau", "hi-Latn", 125),
        ("sava do lakh", "hi-Latn", 225000), ("paune do", "hi-Latn", 1.75),
        ("paune do lakh", "hi-Latn", 175000), ("bees hazaar paanch sau", "hi-Latn", 20500),
        ("do lakh pachas hazaar", "hi-Latn", 250000), ("paanch sau", "hi-Latn", 500),
        ("das", "hi-Latn", 10), ("pachchis hazaar", "hi-Latn", 25000),
        ("hazaar rupaye", "hi-Latn", 1000), ("ek crore", "hi-Latn", 10000000),
        ("20 hazaar", "hi-Latn", 20000), ("1.5 lakh", "hi-Latn", 150000),
        ("do sau", "hi-Latn", 200), ("chhattis", "hi-Latn", 36),
        # Hindi in Devanagari
        ("बीस हज़ार", "hi", 20000), ("बीस हजार", "hi", 20000), ("डेढ़ लाख", "hi", 150000),
        ("ढाई सौ", "hi", 250), ("साढ़े तीन हज़ार", "hi", 3500), ("सवा सौ", "hi", 125),
        ("पौने दो लाख", "hi", 175000), ("पाँच सौ", "hi", 500), ("पांच सौ", "hi", 500),
        ("दो लाख पचास हज़ार", "hi", 250000), ("दस", "hi", 10), ("सवा लाख", "hi", 125000),
        # English
        ("twenty thousand", "en", 20000), ("twenty five thousand", "en", 25000),
        ("one lakh twenty five thousand", "en", 125000), ("two lakh", "en", 200000),
        ("five hundred", "en", 500), ("one and a half", "en", 1.5),
        ("two thousand five hundred", "en", 2500), ("three", "en", 3),
        ("hundred and five", "en", 105), ("two crore", "en", 20000000),
        # Bengali
        ("কুড়ি হাজার", "bn", 20000), ("২০ হাজার", "bn", 20000), ("দেড় লাখ", "bn", 150000),
        ("আড়াই হাজার", "bn", 2500), ("সাড়ে তিন হাজার", "bn", 3500), ("পাঁচশো", "bn", 500),
        ("দুই হাজার পাঁচশো", "bn", 2500), ("এক লাখ", "bn", 100000),
        ("tin hajar", "bn", 3000), ("bish hajar", "bn", 20000), ("der lakh", "bn", 150000),
        ("dosh", "bn", 10), ("panchsho", "bn", 500),
    ],
)
def test_number_values(text, lang, expected):
    assert num(text, lang) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text,lang",
    [("de do", "hi-Latn"), ("le lo bhai", "hi-Latn"), ("ke saath", "hi-Latn"),
     ("दे दो", "hi"), ("this one", "en"), ("sava", "hi-Latn"), ("k", "en")],
)
def test_words_that_are_not_numbers(text, lang):
    assert num(text, lang) is None


@pytest.mark.parametrize(
    "text,lang,expected",
    [
        ("bees hazaar teen rupaye", "hi-Latn", [20000, 3]),
        ("bees hazaar, teen rupaye", "hi-Latn", [20000, 3]),
        ("20 hazaar 3 rupaye sainkda", "hi-Latn", [20000, 3]),
        ("das hazaar, 1500 har hafte, das hafte", "hi-Latn", [10000, 1500, 10]),
        ("teen chaar", "hi-Latn", [3, 4]),
        ("do sau pe", "hi-Latn", [200]),
    ],
)
def test_separate_numbers_stay_separate(text, lang, expected):
    assert all_numbers(text, lang) == expected


def test_sau_pe_is_per_hundred_not_a_number():
    assert all_numbers("sau pe teen rupaye", "hi-Latn") == [3]


def test_normalize_unifies_scripts_and_spelling():
    assert normalize("₹२०,०००") == "₹20000"
    assert normalize("पाँच") == normalize("पांच")
    assert normalize("हज़ार") == normalize("हजार")
    assert normalize("Umm bees HAZAAR") == "bees hazaar"
