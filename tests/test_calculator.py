from datetime import date

import pytest

from backend import calculator as calc


# --- rates and simple interest ----------------------------------------------

def test_annual_rate_per_month_is_times_twelve_not_compounded():
    assert calc.annual_rate(3, "month") == 36
    assert calc.annual_rate(1.5, "month") == 18


def test_annual_rate_per_year_as_is():
    assert calc.annual_rate(24, "year") == 24


def test_annual_rate_week_and_day():
    assert calc.annual_rate(1, "week") == 52
    assert calc.annual_rate(0.1, "day") == pytest.approx(36.5)


def test_annual_rate_unknown_period_refuses_to_guess():
    with pytest.raises(ValueError):
        calc.annual_rate(3, "unknown")


def test_hand_checked_moneylender_example():
    # 20,000 at 3 per hundred per month for 12 months = 7,200 interest, 36% a year.
    annual = calc.annual_rate(3, "month")
    assert annual == 36
    assert calc.simple_interest(20000, annual, 12) == pytest.approx(7200)


def test_simple_interest_part_year():
    assert calc.simple_interest(20000, 36, 6) == pytest.approx(3600)
    assert calc.simple_interest(10000, 7, 12) == pytest.approx(700)


def test_bank_comparison_uses_seven_percent():
    assert calc.BANK_REFERENCE_RATE == 7.0
    assert calc.bank_comparison(20000, 12) == pytest.approx(1400)
    assert calc.bank_comparison(20000, 6) == pytest.approx(700)


# --- instalment loans ---------------------------------------------------------

def test_flat_instalment_cost():
    cost = calc.flat_instalment_cost(10000, 1500, 10)
    assert cost == {"total_repaid": 15000, "extra_paid": 5000}


def test_effective_annual_rate_contractor_advance():
    # 10,000 now, 1,500 a week for 10 weeks. Periodic rate r solves
    # 10000 = 1500 * (1 - (1+r)^-10) / r  ->  r ~= 8.14% a week.
    r = calc.effective_annual_rate(10000, 1500, 10, "week")
    weekly = calc.periodic_rate(10000, 1500, 10)
    assert weekly == pytest.approx(0.0814, abs=1e-3)
    assert r == pytest.approx(((1 + weekly) ** 52 - 1) * 100, rel=1e-9)
    assert r > 5000  # thousands of percent a year


def test_effective_annual_rate_matches_a_known_emi():
    # 1,00,000 at 12% a year (1% a month) for 12 months -> EMI 8,884.88.
    r = calc.effective_annual_rate(100000, 8884.88, 12, "month")
    assert r == pytest.approx((1.01 ** 12 - 1) * 100, abs=0.01)


def test_effective_annual_rate_zero_when_no_extra_paid():
    assert calc.effective_annual_rate(12000, 1000, 12, "month") == 0.0
    assert calc.effective_annual_rate(12000, 900, 12, "month") == 0.0


# --- plausibility -------------------------------------------------------------

def test_plausibility_flags():
    assert calc.implausible({"rate_value": 3, "rate_period": "month"}) == []
    assert calc.implausible({"rate_value": 12, "rate_period": "month"}) == ["rate"]
    assert calc.implausible({"principal": 20_00_000}) == ["principal"]
    assert calc.implausible({"instalment_count": 600}) == ["instalment_count"]
    assert calc.implausible({"rate_value": 10, "rate_period": "month"}) == []


# --- deal cost summary --------------------------------------------------------

def test_deal_cost_interest_loan():
    res = calc.deal_cost({"principal": 20000, "rate_value": 3, "rate_basis": "per_hundred",
                          "rate_period": "month", "duration_months": 12})
    assert res["kind"] == "interest"
    assert res["annual_rate"] == 36
    assert res["interest"] == pytest.approx(7200)
    assert res["total"] == pytest.approx(27200)
    assert res["bank_interest"] == pytest.approx(1400)
    assert res["counter_rate"] == 2
    assert res["months_assumed"] is False


def test_deal_cost_without_duration_shows_one_year_and_says_so():
    res = calc.deal_cost({"principal": 20000, "rate_value": 3, "rate_period": "month"})
    assert res["months"] == 12
    assert res["months_assumed"] is True
    assert res["interest"] == pytest.approx(7200)


def test_deal_cost_gold_loan_principal_from_grams():
    res = calc.deal_cost({"price_per_gram": 5000, "grams": 20, "rate_value": 1.5,
                          "rate_period": "month", "duration_months": 12})
    assert res["principal"] == 100000
    assert res["annual_rate"] == 18
    assert res["interest"] == pytest.approx(18000)


def test_deal_cost_deduction_raises_the_real_rate():
    # 20,000 at 3/month but 2,000 cut upfront: you get 18,000, pay 7,200 a year.
    res = calc.deal_cost({"principal": 20000, "rate_value": 3, "rate_period": "month",
                          "duration_months": 12, "deduction": 2000})
    assert res["received"] == 18000
    assert res["effective_annual_rate"] == pytest.approx(40.0)


def test_deal_cost_percent_deduction():
    res = calc.deal_cost({"principal": 20000, "rate_value": 3, "rate_period": "month",
                          "deduction_percent": 10})
    assert res["received"] == 18000


def test_deal_cost_instalment_loan_derives_count_from_duration():
    res = calc.deal_cost({"principal": 10000, "instalment": 1500, "instalment_period": "week",
                          "duration_months": 10 * 12 / 52})
    assert res["kind"] == "instalment"
    assert res["count"] == 10
    assert res["total"] == 15000
    assert res["extra"] == 5000
    assert res["effective_annual_rate"] > 5000


