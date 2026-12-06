"""Phrase tables for the rule parser: 50+ phrases per Tier 1 language.

Each row is (text, expected). Expected keys must match; a value of ABSENT means
the key must not be present (the parser must not guess it).
"""

import pytest

from backend.parser.terms import parse_terms

ABSENT = object()
PH, PCT = "per_hundred", "percent"


def rate(value, basis, period="unknown"):
    return {"rate_value": value, "rate_basis": basis, "rate_period": period}


def check(text: str, lang: str, expected: dict) -> None:
    terms = parse_terms(text, lang)
    assert terms is not None
    for key, want in expected.items():
        if want is ABSENT:
            assert key not in terms, f"{key} should be absent in {terms}"
        elif isinstance(want, float):
            assert terms.get(key) == pytest.approx(want, rel=1e-3), f"{key} in {terms}"
        else:
            assert terms.get(key) == want, f"{key}: {terms.get(key)!r} != {want!r} in {terms}"


NO_RATE = {"rate_value": ABSENT, "rate_period": ABSENT}

HINGLISH = [
    ("Bees hazaar le lo, teen rupaye sainkda.", {"principal": 20000, **rate(3, PH)}),
    ("3 rupaye saikda", rate(3, PH)),
    ("3 ka byaj", rate(3, PH)),
    ("3 rupaye per hundred", rate(3, PH)),
    ("3 percent", rate(3, PCT)),
    ("3 pratishat", rate(3, PCT)),
    ("teen rupaye sainkda mahina", rate(3, PH, "month")),
    ("teen rupaye sainkda mahine ka", rate(3, PH, "month")),
    ("mahine ka teen rupaye sainkda", rate(3, PH, "month")),
    ("2 rupaye sainkda saal ka", rate(2, PH, "year")),
    ("salana 24 percent", rate(24, PCT, "year")),
    ("36% saal", rate(36, PCT, "year")),
    ("dedh percent mahina", rate(1.5, PCT, "month")),
    ("dhai rupaye sainkda", rate(2.5, PH)),
    ("saade teen percent mahine ka", rate(3.5, PCT, "month")),
    ("sava do rupaye sainkda", rate(2.25, PH)),
    ("paune teen percent", rate(2.75, PCT)),
    ("sau pe teen rupaye mahina", rate(3, PH, "month")),
    ("har sau pe do rupaye", rate(2, PH)),
    ("sainkda teen rupaye", rate(3, PH)),
    ("byaj 3 rupaye sainkda", rate(3, PH)),
    ("3 rupaye sainkda, mahine ka", rate(3, PH, "month")),
    ("Haan mahine ka, ek saal ke liye.",
     {"rate_period": "month", "duration_months": 12.0, "rate_value": ABSENT, "principal": ABSENT}),
    ("Mahine ka?", NO_RATE),
    ("mahine ka ya saal ka", NO_RATE),
    ("saal ka", {"rate_period": "year"}),
    ("ek saal ke liye", {"duration_months": 12.0, "rate_period": ABSENT}),
    ("6 mahine", {"duration_months": 6.0}),
    ("chhe mahine ke liye", {"duration_months": 6.0}),
    ("do saal", {"duration_months": 24.0}),
    ("das hafte", {"instalment_count": 10, "duration_months": 10 * 12 / 52}),
    ("har hafte 1,500", {"instalment": 1500, "instalment_period": "week"}),
    ("1500 har hafte", {"instalment": 1500, "instalment_period": "week"}),
    ("1,500 mahina", {"instalment": 1500, "instalment_period": "month", "principal": ABSENT}),
    ("roz 200 rupaye", {"instalment": 200, "instalment_period": "day"}),
    ("100 din", {"instalment_count": 100, "duration_months": 100 / 30}),
    ("12 kist", {"instalment_count": 12}),
    ("2000 ki kist", {"instalment": 2000, "instalment_period": "unknown"}),
    ("emi 2000", {"instalment": 2000, "instalment_period": "month"}),
    ("das hazaar advance, 1500 har hafte, das hafte",
     {"principal": 10000, "instalment": 1500, "instalment_period": "week", "instalment_count": 10}),
    ("advance kaat ke dunga", {"deduction_mentioned": True, "deduction": ABSENT}),
    ("500 rupaye kaat ke", {"deduction": 500, "principal": ABSENT}),
    ("15% katega", {"deduction_percent": 15, **NO_RATE}),
    ("per gram 5,000", {"price_per_gram": 5000, "principal": ABSENT}),
    ("5000 rupaye per gram", {"price_per_gram": 5000}),
    ("20 gram sona", {"grams": 20}),
    ("per gram 5,000, dedh percent mahina", {"price_per_gram": 5000, **rate(1.5, PCT, "month")}),
    ("Ramesh bhai, 20 hazaar dunga", {"counterparty": "Ramesh", "principal": 20000}),
    ("Haan ji, theek hai", {"counterparty": ABSENT, "principal": ABSENT}),
    ("10,000 do, 12,000 lautana", {"principal": 10000, "total_repayable": 12000}),
    ("kul 26,000 wapas karna", {"total_repayable": 26000, "principal": ABSENT}),
    ("ek lakh le lo, do rupaye sainkda mahina, ek saal",
     {"principal": 100000, **rate(2, PH, "month"), "duration_months": 12.0}),
    ("dedh lakh", {"principal": 150000}),
    ("de do bhai", {"principal": ABSENT, **NO_RATE}),
    ("20 hazaar, 3 rupaye sainkda, 12 mahine",
     {"principal": 20000, **rate(3, PH), "duration_months": 12.0}),
    ("bees hazaar teen rupaye sainkda", {"principal": 20000, **rate(3, PH)}),
    ("teen rupaye sainkda das mahine", {**rate(3, PH), "duration_months": 10.0}),
    ("₹20,000 at 3 rupaye sainkda", {"principal": 20000, **rate(3, PH)}),
    ("pachchis hazaar", {"principal": 25000}),
    ("har hafte 1500 lautana, das hafte tak",
     {"instalment": 1500, "instalment_period": "week", "instalment_count": 10,
      "total_repayable": ABSENT}),
    ("२०,००० rupaye, teen rupaye sainkda", {"principal": 20000, **rate(3, PH)}),
    ("Bees hazaar le lo, teen rupaye sainkda mahina, ek saal ke liye",
     {"principal": 20000, **rate(3, PH, "month"), "duration_months": 12.0}),
]

