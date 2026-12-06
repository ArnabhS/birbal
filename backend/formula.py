"""Safe formula evaluator: the only way the AI's maths reaches a number.

The model writes a formula over named inputs ("investment / stake"); this module
parses it into a syntax tree and walks it against an allow-list. No eval, no
attribute access, no strings, no lists: only arithmetic, numbers, the inputs and
the financial functions below.
"""

from __future__ import annotations

import ast
import math
from typing import Callable

from backend import calculator

# Plain numbers a formula may contain without them being a claim about the deal.
CONSTANTS: frozenset[float] = frozenset({0, 1, 2, 4, 12, 52, 100, 365})

MAX_CHARS = 300
MAX_INPUTS = 12
MAX_EXPONENT = 1000


class FormulaError(ValueError):
    """The formula is unsafe, unknown or cannot be computed."""


def _pmt(rate: float, count: float, principal: float) -> float:
    if count <= 0:
        raise FormulaError("pmt needs a count above 0")
    if rate == 0:
        return principal / count
    return principal * rate / (1 - (1 + rate) ** -count)


def _fv(rate: float, count: float, present: float) -> float:
    return present * (1 + rate) ** count


def _pv(rate: float, count: float, future: float) -> float:
    return future / (1 + rate) ** count


def _npv(rate: float, *flows: float) -> float:
    return sum(flow / (1 + rate) ** t for t, flow in enumerate(flows))


def _irr(*flows: float) -> float:
    lo, hi = -0.99, 10.0
    f_lo, f_hi = _npv(lo, *flows), _npv(hi, *flows)
    if f_lo == 0:
        return lo
    if f_lo * f_hi > 0:
        raise FormulaError("irr needs cash flows that change sign")
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = _npv(mid, *flows)
        if f_mid * f_lo > 0:
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return (lo + hi) / 2


def _rate(count: float, instalment: float, received: float) -> float:
    return calculator.periodic_rate(received, instalment, int(count))


def _annualise(rate: float, periods_per_year: float) -> float:
    return (1 + rate) ** periods_per_year - 1


def _round(x: float, digits: float = 0) -> float:
    return round(x, int(digits))


FUNCTIONS: dict[str, Callable[..., float]] = {
    "pmt": _pmt, "fv": _fv, "pv": _pv, "npv": _npv, "irr": _irr, "rate": _rate,
    "annualise": _annualise, "min": min, "max": max, "abs": abs, "round": _round,
}

_BINARY = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Mod: lambda a, b: a % b,
}


def _walk(node: ast.AST, inputs: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _walk(node.body, inputs)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise FormulaError("only numbers are allowed")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in inputs:
            raise FormulaError(f"unknown name: {node.id}")
        return float(inputs[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _walk(node.operand, inputs)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp):
        left, right = _walk(node.left, inputs), _walk(node.right, inputs)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise FormulaError("exponent too large")
            result = left ** right
            if isinstance(result, complex):
                raise FormulaError("result is not a real number")
            return result
        op = _BINARY.get(type(node.op))
        if op is None:
            raise FormulaError("operator not allowed")
        return op(left, right)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
            raise FormulaError("function not allowed")
        if node.keywords:
            raise FormulaError("keyword arguments are not allowed")
        args = [_walk(arg, inputs) for arg in node.args]
        try:
            result = FUNCTIONS[node.func.id](*args)
        except TypeError as error:
            raise FormulaError(f"wrong arguments for {node.func.id}") from error
        if isinstance(result, complex):
            raise FormulaError("result is not a real number")
        return result
    raise FormulaError("this kind of expression is not allowed")


def parse(expression: str) -> ast.Expression:
    """The formula's syntax tree. `^` means a power, as people write it ("(1 + r) ^ n"),
    so it is read as `**` (Python would read it as XOR, which is not allowed)."""
    # Comments, line continuations and control characters could make the text
    # people read differ from what is computed, so they are refused outright.
    if "#" in expression or "\\" in expression or any(ord(c) < 32 or ord(c) == 127 for c in expression):
        raise FormulaError("formula has characters that are not allowed")
    try:
        return ast.parse(expression.replace("^", "**").strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise FormulaError("cannot read the formula") from error


def evaluate(expression: str, inputs: dict[str, float]) -> float:
    """Compute `expression` over `inputs`; raise FormulaError if it is unsafe or fails."""
    if len(expression) > MAX_CHARS:
        raise FormulaError("formula too long")
    if len(inputs) > MAX_INPUTS:
        raise FormulaError("too many inputs")
    tree = parse(expression)
    try:
        result = _walk(tree, inputs)
    except (ZeroDivisionError, OverflowError, ValueError, RecursionError, TypeError) as error:
        if isinstance(error, FormulaError):
            raise
        raise FormulaError(f"cannot compute: {error}") from error
    if not math.isfinite(result):
        raise FormulaError("result is not a finite number")
    return result


_SIGNS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "×", ast.Div: "÷", ast.Mod: "mod", ast.Pow: "^"}


def _show(node: ast.AST, shown: dict[str, str]) -> str:
    if isinstance(node, ast.Expression):
        return _show(node.body, shown)
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.Name):
        return shown.get(node.id, node.id)
    if isinstance(node, ast.UnaryOp):
        return ("-" if isinstance(node.op, ast.USub) else "+") + _wrap(node.operand, shown)
    if isinstance(node, ast.BinOp):
        sign = _SIGNS[type(node.op)]
        return f"{_wrap(node.left, shown)} {sign} {_wrap(node.right, shown)}"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return f"{node.func.id}({', '.join(_show(a, shown) for a in node.args)})"
    raise FormulaError("this kind of expression is not allowed")


def _wrap(node: ast.AST, shown: dict[str, str]) -> str:
    text = _show(node, shown)
    return f"({text})" if isinstance(node, (ast.BinOp, ast.UnaryOp)) else text


def pretty(expression: str, shown: dict[str, str]) -> str:
    """The formula as people read it, built from the same parse `evaluate` uses:
    inputs by their display text (never function names), × and ÷ for * and /."""
    return _show(parse(expression), shown)


def literals(expression: str) -> set[float]:
    """The plain numbers written in the formula itself (not inputs), read from the
    same parse `evaluate` uses, so a caller can refuse any that were never heard."""
    if len(expression) > MAX_CHARS:
        raise FormulaError("formula too long")
    return {
        float(node.value) for node in ast.walk(parse(expression))
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    }


def lift_literals(expression: str, taken: set[str]) -> tuple[str, dict[str, float], dict[str, str]]:
    """Each number written in the formula that is not one of CONSTANTS becomes a named
    input, so the caller checks it was heard like any other input: "20000 * 8 / 100"
    becomes "lit_0 * lit_1 / 100" with {"lit_0": 20000, "lit_1": 8}. Returns the new
    formula, the values by name, and each number as written (for `pretty`). Constants
    stay in the formula, under `constant_parts_ok`'s folding rules. Names never clash
    with `taken`."""
    source = expression.replace("^", "**").strip()
    tree = parse(expression)
    names: dict[float, str] = {}
    values: dict[str, float] = {}
    written: dict[str, str] = {}
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | set(taken)

    class Lift(ast.NodeTransformer):
        def visit_Constant(self, node: ast.Constant) -> ast.AST:
            value = node.value
            if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) in CONSTANTS:
                return node
            if float(value) not in names:
                i = len(names)
                while f"lit_{i}" in used:
                    i += 1
                name = f"lit_{i}"
                used.add(name)
                names[float(value)] = name
                values[name] = float(value)
                written[name] = ast.get_source_segment(source, node) or str(value)
            return ast.copy_location(ast.Name(id=names[float(value)], ctx=ast.Load()), node)

    lifted = ast.fix_missing_locations(Lift().visit(tree))
    return (ast.unparse(lifted) if values else expression), values, written