def test_deal_cost_total_repayable():
    res = calc.deal_cost({"principal": 10000, "total_repayable": 12000, "duration_months": 6})
    assert res["kind"] == "flat"
    assert res["extra"] == 2000
    assert res["annual_rate"] == pytest.approx(40.0)


def test_deal_cost_returns_none_when_not_enough_terms():
    assert calc.deal_cost({"principal": 20000}) is None
    assert calc.deal_cost({"rate_value": 3, "rate_period": "month"}) is None
    assert calc.deal_cost({"principal": 20000, "rate_value": 3, "rate_period": "unknown"}) is None


def test_counter_rate_aims_halfway_to_a_fair_rate():
    # Halfway from their yearly rate to 12% a year, rounded down to a number people say.
    assert calc.counter_rate(3, "month") == 2        # 36% a year -> 24%
    assert calc.counter_rate(5, "month") == 3        # 60% -> 36%
    assert calc.counter_rate(10, "month") == 5.5     # 120% -> 66%
    assert calc.counter_rate(1.5, "month") == 1.25   # 18% -> 15%
    assert calc.counter_rate(20, "year") == 16
    # At or below 12% a year there is nothing sensible left to bargain over.
    assert calc.counter_rate(1, "month") is None
    assert calc.counter_rate(3, "year") is None
    assert calc.counter_rate(3, "unknown") is None


# --- balance --------------------------------------------------------------------

DEAL = {"principal": 20000, "annual_rate": 24, "start_date": date(2026, 1, 10)}


def test_balance_before_first_month_has_no_interest():
    bal = calc.balance(DEAL, [], date(2026, 2, 9))
    assert bal["interest_due"] == 0
    assert bal["total"] == 20000


def test_balance_accrues_monthly_simple_interest():
    bal = calc.balance(DEAL, [], date(2026, 4, 10))  # 3 months at 2% a month
    assert bal["interest_due"] == pytest.approx(1200)
    assert bal["principal_outstanding"] == 20000
    assert bal["total"] == pytest.approx(21200)


def test_payment_clears_interest_first_then_principal():
    payments = [{"amount": 1000, "paid_on": date(2026, 3, 15)}]
    bal = calc.balance(DEAL, payments, date(2026, 3, 20))
    # Two months accrued 800; 1,000 clears 800 interest then 200 principal.
    assert bal["interest_paid"] == pytest.approx(800)
    assert bal["principal_paid"] == pytest.approx(200)
    assert bal["principal_outstanding"] == pytest.approx(19800)
    assert bal["interest_due"] == 0
    # Next month interest is on the reduced principal.
    bal = calc.balance(DEAL, payments, date(2026, 4, 10))
    assert bal["interest_due"] == pytest.approx(396)


def test_balance_flat_instalment_deal():
    deal = {"principal": 10000, "instalment": 1500, "instalment_count": 10,
            "start_date": date(2026, 1, 1)}
    payments = [{"amount": 1500, "paid_on": date(2026, 1, 8)},
                {"amount": 1500, "paid_on": date(2026, 1, 15)}]
    bal = calc.balance(deal, payments, date(2026, 1, 20))
    assert bal["total"] == 12000
    assert bal["paid"] == 3000


def test_balance_never_negative():
    payments = [{"amount": 50000, "paid_on": date(2026, 2, 1)}]
    assert calc.balance(DEAL, payments, date(2026, 6, 1))["total"] == 0


def test_add_months_clamps_day():
    assert calc.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert calc.add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_round_rupees_half_up():
    assert calc.round_rupees(2.5) == 3
    assert calc.round_rupees(7199.5) == 7200


def test_bad_inputs_raise_or_return_none_instead_of_hanging():
    with pytest.raises(ValueError):
        calc.periodic_rate(0, 1500, 10)
    with pytest.raises(ValueError):
        calc.periodic_rate(-5000, 1500, 10)
    assert calc.deal_cost({"principal": 10000, "deduction": 10000, "instalment": 1500,
                           "instalment_period": "week", "instalment_count": 10}) is None
    assert calc.deal_cost({"principal": 10000, "deduction_percent": 100, "rate_value": 3,
                           "rate_period": "month"}) is None
    assert calc.implausible({"principal": 10000, "deduction": 12000}) == ["deduction"]


def test_due_dates_and_on_time():
    start = date(2026, 1, 10)
    assert calc.due_dates(start, "month", 2) == [date(2026, 2, 10), date(2026, 3, 10)]
    assert calc.due_dates(start, "week", 2) == [date(2026, 1, 17), date(2026, 1, 24)]
    payments = [{"amount": 1500, "paid_on": date(2026, 1, 17)},
                {"amount": 1500, "paid_on": date(2026, 1, 26)}]  # second is 2 days late
    assert calc.on_time(payments, start, "week") == (1, 2)
    assert calc.on_time(payments, start, None) == (0, 0)


def test_quarterly_rate_is_four_times_a_year():
    from backend import calculator

    assert calculator.annual_rate(3, "quarter") == 12
    cost = calculator.deal_cost({"principal": 20000, "rate_value": 3, "rate_basis": "percent",
                                 "rate_period": "quarter", "duration_months": 12})
    assert cost["annual_rate"] == 12 and cost["interest"] == 2400
