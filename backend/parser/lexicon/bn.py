"""Bengali, in Bengali script (bn-IN browser speech) and romanised."""

NUMBERS = {
    # Bengali script
    "এক": 1, "দুই": 2, "দু": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "পাচ": 5, "ছয়": 6, "ছয়": 6,
    "ছ": 6, "সাত": 7, "আট": 8, "নয়": 9, "দশ": 10, "এগারো": 11, "বারো": 12, "তেরো": 13,
    "চোদ্দ": 14, "চৌদ্দ": 14, "পনেরো": 15, "ষোলো": 16, "সতেরো": 17, "আঠারো": 18,
    "উনিশ": 19, "কুড়ি": 20, "বিশ": 20, "পঁচিশ": 25, "ত্রিশ": 30, "তিরিশ": 30,
    "চল্লিশ": 40, "পঞ্চাশ": 50, "ষাট": 60, "সত্তর": 70, "আশি": 80, "নব্বই": 90,
    "একশো": 100, "একশ": 100, "দুশো": 200, "তিনশো": 300, "চারশো": 400, "পাঁচশো": 500,
    "ছশো": 600, "সাতশো": 700, "আটশো": 800, "নশো": 900,
    # Romanised
    "ek": 1, "dui": 2, "du": 2, "tin": 3, "char": 4, "panch": 5, "chhoy": 6, "choy": 6,
    "saat": 7, "sat": 7, "aat": 8, "noy": 9, "dosh": 10, "egaro": 11, "baro": 12,
    "tero": 13, "choddo": 14, "ponero": 15, "sholo": 16, "sotero": 17, "atharo": 18,
    "unish": 19, "kuri": 20, "bish": 20, "ponchish": 25, "tirish": 30, "chollish": 40,
    "ponchash": 50, "shat": 60, "sottor": 70, "ashi": 80, "nobboi": 90,
    "eksho": 100, "dusho": 200, "tinsho": 300, "charsho": 400, "panchsho": 500,
}

MULTIPLIERS = {
    "শো": 100, "শ": 100, "হাজার": 1000, "লাখ": 100000, "লক্ষ": 100000, "কোটি": 10000000,
    "sho": 100, "hajar": 1000, "hazar": 1000, "lakh": 100000, "lokkho": 100000, "koti": 10000000,
}

FRACTIONS = {"দেড়": 1.5, "আড়াই": 2.5, "der": 1.5, "arai": 2.5}

MODIFIERS = {"সাড়ে": 0.5, "সোয়া": 0.25, "পৌনে": -0.25, "sare": 0.5, "share": 0.5,
             "soa": 0.25, "sowa": 0.25, "poune": -0.25}

AMBIGUOUS = {"tin", "noy", "নয়", "du", "দু", "sat", "ছ"}

CONCEPTS = {
    # Spellings speech engines produce are listed too (Whisper: "তাকা", "সত্করা").
    "CUR": ["টাকা", "টাকার", "টাকায়", "taka", "takar", "takay", "তাকা", "টাকাৰ"],
    "PH": ["শতকরা", "shotokora", "সত্করা", "সতকরা", "শতকড়া"],
    # Browser speech set to Bengali writes English loan words in Bengali script.
    "PCT": ["শতাংশ", "পার্সেন্ট", "পারসেন্ট", "percent"],
    "MONTH": ["মাস", "মাসে", "মাসের", "মাসিক", "mas", "mash", "mashe", "masher", "mashik", "মাশে",
              "মান্থ", "মান্থলি"],
    "YEAR": ["বছর", "বছরে", "বছরের", "বার্ষিক", "bochor", "bochhor", "bochore", "bochhore",
             "ইয়ার", "ইয়ারলি"],
    "WEEK": ["সপ্তাহ", "সপ্তাহে", "হপ্তা", "হপ্তায়", "soptaho", "soptahe", "hopta", "hoptay",
             "উইক", "উইকলি"],
    "DAY": ["দিন", "রোজ", "প্রতিদিন", "din", "roj"],
    "QUARTER": ["ত্রৈমাসিক", "কোয়ার্টারলি", "কোয়ার্টার", "traimasik", "troimasik"],
    "HALF_YEAR": ["ষাণ্মাসিক", "ছয়মাসিক"],
    "INTEREST": ["সুদ", "সুদে", "sud", "shud", "ইন্টারেস্ট", "শুদ"],
    "INSTAL": ["কিস্তি", "kisti", "ইএমআই"],
    "EVERY": ["প্রতি", "proti"],
    "DEDUCT": ["কাটবে", "কেটে", "কাটা", "katbe", "kete"],
    "GRAM": ["গ্রাম"],
    "TOTAL": ["মোট", "ফেরত", "শোধ", "mot", "ferot", "shodh"],
}

PHRASES = {
    "per_hundred": ["একশো টাকায়", "একশ টাকায়", "১০০ টাকায়", "শো টাকায়", "eksho takay",
                    "100 takay", "প্রতি একশো"],
    "kaatke": ["কেটে নেবে", "কেটে নেব", "kete nebe"],
}

FILLER = {"এর", "র", "এ", "তে", "করে", "er", "e", "te", "kore", "হ্যাঁ", "ha"}