def _has_input(node: ast.AST) -> bool:
    """Does this part use an input name? A call's own function name does not count."""
    if isinstance(node, ast.Name):
        return True
    if isinstance(node, ast.Call):
        return any(_has_input(arg) for arg in node.args)
    return any(_has_input(child) for child in ast.iter_child_nodes(node))


_FACTORS = [f for c in (1, 2, 4, 12, 52, 365)
            for f in (c, 1 / c, c / 100, 100 / c, c * 100, 1 / (c * 100))]


def _close(value: float, pool) -> bool:
    return any(abs(value - p) <= 1e-9 * max(1.0, abs(p)) for p in pool)


def _run(node: ast.AST, kinds: tuple, sign: int, out: list) -> None:
    """Flatten a run of one operator family (`* /` or `+ -`) into (operand, sign) pairs."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, kinds):
        _run(node.left, kinds, sign, out)
        flips = isinstance(node.op, (ast.Div, ast.Sub))
        _run(node.right, kinds, -sign if flips else sign, out)
    else:
        out.append((node, sign))


def _runs_ok(node: ast.AST) -> bool:
    """Constants chained in one run must fold to a plain conversion factor (for * and /)
    or a plain constant (for + and -): `a * 100 * 100` and `a + 100 + 100` are refused."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Div, ast.Add, ast.Sub)):
        multiplicative = isinstance(node.op, (ast.Mult, ast.Div))
        kinds = (ast.Mult, ast.Div) if multiplicative else (ast.Add, ast.Sub)
        operands: list = []
        _run(node, kinds, 1, operands)
        folded = 1.0 if multiplicative else 0.0
        count = 0
        for leaf, sign in operands:
            if _has_input(leaf):
                if not _runs_ok(leaf):
                    return False
                continue
            try:
                value = _walk(leaf, {})
            except (FormulaError, ArithmeticError, ValueError, TypeError):
                return False
            count += 1
            if multiplicative:
                folded *= value if sign > 0 else 1 / value if value else float("nan")
            else:
                folded += value * sign
        if count:
            if multiplicative and not _close(abs(folded), _FACTORS):
                return False
            if not multiplicative and not (_close(folded, CONSTANTS) or _close(-folded, CONSTANTS)):
                return False
        return True
    return all(_runs_ok(child) for child in ast.iter_child_nodes(node))


def constant_parts_ok(expression: str) -> bool:
    """False if any part made only of numbers (no input names) works out to something
    other than a plain constant: `a * (100 * 100)` would otherwise make up a factor."""
    tree = parse(expression)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Call)):
            continue
        if _has_input(node):
            continue
        try:
            value = _walk(node, {})
        except (FormulaError, ArithmeticError, ValueError, TypeError):
            return False
        if value not in CONSTANTS and not (isinstance(node, ast.UnaryOp) and -value in CONSTANTS):
            return False
    return _runs_ok(tree)
