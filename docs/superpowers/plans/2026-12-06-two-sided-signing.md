# Both Sides Sign (Triple Tap and QR) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every receipt is one locked version that the user confirms with three taps and the other side signs on their own phone by scanning a QR code. Either way it ends in a shareable agreement page and a privacy-safe check page.

**Architecture:**
- **Locking.** The read-back locks the terms as a version, with a `terms_fingerprint` that has no times in it.
- **The user's confirmation.** A triple-tap event carrying that fingerprint is recorded by the backend, not by the AI, and the agent is told after. The receipt is saved as "borrower only".
- **The other side's signature.** The backend issues a 2-minute, single-use sign token, shown as a QR code (an SVG made on the server). The lender's phone opens a small separate page, `/sign/<token>`, and signs. The server records the signature and pushes "signed by both" to the user's open connection.
- **Sharing.** A read-only agreement page and a `/check/<fingerprint>` page share the result.

**Tech Stack:** FastAPI, SQLite (`backend/store.py`), the existing WebSocket loop in `backend/main.py`; React 18 + Vite multi-page (new `sign.html` and `agreement.html` entries); one new pinned Python package, `segno` (pure-Python QR code to SVG).

**Spec:** `docs/ROUND3_PLAN.md` (stage 3).

## Global Constraints

- **Works with no keys.** The triple tap, the QR, the lender's page and the agreement page all work without keys. Only the AI's own answers need a key.
- **A spoken "haan" never finalises a receipt.** Only the triple-tap event does.
- **"Signed by both" needs both** the user's triple tap and the other side's signature, on the same `terms_fingerprint`. Otherwise the status is "borrower only" (`borrower_only`, or `lender_refused`).
- **Signed means locked.** Changes create a new version; old versions are kept. Payments are new entries.
- **Sign tokens** are random (`secrets.token_urlsafe(16)`), single-use, and expire after 120 seconds.
- **The check page** shows no name, phone number, amount or other term: only version, status and date.
- **The lender's phone number** is optional, never logged, never sent to the AI, and deleted with the owner's data. The README says it's stored on our server.
- **Wording on screen:** "a record of what both people agreed". Never "legal contract".
- **The only new dependency** is `segno`. Pin it to an exact version at least two weeks old, in both `requirements.in` and `requirements.txt`.
- **New environment variable:** `PUBLIC_URL` (optional; the base for QR links when the app is behind a proxy). It goes into `.env.example`, `docker-compose.yml` and `render.yaml`.
- **Commits** are under the user's identity only, with no `Co-Authored-By` trailer.
- **Tests:** `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" -v "$PWD/demo:/app/demo" app pytest -q`.

## Review Focus

1. **The terms change between the read-back and the tap** (the tap carries the old fingerprint). Expected: the tap is refused, and the new version is read back with "Naya version: phir teen baar tap kariye". Test in Task 2.
2. **The QR is scanned twice, or after 2 minutes** (a forwarded photo, say). Expected: the second POST and the late GET both answer 410 with a plain message on the lender's page. Test in Task 3.
3. **The lender taps "Nahi".** Expected: the status is `lender_refused` and the user's screen says so, while the receipt stays saved as borrower-only. Test in Task 3.
4. **The user's screen is closed when the lender signs.** Expected: the signature is still saved, and My deals shows "signed by both" on the next visit. Test in Task 3.
5. **A crafted fingerprint on `/check/`** (not hex, or very long). Expected: 404, no error trace, no data. Test in Task 4.

---

### Task 1: Store: version fingerprint, statuses, signatures, sign tokens

**Files:**
- Modify: `backend/store.py`:
  - the schema (lines 21–58)
  - migration in `Store.__init__`
  - new methods
- Test: `tests/test_memory.py`, or a new `tests/test_signing_store.py`

