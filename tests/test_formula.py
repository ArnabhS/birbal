import pytest
from backend import calculator, formula
from backend.formula import FormulaError, evaluate

def test_arithmetic_with_named_inputs():
    assert evaluate("investment / stake", {"investment": 1_000_000, "stake": 0.10}) == pytest.approx(10_000_000)
    assert evaluate("(a + b) * 2", {"a": 1, "b": 2}) == 6

def test_financial_functions_match_hand_values():
    assert evaluate("pmt(0.01, 12, 100000)", {}) == pytest.approx(8884.88, abs=0.01)
    assert evaluate("fv(0.1, 2, 100)", {}) == pytest.approx(121)
    assert evaluate("pv(0.1, 2, 121)", {}) == pytest.approx(100)
    assert evaluate("npv(0.1, -100, 110)", {}) == pytest.approx(0, abs=1e-9)
    assert evaluate("irr(-100, 110)", {}) == pytest.approx(0.10, abs=1e-6)
    assert evaluate("annualise(0.02, 12)", {}) == pytest.approx(1.02 ** 12 - 1)
    assert evaluate("rate(40, 500, 15000)", {}) == pytest.approx(calculator.periodic_rate(15000, 500, 40))
    assert evaluate("round(max(1.26, 0.5), 1) + abs(-1) + min(3, 4)", {}) == pytest.approx(5.3)

@pytest.mark.parametrize("bad", ["__import__('os')", "x.real", "(lambda: 1)()", "open('f')",
                                 "9 ** 9 ** 9", "[1, 2]", "a if a else b", "unknown_name + 1"])
def test_unsafe_or_unknown_is_refused(bad):
    with pytest.raises(FormulaError):
        evaluate(bad, {"a": 1, "b": 2, "x": 1})

def test_limits_and_maths_errors():
    with pytest.raises(FormulaError): evaluate("1" + "+1" * 200, {})
    with pytest.raises(FormulaError): evaluate("a", {f"v{i}": 1 for i in range(13)} | {"a": 1})
    with pytest.raises(FormulaError): evaluate("1 / 0", {})
    with pytest.raises(FormulaError): evaluate("irr(100, 110)", {})  # no change of sign
    with pytest.raises(FormulaError): evaluate("pmt(0.01, 0, 100)", {})

def test_pretty_shows_values_and_signs():
    assert formula.pretty("investment / stake", {"investment": "₹10,00,000", "stake": "10%"}) == "₹10,00,000 ÷ 10%"

@pytest.mark.parametrize("bad", ["fv(-2, 0.5, 100)", "pv(-2, 0.5, 100)", "annualise(-2, 0.5)", "(-8) ** 0.5"])
def test_complex_results_are_refused(bad):
    with pytest.raises(FormulaError):
        evaluate(bad, {})

@pytest.mark.parametrize("bad", ["a / b # * 1000", "a + \\\n b", "a +\nb", "a\x00", "a\t+ b"])
def test_text_that_could_disguise_the_formula_is_refused(bad):
    with pytest.raises(FormulaError):
        evaluate(bad, {"a": 1, "b": 2})
    with pytest.raises(FormulaError):
        formula.pretty(bad, {"a": "x"})

def test_pretty_follows_the_parse_and_leaves_function_names():
    assert formula.pretty("pmt(r, n, p)", {"pmt": "X", "r": "1%"}) == "pmt(1%, n, p)"
    assert formula.pretty("(a + b) * 2", {"a": "A", "b": "B"}) == "(A + B) × 2"


def test_literals_lists_the_numbers_written_in_the_formula():
    assert formula.literals("a * 100 + 0.07 / b") == {100.0, 0.07}
    with pytest.raises(formula.FormulaError):
        formula.literals("a # b")


def test_constant_parts_must_be_plain_constants():
    assert formula.constant_parts_ok("a * 100")
    assert formula.constant_parts_ok("a / 100 * 12")
    assert formula.constant_parts_ok("a * -1")
    assert not formula.constant_parts_ok("a * (100 * 100)")
    assert not formula.constant_parts_ok("a * (12 / 100)")
    assert not formula.constant_parts_ok("100 * 365")


def test_constant_only_calls_are_checked_too():
    assert not formula.constant_parts_ok("a * annualise(2, 12)")
    assert formula.constant_parts_ok("a * max(100, 365)")
    assert formula.constant_parts_ok("pmt(a / 12, 12, b)")


def test_chained_constants_must_fold_to_a_conversion_factor():
    ok = ["a / 100 * 12", "a * 12 / 100", "(1 + r) ** n", "p * r / 100 * m / 12", "1 - x / 100", "1 + r", "a * 100"]
    bad = ["a * 100 * 100", "a * 365 * 52", "a + 100 + 100", "a / (100 * 100)"]
    for expr in ok:
        assert formula.constant_parts_ok(expr), expr
    for expr in bad:
        assert not formula.constant_parts_ok(expr), expr

def test_caret_is_a_power_like_double_star():
    assert evaluate("(1 + r) ^ n", {"r": 0.1, "n": 2}) == pytest.approx(1.21)
    assert evaluate("(1 + r) ** n", {"r": 0.1, "n": 2}) == pytest.approx(1.21)
    assert formula.pretty("(1 + r) ^ n", {"r": "0.1", "n": "2"}) == "(1 + 0.1) ^ 2"
    with pytest.raises(FormulaError):
        evaluate("9 ^ 9 ^ 9", {})  # still capped like **


def test_lift_literals_turns_written_numbers_into_inputs():
    expr, values, written = formula.lift_literals("20000 * 8 / 100 / 12 + 8", set())
    assert values == {"lit_0": 20000.0, "lit_1": 8.0}  # one name per value; constants stay
    assert written == {"lit_0": "20000", "lit_1": "8"}
    assert formula.evaluate(expr, values) == formula.evaluate("20000 * 8 / 100 / 12 + 8", {})
    assert formula.constant_parts_ok(expr)


def test_lift_literals_avoids_taken_names_and_leaves_constant_formulas_alone():
    expr, values, _ = formula.lift_literals("lit_0 + 2.5", {"lit_1"})
    assert values == {"lit_2": 2.5} and "lit_0" in expr
    assert formula.lift_literals("a * 100", set()) == ("a * 100", {}, {})