HINDI = [
    ("बीस हज़ार ले लो, तीन रुपये सैकड़ा", {"principal": 20000, **rate(3, PH)}),
    ("तीन रुपये सैकड़ा महीना", rate(3, PH, "month")),
    ("तीन रुपये सैकड़ा महीने का", rate(3, PH, "month")),
    ("महीने का तीन रुपये सैकड़ा", rate(3, PH, "month")),
    ("दो रुपये सैकड़ा सालाना", rate(2, PH, "year")),
    ("3 प्रतिशत", rate(3, PCT)),
    ("३ प्रतिशत महीना", rate(3, PCT, "month")),
    ("36 प्रतिशत सालाना", rate(36, PCT, "year")),
    ("डेढ़ प्रतिशत महीना", rate(1.5, PCT, "month")),
    ("ढाई रुपये सैकड़ा", rate(2.5, PH)),
    ("साढ़े तीन प्रतिशत", rate(3.5, PCT)),
    ("सवा दो रुपये सैकड़ा", rate(2.25, PH)),
    ("पौने तीन प्रतिशत", rate(2.75, PCT)),
    ("सौ पर तीन रुपये महीना", rate(3, PH, "month")),
    ("3 का ब्याज", rate(3, PH)),
    ("तीन का ब्याज महीने का", rate(3, PH, "month")),
    ("हां महीने का, एक साल के लिए", {"rate_period": "month", "duration_months": 12.0}),
    ("महीने का?", NO_RATE),
    ("महीने का या साल का", NO_RATE),
    ("साल का", {"rate_period": "year"}),
    ("एक साल के लिए", {"duration_months": 12.0, "rate_period": ABSENT}),
    ("छह महीने", {"duration_months": 6.0}),
    ("दो साल", {"duration_months": 24.0}),
    ("दस हफ्ते", {"instalment_count": 10}),
    ("दस हफ़्ते", {"instalment_count": 10}),
    ("हर हफ्ते 1500", {"instalment": 1500, "instalment_period": "week"}),
    ("हर हफ्ते १५०० रुपये", {"instalment": 1500, "instalment_period": "week"}),
    ("1500 महीना", {"instalment": 1500, "instalment_period": "month"}),
    ("रोज 200 रुपये", {"instalment": 200, "instalment_period": "day"}),
    ("12 किस्त", {"instalment_count": 12}),
    ("हर महीने 2000 की किस्त", {"instalment": 2000, "instalment_period": "month"}),
    ("दस हजार एडवांस, हर हफ्ते 1500, दस हफ्ते",
     {"principal": 10000, "instalment": 1500, "instalment_period": "week", "instalment_count": 10}),
    ("500 रुपये काट के", {"deduction": 500, "principal": ABSENT}),
    ("15% कटेगा", {"deduction_percent": 15, **NO_RATE}),
    ("एडवांस काट के देंगे", {"deduction_mentioned": True}),
    ("प्रति ग्राम 5000", {"price_per_gram": 5000}),
    ("20 ग्राम सोना", {"grams": 20}),
    ("दस हजार दो, बारह हजार लौटाना", {"principal": 10000, "total_repayable": 12000}),
    ("कुल 26000 वापस", {"total_repayable": 26000}),
    ("हर हफ्ते 1500 लौटाना, दस हफ्ते तक।",
     {"instalment": 1500, "instalment_period": "week", "instalment_count": 10,
      "total_repayable": ABSENT}),
    ("डेढ़ लाख", {"principal": 150000}),
    ("दो लाख पचास हज़ार", {"principal": 250000}),
    ("ढाई सौ रुपये", {"principal": 250}),
    ("बीस हजार तीन रुपये सैकड़ा", {"principal": 20000, **rate(3, PH)}),
    ("२०,००० रुपये", {"principal": 20000}),
    ("एक लाख ले लो, दो रुपये सैकड़ा महीना, एक साल",
     {"principal": 100000, **rate(2, PH, "month"), "duration_months": 12.0}),
    ("पांच हजार", {"principal": 5000}),
    ("पाँच हज़ार", {"principal": 5000}),
    ("तीन रुपये सैकड़ा दस महीने", {**rate(3, PH), "duration_months": 10.0}),
    ("चालीस हज़ार", {"principal": 40000}),
    ("सवा लाख", {"principal": 125000}),
    ("पच्चीस हजार", {"principal": 25000}),
    ("₹20000", {"principal": 20000}),
    ("बीस हज़ार, तीन परसेंट महीना", {"principal": 20000, **rate(3, PCT, "month")}),
    ("दे दो भाई", {"principal": ABSENT, **NO_RATE}),
]

