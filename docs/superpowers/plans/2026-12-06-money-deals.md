# Any Money Deal (Generic Terms and Formula Tool) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Birbal's AI path coaches any money conversation, with no fixed list of kinds: a moneylender's loan, a founder pitching an investor, a dealer's EMI offer, a shopkeeper's udhaar, a partner's profit share, supplier credit, or anything else. Every new number comes from a checked formula tool.

**Architecture:**
- **The deal:** the deal dict gains `kind` (a free description the AI writes, not a fixed list), `other_side` (the role word for the other person, also from the AI), a generic `terms` list and an `unclear` list, beside today's loan fields. Only a loan (`kind` missing or `"loan"`) uses today's typed fields, cost card and rules path.
- **The formula tool:** a new `backend/formula.py` evaluates AI-written expressions safely, with financial functions. A new `calculate` tool checks that every input was heard, then shows a "hisaab" card.
- **Rollout:** non-loan kinds sit behind `MONEY_KINDS=all`.

**Tech Stack:** Python 3.12, FastAPI, LangGraph `create_react_agent`, langchain-core `@tool` with pydantic argument models; React 18 + Tailwind 3.

**Spec:** `docs/ROUND3_PLAN.md` (stages 0 and 1).

## Global Constraints

- `docker compose up` must work with no keys and no `.env`. The rules path stays loan-only and makes no network calls.
- **Numbers.** The AI never states a number it worked out itself. Every new number comes from `calculator.py` or `formula.evaluate` working on numbers that were heard. The formula is shown on screen.
- **Ask when unsure.** A missing or ambiguous term becomes a question for the user to ask the other side, never a guess.
- **Facts, not advice.** Never "accept", "reject" or "don't take this deal". The one existing exception is `too_high`.
- **Names and logs.** No names or personal details go in terms or in logs. Words are logged only with `LOG_TRANSCRIPTS=1`.
- **Environment variables.** Every new one goes into `.env.example`, `docker-compose.yml` (with an empty-safe default) and `render.yaml`.
- **Dependencies.** No new Python or npm dependencies in this plan.
- **Tests.** Run inside the container: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest -q`. All existing tests stay green.
- **Commits.** Under the user's identity only, with no `Co-Authored-By` trailer (user rule).
- **Never call a real provider.** Tests use `ScriptedModel` from `tests/test_agent.py`.

## Assumptions (open questions from the spec, decided here; change before running if wrong)

1. Loans keep today's calculator-built cost card in the AI path. `calculate` is for everything else and for what-ifs.
2. **No fixed list of kinds.** `kind` is a short free description ("equity investment", "dealer EMI", "shop udhaar"), and `other_side` is the role word in the reply language ("investor", "dealer", "dukaandaar"). The screen shows `other_side`, falling back to "saamne wale".
3. **Demos for non-loan deals** (founder and investor, dealer EMI, shopkeeper udhaar; Task 7) go to the AI when a key is set, because the rules only understand loans. Without a key, those demo buttons say "needs an AI key". This is a deliberate exception to "demo lines are answered by the rules", and those demos won't play word for word the same each time.

## Review Focus

1. **A percent heard as "10 percent" but passed as `0.10`.** Expected: accepted as heard, since a percent's fraction counts as heard. Test in Task 2.
2. **An expression that tries code** (`__import__('os')`, `x.y`, a lambda, `9**9**9`). Expected: refused with a plain error, no crash, no hang. Test in Task 1.
3. **`irr` with no change of sign in the cash flows, and division by zero.** Expected: the `calculate` tool returns an error dict and shows no card. Tests in Tasks 1 and 2.
4. **A non-loan kind while `MONEY_KINDS=loan`.** Expected: nothing saved, a note returned, no crash. Test in Task 3.
5. **An AI-written question in `unclear` that contains digits.** Expected: the digits are stripped before it's shown or spoken, because numbers only come from code. Test in Task 3.

---

### Task 1: Safe formula evaluator

**Files:**
- Create: `backend/formula.py`
- Test: `tests/test_formula.py`

**Interfaces:**
- Produces:
  - `class FormulaError(ValueError)`
  - `evaluate(expression: str, inputs: dict[str, float]) -> float`
  - `pretty(expression: str, shown: dict[str, str]) -> str`: replaces each input name with its display string, `*` with `×` and `/` with `÷`.
  - `CONSTANTS: frozenset[float] = frozenset({0, 1, 2, 4, 12, 52, 100, 365})`
  - Limits: `MAX_CHARS = 300`, `MAX_INPUTS = 12`, `MAX_EXPONENT = 1000`

- [ ] **Step 1: Write the failing tests**

```python
import math, pytest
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
```

- [ ] **Step 2: Run them and check they fail**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest tests/test_formula.py -q`
Expected: FAIL with `ImportError` (there's no `backend.formula` yet).

- [ ] **Step 3: Implement `backend/formula.py`**

The approach:
- Parse with `ast.parse(expression, mode="eval")` and walk the tree with an allow-list.
- **Allowed nodes:** `Expression`, `BinOp` (`Add`, `Sub`, `Mult`, `Div`, `Pow`, `Mod`), `UnaryOp` (`USub`, `UAdd`), `Constant` (int or float only), `Name` (must be in `inputs`), and `Call` where `func` is a bare `Name` in the function table. No keywords except `round`'s second argument given by position.
- **Pow:** reject when `abs(exponent) > MAX_EXPONENT`, before computing.
- **Errors:** turn `ZeroDivisionError`, `OverflowError` and non-finite results into `FormulaError`.
- **Functions:**
  - `pmt(rate, count, principal)`: `principal * rate / (1 - (1 + rate) ** -count)`, and `principal / count` when `rate == 0`. A count of 0 or less is an error.
  - `fv(rate, count, pv)`
  - `pv(rate, count, fv)`
  - `npv(rate, *flows)`: the first flow is at t = 0.
  - `irr(*flows)`: bisection on `npv` over [-0.99, 10], 200 iterations. With no change of sign, raise `FormulaError`.
  - `rate(count, instalment, received)`: calls `calculator.periodic_rate(received, instalment, count)`.
  - `annualise(rate, periods_per_year)`: `(1 + rate) ** n - 1`.
  - `min`, `max`, `abs`, `round(x, digits=0)`.

- [ ] **Step 4: Run them and check they pass**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/formula.py tests/test_formula.py
git commit -m "Formula evaluator: safe arithmetic and financial functions for the AI's maths"
```

### Task 2: `calculate` tool with heard-input checks and the hisaab card

**Files:**
- Modify: `backend/agent.py`:
  - `make_tools` (add `calculate`; remove `loan_cost` and `repayment_plan`)
  - `placeholder_forms` (accept a `unit`)
- Modify: `tests/test_agent.py`: tests that call `loan_cost` or `repayment_plan` switch to `calculate`.
- Test: `tests/test_agent.py` (new tests below)

**Interfaces:**
- Consumes: `formula.evaluate`, `formula.pretty`, `formula.CONSTANTS`, `FormulaError` (Task 1).
- Produces:
  - **The tool:** `calculate(name: str, label: str, expression: str, inputs: dict[str, float], unit: Literal["rupees", "percent", "months", "years", "count", "times", "number"]) -> dict`
    - On success: `{"shown": True, "placeholder": "{<name>}"}`.
    - On failure: `{"error": "<plain reason>"}`, with no card.
  - **The card**, added as `cards[f"calc:{name}"]`: `{"type": "calc", "lang": str, "label": str, "figure": str, "formula": str, "spoken": str}`
  - **Results kept:** `session["deal"]["results"]: dict[str, float]` holds every result so far, by name, and is reusable as an input.
  - **Formatting:** `placeholder_forms(key: str, value, lang: str, unit: str | None = None) -> tuple[str, str]`. With `unit`: rupees uses the money form, percent the rate form, months and count the count form, and times gives `"{x} guna"` / `"{x} times"`.
  - **The check:** `heard_inputs(inputs: dict[str, float], heard: str, lang: str, deal: dict) -> list[str]` returns the names of inputs that weren't heard. An input counts as heard if:
    - its value, or its value × 100, is a number in `memory.amounts(heard, lang)`, or
    - it is one of `numbers_of(deal)`, or
    - it is one of `deal["results"]` or a generic term value, or
    - it is in `formula.CONSTANTS`.

    For languages without our lexicon (Tier 2/3), trust the model, as `check_terms` does.

- [ ] **Step 1: Write the failing tests**

```python
def test_calculate_shows_a_hisaab_card(fresh_store, monkeypatch):
    session = {"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}
    call = tool_call("calculate", {"name": "valuation", "label": "Valuation", "unit": "rupees",
                                   "expression": "investment / stake",
                                   "inputs": {"investment": 1000000, "stake": 0.10}})
    end, = run_turns(session, fresh_store, monkeypatch,
                     [("ten lakh for ten percent", [call, AIMessage(content="")])])
    card, = end["cards"]
    assert card["type"] == "calc" and card["figure"] == "₹1,00,00,000"
    assert "÷" in card["formula"] and session["deal"]["results"]["valuation"] == 10000000

def test_calculate_refuses_a_number_nobody_said(fresh_store):
    session = {"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, cards := {}, phrase="ten lakh for ten percent")}
    out = tools["calculate"].invoke({"name": "v", "label": "V", "unit": "rupees",
                                     "expression": "a / b", "inputs": {"a": 1000000, "b": 0.07}})
    assert "error" in out and "b" in out["error"] and cards == {}

def test_calculate_reports_maths_errors_without_a_card(fresh_store):
    session = {"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, cards := {}, phrase="100 and 110")}
    assert "error" in tools["calculate"].invoke({"name": "r", "label": "R", "unit": "percent",
        "expression": "irr(a, b)", "inputs": {"a": 100, "b": 110}})
    assert cards == {}

def test_earlier_results_can_be_inputs(fresh_store):
    session = {"id": "s", "owner": "o", "lang": "en", "memory": {}, "deal": {"results": {"founder_share": 90}}}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, {}, phrase="after a twenty percent round")}
    out = tools["calculate"].invoke({"name": "kept", "label": "You keep", "unit": "percent",
        "expression": "founder_share * (1 - round_cut / 100)",
        "inputs": {"founder_share": 90, "round_cut": 20}})
    assert out["shown"] and session["deal"]["results"]["kept"] == 72

def test_loan_cost_and_repayment_plan_are_gone(fresh_store):
    names = {t.name for t in agent.make_tools({"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}, fresh_store, {}, {})}
    assert names == {"record_terms", "calculate", "deal_book", "remember"}
```

- [ ] **Step 2: Run them and check they fail**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest tests/test_agent.py -q -k "calculate or results or gone"`
Expected: FAIL: there's no `calculate` tool yet.

- [ ] **Step 3: Implement**

In `make_tools`:
- Add `calculate`. Its docstring is the tool description the model reads. It must say:
  - "the only way to get a new number"
  - inputs must be numbers that were heard, saved terms or earlier results
  - write percents as said ("10" with `/ 100` in the expression) or as fractions
  - the list of functions
  - "explain nothing yourself; the card shows the formula"
- On success:
  - `publish({name: value})`, with the unit-aware form via `placeholder_forms`
  - add the value to `allowed`
  - store it in `session["deal"]["results"]`
  - build the card, with the spoken form `"{label}: {spoken value}"`
- Log `log("calculate", unit=unit, inputs=len(inputs), funcs=<sorted function names used>)`, never labels or words.
- Delete `loan_cost` and `repayment_plan`. Update the existing tests that used them so they call `calculate` with an equivalent expression.

- [ ] **Step 4: Run the whole suite**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/agent.py tests/test_agent.py
git commit -m "calculate tool: the AI writes the formula, code checks the inputs and works it out"
```

### Task 3: Generic deal terms in `record_terms`, behind `MONEY_KINDS`

**Files:**
- Modify: `backend/agent.py`:
  - `record_terms` gets new parameters
  - new helpers `check_generic_terms` and `merge_generic`
  - `said_by` values become `user` / `other` / `both`
  - `numbers_of` adds generic term values and results
- Modify: `.env.example`, `docker-compose.yml`, `render.yaml` (`MONEY_KINDS`)
- Modify: `tests/test_agent.py` (existing `said_by: "borrower"` becomes `"user"`, `"lender"` becomes `"other"`)
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: `memory.amounts` (existing), `heard_inputs` (Task 2).
- Produces:
  - `class Term(BaseModel)`: `name: str` (snake_case), `label: str` (reply language, no names of people), `value: float | str`, `unit: Literal["rupees", "percent", "months", "years", "days", "count", "times", "text"]`, `said_by: Literal["user", "other", "both"]`, `quote: str` (the words as heard).
  - `class Unclear(BaseModel)`: `term: str`, `question: str`
  - `record_terms(..., kind: str | None = None, other_side: str | None = None, terms: list[Term] | None = None, unclear: list[Unclear] | None = None)`. The existing loan parameters are unchanged except `said_by: Literal["user", "other", "both"] | None`.
    - `kind`: a free description, at most 40 characters, no names of people. `"loan"` means a money loan with interest, which keeps today's loan behaviour.
    - `other_side`: the other person's role in the reply language, at most 24 characters, no names.
    - Longer values are cut to the limit; digits are removed from both.
  - **Deal keys:** `deal["kind"]: str` (missing means `"loan"`), `deal["other_side"]: str`, `deal["terms"]: list[dict]` (the `Term` fields), `deal["unclear"]: list[dict]`.
  - `check_generic_terms(terms: list[dict], heard: str, lang: str, deal: dict) -> tuple[list[dict], list[str]]`:
    - A numeric `value` must pass the same heard test as `heard_inputs`.
    - A text `value` needs its `quote` inside `heard`.
    - Failures are dropped, with a note.
  - `merge_generic(current: list[dict], new: list[dict]) -> tuple[list[dict], list[str]]`:
    - Matches by `name`.
    - A `said_by="user"` term never replaces an existing term.
    - Returns the merged list and the names that changed.
  - `all_kinds_on() -> bool`: true when `MONEY_KINDS` is `"all"` (default `"loan"`, meaning only loans are saved).
  - **The question card** when `unclear` is non-empty: `whispers`-style `{"type": "question", "lang": ..., "headline": <question with digits removed>, "spoken": <same>}`, added as `cards["terms"]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_generic_terms_are_saved_when_heard(fresh_store, monkeypatch):
    monkeypatch.setenv("MONEY_KINDS", "all")
    session = {"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, {}, phrase="ten lakh for ten percent")}
    out = tools["record_terms"].invoke({"kind": "equity investment", "other_side": "investor", "terms": [
        {"name": "investment", "label": "Investment", "value": 1000000, "unit": "rupees", "said_by": "other", "quote": "ten lakh"},
        {"name": "stake", "label": "Stake", "value": 10, "unit": "percent", "said_by": "other", "quote": "ten percent"},
        {"name": "board_seat", "label": "Board seat", "value": 1, "unit": "count", "said_by": "other", "quote": "one seat"}]})
    assert session["deal"]["kind"] == "equity investment" and session["deal"]["other_side"] == "investor"
    assert [t["name"] for t in session["deal"]["terms"]] == ["investment", "stake"]
    assert out["ignored"]

def test_unclear_shows_a_question_without_digits(fresh_store, monkeypatch):
    monkeypatch.setenv("MONEY_KINDS", "all")
    session = {"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}
    cards = {}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, cards, phrase="ten lakh for ten percent")}
    tools["record_terms"].invoke({"kind": "equity", "unclear": [{"term": "basis", "question": "Ask: is 10 lakh pre-money or post-money?"}]})
    assert cards["terms"]["type"] == "question" and not any(c.isdigit() for c in cards["terms"]["headline"])

def test_users_ask_never_replaces_a_generic_term(fresh_store, monkeypatch):
    monkeypatch.setenv("MONEY_KINDS", "all")
    session = {"id": "s", "owner": "o", "lang": "en", "memory": {}, "deal": {"kind": "equity", "terms": [
        {"name": "stake", "label": "Stake", "value": 10, "unit": "percent", "said_by": "other", "quote": "ten percent"}]}}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, {}, phrase="I want it at eight percent")}
    tools["record_terms"].invoke({"terms": [{"name": "stake", "label": "Stake", "value": 8, "unit": "percent", "said_by": "user", "quote": "eight percent"}]})
    assert session["deal"]["terms"][0]["value"] == 10

def test_other_kinds_wait_for_the_switch(fresh_store, monkeypatch):
    monkeypatch.delenv("MONEY_KINDS", raising=False)
    session = {"id": "s", "owner": "o", "lang": "en", "deal": {}, "memory": {}}
    tools = {t.name: t for t in agent.make_tools(session, fresh_store, {}, {}, phrase="ten lakh for ten percent")}
    out = tools["record_terms"].invoke({"kind": "equity", "terms": [
        {"name": "investment", "label": "Investment", "value": 1000000, "unit": "rupees", "said_by": "other", "quote": "ten lakh"}]})
    assert "note" in out and "terms" not in session["deal"]
```

- [ ] **Step 2: Run them and check they fail**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest tests/test_agent.py -q -k "generic or unclear or ask_never or switch"`
Expected: FAIL: `record_terms` has no `kind` parameter yet.

- [ ] **Step 3: Implement**

- Add the parameters and the helpers.
- Rename `said_by` to `user` / `other` / `both`, with the same logic as today: `user` may fill a term not heard yet but never changes one.
- Update the docstring. It must explain:
  - `kind`
  - `terms` (any named term, with the quote)
  - `unclear`: list what couldn't be told, with the question for the user to ask the other side, and no numbers in the question
- Add `MONEY_KINDS` (default `loan`), with a one-line comment, to `.env.example`, `docker-compose.yml` (`${MONEY_KINDS:-loan}`) and `render.yaml`.
- Add `"MONEY_KINDS"` to `PROVIDER_VARS` in `tests/conftest.py`, so a local `.env` can't leak into tests.

- [ ] **Step 4: Run the whole suite**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/agent.py tests/test_agent.py tests/conftest.py .env.example docker-compose.yml render.yaml
git commit -m "record_terms takes any kind of deal: named terms, unclear terms, behind MONEY_KINDS"
```

### Task 4: Generic prompt and the CLAUDE.md rules

**Files:**
- Modify: `backend/agent.py`: `system_prompt`, `waiting_for`
- Modify: `CLAUDE.md`:
  - the product rule on maths
  - deal kinds and roles
  - the tools list
  - `MONEY_KINDS` in Environment variables
- Modify: `README.md`, section "AI (optional)": the kinds of deal, `calculate`, `MONEY_KINDS`
- Test: `tests/test_agent.py::test_prompt_is_short_and_says_what_is_awaited` (update)

**Interfaces:**
- Produces: `system_prompt(session: dict) -> str`, using the wording from spec section 1.3. "The person you coach" and "the other side" replace "the borrower" and "the lender". `waiting_for` says "Waiting for: the user to confirm the receipt read back." and "Waiting for: the other side to confirm the payment was received."

- [ ] **Step 1: Update the prompt test**

```python
def test_prompt_is_short_and_says_what_is_awaited():
    session = session_with_deal()
    prompt = agent.system_prompt(session)
    assert len(prompt) < 1100 and "Waiting" not in prompt
    assert "money conversation" in prompt and "loan deal" not in prompt
    session["memory"]["flow"] = {"lender_at": None, "user_at": None}
    assert "Waiting for: the user to confirm" in agent.system_prompt(session)
```

- [ ] **Step 2: Run it and check it fails**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest tests/test_agent.py::test_prompt_is_short_and_says_what_is_awaited -q`
Expected: FAIL: the prompt still says "loan deal".

- [ ] **Step 3: Replace the prompt text, and update CLAUDE.md and README**

- The prompt text is the spec's 1.3 block. Keep `{language}`, `waiting_for(session)` and the "Deal so far" line. Drop `results` and `unclear` from the deal JSON, to save tokens.
- **CLAUDE.md product rule**, verbatim:

  > **Numbers come from code only.** An AI model may extract terms and write a formula over numbers that were heard; `formula.py` or `calculator.py` computes every number, and the formula is shown. The AI never states a number it worked out itself.

- **README:** state that non-loan kinds need an AI key and `MONEY_KINDS=all`.

- [ ] **Step 4: Run the whole suite**

Run: the full pytest command. Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/agent.py tests/test_agent.py CLAUDE.md README.md
git commit -m "A generic prompt for any money conversation; rules and README updated"
```

### Task 5: Screen: generic deal sheet, hisaab card and role words

**Files:**
- Modify: `frontend/src/components/Live.jsx`: `DealSheet` and `hasTerms` (lines 77–99)
- Modify: `frontend/src/components/Cards.jsx`: new `CalcCard`, plus a dispatch in `ReplyCard` (or wherever `whisper.type` picks the card)
- Modify: `frontend/src/lib/i18n.js`: new strings in EN and in every Tier 1 language in `STRINGS`
- Modify: `frontend/src/App.jsx`: wherever result cards are routed by `type`, route `"calc"` to `CalcCard`

**Interfaces:**
- Consumes:
  - the `deal` in `result` messages: `deal.kind`, `deal.terms[]` (`{name, label, value, unit, said_by}`), `deal.unclear[]`
  - cards of `type: "calc"` (Task 2)
- Produces:
  - `CalcCard({ card, lang })`: the label as a `.label`, the figure in `poster` with `text-sindoor`, the formula in `font-serif italic`, in a `pinned` card with the −1.2° tilt like `WhisperCard`
  - `DealSheet`: when `deal.kind && deal.kind !== "loan"`, a small heading with `deal.kind`, then one row per term (label, then the value formatted by unit with Indian grouping), and a haldi "?" on terms named in `deal.unclear`; loans unchanged
  - `hasTerms(deal)`: also true when `deal.terms?.length`
  - **Role word:** `deal.other_side` when set; for loans the existing lender string; otherwise i18n key `roleOtherFallback` ("saamne wale" in Hinglish, and the matching value in the other Tier 1 languages)
  - i18n key `needsAiKind`: "Is tarah ki deal ke liye AI key chahiye"

- [ ] **Step 1: Build the frontend and record the baseline**

Run: `docker compose build -q`
Expected: it builds, with no errors.

- [ ] **Step 2: Implement the components and strings**

Follow the tokens and type rules in CLAUDE.md "UI and design": text on haldi is ink, tap targets are 48 px or larger, and reduced motion is respected.

- [ ] **Step 3: Build, then check by eye at 390 px and 1440 px**

1. Run: `docker compose build -q && docker compose up -d`. Expected: it builds and is healthy.
2. Open http://localhost:3000 and type the line "ten lakh for ten percent" in the demo panel's text box. With no key, check that the screen shows the rules' reply and nothing breaks.
3. Take screenshots at 390 px and 1440 px of a stubbed generic deal: set `deal` to an equity example in React devtools, or use a temporary story. Check them against "Quality floor".

- [ ] **Step 4: Commit**

```bash
git add frontend/src
git commit -m "Screen: deal sheet rows for any kind of deal, hisaab card, role words"
```

### Task 6: Eval set for money kinds, and a live scoring script

**Files:**
- Create: `docs/eval/money_kinds.json`
- Create: `scripts/eval_money.py`
- Test: `tests/test_samples.py` (add a schema check for the eval file)

**Interfaces:**
- Consumes: `agent.stream_answer` (existing), `all_kinds_on()` (Task 3).
- Produces:
  - **The eval file:** `{"conversations": [{"id": str, "category": str, "lang": str, "turns": [{"speaker": "user"|"other", "text": str}], "expect": {"terms": {name: value}, "asks": [term], "figures": {name: value}, "silent_turns": [int]}}]}`. At least 24 conversations, at least two per category: `loan` (moneylender, Hinglish and Bengali), `emi` (a dealer's EMI on a bike or phone, with a "zero interest" offer that has a file charge), `equity` (founder and investor, English and Hinglish, with pre- or post-money left unclear in one), `shop_credit` (a shopkeeper's udhaar), `profit_share` (a partner), `supplier_credit` (late fee or early-payment discount), `compare` (two offers), `small_talk` (should stay silent).
  - **The script:** `scripts/eval_money.py`, run by the user with keys. It sets `MONEY_KINDS=all`, plays each conversation through `stream_answer`, and prints one line per conversation plus totals: `figures_right`, `asked_when_unclear`, `silent_on_small_talk`, `digits_dropped`. It refuses to run without an AI key, saying so.

- [ ] **Step 1: Write the failing schema test**

```python
def test_money_eval_file_is_well_formed():
    data = json.loads((ROOT / "docs/eval/money_kinds.json").read_text(encoding="utf-8"))
    cats = [c["category"] for c in data["conversations"]]
    for cat in ["loan", "emi", "equity", "shop_credit", "profit_share", "supplier_credit", "compare", "small_talk"]:
        assert cats.count(cat) >= 2, cat
    for c in data["conversations"]:
        assert c["turns"] and set(c["expect"]) <= {"terms", "asks", "figures", "silent_turns"}
```

- [ ] **Step 2: Run it and check it fails**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" -v "$PWD/docs:/app/docs" app pytest tests/test_samples.py -q -k money`
Expected: FAIL: the file doesn't exist yet.

- [ ] **Step 3: Write the eval file and the script**

Use fictional first names only. Hand-check every expected figure. For example, equity with ₹10 lakh for 10% gives a valuation of 1,00,00,000; profit share with a 30% cut of ₹40,000 profit gives 12,000 a month.

- [ ] **Step 4: Run the test and check it passes**

Run: the same command. Expected: PASS. Then tell the user to run `docker compose run --rm app python scripts/eval_money.py` with their keys. Never run it yourself with real keys.

- [ ] **Step 5: Commit**

```bash
git add docs/eval/money_kinds.json scripts/eval_money.py tests/test_samples.py
git commit -m "Eval set for every kind of money deal, and a live scoring script"
```

### Task 7: Demos for non-loan deals (founder and investor, dealer EMI, shopkeeper udhaar)

**Files:**
- Create: `demo/scripts/7-founder-investor-en.json`, `demo/scripts/8-dealer-emi-hinglish.json`, `demo/scripts/9-shop-udhaar-hinglish.json`
- Modify: `backend/samples.py` (pass `needs_ai` through to `/api/samples`)
- Modify: `backend/main.py`:
  - `parsed()` keeps a boolean `demo_ai`
  - `handle_message`: a demo line with `demo_ai` goes to the AI when `agent.available()` and `all_kinds_on()`; otherwise it gets a `needs_ai` card
  - `feature_config` adds `llm.all_kinds: bool`
- Modify: `frontend/src/components/DemoPanel.jsx`, `frontend/src/App.jsx`: scripts with `needs_ai` are marked "needs an AI key" and can't be played when `config.llm.provider` is empty or `config.llm.all_kinds` is false; playback sends `demo_ai: true` for their lines
- Modify: `README.md` (the demo list: which demos need an AI key)
- Test: `tests/test_samples.py`, `tests/test_agent.py`

**Interfaces:**
- Consumes: `all_kinds_on()` (Task 3), the `calculate` card (Task 2).
- Produces:
  - **The script field:** `"needs_ai": true`, plus `"voices"` as in the existing scripts. Fictional first names only.
  - **The utterance message:** `{"type": "utterance", "text": ..., "demo": true, "demo_ai": true}`.
  - **The `needs_ai` card:** `{"type": "question", "event": "needs_ai", "headline": t("needsAiKind"), "spoken": same}`, built from a whispers template in every Tier 1 language.
- **The three scripts:** 5–8 turns each, ending with a "deal pakki" so the receipt flow is shown.
  - **Founder and investor** (English; founder female, investor male): "ten lakh for ten percent" → Birbal asks pre- or post-money → "post-money" → valuation ₹1 crore → "you keep 90%".
  - **Dealer EMI** (Hinglish; buyer male, dealer female): "zero percent EMI, 12 mahine, 5,000 mahina, 2,000 file charge" on a ₹58,000 phone → the real yearly cost of the file charge.
  - **Shopkeeper udhaar** (Hinglish; buyer female, shopkeeper male): "abhi le jao, mahine ke end mein dena, warna 2% mahina lagega" on ₹6,000 → "late hua toh saal ka 24%".

- [ ] **Step 1: Write the failing tests**

```python
def test_non_loan_demos_need_ai_and_have_voices():
    scripts = {s["id"]: s for s in load_scripts()}
    for sid in ["7-founder-investor-en", "8-dealer-emi-hinglish", "9-shop-udhaar-hinglish"]:
        assert scripts[sid]["needs_ai"] is True and set(scripts[sid]["voices"]) == {"user", "lender"}

def test_ai_demo_line_without_a_key_says_so(no_llm):
    session = main.new_session("o")
    reply = main.handle_message(session, {"type": "utterance", "id": 1, "text": "ten lakh for ten percent",
                                          "demo": True, "demo_ai": True})
    assert reply["whisper"]["event"] == "needs_ai"

def test_plain_demo_lines_still_use_the_rules_with_a_key(with_llm, monkeypatch):
    called = []
    monkeypatch.setattr(main, "ai_turn", lambda *a, **k: called.append(1) or {})
    main.handle_message(main.new_session("o"), {"type": "utterance", "id": 1, "demo": True,
                                                "text": "Bees hazaar le lo, teen rupaye sainkda."})
    assert called == []
```

- [ ] **Step 2: Run them and check they fail**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" -v "$PWD/demo:/app/demo" app pytest -q -k "non_loan_demos or ai_demo_line or plain_demo_lines"`
Expected: the first two FAIL; the third passes already, and guards the existing behaviour.

- [ ] **Step 3: Write the scripts, then make the server, panel and README changes**

Hand-check every figure the scripts should produce, and add those figures to `docs/eval/money_kinds.json` as eval conversations too.

- [ ] **Step 4: Run the whole suite and build**

Run: the full pytest command, then `docker compose build -q`. Expected: all PASS; it builds. Without keys, check by eye that the three demos show "needs an AI key" and the loan demos still play.

- [ ] **Step 5: Commit**

```bash
git add demo/scripts backend frontend/src tests README.md docs/eval/money_kinds.json
git commit -m "Demos for a founder and investor, a dealer's EMI and a shopkeeper's udhaar (with an AI key)"
```
