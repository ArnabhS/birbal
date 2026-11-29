"""Indian English, including lakh and crore."""

NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}

# Tens words that combine with a following unit: "twenty five".
TENS = {"twenty", "thirty", "forty", "fourty", "fifty", "sixty", "seventy", "eighty", "ninety"}

MULTIPLIERS = {
    "hundred": 100, "thousand": 1000, "k": 1000, "lakh": 100000, "lakhs": 100000,
    "lac": 100000, "lacs": 100000, "million": 1000000, "crore": 10000000, "crores": 10000000,
}

AMBIGUOUS = {"one"}  # "this one"

CONCEPTS = {
    "CUR": ["rupees", "rupee", "rs", "inr", "₹"],
    "PCT": ["percent", "percentage", "pc", "%"],
    "MONTH": ["month", "months", "monthly"],
    "YEAR": ["year", "years", "yearly", "annual", "annually"],
    "WEEK": ["week", "weeks", "weekly"],
    "DAY": ["day", "days", "daily"],
    "QUARTER": ["quarter", "quarters", "quarterly"],
    "HALF_YEAR": ["halfyearly", "biannual", "semiannual", "semiannually"],
    "INTEREST": ["interest"],
    "INSTAL": ["installment", "installments", "instalment", "instalments", "emi", "emis"],
    "EVERY": ["every", "each", "per"],
    "DEDUCT": ["cut", "deduct", "deducted", "deduction", "fee", "fees", "charge", "charges",
               "processing"],
    "GRAM": ["gram", "grams", "gm", "gms"],
    "TOTAL": ["total", "return", "repay", "back"],
}

PHRASES = {
    "per_hundred": ["per hundred", "per 100", "on every hundred", "for every hundred",
                    "every hundred", "on hundred"],
    "per_annum": ["per annum"],
    "kaatke": ["cut upfront", "deducted upfront"],
}

FILLER = {"a", "an", "the", "per", "of", "for", "at", "on", "in", "is"}