ENGLISH = [
    ("twenty thousand at three percent per month", {"principal": 20000, **rate(3, PCT, "month")}),
    ("3 percent a month", rate(3, PCT, "month")),
    ("3% per month", rate(3, PCT, "month")),
    ("3 percent monthly", rate(3, PCT, "month")),
    ("36 percent per annum", rate(36, PCT, "year")),
    ("36 percent a year", rate(36, PCT, "year")),
    ("24% annual interest", rate(24, PCT, "year")),
    ("three percent", rate(3, PCT)),
    ("3 rupees per hundred", rate(3, PH)),
    ("3 rupees per hundred per month", rate(3, PH, "month")),
    ("one and a half percent per month", rate(1.5, PCT, "month")),
    ("two and a half percent", rate(2.5, PCT)),
    ("monthly interest of 2 percent", rate(2, PCT, "month")),
    ("interest 3 rupees per hundred", rate(3, PH)),
    ("three percent for 12 months", {**rate(3, PCT), "duration_months": 12.0}),
    ("2 percent per month for 10 months", {**rate(2, PCT, "month"), "duration_months": 10.0}),
    ("for one year", {"duration_months": 12.0}),
    ("for 6 months", {"duration_months": 6.0}),
    ("for two years", {"duration_months": 24.0}),
    ("10 weeks", {"instalment_count": 10}),
    ("1500 every week", {"instalment": 1500, "instalment_period": "week"}),
    ("every week 1500 rupees", {"instalment": 1500, "instalment_period": "week"}),
    ("1500 weekly", {"instalment": 1500, "instalment_period": "week"}),
    ("200 rupees daily", {"instalment": 200, "instalment_period": "day"}),
    ("EMI 5000", {"instalment": 5000, "instalment_period": "month"}),
    ("5000 emi", {"instalment": 5000, "instalment_period": "month"}),
    ("12 installments", {"instalment_count": 12}),
    ("processing fee 500", {"deduction": 500, "principal": ABSENT}),
    ("500 processing fee", {"deduction": 500, "principal": ABSENT}),
    ("15 percent cut", {"deduction_percent": 15, **NO_RATE}),
    ("they cut it upfront", {"deduction_mentioned": True}),
    ("5000 per gram", {"price_per_gram": 5000}),
    ("per gram 5000", {"price_per_gram": 5000}),
    ("20 grams of gold", {"grams": 20}),
    ("one lakh twenty five thousand", {"principal": 125000}),
    ("two lakh", {"principal": 200000}),
    ("20k", {"principal": 20000}),
    ("Rs 20,000", {"principal": 20000}),
    ("₹1,20,000", {"principal": 120000}),
    ("take 10,000 and return 12,000", {"principal": 10000, "total_repayable": 12000}),
    ("total 26000", {"total_repayable": 26000}),
    ("repay 12000 in 6 months", {"total_repayable": 12000, "duration_months": 6.0}),
    ("twenty thousand, three percent, one year",
     {"principal": 20000, **rate(3, PCT), "duration_months": 12.0}),
    ("per month", {"rate_period": "month"}),
    ("per year", {"rate_period": "year"}),
    ("monthly or yearly", NO_RATE),
    ("is it monthly?", NO_RATE),
    ("fifty thousand", {"principal": 50000}),
    ("five hundred rupees", {"principal": 500}),
    ("1.5 lakh", {"principal": 150000}),
    ("10,000 advance, 1,500 every week for 10 weeks",
     {"principal": 10000, "instalment": 1500, "instalment_period": "week", "instalment_count": 10}),
    ("5 thousand", {"principal": 5000}),
    ("one lakh twenty five thousand, emi 5000, processing fee 500",
     {"principal": 125000, "instalment": 5000, "instalment_period": "month", "deduction": 500}),
    ("Ramesh ji gave twenty thousand", {"counterparty": "Ramesh", "principal": 20000}),
]