**Interfaces:**
- Produces:
  - `terms_fingerprint(terms: dict, readback: str, lang: str) -> str`: SHA-256 over canonical JSON `{"terms", "readback", "lang"}`, with sorted keys, `ensure_ascii=False` and compact separators.
  - **New `receipts` columns:**
    - `terms_fingerprint TEXT NOT NULL DEFAULT ''`
    - `status TEXT NOT NULL DEFAULT 'legacy'` (`legacy`, `borrower_only`, `signed_both`, `lender_refused`)
    - `kind TEXT NOT NULL DEFAULT 'loan'`
    - `share_token TEXT NOT NULL DEFAULT ''`

    They're added with `ALTER TABLE` when missing, so existing databases keep working.
  - **New tables:**
    - `signatures(id INTEGER PRIMARY KEY, receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE, side TEXT NOT NULL, method TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', answer TEXT NOT NULL DEFAULT 'yes', signed_at TEXT NOT NULL)`
    - `sign_tokens(token TEXT PRIMARY KEY, receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE, fingerprint TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT NOT NULL DEFAULT '')`
  - **New `Store` methods:**
    - `save_user_signed(deal_id: int, terms: dict, readback: str, lang: str, kind: str = "loan") -> dict`: inserts the next version with status `borrower_only`, `terms_fingerprint`, a fresh `share_token` and a `signatures` row (`side="user"`, `method="triple_tap"`). It keeps filling the legacy `fingerprint` and `user_confirmed_at` columns.
    - `signatures(receipt_id: int) -> list[dict]`
    - `issue_sign_token(receipt_id: int, fingerprint: str, ttl_seconds: int = 120, now: datetime | None = None) -> str`
    - `peek_sign_token(token: str, now: datetime | None = None) -> dict | None`: a usable token and its receipt, or None.
    - `use_sign_token(token: str, now: datetime | None = None) -> dict | None`: marks it used and returns it once.
    - `sign_other(receipt_id: int, fingerprint: str, answer: Literal["yes","no"], name: str, phone: str) -> dict`: refuses with `ValueError` if the fingerprint differs or the receipt isn't `borrower_only`. Sets the status to `signed_both` or `lender_refused`.
    - `receipt_by_fingerprint(fp: str) -> dict | None`
    - `receipt_by_share_token(token: str) -> dict | None`
    - `owner_of_receipt(receipt_id: int) -> str | None`
  - `_receipt(row)` adds `terms_fingerprint`, `status`, `kind`, `share_token` and `signatures`.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import datetime, timedelta, timezone
import pytest
from backend import store as store_mod

TERMS = {"principal": 20000, "rate_value": 2, "rate_basis": "per_hundred", "rate_period": "month", "duration_months": 10}

def test_user_signed_receipt_then_other_side_signs(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "Toh tay hua...", "hi-Latn")
    assert r["status"] == "borrower_only" and r["terms_fingerprint"] == store_mod.terms_fingerprint(TERMS, "Toh tay hua...", "hi-Latn")
    signed = fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "Ramesh", "")
    assert signed["status"] == "signed_both" and [s["side"] for s in signed["signatures"]] == ["user", "other"]

def test_wrong_fingerprint_or_second_signature_is_refused(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn")
    with pytest.raises(ValueError): fresh_store.sign_other(r["id"], "0" * 64, "yes", "R", "")
    fresh_store.sign_other(r["id"], r["terms_fingerprint"], "no", "R", "")
    with pytest.raises(ValueError): fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "R", "")

def test_sign_token_is_single_use_and_expires(fresh_store):
    deal = fresh_store.create_deal("o1", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, "x", "hi-Latn")
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"], now=now)
    assert fresh_store.peek_sign_token(tok, now=now + timedelta(seconds=119))
    assert fresh_store.peek_sign_token(tok, now=now + timedelta(seconds=121)) is None
    assert fresh_store.use_sign_token(tok, now=now) and fresh_store.use_sign_token(tok, now=now) is None

def test_old_databases_get_the_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    import sqlite3
    conn = sqlite3.connect(path)
    conn.executescript(OLD_SCHEMA)  # a frozen copy of today's store.SCHEMA, pasted into the test
    conn.close()
    s = store_mod.Store(path)
    deal = s.create_deal("o", "", "en")
    assert s.save_user_signed(deal, TERMS, "x", "en")["status"] == "borrower_only"
