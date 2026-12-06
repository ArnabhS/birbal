"""All money maths. Pure functions; every number Birbal speaks comes from here.

Rates are in percent (36 means 36% a year). Money is in rupees as floats and is
rounded to whole rupees only when spoken or shown (`round_rupees`).
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

# Kisan Credit Card short-term crop loans: 7% a year to the farmer under the
# Modified Interest Subvention Scheme, continued for 2025-26 (RBI circular
# RBI/2025-26/193; Cabinet approval:
# https://www.pib.gov.in/PressReleasePage.aspx?PRID=2131989).
BANK_REFERENCE_RATE = 7.0

PERIODS_PER_YEAR = {"day": 365, "week": 52, "month": 12, "quarter": 4, "half_year": 2, "year": 1}
MONTHS_PER_PERIOD = {"day": 12 / 365, "week": 12 / 52, "month": 1, "quarter": 3, "half_year": 6, "year": 12}

# Plausibility limits: above these the confidence gate confirms before computing.
MAX_ANNUAL_RATE = 120.0          # 10 per hundred per month
MAX_PRINCIPAL = 10_00_000.0      # 10 lakh
MAX_INSTALMENT_COUNT = 520       # 10 years of weekly payments


def round_rupees(amount: float) -> int:
    """Round half up to whole rupees (Python's round() would make 2.5 -> 2)."""
    return int(Decimal(str(amount)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def annual_rate(rate_value: float, rate_period: str) -> float:
    """Annual simple rate in percent. Per month is x12, not compounded."""
    if rate_period not in PERIODS_PER_YEAR:
        raise ValueError(f"rate period must be stated, got {rate_period!r}")
    return rate_value * PERIODS_PER_YEAR[rate_period]


def simple_interest(principal: float, annual_rate_pct: float, months: float) -> float:
    return principal * annual_rate_pct / 100 * months / 12


def bank_comparison(principal: float, months: float) -> float:
    """Interest on the same loan at the Kisan Credit Card rate."""
    return simple_interest(principal, BANK_REFERENCE_RATE, months)


def flat_instalment_cost(principal_received: float, instalment: float, count: int) -> dict:
    total = instalment * count
    return {"total_repaid": total, "extra_paid": total - principal_received}


def periodic_rate(principal_received: float, instalment: float, count: int) -> float:
    """Rate r per instalment period solving the annuity equation
    principal = instalment * (1 - (1 + r) ** -count) / r, by bisection."""
    if principal_received <= 0 or instalment <= 0 or count <= 0:
        raise ValueError("principal received, instalment and count must be positive")
    if instalment * count <= principal_received:
        return 0.0

    def present_value(r: float) -> float:
        return instalment * (1 - (1 + r) ** -count) / r

    lo, hi = 1e-12, 1.0
    for _ in range(64):  # widen until bracketed; capped so bad input can't spin
        if present_value(hi) <= principal_received:
            break
        hi *= 2
    else:
        raise ValueError("rate out of range")
    for _ in range(200):
        mid = (lo + hi) / 2
        if present_value(mid) > principal_received:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def effective_annual_rate(
    principal_received: float, instalment: float, count: int, period: str
) -> float:
    """Effective annual rate in percent, compounding per instalment period."""
    r = periodic_rate(principal_received, instalment, count)
    return ((1 + r) ** PERIODS_PER_YEAR[period] - 1) * 100


# From here (15% a month), when the lender won't come down, Birbal says plainly to avoid
# the loan if possible (decided by the team, 29 Nov 2026; see CLAUDE.md product rules).
CAUTION_ANNUAL_RATE = 180.0

# A reachable rate to ask a moneylender for: well above the bank's 7% (a lender
# won't match a bank), well below typical informal rates. Counter-offers aim halfway
# from their rate towards it.
FAIR_TARGET_RATE = 12.0


def counter_rate(rate_value: float, rate_period: str = "month") -> float | None:
    """One rate to ask for, in the units it was spoken in: halfway from theirs to
    FAIR_TARGET_RATE a year, rounded down to a number people say (3 -> 2 rupaye
    sainkda a month; 10 -> 5.5). None when theirs is already at or below the target,
    so there is nothing sensible left to bargain over."""
    if rate_period not in PERIODS_PER_YEAR or rate_value <= 0:
        return None
    annual = annual_rate(rate_value, rate_period)
    if annual <= FAIR_TARGET_RATE:
        return None
    target = (annual + FAIR_TARGET_RATE) / 2 / PERIODS_PER_YEAR[rate_period]
    step = 0.5 if target >= 2 else 0.25 if target >= 0.5 else 0.05
    lower = round(int(target / step + 1e-9) * step, 2)
    return lower if 0 < lower < rate_value else None


def implausible(terms: dict) -> list[str]:
    """Terms that look wrong enough to confirm before computing."""
    flags = []
    period = terms.get("rate_period")
    if "rate_value" in terms and period in PERIODS_PER_YEAR:
        if annual_rate(terms["rate_value"], period) > MAX_ANNUAL_RATE:
            flags.append("rate")
    if terms.get("principal", 0) > MAX_PRINCIPAL:
        flags.append("principal")
    if terms.get("instalment_count", 0) > MAX_INSTALMENT_COUNT:
        flags.append("instalment_count")
    principal = principal_of(terms)
    if principal and (
        terms.get("deduction", 0) >= principal or terms.get("deduction_percent", 0) >= 100
    ):
        flags.append("deduction")
    return flags


def principal_of(terms: dict) -> float | None:
    if "principal" in terms:
        return terms["principal"]
    if "price_per_gram" in terms and "grams" in terms:
        return terms["price_per_gram"] * terms["grams"]
    return None


def received_of(terms: dict, principal: float) -> float:
    """What the borrower actually gets after any upfront cut."""
    if "deduction" in terms:
        return principal - terms["deduction"]
    if "deduction_percent" in terms:
        return principal * (1 - terms["deduction_percent"] / 100)
    return principal


def instalment_count_of(terms: dict) -> int | None:
    if "instalment_count" in terms:
        return int(terms["instalment_count"])
    period = terms.get("instalment_period")
    if "duration_months" in terms and period in MONTHS_PER_PERIOD:
        return round(terms["duration_months"] / MONTHS_PER_PERIOD[period])
    return None


def deal_cost(terms: dict) -> dict | None:
    """The real cost of a deal, or None if the terms are not enough to compute it.

    Kinds: "interest" (rate on principal), "instalment" (fixed payments),
    "flat" (pay back a stated total). Months default to 12 for interest loans
    when no duration was said, and `months_assumed` says so.
    """
    principal = principal_of(terms)
    if principal is None or principal <= 0:
        return None
    received = received_of(terms, principal)
    if received <= 0:  # a cut as big as the loan: nothing sensible to compute
        return None

    period = terms.get("instalment_period")
    count = instalment_count_of(terms)
    if "instalment" in terms and count and period in PERIODS_PER_YEAR:
        cost = flat_instalment_cost(received, terms["instalment"], count)
        months = count * MONTHS_PER_PERIOD[period]
        return {
            "kind": "instalment",
            "principal": principal,
            "received": received,
            "instalment": terms["instalment"],
            "instalment_period": period,
            "count": count,
            "months": months,
            "total": cost["total_repaid"],
            "extra": cost["extra_paid"],
            "effective_annual_rate": effective_annual_rate(
                received, terms["instalment"], count, period
            ),
            "bank_interest": bank_comparison(received, months),
        }

    if "rate_value" in terms and terms.get("rate_period") in PERIODS_PER_YEAR:
        annual = annual_rate(terms["rate_value"], terms["rate_period"])
        months = terms.get("duration_months")
        months_assumed = months is None
        months = 12.0 if months is None else months
        interest = simple_interest(principal, annual, months)
        return {
            "kind": "interest",
            "principal": principal,
            "received": received,
            "rate_value": terms["rate_value"],
            "rate_period": terms["rate_period"],
            "annual_rate": annual,
            "months": months,
            "months_assumed": months_assumed,
            "interest": interest,
            "total": principal + interest,
            "effective_annual_rate": (
                interest / received / (months / 12) * 100 if received != principal else annual
            ),
            "bank_rate": BANK_REFERENCE_RATE,
            "bank_interest": bank_comparison(principal, months),
            "counter_rate": counter_rate(terms["rate_value"], terms["rate_period"]),
        }

    if "total_repayable" in terms:
        extra = terms["total_repayable"] - received
        months = terms.get("duration_months")
        return {
            "kind": "flat",
            "principal": principal,
            "received": received,
            "total": terms["total_repayable"],
            "extra": extra,
            "months": months,
            "annual_rate": extra / received / (months / 12) * 100 if months else None,
            "bank_interest": bank_comparison(received, months) if months else None,
        }

    return None


# --- balance -------------------------------------------------------------------


def add_months(d: date, months: int) -> date:
    """Same day `months` later, clamped to the month's last day."""
    year, month = divmod(d.month - 1 + months, 12)
    year += d.year
    month += 1
    days_in_month = [31, 29 if _leap(year) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(year, month, min(d.day, days_in_month[month - 1]))


def _leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def balance(deal: dict, payments: list[dict], as_of: date) -> dict:
    """What is still owed on `as_of`.

    Assumption (also in the README): for interest loans, simple interest accrues
    once a month, on each monthly anniversary of the start date, on the principal
    still outstanding. Each payment clears accrued interest first, then principal.
    Instalment and flat deals owe their agreed total minus what has been paid.
    """
    paid_list = sorted(
        (p for p in payments if p["paid_on"] <= as_of), key=lambda p: p["paid_on"]
    )
    paid = sum(p["amount"] for p in paid_list)

    if "annual_rate" not in deal:
        if "instalment" in deal and "instalment_count" in deal:
            owed = deal["instalment"] * deal["instalment_count"]
        else:
            owed = deal.get("total_repayable", deal["principal"])
        return {"owed": owed, "paid": paid, "total": max(owed - paid, 0.0)}

    monthly_rate = deal["annual_rate"] / 12 / 100
    outstanding = float(deal["principal"])
    accrued = interest_paid = principal_paid = 0.0
    start = deal["start_date"]

    events: list[tuple[date, int, float]] = [(p["paid_on"], 1, p["amount"]) for p in paid_list]
    n = 1
    while (anniversary := add_months(start, n)) <= as_of:
        events.append((anniversary, 0, 0.0))  # accrual sorts before a same-day payment
        n += 1

    for _, kind, amount in sorted(events):
        if kind == 0:
            accrued += outstanding * monthly_rate
            continue
        to_interest = min(amount, accrued)
        accrued -= to_interest
        interest_paid += to_interest
        to_principal = min(amount - to_interest, outstanding)
        outstanding -= to_principal
        principal_paid += to_principal

    return {
        "principal_outstanding": outstanding,
        "interest_due": accrued,
        "interest_paid": interest_paid,
        "principal_paid": principal_paid,
        "paid": paid,
        "total": outstanding + accrued,
    }


# --- repayment schedule ------------------------------------------------------------


def nth_due_date(start: date, period: str, k: int) -> date | None:
    """Due date of the k-th payment after `start` (k from 1), without listing the others;
    None for a period with no schedule. Raises ValueError or OverflowError past year 9999."""
    if period in ("month", "quarter", "half_year", "year"):
        return add_months(start, int(MONTHS_PER_PERIOD[period]) * k)
    days = {"week": 7, "day": 1}.get(period)
    return None if days is None else start + timedelta(days=days * k)


def due_dates(start: date, period: str, count: int) -> list[date]:
    """Due date of each of the first `count` payments after `start`."""
    if nth_due_date(start, period, 1) is None:
        return []
    return [nth_due_date(start, period, k) for k in range(1, count + 1)]


def on_time(payments: list[dict], start: date, period: str | None) -> tuple[int, int]:
    """(payments made by their due date, payments that had a due date).

    The k-th payment is on time if made on or before the k-th due date.
    Deals with no schedule (a single total to repay) don't count.
    """
    if not period:
        return 0, 0
    ordered = sorted(payments, key=lambda p: p["paid_on"])
    dues = due_dates(start, period, len(ordered))
    if len(dues) < len(ordered):
        return 0, 0
    made = sum(1 for p, due in zip(ordered, dues) if p["paid_on"] <= due)
    return made, len(ordered)