BENGALI = [
    ("কুড়ি হাজার টাকা, মাসে শতকরা তিন টাকা সুদ", {"principal": 20000, **rate(3, PH, "month")}),
    ("২০ হাজার টাকা, একশো টাকায় তিন টাকা মাসে", {"principal": 20000, **rate(3, PH, "month")}),
    ("শতকরা তিন টাকা", rate(3, PH)),
    ("তিন টাকা শতকরা", rate(3, PH)),
    ("৩ পার্সেন্ট", rate(3, PCT)),
    ("মাসে ৩ পার্সেন্ট", rate(3, PCT, "month")),
    ("বছরে ২৪ শতাংশ", rate(24, PCT, "year")),
    ("দেড় শতাংশ মাসে", rate(1.5, PCT, "month")),
    ("আড়াই টাকা শতকরা", rate(2.5, PH)),
    ("সাড়ে তিন শতাংশ", rate(3.5, PCT)),
    ("তিন টাকা সুদ", rate(3, PH)),
    ("হ্যাঁ মাসে, এক বছরের জন্য", {"rate_period": "month", "duration_months": 12.0}),
    ("মাসে?", NO_RATE),
    ("মাসে না বছরে", NO_RATE),
    ("বছরে", {"rate_period": "year"}),
    ("এক বছর", {"duration_months": 12.0, "rate_period": ABSENT}),
    ("ছয় মাস", {"duration_months": 6.0}),
    ("দুই বছর", {"duration_months": 24.0}),
    ("দশ সপ্তাহ", {"instalment_count": 10}),
    ("প্রতি সপ্তাহে ১৫০০ টাকা", {"instalment": 1500, "instalment_period": "week"}),
    ("১৫০০ টাকা প্রতি সপ্তাহে", {"instalment": 1500, "instalment_period": "week"}),
    ("মাসে ২০০০ টাকা কিস্তি", {"instalment": 2000, "instalment_period": "month"}),
    ("১২ কিস্তি", {"instalment_count": 12}),
    ("রোজ ২০০ টাকা", {"instalment": 200, "instalment_period": "day"}),
    ("৫০০ টাকা কেটে নেবে", {"deduction": 500, "principal": ABSENT}),
    ("১৫% কাটবে", {"deduction_percent": 15, **NO_RATE}),
    ("প্রতি গ্রাম ৫০০০", {"price_per_gram": 5000}),
    ("২০ গ্রাম সোনা", {"grams": 20}),
    ("দেড় লাখ", {"principal": 150000}),
    ("এক লাখ টাকা", {"principal": 100000}),
    ("পাঁচশো টাকা", {"principal": 500}),
    ("দুই হাজার পাঁচশো টাকা", {"principal": 2500}),
    ("দশ হাজার দাও, বারো হাজার ফেরত", {"principal": 10000, "total_repayable": 12000}),
    ("মোট ২৬০০০ শোধ", {"total_repayable": 26000}),
    ("কুড়ি হাজার", {"principal": 20000}),
    ("20 হাজার টাকা তিন টাকা শতকরা মাসে", {"principal": 20000, **rate(3, PH, "month")}),
    ("৩ টাকা শতকরা, এক বছর", {**rate(3, PH), "duration_months": 12.0}),
    ("এক বছরের জন্য তিন টাকা শতকরা", {**rate(3, PH), "duration_months": 12.0}),
    # Romanised Bengali
    ("kuri hajar taka, mashe shotokora tin taka", {"principal": 20000, **rate(3, PH, "month")}),
    ("bish hajar taka", {"principal": 20000}),
    ("tin taka sud", rate(3, PH)),
    ("mashe tin taka shotokora", rate(3, PH, "month")),
    ("bochore 24 percent", rate(24, PCT, "year")),
    ("der lakh", {"principal": 150000}),
    ("arai hajar", {"principal": 2500}),
    ("sare tin hajar", {"principal": 3500}),
    ("ek bochor", {"duration_months": 12.0}),
    ("choy mash", {"duration_months": 6.0}),
    ("dosh soptaho", {"instalment_count": 10}),
    ("proti soptahe 1500 taka", {"instalment": 1500, "instalment_period": "week"}),
    ("panchsho taka", {"principal": 500}),
    ("dui hajar panchsho", {"principal": 2500}),
    ("ek lakh taka, mashe dui taka shotokora, ek bochor",
     {"principal": 100000, **rate(2, PH, "month"), "duration_months": 12.0}),
]


