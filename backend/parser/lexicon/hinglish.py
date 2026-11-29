"""Hinglish (Hindi in Latin script) as Wispr Flow and people type it."""

NUMBERS = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4,
    "paanch": 5, "panch": 5, "paach": 5, "chhe": 6, "chhah": 6, "chhai": 6, "chah": 6,
    "saat": 7, "sat": 7, "aath": 8, "aat": 8, "nau": 9, "nao": 9, "das": 10, "dus": 10,
    "gyarah": 11, "gyaarah": 11, "gyara": 11, "barah": 12, "baarah": 12, "bara": 12, "baara": 12,
    "terah": 13, "tera": 13, "chaudah": 14, "chauda": 14, "pandrah": 15, "pandra": 15,
    "pandhrah": 15, "solah": 16, "sola": 16, "satrah": 17, "satra": 17,
    "atharah": 18, "athaarah": 18, "athara": 18, "unnis": 19, "unees": 19, "unnees": 19,
    "bees": 20, "bis": 20, "ikkis": 21, "ikkees": 21, "bais": 22, "baais": 22,
    "teis": 23, "tees": 30, "chaubis": 24, "chaubees": 24, "pachchis": 25, "pachis": 25,
    "pachees": 25, "pachchees": 25, "chhabbis": 26, "sattais": 27, "atthais": 28,
    "untees": 29, "ikattis": 31, "battis": 32, "taintis": 33, "chauntis": 34,
    "paintis": 35, "paintees": 35, "chhattis": 36, "chhattees": 36, "saintis": 37,
    "adtis": 38, "untalis": 39, "chalis": 40, "chaalis": 40, "iktalis": 41,
    "bayalis": 42, "taintalis": 43, "chauvalis": 44, "paintalis": 45, "paintaalis": 45,
    "chhiyalis": 46, "saintalis": 47, "adtalis": 48, "unchas": 49, "pachas": 50,
    "pachaas": 50, "ikyavan": 51, "bavan": 52, "tirpan": 53, "chauvan": 54,
    "pachpan": 55, "chhappan": 56, "sattavan": 57, "atthavan": 58, "unsath": 59,
    "saath": 60, "sath": 60, "iksath": 61, "basath": 62, "tirsath": 63, "chausath": 64,
    "painsath": 65, "chhiyasath": 66, "sadsath": 67, "adsath": 68, "unhattar": 69,
    "sattar": 70, "ikhattar": 71, "bahattar": 72, "tihattar": 73, "chauhattar": 74,
    "pachattar": 75, "pachhattar": 75, "chhihattar": 76, "satattar": 77, "athattar": 78,
    "unasi": 79, "assi": 80, "ikyasi": 81, "bayasi": 82, "tirasi": 83, "chaurasi": 84,
    "pachasi": 85, "chhiyasi": 86, "sattasi": 87, "athasi": 88, "navasi": 89,
    "nabbe": 90, "ikyanve": 91, "banve": 92, "tiranve": 93,
    "chauranve": 94, "pachanve": 95, "chhiyanve": 96, "sattanve": 97, "atthanve": 98,
    "ninyanve": 99,
}

MULTIPLIERS = {
    "sau": 100,
    "hazaar": 1000, "hazar": 1000, "hajar": 1000, "hajaar": 1000, "hazzar": 1000,
    "lakh": 100000, "laakh": 100000, "lac": 100000, "lakhs": 100000,
    "crore": 10000000, "karod": 10000000, "karor": 10000000, "caror": 10000000,
}

FRACTIONS = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5, "arhai": 2.5}

MODIFIERS = {
    "saade": 0.5, "sade": 0.5, "saadhe": 0.5, "sadhe": 0.5,
    "sava": 0.25, "sawa": 0.25, "savaa": 0.25,
    "paune": -0.25, "pone": -0.25,
}

# Number words that are also ordinary words ("de do", "ke saath", "tera"):
# counted as numbers only next to a money or time word.
AMBIGUOUS = {"do", "saath", "sath", "sat", "tera", "bara", "aat", "tin", "bis", "sola"}

CONCEPTS = {
    "CUR": ["rupaye", "rupaiye", "rupay", "rupee", "rupees", "rupiya", "rupiye", "rupaya",
            "rupe", "rs", "inr", "₹"],
    "PH": ["sainkda", "saikda", "sekda", "saikde", "sainkde", "sekde", "sankda", "saikra",
           "sekra", "sainkra", "saikdaa", "sainkada", "saikada"],
    "PCT": ["percent", "pratishat", "pratisat", "parsent", "persent", "%"],
    "MONTH": ["mahina", "mahine", "mahino", "mahinon", "maheena", "maheene", "mahinaa",
              "maah", "masik"],
    "YEAR": ["saal", "sal", "saalon", "salon", "salana", "saalana", "varsh", "baras",
             "varshik"],
    "WEEK": ["hafta", "hafte", "hafton", "haftaa", "saptah", "saptahik"],
    "DAY": ["din", "dino", "dinon", "roz", "roj", "rozana", "rojana", "rozaana"],
    "QUARTER": ["timahi", "timaahi", "timahee", "traimasik", "quarterly", "kwarterli"],
    "HALF_YEAR": ["chhamahi", "chhamaahi", "chamahi", "ardhvarshik"],
    "INTEREST": ["byaj", "byaaj", "byaz", "byaaz", "sood", "sud", "biyaj", "biaj"],
    "INSTAL": ["kist", "kisht", "kishte", "kiston", "kishton", "qist", "kisten"],
    "EVERY": ["har", "prati"],
    "DEDUCT": ["kaat", "kat", "katke", "katega", "kategi", "katenge", "kaatenge",
               "kaatunga", "kaatega", "kaatna", "katna"],
    "GRAM": ["graam"],
    "TOTAL": ["kul", "poora", "pura", "milake", "lautana", "lautane", "lautaoge", "lautana",
              "wapas", "vapas", "chukana", "chukaana", "chukane"],
}

PHRASES = {
    "per_hundred": ["sau pe", "sau par", "sau rupaye pe", "sau rupaye par", "sau rupay pe",
                    "har sau pe", "har sau", "prati sau", "100 pe", "100 par",
                    "100 rupaye pe", "100 rupaye par"],
    "kaatke": ["kaat ke", "kaat kar", "kat ke", "kat kar", "kaat lunga", "kaat lenge"],
}

FILLER = {"ka", "ke", "ki", "ko", "pe", "par", "mein", "me", "main", "wala", "wale", "wali",
          "se", "hi", "to", "toh", "tak", "ab", "haan", "ji", "bhai"}