```

`OLD_SCHEMA` is today's `store.SCHEMA` (lines 20–58), copied into the test as a literal, so the test keeps proving the migration after the schema changes.

- [ ] **Step 2: Run them and check they fail**

Run: the pytest command with `-k "signed or fingerprint or token or old_databases"`. Expected: FAIL.

- [ ] **Step 3: Implement the schema, the migration and the methods above**

- [ ] **Step 4: Run the whole suite**

Expected: all PASS. The seed deals stay `legacy`.

- [ ] **Step 5: Commit**

```bash
git add backend/store.py tests/
git commit -m "Store: version fingerprints, receipt status, signatures and single-use sign tokens"
```

### Task 2: Triple tap confirms; spoken "haan" no longer does; the agent is told

**Files:**
- Modify: `backend/memory.py`:
  - `_start_receipt` (lines 339–371)
  - `_confirming` (374–391)
  - `_stamp` (394–414)
  - `handle` (270–337)
  - `tap_lender` removed
- Modify: `backend/main.py`:
  - `handle_message` `confirm` branch (lines 414–420)
  - `parsed()` keeps `fingerprint` (64 hex characters) and `method`
  - a new `note_event(session, text)`
- Modify: `backend/agent.py`:
  - `waiting_for`
  - the `deal_book` docstring and the `"yes"` action: a yes now returns the tap instruction
- Modify: `backend/whispers.py`: new memory templates in every Tier 1 language:
  - `tap_needed`: "Sahi hai toh teen baar tap kariye."
  - `stale_version`: "Naya version: phir teen baar tap kariye."
  - `user_signed`: "Aapne pakka kiya. Ab lender apne phone se QR scan karein."
- Modify: the demo scripts `demo/scripts/1-moneylender-hinglish.json`, `5-spoken-receipt-bangla.json` and `6-tailoring-business-hinglish.json`. The borrower's final "haan" line becomes `{"speaker": "user", "action": "triple_tap"}`.
- Modify: `frontend/src/App.jsx` (demo playback: a turn with `action: "triple_tap"` sends `confirm`, with the fingerprint from the last `receipt_readback` card)
- Modify: `frontend/src/components/Cards.jsx`:
  - `ReceiptCard`: the `Stamp` tap button becomes a `TripleTap` button
  - `tapLabel` for the lender removed
- Create: `frontend/src/components/TripleTap.jsx`
- Test: `tests/test_memory.py`, `tests/test_agent.py`, `tests/test_samples.py`, `tests/test_live_session.py`

**Interfaces:**
- Consumes: `store.save_user_signed`, `terms_fingerprint` (Task 1).
- Produces:
  - **The read-back.** `session["memory"]["flow"]` gains `fingerprint: str` and `kind: str`. The `receipt_readback` card's `receipt` dict gains `fingerprint`, `version` (the next version number) and `tap: true`.
  - **The handler:** `handle(intent, text, session, store, ..., fingerprint: str | None = None)`.
    - `tap_user` with a matching fingerprint calls `store.save_user_signed` and returns a `receipt_user_signed` card that includes the saved receipt view.
    - A mismatched fingerprint returns a `receipt_stale` card and a fresh read-back.
    - With no flow, it returns None.
  - **Words that confirm.** In `_confirming` and in `receipt_answer` with `yes=True`, they return a `receipt_tap_needed` card and never save.
  - **Telling the agent:** `note_event(session: dict, text: str) -> None` appends `("user", f"[event] {text}")` to `session["history"]`, trimmed like other history. After a successful tap, `handle_message` calls `note_event(session, f"The user confirmed version {v} with three taps.")`.
  - `waiting_for` → "Waiting for: the user to tap three times to confirm the receipt read back.\n"
  - **The frontend button:** `TripleTap({ label, onConfirm })`.
    - One 56 px button with three dots that fill in.
    - Three taps within 1,500 ms call `onConfirm()`. The count resets after 1,500 ms of no tap.
    - Enter or Space count as taps.
    - It has an `aria-label`.
  - **The confirm message:** `{"type": "confirm", "who": "user", "method": "triple_tap", "fingerprint": "<64 hex>"}`.

- [ ] **Step 1: Write the failing tests** (`TERMS` as in Task 1)

```python
def test_spoken_haan_asks_for_the_triple_tap(fresh_store):
    session = {"id": "s", "owner": "o", "lang": "hi-Latn", "memory": {}, "deal": dict(TERMS)}
    memory.handle("make_receipt", "", session, fresh_store)
    card = memory.handle("receipt_confirming", "haan theek hai", session, fresh_store)
    assert card["event"] == "receipt_tap_needed" and fresh_store.latest_deal("o") is None

def test_triple_tap_with_the_shown_fingerprint_saves_borrower_only(fresh_store):
    session = {"id": "s", "owner": "o", "lang": "hi-Latn", "memory": {}, "deal": dict(TERMS)}
    shown = memory.handle("make_receipt", "", session, fresh_store)["receipt"]["fingerprint"]
    card = memory.handle("tap_user", "", session, fresh_store, fingerprint=shown)
    assert card["event"] == "receipt_user_signed" and card["receipt"]["status"] == "borrower_only"