@pytest.mark.parametrize("text,expected", HINGLISH)
def test_hinglish(text, expected):
    check(text, "hi-Latn", expected)


@pytest.mark.parametrize("text,expected", HINDI)
def test_hindi(text, expected):
    check(text, "hi", expected)


@pytest.mark.parametrize("text,expected", ENGLISH)
def test_english(text, expected):
    check(text, "en", expected)


@pytest.mark.parametrize("text,expected", BENGALI)
def test_bengali(text, expected):
    check(text, "bn", expected)


def test_at_least_50_phrases_per_tier1_language():
    for table in (HINGLISH, HINDI, ENGLISH, BENGALI):
        assert len(table) >= 50


def test_unknown_period_is_never_assumed():
    for text, lang in [("teen rupaye sainkda", "hi-Latn"), ("तीन रुपये सैकड़ा", "hi"),
                       ("three percent", "en"), ("শতকরা তিন টাকা", "bn")]:
        assert parse_terms(text, lang)["rate_period"] == "unknown"


def test_unsupported_language_returns_none():
    assert parse_terms("moonu roopa", "ta") is None


def test_source_spans_point_at_the_words():
    terms = parse_terms("Bees hazaar le lo, teen rupaye sainkda mahina", "hi-Latn")
    assert terms["source_spans"]["principal"] == "bees hazaar"
    assert terms["source_spans"]["rate"] == "teen rupaye sainkda mahina"


# Browser speech writes English loan words in the picker's script, and people mix
# languages, so every Tier 1 language understands all four word lists.
@pytest.mark.parametrize("text,lang,expected", [
    ("20000 पर मंथ", "hi-Latn", {"instalment": 20000, "instalment_period": "month"}),  # like "1,500 mahina"
    ("20000 तीन परसेंट पर मंथ", "hi-Latn", {"principal": 20000, **rate(3, PCT, "month")}),
    ("बीस हजार थ्री परसेंट", "hi", {"principal": 20000, "rate_value": ABSENT}),
    ("3 परसेंट मंथली", "hi", rate(3, PCT, "month")),
    ("24 परसेंट ईयरली", "hi", rate(24, PCT, "year")),
    ("हर वीक 1500", "hi", {"instalment": 1500, "instalment_period": "week"}),
    ("3 रुपये पर हंड्रेड", "hi", rate(3, PH)),
    ("1500 ईएमआई", "hi", {"instalment": 1500, "instalment_period": "unknown"}),
    ("bees hazaar per month 3 percent", "en", {"principal": 20000, **rate(3, PCT, "month")}),
    ("twenty thousand, teen rupaye sainkda mahina", "en", {"principal": 20000, **rate(3, PH, "month")}),
    ("बीस हज़ार, तीन रुपये सैकड़ा महीना", "hi-Latn", {"principal": 20000, **rate(3, PH, "month")}),
    ("20,000 ले लो, 3 रूपे सैकरा महिना, एक साल के लिए.", "hi",  # as Whisper wrote it
     {"principal": 20000, **rate(3, PH, "month"), "duration_months": 12.0}),
    ("৩ পার্সেন্ট মান্থলি", "bn", rate(3, PCT, "month")),
    ("কুডি হাজার তাকা দেবো, মাশে সত্করা তিন তাকা শুদ", "bn",  # as Whisper wrote it
     {"principal": 20000, **rate(3, PH, "month")}),
    ("কুড়ি হাজার, 3 percent per month", "bn", {"principal": 20000, **rate(3, PCT, "month")}),
])
def test_mixed_and_transliterated(text, lang, expected):
    check(text, lang, expected)


# --- quarterly rates (29 Nov: "Quarterly বলছে" was read as per month) ---------------------


import pytest  # noqa: E402

from backend.parser.terms import parse_terms as _parse  # noqa: E402


@pytest.mark.parametrize("text,lang", [
    ("bees hazaar, teen percent quarterly", "hi-Latn"),
    ("bees hazaar, teen percent timahi", "hi-Latn"),
    ("बीस हज़ार, तीन प्रतिशत तिमाही", "hi"),
    ("twenty thousand at three percent a quarter", "en"),
    ("কুড়ি হাজার টাকা, তিন শতাংশ ত্রৈমাসিক", "bn"),
])
def test_quarterly_rate(text, lang):
    terms = _parse(text, lang)
    assert terms["rate_value"] == 3 and terms["rate_period"] == "quarter"


def test_quarterly_answers_the_period_question():
    from backend.graph import run_live

    s = {"id": "s", "owner": "o", "lang": "bn", "deal": {}, "memory": {}}
    assert run_live(s, "২০,০০০ টাকা loan নিচ্ছি, 3% rate.")["whisper"]["missing"] == "period"
    w = run_live(s, "Quarterly বলছে।")["whisper"]
    assert s["deal"]["rate_period"] == "quarter" and w["headline"] == "বছরে 12%"