def test_tap_on_an_old_version_is_refused(fresh_store):
    session = {"id": "s", "owner": "o", "lang": "hi-Latn", "memory": {}, "deal": dict(TERMS)}
    old = memory.handle("make_receipt", "", session, fresh_store)["receipt"]["fingerprint"]
    memory.handle("receipt_confirming", "nahi, pachchees hazaar", session, fresh_store)
    card = memory.handle("tap_user", "", session, fresh_store, fingerprint=old)
    assert card["event"] == "receipt_stale" and fresh_store.latest_deal("o") is None

def test_the_agent_hears_about_the_tap(fresh_store):
    session = main.new_session("o")
    session["deal"] = dict(TERMS)
    fp = main.handle_message(session, {"type": "receipt"})["whisper"]["receipt"]["fingerprint"]
    main.handle_message(session, {"type": "confirm", "who": "user", "method": "triple_tap", "fingerprint": fp})
    assert session["history"][-1][1].startswith("[event] The user confirmed version 1")
```

Update `test_receipt_and_payment_through_the_ai` in `tests/test_agent.py`: the "haan theek hai" turn now expects `receipt_tap_needed`. Add a tap through `memory.handle("tap_user", ..., fingerprint=...)` before the payment turns. In `tests/test_samples.py`, check that every script ending in a receipt has a `triple_tap` turn and no spoken final "haan".

- [ ] **Step 2: Run them and check they fail**

Run: the pytest command. Expected: the new tests FAIL.

- [ ] **Step 3: Implement the backend, the templates, the scripts and the frontend button**

- [ ] **Step 4: Run the whole suite and build**

Run: `<pytest command> && docker compose build -q`
Expected: all PASS; it builds.

- [ ] **Step 5: Check by hand with no keys**

1. `docker compose up -d`
2. Play "Moneylender loan" in the demo panel.
3. Check that the receipt card shows the triple-tap button and the demo taps it, and that the card turns into "Aapne pakka kiya…".

- [ ] **Step 6: Commit**

```bash
git add backend frontend/src demo/scripts tests
git commit -m "The borrower confirms a receipt with three taps; a spoken haan no longer finalises it"
```

### Task 3: QR sign token, the lender's page, the signature API and the live update

**Files:**
- Modify: `requirements.in`, `requirements.txt` (`segno==<pinned>`)
- Create: `backend/signing.py`:
  - QR SVG
  - public base URL
  - the owner notification registry
- Modify: `backend/main.py`:
  - routes `GET /sign/{token}` (serves `frontend/dist/sign.html`), `GET /api/sign/{token}`, `POST /api/sign/{token}`
  - a new control message `{"type": "sign_qr"}` makes a fresh token for the last `borrower_only` receipt
  - `live_socket` registers its outbox with `signing.register(owner, queue)`
  - the `receipt_user_signed` card from Task 2 gets `sign_qr_svg` and `sign_url`
- Modify: `frontend/vite.config.js` (`build.rollupOptions.input` = `index.html`, `sign.html`)
- Create: `frontend/sign.html`, `frontend/src/sign.jsx`
- Modify: `frontend/src/components/Cards.jsx` (show the QR SVG, a "Naya QR" button, and the waiting / signed by both / refused states)
- Modify: `frontend/src/lib/i18n.js` (lender page strings in Tier 1 languages)
- Modify: `.env.example`, `docker-compose.yml`, `render.yaml` (`PUBLIC_URL`)
- Test: `tests/test_api.py`, or a new `tests/test_signing_api.py`

**Interfaces:**
- Consumes: Task 1's store methods; Task 2's `receipt_user_signed` card.
- Produces:
  - `signing.qr_svg(url: str) -> str`: an inline SVG string from `segno`.
  - `signing.public_base(headers: Mapping[str, str], fallback: str) -> str`: uses `PUBLIC_URL` if set, otherwise the request's scheme and host. It honours `x-forwarded-proto` only when `TRUSTED_PROXY_HOPS` is set.
  - `signing.register(owner: str, queue: asyncio.Queue) -> Callable[[], None]`: returns the unregister function.
  - `signing.notify(owner: str, message: dict) -> int`: the number of connections notified.
  - `GET /api/sign/{token}?lang=xx` → 200 `{"version", "fingerprint", "kind", "readback", "lang", "expires_in"}`, or 410 `{"error": "expired or used"}`. It doesn't use up the token.
  - `POST /api/sign/{token}`:
    - Body: `{"fingerprint": str, "answer": "yes"|"no", "name": str (1–40 chars), "phone": str ("" or 10–13 digits, optional leading +)}`.
    - It uses up the token, calls `store.sign_other` and notifies the owner with `{"type": "result", "confidence": "memory", "whisper": <receipt_signed_both | receipt_lender_refused card>}`.
    - Responses: 200 `{"status"}`, 410 (expired or used), 409 (fingerprint mismatch), 400 (bad name or phone).
    - Rate limiting: `stt_wispr.RateLimiter(limit=10, window=60)` per client key, with the same-origin check skipped (the lender's phone is a different browser but the same origin, so keep `_same_origin`).
  - **The lender's page** (`sign.jsx`):
    - a language picker
    - the terms (`readback`)
    - "Suniye", which reads them with `speechSynthesis`
    - a first-name field, an optional phone field
    - the buttons "Haan, sahi hai" and "Nahi"
    - the result states, including "expired: ask for a new QR"
    - the poster tokens and fonts, no login

- [ ] **Step 1: Write the failing tests**

```python
def signed_receipt(store):
    deal = store.create_deal("owner-x", "", "hi-Latn")
    return store.save_user_signed(deal, TERMS, "Toh tay hua...", "hi-Latn")