# An amount said in another currency is never a rupee principal or instalment.
@pytest.mark.parametrize("text,lang", [
    ("one million dollars at five percent a year", "en"),
    ("20,000 USD at 3 percent a month", "en"),
    ("$20,000 at 3 percent a month", "en"),
    ("5000 euros loan, 2 percent a month", "en"),
    ("bees hazaar dollar, teen rupaye sainkda mahina", "hi-Latn"),
    ("20000 dirham chahiye, 2 percent mahina", "hi-Latn"),
    ("बीस हज़ार डॉलर, तीन रुपये सैकड़ा महीना", "hi"),
    ("५००० पाउंड का कर्ज़", "hi"),
    ("বিশ হাজার ডলার, মাসে তিন টাকা", "bn"),
    ("২০০০০ ইউরো ধার", "bn"),
    ("har mahine 500 dollar ki kist", "hi-Latn"),
])
def test_a_foreign_amount_is_not_a_rupee_amount(text, lang):
    terms = parse_terms(text, lang) or {}
    assert "principal" not in terms and "instalment" not in terms, terms


@pytest.mark.parametrize("text,lang,principal", [
    ("bees hazaar rupaye, teen rupaye sainkda mahina", "hi-Latn", 20000),
    ("বিশ হাজার টাকা, মাসে তিন টাকা", "bn", 20000),
    ("20,000 rupees at 3 percent a month", "en", 20000),
])
def test_rupee_amounts_still_count(text, lang, principal):
    assert parse_terms(text, lang)["principal"] == principal


# A foreign-currency word or sign anywhere in the phrase: no rupee amount from it at all
# (fail closed), but the rate and periods are still read, as in the same phrase in rupees.
MONEY_KEYS = {"principal", "instalment", "instalment_period", "deduction", "total_repayable",
              "price_per_gram", "source_spans"}


@pytest.mark.parametrize("foreign,rupees,lang", [
    ("one million US dollars at five percent a year", "one million rupees at five percent a year", "en"),
    ("20,000 US$ at 3 percent a month", "20,000 rupees at 3 percent a month", "en"),
    ("twenty thousand in dollars at 3 percent a month", "twenty thousand in rupees at 3 percent a month", "en"),
    ("USD: 20,000 at 3 percent a month", "rupees: 20,000 at 3 percent a month", "en"),
    ("bees hazaar american dollar teen rupaye sainkda mahina", "bees hazaar rupaye teen rupaye sainkda mahina",
     "hi-Latn"),
    ("bees hazaar chahiye, dollar mein, teen rupaye sainkda mahina",
     "bees hazaar chahiye, rupaye mein, teen rupaye sainkda mahina", "hi-Latn"),
    ("har hafte 1,500 euro, das hafte", "har hafte 1,500 rupaye, das hafte", "hi-Latn"),
    ("बीस हज़ार अमेरिकी डॉलरों में, तीन रुपये सैकड़ा महीना", "बीस हज़ार रुपये में, तीन रुपये सैकड़ा महीना", "hi"),
    ("बीस हज़ार चाहिए, पेमेंट £ में, तीन रुपये सैकड़ा महीना", "बीस हज़ार चाहिए, पेमेंट रुपये में, तीन रुपये सैकड़ा महीना", "hi"),
    ("বিশ হাজার আমেরিকান ডলারে, মাসে তিন টাকা সুদ", "বিশ হাজার টাকায়, মাসে তিন টাকা সুদ", "bn"),
    ("বিশ হাজার দিরহামের ধার, মাসে ২ টাকা", "বিশ হাজার টাকার ধার, মাসে ২ টাকা", "bn"),
])
def test_a_foreign_currency_anywhere_in_the_phrase_sets_no_rupee_amount(foreign, rupees, lang):
    got = parse_terms(foreign, lang) or {}
    twin = parse_terms(rupees, lang) or {}
    assert not MONEY_KEYS & set(got) - {"source_spans"}, got
    assert {k: v for k, v in twin.items() if k not in MONEY_KEYS} == \
        {k: v for k, v in got.items() if k not in MONEY_KEYS}, (got, twin)
    assert set(twin) & {"principal", "instalment"}, twin  # the rupee twin does read an amount