def test_lender_signs_once_through_the_link(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.get(f"/api/sign/{tok}").json()["version"] == 1
    body = {"fingerprint": r["terms_fingerprint"], "answer": "yes", "name": "Ramesh", "phone": ""}
    assert c.post(f"/api/sign/{tok}", json=body).json()["status"] == "signed_both"
    assert c.post(f"/api/sign/{tok}", json=body).status_code == 410

def test_refusal_and_bad_input(fresh_store):
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert c.post(f"/api/sign/{tok}", json={"fingerprint": r["terms_fingerprint"], "answer": "yes", "name": "", "phone": ""}).status_code == 400
    assert c.post(f"/api/sign/{tok}", json={"fingerprint": "0" * 64, "answer": "yes", "name": "R", "phone": ""}).status_code == 409
    tok2 = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert c.post(f"/api/sign/{tok2}", json={"fingerprint": r["terms_fingerprint"], "answer": "no", "name": "R", "phone": ""}).json()["status"] == "lender_refused"

def test_signature_saved_even_with_the_users_screen_closed(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    TestClient(app).post(f"/api/sign/{tok}", json={"fingerprint": r["terms_fingerprint"], "answer": "yes", "name": "R", "phone": ""})
    assert fresh_store.latest_receipt(r["deal_id"])["status"] == "signed_both"

def test_open_screen_hears_the_signature(fresh_store):
    import asyncio
    q = asyncio.Queue()
    off = signing.register("owner-x", q)
    assert signing.notify("owner-x", {"type": "result"}) == 1
    off()
    assert signing.notify("owner-x", {"type": "result"}) == 0

def test_phone_number_never_logged(fresh_store, caplog):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    TestClient(app).post(f"/api/sign/{tok}", json={"fingerprint": r["terms_fingerprint"], "answer": "yes", "name": "R", "phone": "+919876543210"})
    assert "9876543210" not in caplog.text
```


- [ ] **Step 2: Run them and check they fail**

Expected: FAIL (there are no routes yet).

- [ ] **Step 3: Implement**

- Pin `segno`: check PyPI for the latest release at least two weeks old, and add it to `requirements.in` and `requirements.txt`.
- Add the routes, `signing.py`, the outbox registration in `live_socket` (send what arrives on the queue alongside normal replies), the Vite second entry, the lender's page, the card states and `PUBLIC_URL`.

- [ ] **Step 4: Run the whole suite and build**

Run: `<pytest command> && docker compose build -q`
Expected: all PASS; it builds, and `frontend/dist/sign.html` exists in the image.

- [ ] **Step 5: Check by hand with no keys**

1. Run `docker compose up -d`.
2. Make a receipt and triple-tap it.
3. Open the `sign_url` from the card in a second browser profile and sign.
4. Check that the first window changes to "signed by both" by itself.
5. Check that reopening the same URL says it has expired or been used.

- [ ] **Step 6: Commit**

```bash
git add requirements.in requirements.txt backend frontend tests .env.example docker-compose.yml render.yaml
git commit -m "The other side signs on their own phone: QR link, signing page, live update"
```

### Task 4: Agreement page, check page and WhatsApp links

**Files:**
- Modify: `backend/main.py`:
  - `GET /api/agreement/{share_token}`
  - `GET /agreement/{share_token}` (serves `frontend/dist/agreement.html`)
  - `GET /check/{fingerprint}`: a small HTML page rendered on the server, with values escaped
- Modify: `backend/memory.py`, `receipt_view`: add `agreement_url`, `check_url`, `whatsapp_other_url` and `whatsapp_trusted_url`. The text comes from `whispers`, in the deal's language.
- Modify: `frontend/vite.config.js` (a third entry, `agreement.html`)
- Create: `frontend/agreement.html`, `frontend/src/agreement.jsx`
- Modify: `frontend/src/components/Cards.jsx`, `ReceiptCard`: the buttons "Send to lender", "Send to someone you trust", "Open agreement"
- Modify: `README.md` (privacy: the lender's number on our server; the wording "a record of what both people agreed"), `CLAUDE.md` (the receipt section becomes this flow)
- Test: `tests/test_signing_api.py`

**Interfaces:**
- Consumes: `store.receipt_by_share_token`, `store.receipt_by_fingerprint` (Task 1).
- Produces:
  - `GET /api/agreement/{share_token}`:
    - 200 `{"version", "status", "kind", "lang", "readback", "terms", "figures", "signatures": [{"side", "name", "method", "signed_at", "answer"}], "check_url", "created_at"}`, or 404.
    - `figures` come from `calculator.deal_cost(terms)` for loans, and from saved results for other kinds.
    - `phone` is never included.
  - `GET /check/{fingerprint}`: 200 HTML containing only the version, a status line ("Dono ne sign kiya" / "Sirf borrower ne" / "Lender ne mana kiya") and "Badla nahi gaya: <date>". A fingerprint that isn't `^[0-9a-f]{64}$` or isn't found gives 404.
  - **The agreement page:**
    - made to print: `@media print` hides buttons, A4 margins
    - both languages when the lender's page used a different one
    - the footer line "a record of what both people agreed"

- [ ] **Step 1: Write the failing tests**

```python
def test_agreement_matches_the_calculator_and_hides_the_phone(fresh_store):
    r = signed_receipt(fresh_store)
    fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "Ramesh", "+919876543210")
    share = fresh_store.latest_receipt(r["deal_id"])["share_token"]
    data = TestClient(app).get(f"/api/agreement/{share}").json()
    from backend import calculator
    assert data["figures"]["interest"] == calculator.deal_cost(TERMS)["interest"]
    assert "9876543210" not in json.dumps(data) and data["status"] == "signed_both"

def test_check_page_shows_nothing_private(fresh_store):
    r = signed_receipt(fresh_store)
    fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "Ramesh", "")
    page = TestClient(app).get(f"/check/{r['terms_fingerprint']}").text
    assert "Ramesh" not in page and "20,000" not in page and "20000" not in page and "1" in page

@pytest.mark.parametrize("bad", ["abc", "<script>", "0" * 500])
def test_check_page_refuses_bad_fingerprints(bad):
    assert TestClient(app).get(f"/check/{bad}").status_code == 404
```

- [ ] **Step 2: Run them and check they fail**

Expected: FAIL.

- [ ] **Step 3: Implement the routes, the links, the agreement page, and the README and CLAUDE.md updates**

- [ ] **Step 4: Run the whole suite and build, then check by hand**

1. Run `<pytest command> && docker compose build -q && docker compose up -d`. Expected: all PASS; it builds.
2. Sign a receipt end to end.
3. Open the agreement page and print it to PDF in Chrome. Check that the Hindi and Bengali letters are joined correctly.
4. Open the check URL and check that it shows nothing private.
5. Take screenshots at 390 px and 1440 px.

- [ ] **Step 5: Commit**

```bash
git add backend frontend tests README.md CLAUDE.md
git commit -m "Agreement page, privacy-safe check page and WhatsApp links for both sides"
```

## Later (not in this plan)

- Return QR for an offline borrower's phone.
- A device signature with the browser's built-in cryptography.
- A verifier slot (WhatsApp code or Aadhaar eSign) for the lender's number.
- A trial of the earbud triple press through Media Session `previoustrack`.
