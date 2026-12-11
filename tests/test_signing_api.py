"""The other side signs on their own phone: the QR token, the signing API, the lender's
page and the live update on the borrower's screen. Then the agreement page, the public
check page and the WhatsApp links."""

import asyncio
import json
import logging
import re
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend import main, obs, signing
from backend import store as store_mod
from backend.adapters import stt_wispr
from backend.main import app

TERMS = {"principal": 20000, "rate_value": 2, "rate_basis": "per_hundred", "rate_period": "month",
         "duration_months": 10}
PHONE = "+919876543210"


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    """Each test gets its own rate limiters (made as main makes them), and no PUBLIC_URL."""
    for name, limiter in main.make_public_limiters().items():
        monkeypatch.setattr(main, name, limiter)
    monkeypatch.delenv("PUBLIC_URL", raising=False)


@pytest.fixture
def events(monkeypatch):
    lines = []
    monkeypatch.setattr(obs._logger, "info", lambda msg: lines.append(msg))
    return lines


def signed_receipt(store, owner="owner-x", terms=TERMS):
    deal = store.create_deal(owner, "", "hi-Latn")
    return store.save_user_signed(deal, terms, "Toh tay hua...", "hi-Latn", salt=store_mod.new_fp_salt())


def body(r, answer="yes", name="Ramesh", phone=""):
    return {"fingerprint": r["terms_fingerprint"], "answer": answer, "name": name, "phone": phone}


# --- the brief's tests ------------------------------------------------------------------------------


def test_lender_signs_once_through_the_link(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.get(f"/api/sign/{tok}").json()["version"] == 1
    assert c.post(f"/api/sign/{tok}", json=body(r)).json()["status"] == "signed_both"
    assert c.post(f"/api/sign/{tok}", json=body(r)).status_code == 410


def test_refusal_and_bad_input(fresh_store):
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert c.post(f"/api/sign/{tok}", json=body(r, name="")).status_code == 400
    assert c.post(f"/api/sign/{tok}", json={**body(r, name="R"), "fingerprint": "0" * 64}).status_code == 409
    tok2 = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert c.post(f"/api/sign/{tok2}", json=body(r, answer="no", name="R")).json()["status"] == "lender_refused"


def test_signature_saved_even_with_the_users_screen_closed(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    TestClient(app).post(f"/api/sign/{tok}", json=body(r, name="R"))
    assert fresh_store.latest_receipt(r["deal_id"])["status"] == "signed_both"


def test_open_screen_hears_the_signature():
    q = asyncio.Queue()
    off = signing.register("owner-x", q)
    assert signing.notify("owner-x", {"type": "result"}) == 1
    off()
    assert signing.notify("owner-x", {"type": "result"}) == 0


def test_phone_number_never_logged(fresh_store, events, caplog):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    res = TestClient(app).post(f"/api/sign/{tok}", json=body(r, name="R", phone=PHONE))
    assert res.status_code == 200
    logged = "\n".join(events) + caplog.text
    assert "9876543210" not in logged and tok not in logged
    assert any(line.startswith("sign.answer") for line in events)


# --- review focus: scanned twice, late, refused, screen closed ---------------------------------------


def test_late_get_and_late_post_are_gone(fresh_store):
    r = signed_receipt(fresh_store)
    old = datetime.now(timezone.utc) - timedelta(seconds=121)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"], now=old)
    c = TestClient(app)
    late_get = c.get(f"/api/sign/{tok}")
    assert late_get.status_code == 410 and late_get.json() == {"error": "expired or used"}
    assert c.post(f"/api/sign/{tok}", json=body(r)).status_code == 410
    assert fresh_store.latest_receipt(r["deal_id"])["status"] == "borrower_only"


def test_scanned_twice_get_after_use_is_gone(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.get(f"/api/sign/{tok}").status_code == 200
    assert c.get(f"/api/sign/{tok}").status_code == 200  # looking doesn't use it up
    assert c.post(f"/api/sign/{tok}", json=body(r)).status_code == 200
    assert c.get(f"/api/sign/{tok}").status_code == 410


def test_refusal_keeps_the_borrower_only_receipt(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert TestClient(app).post(f"/api/sign/{tok}", json=body(r, answer="no")).json() == {"status": "lender_refused"}
    saved = fresh_store.latest_receipt(r["deal_id"])
    assert saved["id"] == r["id"] and saved["status"] == "lender_refused"
    assert [(s["side"], s["answer"]) for s in saved["signatures"]] == [("user", "yes"), ("other", "no")]


def test_my_deals_shows_signed_by_both_on_the_next_visit():
    client = TestClient(app)
    client.get("/")  # the owner cookie
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
    tok = card["sign_url"].rsplit("/", 1)[1]
    phone = TestClient(app)
    fp = phone.get(f"/api/sign/{tok}").json()["fingerprint"]
    assert phone.post(f"/api/sign/{tok}", json={"fingerprint": fp, "answer": "yes", "name": "Zubeida",
                                                 "phone": PHONE}).status_code == 200
    deals = client.get("/api/deals").json()["deals"]
    signed = next(d for d in deals if d["id"] == card["receipt"]["deal_id"])
    assert signed["receipt"]["status"] == "signed_both"
    text = json.dumps(deals, ensure_ascii=False)
    assert "Zubeida" not in text and "9876543210" not in text  # the other side's details stay off the list


def test_reset_demo_data_deletes_the_lenders_number(fresh_store):
    client = TestClient(app)
    client.get("/")
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
    tok = card["sign_url"].rsplit("/", 1)[1]
    TestClient(app).post(f"/api/sign/{tok}", json={"fingerprint": card["receipt"]["fingerprint"], "answer": "yes",
                                                    "name": "Zubeida", "phone": PHONE})
    assert fresh_store.conn.execute("SELECT COUNT(*) FROM signatures WHERE phone = ?", (PHONE,)).fetchone()[0] == 1
    assert client.post("/api/demo/reset").json() == {"ok": True}
    assert fresh_store.conn.execute("SELECT COUNT(*) FROM signatures WHERE phone = ?", (PHONE,)).fetchone()[0] == 0


# --- carried findings: allowlist, superseded version, cross-checks, validation -----------------------


def test_get_returns_only_the_allowed_fields(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    res = TestClient(app).get(f"/api/sign/{tok}")
    data = res.json()
    assert set(data) == {"version", "fingerprint", "kind", "readback", "lang", "expires_in"}
    assert data["fingerprint"] == r["terms_fingerprint"] and data["kind"] == "loan"
    assert data["readback"] == "Toh tay hua..." and data["lang"] == "hi-Latn"
    assert 100 < data["expires_in"] <= 120
    for secret in (r["share_token"], r["fp_salt"], tok):
        assert secret not in res.text
    assert res.headers["cache-control"] == "no-store"


def test_get_reads_the_terms_in_the_picked_language(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    en = c.get(f"/api/sign/{tok}?lang=en").json()
    assert en["lang"] == "en" and en["readback"].startswith("So it's agreed")
    bn = c.get(f"/api/sign/{tok}?lang=bn").json()
    assert bn["lang"] == "bn" and bn["readback"] not in (en["readback"], "Toh tay hua...")
    assert en["fingerprint"] == bn["fingerprint"] == r["terms_fingerprint"]  # one version, any language
    odd = c.get(f"/api/sign/{tok}?lang=<script>").json()
    assert odd["lang"] == "hi-Latn" and odd["readback"] == "Toh tay hua..."


def test_a_superseded_version_cannot_be_signed(fresh_store):
    r1 = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r1["id"], r1["terms_fingerprint"])
    fresh_store.save_user_signed(r1["deal_id"], {**TERMS, "rate_value": 3}, "Naya...", "hi-Latn",
                                 salt=store_mod.new_fp_salt())
    c = TestClient(app)
    assert c.get(f"/api/sign/{tok}").status_code == 409
    res = c.post(f"/api/sign/{tok}", json=body(r1))
    assert res.status_code == 409 and res.json()["error"] == "superseded"
    assert fresh_store.receipts(r1["deal_id"])[0]["status"] == "borrower_only"


def test_token_and_fingerprint_must_be_for_the_same_receipt(fresh_store):
    a = signed_receipt(fresh_store)
    b = signed_receipt(fresh_store, terms={**TERMS, "principal": 5000})
    tok = fresh_store.issue_sign_token(a["id"], a["terms_fingerprint"])
    c = TestClient(app)
    assert c.post(f"/api/sign/{tok}", json=body(b)).status_code == 409  # b's fingerprint, a's token
    bad = fresh_store.issue_sign_token(a["id"], b["terms_fingerprint"])  # a token bound to the wrong version
    assert c.post(f"/api/sign/{bad}", json=body(b)).status_code == 409
    assert c.post(f"/api/sign/{bad}", json=body(a)).status_code == 409
    assert fresh_store.latest_receipt(a["deal_id"])["status"] == "borrower_only"
    assert fresh_store.latest_receipt(b["deal_id"])["status"] == "borrower_only"


def test_an_answered_receipt_is_not_signed_again_with_another_token(fresh_store):
    r = signed_receipt(fresh_store)
    first = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.post(f"/api/sign/{first}", json=body(r, answer="no")).status_code == 200
    # A newer token (issuing one revokes the older ones) still can't answer it again.
    second = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert c.get(f"/api/sign/{second}").status_code == 409
    assert c.post(f"/api/sign/{second}", json=body(r)).status_code == 409
    assert fresh_store.latest_receipt(r["deal_id"])["status"] == "lender_refused"


@pytest.mark.parametrize("phone", ["", "9876543210", PHONE, "+9198765432101", "0987654321"])
def test_good_phones(fresh_store, phone):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert TestClient(app).post(f"/api/sign/{tok}", json=body(r, phone=phone)).status_code == 200
    assert fresh_store.latest_receipt(r["deal_id"])["signatures"][1]["phone"] == phone


@pytest.mark.parametrize("phone", ["12345", "98765 43210", "+91-9876543210", "98765432101234", "++919876543210",
                                   "९८७६५४३२१०", "abcdefghij", " 9876543210", "9876543210\n", 9876543210, None])
def test_bad_phones_are_refused_without_echoing_them(fresh_store, phone):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    res = c.post(f"/api/sign/{tok}", json=body(r, phone=phone))
    assert res.status_code == 400 and res.json() == {"error": "bad phone"}
    assert c.get(f"/api/sign/{tok}").status_code == 200  # the token is not used up by a bad form


@pytest.mark.parametrize("name", ["", "   ", "\x00\x07", "x" * 41, None, 7])
def test_bad_names_are_refused(fresh_store, name):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    res = TestClient(app).post(f"/api/sign/{tok}", json=body(r, name=name))
    assert res.status_code == 400 and res.json() == {"error": "bad name"}


def test_name_loses_control_characters_and_keeps_indian_letters(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    name = "  रमे‍श\x00\n‮<b>  "
    assert TestClient(app).post(f"/api/sign/{tok}", json=body(r, name=name)).status_code == 200
    assert fresh_store.latest_receipt(r["deal_id"])["signatures"][1]["name"] == "रमे‍श<b>"


def test_name_of_forty_characters_is_fine(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    assert TestClient(app).post(f"/api/sign/{tok}", json=body(r, name="R" * 40)).status_code == 200


@pytest.mark.parametrize("payload", [None, [], "yes", {"answer": "maybe"}, {"fingerprint": "zz"}])
def test_malformed_bodies_are_refused(fresh_store, payload):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    sent = {**body(r), **payload} if isinstance(payload, dict) else payload
    res = TestClient(app).post(f"/api/sign/{tok}", json=sent)
    assert res.status_code == 400
    assert fresh_store.latest_receipt(r["deal_id"])["status"] == "borrower_only"


def test_not_json_is_refused(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    res = TestClient(app).post(f"/api/sign/{tok}", content=b"{nope", headers={"content-type": "application/json"})
    assert res.status_code == 400


def test_unknown_or_odd_tokens_are_gone():
    c = TestClient(app)
    for tok in ("nope", "x" * 200, "%00"):
        assert c.get(f"/api/sign/{tok}").status_code == 410
        assert c.post(f"/api/sign/{tok}", json={"fingerprint": "0" * 64, "answer": "yes", "name": "R",
                                                 "phone": ""}).status_code == 410


def test_another_site_cannot_post_a_signature(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.post(f"/api/sign/{tok}", json=body(r), headers={"origin": "https://evil.example"}).status_code == 403
    assert c.post(f"/api/sign/{tok}", json=body(r), headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert c.post(f"/api/sign/{tok}", json=body(r), headers={"origin": "http://testserver"}).status_code == 200


def test_signing_is_rate_limited(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    codes = [c.post(f"/api/sign/{tok}", json=body(r, name="")).status_code for _ in range(11)]
    assert codes == [400] * 10 + [429]


# --- the owner's screen hears it ---------------------------------------------------------------------


def test_owner_is_told_without_the_name_or_phone(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    q = asyncio.Queue()
    off = signing.register("owner-x", q)
    other = asyncio.Queue()
    off_other = signing.register("someone-else", other)
    try:
        TestClient(app).post(f"/api/sign/{tok}", json=body(r, name="Ramesh", phone=PHONE))
    finally:
        off()
        off_other()
    msg = q.get_nowait()
    assert msg["type"] == "result" and msg["confidence"] == "memory"
    assert msg["whisper"]["event"] == "receipt_signed_both"
    assert msg["whisper"]["receipt"]["status"] == "signed_both"
    text = json.dumps(msg, ensure_ascii=False)
    for private in ("Ramesh", "9876543210", r["fp_salt"], tok):
        assert private not in text
    # The share token reaches the owner only inside their own agreement link.
    assert text.count(r["share_token"]) == text.count(f"/agreement/{r['share_token']}") > 0
    assert other.empty()


def test_owner_is_told_of_a_refusal(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    q = asyncio.Queue()
    off = signing.register("owner-x", q)
    try:
        TestClient(app).post(f"/api/sign/{tok}", json=body(r, answer="no"))
    finally:
        off()
    w = q.get_nowait()["whisper"]
    assert w["event"] == "receipt_lender_refused" and w["receipt"]["status"] == "lender_refused"
    assert "naya version" in w["headline"] and "naya version" in w["speak"]  # the next step (ruling S6)


def test_notify_from_another_thread_reaches_the_queue():
    async def scenario():
        q = asyncio.Queue()
        off = signing.register("owner-t", q)
        count = await asyncio.to_thread(signing.notify, "owner-t", {"type": "result", "n": 1})
        got = await asyncio.wait_for(q.get(), 1)
        off()
        return count, got

    count, got = asyncio.run(scenario())
    assert count == 1 and got == {"type": "result", "n": 1}


def test_call_ended_gets_through_a_full_screen_queue():
    async def scenario():
        q = asyncio.Queue(maxsize=2)
        off = signing.register("owner-full", q)
        signing.notify("owner-full", {"type": "result", "n": 1})
        signing.notify("owner-full", {"type": "result", "n": 2})
        signing.notify("owner-full", {"type": "result", "n": 3})  # dropped: the queue is full
        signing.notify("owner-full", {"type": "call_ended", "via": "phone"})
        got = [q.get_nowait() for _ in range(q.qsize())]
        off()
        return got

    got = asyncio.run(scenario())
    assert got[-1]["type"] == "call_ended" and len(got) == 2 and {"type": "result", "n": 3} not in got


def tap_a_receipt(ws):
    ws.send_json({"type": "hello", "lang": "hi-Latn"})
    ws.receive_json()
    ws.send_json({"type": "utterance", "id": 1, "text": "Bees hazaar, do rupaye sainkda mahina, das mahine"})
    ws.receive_json()
    ws.send_json({"type": "receipt", "id": 2})
    readback = ws.receive_json()["whisper"]
    ws.send_json({"type": "confirm", "id": 3, "who": "user", "method": "triple_tap",
                  "fingerprint": readback["receipt"]["fingerprint"]})
    card = ws.receive_json()["whisper"]
    assert card["event"] == "receipt_user_signed"
    return card


def test_tapped_receipt_card_carries_the_qr_and_the_link():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
    assert card["sign_url"].startswith("http://testserver/sign/")
    assert card["sign_qr_svg"].startswith("<svg") and "<script" not in card["sign_qr_svg"]
    assert card["sign_expires_in"] == 120
    tok = card["sign_url"].rsplit("/", 1)[1]
    assert client.get(f"/api/sign/{tok}").json()["fingerprint"] == card["receipt"]["fingerprint"]


def test_open_screen_changes_by_itself_when_the_lender_signs(events):
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
        tok = card["sign_url"].rsplit("/", 1)[1]
        res = TestClient(app).post(f"/api/sign/{tok}", json={
            "fingerprint": card["receipt"]["fingerprint"], "answer": "yes", "name": "Ramesh", "phone": PHONE})
        assert res.json()["status"] == "signed_both"
        pushed = ws.receive_json()
        assert pushed["type"] == "result" and pushed["whisper"]["event"] == "receipt_signed_both"
        assert "Ramesh" not in json.dumps(pushed) and "9876543210" not in json.dumps(pushed)
        # The socket still answers normally afterwards.
        ws.send_json({"type": "focus", "id": 9, "deal_id": card["receipt"]["deal_id"]})
        assert ws.receive_json()["type"] == "focused"
    assert not any(tok in line or "9876543210" in line for line in events)
    assert signing.notify(owner_of(card), {"type": "result"}) == 0  # unregistered on disconnect


def owner_of(card):
    return store_mod.get_store().owner_of_receipt(card["receipt"]["id"])


def test_naya_qr_gives_a_fresh_token():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
        ws.send_json({"type": "sign_qr", "id": 4})
        fresh = ws.receive_json()["whisper"]
    assert fresh["event"] == "receipt_sign_qr" and fresh["receipt"]["id"] == card["receipt"]["id"]
    assert fresh["sign_url"] != card["sign_url"] and fresh["sign_qr_svg"].startswith("<svg")


def test_naya_qr_with_nothing_waiting():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "sign_qr", "id": 1})
        w = ws.receive_json()["whisper"]
    assert w["event"] == "receipt_nothing_to_sign" and "sign_url" not in w


def test_naya_qr_for_a_refused_receipt_stays_refused(fresh_store):
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
        tok = card["sign_url"].rsplit("/", 1)[1]
        TestClient(app).post(f"/api/sign/{tok}", json={
            "fingerprint": card["receipt"]["fingerprint"], "answer": "no", "name": "R", "phone": ""})
        assert ws.receive_json()["whisper"]["event"] == "receipt_lender_refused"
        ws.send_json({"type": "sign_qr", "id": 5})
        w = ws.receive_json()["whisper"]
    # A refused version stays refused: the user changes the terms (a new version) to ask again.
    assert w["event"] == "receipt_nothing_to_sign"


# --- the lender's page -------------------------------------------------------------------------------


def test_sign_page_is_served_without_caching_or_referrer(fresh_store):
    if not (main.FRONTEND_DIR / "sign.html").is_file():
        pytest.skip("frontend not built")
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    res = TestClient(app).get(f"/sign/{tok}")
    assert res.status_code == 200 and "text/html" in res.headers["content-type"]
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["referrer-policy"] == "no-referrer"
    assert "noindex" in res.headers["x-robots-tag"]
    assert "Birbal" in res.text
    assert TestClient(app).get(f"/api/sign/{tok}").status_code == 200  # opening the page used nothing up


# --- the public link and the QR ------------------------------------------------------------------------


def test_public_base_prefers_a_valid_public_url(monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://birbal.onrender.com/")
    assert signing.public_base({}, "http://evil.example") == "https://birbal.onrender.com"
    monkeypatch.setenv("PUBLIC_URL", "http://localhost:3000")
    assert signing.public_base({}, "http://x") == "http://localhost:3000"
    for lan in ("http://192.168.1.20:3000", "http://10.0.0.5:3000", "http://birbal-laptop.local:3000",
                "http://[fd00::1]:3000"):
        monkeypatch.setenv("PUBLIC_URL", lan)  # a phone on the same Wi-Fi
        assert signing.public_base({}, "http://x") == lan


@pytest.mark.parametrize("bad", ["http://birbal.example", "http://8.8.8.8", "http://0.0.0.0:3000", "http://[::]:3000",
                                 "http://198.18.0.1", "http://198.19.255.254:3000", "http://[2001:db8::1]:3000",
                                 "javascript:alert(1)", "https://", "ftp://x.example",
                                 "https://user:pw@x.example", "https://x.example/path?q=1", "https://x.exa mple"])
def test_public_base_ignores_a_bad_public_url(monkeypatch, bad):
    monkeypatch.setenv("PUBLIC_URL", bad)
    assert signing.public_base({}, "http://localhost:3000") == "http://localhost:3000"


def test_public_base_honours_forwarded_proto_only_behind_a_trusted_proxy(monkeypatch):
    headers = {"x-forwarded-proto": "https"}
    assert signing.public_base(headers, "http://birbal.onrender.com") == "http://birbal.onrender.com"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert signing.public_base(headers, "http://birbal.onrender.com") == "https://birbal.onrender.com"
    assert signing.public_base({"x-forwarded-proto": "gopher"}, "http://h.example") == "http://h.example"
    assert signing.public_base({}, "ws://h.example:3000/ws") == "http://h.example:3000"
    assert signing.public_base({}, "wss://h.example/ws") == "https://h.example"


@pytest.mark.parametrize("fallback", ["http://ev<il>.example", "http://a b", "", "http://x.example@evil", "nope"])
def test_public_base_refuses_an_odd_host(fallback):
    assert signing.public_base({}, fallback) == ""


def test_qr_svg_is_a_plain_svg():
    svg = signing.qr_svg("https://birbal.example/sign/abc")
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert "<?xml" not in svg and "<script" not in svg and "abc" not in svg


def test_access_log_never_shows_a_sign_token():
    flt = signing.RedactSignTokens()
    rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                            '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", "/sign/SeCrEt-tok?x=1", "1.1", 200), None)
    assert flt.filter(rec) and "SeCrEt" not in rec.getMessage() and "/sign/" in rec.getMessage()
    rec2 = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                             '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "POST", "/api/sign/SeCrEt", "1.1", 410), None)
    flt.filter(rec2)
    assert "SeCrEt" not in rec2.getMessage()
    plain = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "GET /sign/SeCrEt done", None, None)
    flt.filter(plain)
    assert "SeCrEt" not in plain.getMessage()
    assert any(isinstance(f, signing.RedactSignTokens) for f in logging.getLogger("uvicorn.access").filters)


# --- fix round 1 ---------------------------------------------------------------------------------------


def test_junk_from_many_addresses_does_not_block_a_real_lender(fresh_store, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    junk = "A" * 32  # shaped like a token, but unknown
    for n in range(6):
        for _ in range(10):
            c.post(f"/api/sign/{junk}", json=body(r), headers={"x-forwarded-for": f"203.0.113.{n}"})
    for n in range(2):
        for _ in range(30):
            c.get(f"/api/sign/{junk}", headers={"x-forwarded-for": f"198.51.100.{n}"})
    lender = {"x-forwarded-for": "192.0.2.7"}
    for _ in range(50):  # tokens that can't be ours don't count at all, even for this address
        assert c.post("/api/sign/nope", json=body(r), headers=lender).json() == {"error": "expired or used"}
        assert c.get(f"/api/sign/{'x' * 200}", headers=lender).status_code == 410
    assert c.get(f"/api/sign/{tok}", headers=lender).status_code == 200
    assert c.post(f"/api/sign/{tok}", json=body(r), headers=lender).json()["status"] == "signed_both"


def test_borrower_cannot_sign_as_the_lender_from_their_own_browser():
    client = TestClient(app)
    client.get("/")  # the borrower's owner cookie
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
    tok = card["sign_url"].rsplit("/", 1)[1]
    answer = {"fingerprint": card["receipt"]["fingerprint"], "answer": "yes", "name": "Me", "phone": ""}
    assert client.get(f"/api/sign/{tok}").status_code == 200  # the terms can be looked at
    res = client.post(f"/api/sign/{tok}", json=answer)
    assert res.status_code == 403 and res.json() == {"error": "same browser"}
    assert owner_receipt_status(card) == "borrower_only"
    assert TestClient(app).post(f"/api/sign/{tok}", json=answer).json()["status"] == "signed_both"  # not used up


def owner_receipt_status(card):
    return store_mod.get_store().latest_receipt(card["receipt"]["deal_id"])["status"]


@pytest.mark.parametrize("name", ["", "   ", "\x00", None])
def test_refusing_needs_no_name(fresh_store, name):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    sent = body(r, answer="no", name=name)
    assert TestClient(app).post(f"/api/sign/{tok}", json=sent).json() == {"status": "lender_refused"}
    assert fresh_store.latest_receipt(r["deal_id"])["signatures"][1]["name"] == ""


def test_refusing_without_the_name_field_and_with_a_too_long_name(fresh_store):
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    long = c.post(f"/api/sign/{tok}", json=body(r, answer="no", name="x" * 41))
    assert long.status_code == 400 and long.json() == {"error": "bad name"}
    sent = {k: v for k, v in body(r, answer="no").items() if k != "name"}
    assert c.post(f"/api/sign/{tok}", json=sent).json() == {"status": "lender_refused"}


def test_saying_yes_still_needs_a_name(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    sent = {k: v for k, v in body(r).items() if k != "name"}
    assert TestClient(app).post(f"/api/sign/{tok}", json=sent).json() == {"error": "bad name"}


def test_new_qr_is_rate_limited_per_owner():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        tap_a_receipt(ws)
        events = []
        for n in range(main.SIGN_QR_PER_MINUTE + 1):
            ws.send_json({"type": "sign_qr", "id": 10 + n})
            events.append(ws.receive_json()["whisper"])
    assert [w["event"] for w in events[:-1]] == ["receipt_sign_qr"] * main.SIGN_QR_PER_MINUTE
    assert events[-1]["event"] == "receipt_qr_wait" and "sign_url" not in events[-1]


def test_a_bad_public_url_is_logged_once_without_its_value(monkeypatch, events):
    monkeypatch.setenv("PUBLIC_URL", "http://secret-host.example")
    main.check_public_url()
    assert [line.split()[0] for line in events] == ["config.public_url"]
    assert "valid=False" in events[0] and "secret-host" not in events[0]
    events.clear()
    monkeypatch.setenv("PUBLIC_URL", "https://birbal.example")
    main.check_public_url()
    monkeypatch.delenv("PUBLIC_URL")
    main.check_public_url()
    assert events == []


# --- fix round 2 ---------------------------------------------------------------------------------------


def qr_session(owner, address):
    """A borrower's /ws session (as live_socket makes it) whose deal has a receipt waiting."""
    store = store_mod.get_store()
    signed_receipt(store, owner=owner)
    session = main.new_session(None)
    session.update(owner=owner, client_key=address, public_base="http://testserver", lang="hi-Latn")
    return session


def ask_qr(session):
    return main.handle_message(session, {"type": "sign_qr", "id": 1})["whisper"]["event"]


def test_many_minted_owners_from_many_addresses_dont_block_a_real_borrower(monkeypatch):
    monkeypatch.setattr(signing, "qr_svg", lambda url: "<svg/>")  # the flood needs no drawing
    for n in range(120):  # 120 owners, 120 addresses, each at its own limit: 720 QR codes
        flood = qr_session(f"minted-{n}", f"203.0.{n // 250}.{n % 250}")
        assert [ask_qr(flood) for _ in range(main.SIGN_QR_PER_MINUTE)] == ["receipt_sign_qr"] * main.SIGN_QR_PER_MINUTE
    assert ask_qr(qr_session("real-borrower", "192.0.2.10")) == "receipt_sign_qr"


def test_one_address_minting_owners_is_limited(monkeypatch):
    monkeypatch.setattr(signing, "qr_svg", lambda url: "<svg/>")
    got = [ask_qr(qr_session(f"minted-{n}", "198.51.100.9")) for n in range(main.SIGN_QR_PER_ADDRESS + 3)]
    assert got == ["receipt_sign_qr"] * main.SIGN_QR_PER_ADDRESS + ["receipt_qr_wait"] * 3
    assert ask_qr(qr_session("neighbour", "198.51.100.10")) == "receipt_sign_qr"


def test_asking_with_nothing_waiting_spends_no_limit():
    idle = main.new_session(None)
    idle.update(client_key="198.51.100.20", public_base="http://testserver")
    assert {ask_qr(idle) for _ in range(main.SIGN_QR_PER_ADDRESS + 5)} == {"receipt_nothing_to_sign"}
    assert ask_qr(qr_session("same-address", "198.51.100.20")) == "receipt_sign_qr"


def test_the_socket_keys_new_qr_limits_by_address(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    seen = []
    real = main.handle_message

    def spy(session, msg):
        seen.append(session.get("client_key"))
        return real(session, msg)

    monkeypatch.setattr(main, "handle_message", spy)
    with TestClient(app).websocket_connect("/ws", headers={"x-forwarded-for": "192.0.2.55"}) as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
    assert seen and set(seen) == {"192.0.2.55"}


def test_rate_limiter_without_a_shared_cap():
    rl = stt_wispr.RateLimiter(limit=2, window=60, global_limit=None)
    assert all(rl.allow(f"k{n}") for n in range(1000))
    assert rl.allow("k1") and not rl.allow("k1")


# --- Task 4: the agreement page, the check page and the WhatsApp links ---------------------------------


def share_of(store, r):
    return store.latest_receipt(r["deal_id"])["share_token"]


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


AGREEMENT_FIELDS = {"version", "status", "kind", "lang", "readback", "terms", "figures", "signatures",
                    "check_url", "created_at", "other_lang", "other_readback", "recording"}


def test_agreement_has_only_the_allowed_fields(fresh_store):
    r = signed_receipt(fresh_store)
    fresh_store.sign_other(r["id"], r["terms_fingerprint"], "yes", "Ramesh", PHONE)
    share = share_of(fresh_store, r)
    res = TestClient(app).get(f"/api/agreement/{share}")
    data = res.json()
    assert set(data) == AGREEMENT_FIELDS
    assert data["version"] == 1 and data["kind"] == "loan" and data["lang"] == "hi-Latn"
    assert data["readback"] == "Toh tay hua..." and data["terms"] == TERMS
    assert [set(s) for s in data["signatures"]] == [{"side", "name", "method", "signed_at", "answer"}] * 2
    assert [(s["side"], s["method"], s["answer"], s["name"]) for s in data["signatures"]] == [
        ("user", "triple_tap", "yes", ""), ("other", "qr_link", "yes", "Ramesh")]
    assert data["check_url"] == f"http://testserver/check/{r['terms_fingerprint']}"
    for secret in (r["fp_salt"], share, "9876543210"):
        assert secret not in res.text
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["referrer-policy"] == "no-referrer" and "noindex" in res.headers["x-robots-tag"]


def test_agreement_figures_are_the_calculators_for_instalments(fresh_store):
    from backend import calculator
    terms = {"principal": 15000, "instalment": 500, "instalment_period": "week", "instalment_count": 40}
    r = signed_receipt(fresh_store, terms=terms)
    figures = TestClient(app).get(f"/api/agreement/{share_of(fresh_store, r)}").json()["figures"]
    cost = calculator.deal_cost(terms)
    assert figures["effective_annual_rate"] == cost["effective_annual_rate"]
    assert figures["total"] == cost["total"] == 20000 and figures["count"] == 40
    # The schedule, from code: the first and the last payment dates after the receipt's day.
    assert figures["first_due"] < figures["last_due"]


def test_agreement_uses_the_public_url_for_the_check_link(fresh_store, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://birbal.example")
    r = signed_receipt(fresh_store)
    data = TestClient(app).get(f"/api/agreement/{share_of(fresh_store, r)}").json()
    assert data["check_url"] == f"https://birbal.example/check/{r['terms_fingerprint']}"


@pytest.mark.parametrize("token", ["A" * 22, "nope", "x" * 200, "%3Cscript%3E"])
def test_agreement_for_unknown_or_odd_links_is_not_found(fresh_store, token):
    res = TestClient(app).get(f"/api/agreement/{token}")
    assert res.status_code == 404 and res.json() == {"error": "not found"}


def test_agreement_shows_both_languages_when_the_lender_read_another(fresh_store):
    deal = fresh_store.create_deal("owner-x", "", "hi-Latn")
    from backend import whispers
    r = fresh_store.save_user_signed(deal, TERMS, whispers.readback(TERMS, "hi-Latn"), "hi-Latn",
                                     salt=store_mod.new_fp_salt())
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.get(f"/api/sign/{tok}?lang=bn").json()["lang"] == "bn"
    assert c.post(f"/api/sign/{tok}", json={**body(r), "lang": "bn"}).status_code == 200
    data = c.get(f"/api/agreement/{share_of(fresh_store, r)}").json()
    assert data["other_lang"] == "bn" and data["other_readback"] == whispers.readback(TERMS, "bn")
    assert data["readback"] == whispers.readback(TERMS, "hi-Latn")


@pytest.mark.parametrize("lang", ["hi-Latn", "", "xx", None, 7])
def test_agreement_has_one_language_when_the_lender_read_the_same(fresh_store, lang):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.post(f"/api/sign/{tok}", json={**body(r), "lang": lang}).status_code == 200
    data = c.get(f"/api/agreement/{share_of(fresh_store, r)}").json()
    assert data["other_lang"] is None and data["other_readback"] is None


def test_agreement_before_the_lender_answers_and_after_a_refusal(fresh_store):
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    data = c.get(f"/api/agreement/{share_of(fresh_store, r)}").json()
    assert data["status"] == "borrower_only" and [s["side"] for s in data["signatures"]] == ["user"]
    fresh_store.sign_other(r["id"], r["terms_fingerprint"], "no", "", "")
    data = c.get(f"/api/agreement/{share_of(fresh_store, r)}").json()
    assert data["status"] == "lender_refused" and data["signatures"][1]["answer"] == "no"


def test_agreement_page_is_served_privately(fresh_store):
    if not (main.FRONTEND_DIR / "agreement.html").is_file():
        pytest.skip("frontend not built")
    r = signed_receipt(fresh_store)
    res = TestClient(app).get(f"/agreement/{share_of(fresh_store, r)}")
    assert res.status_code == 200 and "text/html" in res.headers["content-type"]
    assert res.headers["cache-control"] == "no-store" and res.headers["referrer-policy"] == "no-referrer"
    assert "noindex" in res.headers["x-robots-tag"] and "frame-ancestors 'none'" in res.headers["content-security-policy"]


@pytest.mark.parametrize("answer,line", [(None, "Sirf borrower ne"), ("yes", "Dono ne sign kiya"),
                                         ("no", "Lender ne mana kiya")])
def test_check_page_status_lines(fresh_store, answer, line):
    r = signed_receipt(fresh_store)
    if answer:
        fresh_store.sign_other(r["id"], r["terms_fingerprint"], answer, "Ramesh" if answer == "yes" else "", PHONE)
    res = TestClient(app).get(f"/check/{r['terms_fingerprint']}")
    assert res.status_code == 200 and "text/html" in res.headers["content-type"]
    assert line in res.text and "Badla nahi gaya:" in res.text
    others = {"Sirf borrower ne", "Dono ne sign kiya", "Lender ne mana kiya"} - {line}
    assert not any(o in res.text for o in others)
    for private in ("Ramesh", "9876543210", "Toh tay hua", r["fp_salt"], r["share_token"]):
        assert private not in res.text


def test_check_page_headers_are_strict(fresh_store):
    r = signed_receipt(fresh_store)
    res = TestClient(app).get(f"/check/{r['terms_fingerprint']}")
    csp = res.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "script-src" not in csp and "unsafe-inline" not in csp
    assert "frame-ancestors 'none'" in csp and "form-action 'none'" in csp and "base-uri 'none'" in csp
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["cache-control"] == "no-store" and res.headers["referrer-policy"] == "no-referrer"
    assert "<script" not in res.text.lower()
    # The one inline style is allowed by its hash, so the policy needs no 'unsafe-inline'.
    style = re.search(r"<style>(.*?)</style>", res.text, re.S).group(1)
    import base64, hashlib
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in csp


def test_check_page_is_in_the_receipts_language_with_english(fresh_store):
    deal = fresh_store.create_deal("owner-x", "", "bn")
    r = fresh_store.save_user_signed(deal, TERMS, "তাহলে ঠিক হলো...", "bn", salt=store_mod.new_fp_salt())
    text = TestClient(app).get(f"/check/{r['terms_fingerprint']}").text
    assert 'lang="bn"' in text and "বদলানো হয়নি" in text and "Unchanged since" in text
    assert "Borrower only" in text


@pytest.mark.parametrize("fp", ["0" * 64, "A" * 64, "g" * 64, "0" * 63, "0" * 65, " " + "0" * 63])
def test_check_page_unknown_or_malformed_is_not_found_and_echoes_nothing(fp):
    res = TestClient(app).get("/check/" + urllib.parse.quote(fp))
    assert res.status_code == 404 and "text/html" in res.headers["content-type"]
    assert fp.strip() not in res.text and "Traceback" not in res.text
    assert "default-src 'none'" in res.headers["content-security-policy"]


def test_check_page_finds_a_receipt_only_by_its_own_fingerprint(fresh_store):
    r = signed_receipt(fresh_store)
    # The old-style fingerprint (with confirmation times) is not looked up: it is unsalted.
    assert TestClient(app).get(f"/check/{r['fingerprint']}").status_code == 404
    assert TestClient(app).get(f"/check/{r['terms_fingerprint'].upper()}").status_code == 404


def test_check_status_line_covers_older_receipts():
    for lang in ("hi-Latn", "hi", "en", "bn"):
        assert main.check_page_lines("legacy", lang)["status"]
    assert main.check_page_lines("legacy", "hi-Latn")["status"] == "Purani rasid: bolkar pakki ki gayi"
    assert main.check_page_lines("legacy", "en")["status"] == "Older receipt, confirmed aloud"
    assert main.check_page_lines("strange", "en") is None


def test_public_pages_are_rate_limited_per_address(fresh_store, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    r = signed_receipt(fresh_store)
    share, fp = share_of(fresh_store, r), r["terms_fingerprint"]
    c = TestClient(app)
    busy = {"x-forwarded-for": "203.0.113.5"}
    for _ in range(main.PUBLIC_PAGE_PER_MINUTE):
        assert c.get(f"/api/agreement/{share}", headers=busy).status_code == 200
        assert c.get(f"/check/{fp}", headers=busy).status_code == 200
    assert c.get(f"/api/agreement/{share}", headers=busy).status_code == 429
    limited = c.get(f"/check/{fp}", headers=busy)
    assert limited.status_code == 429 and "default-src 'none'" in limited.headers["content-security-policy"]
    other = {"x-forwarded-for": "192.0.2.80"}
    assert c.get(f"/api/agreement/{share}", headers=other).status_code == 200
    assert c.get(f"/check/{fp}", headers=other).status_code == 200


def test_malformed_links_spend_no_limit(fresh_store):
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    for _ in range(main.PUBLIC_PAGE_PER_MINUTE + 5):
        assert c.get("/check/nope").status_code == 404
        assert c.get("/api/agreement/no").status_code == 404
    assert c.get(f"/check/{r['terms_fingerprint']}").status_code == 200
    assert c.get(f"/api/agreement/{share_of(fresh_store, r)}").status_code == 200


def test_public_pages_log_no_share_token_or_fingerprint(fresh_store, events):
    r = signed_receipt(fresh_store)
    share, fp = share_of(fresh_store, r), r["terms_fingerprint"]
    c = TestClient(app)
    c.get(f"/api/agreement/{share}")
    c.get(f"/check/{fp}")
    c.get(f"/check/{'0' * 64}")
    assert any(line.startswith("agreement.view") for line in events)
    assert any(line.startswith("check.view") for line in events)
    assert not any(share in line or fp in line or "0" * 64 in line for line in events)


@pytest.mark.parametrize("path", ["/agreement/SeCrEt", "/api/agreement/SeCrEt", "/check/SeCrEt?x=1"])
def test_access_log_never_shows_a_share_token_or_fingerprint(path):
    rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                            '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", path, "1.1", 200), None)
    signing.RedactSignTokens().filter(rec)
    assert "SeCrEt" not in rec.getMessage() and path.split("SeCrEt")[0] in rec.getMessage()


# --- the receipt card's links ------------------------------------------------------------------------------


def wa_text(url):
    assert url.startswith("https://wa.me/?text=")
    return urllib.parse.unquote(url.split("=", 1)[1])


def test_tapped_card_carries_the_agreement_check_and_whatsapp_links():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
    rv = card["receipt"]
    share = store_mod.get_store().latest_receipt(rv["deal_id"])["share_token"]
    assert rv["agreement_url"] == f"http://testserver/agreement/{share}"
    assert rv["check_url"] == f"http://testserver/check/{rv['fingerprint']}"
    other, trusted = wa_text(rv["whatsapp_other_url"]), wa_text(rv["whatsapp_trusted_url"])
    for text in (other, trusted):
        assert rv["agreement_url"] in text and rv["check_url"] in text
        assert "Udhaar lene wale ne teen baar tap karke pakka kiya." in text
        assert "Dono ne sign kiya" not in text and "Lender ne bhi" not in text
        assert "contract" not in text.lower()
    assert other != trusted and "Sambhal kar rakhiye" in trusted
    assert client.get(rv["agreement_url"].replace("http://testserver", "")).status_code in (200, 503)


def test_whatsapp_text_follows_the_status():
    from backend import memory
    store = store_mod.get_store()
    r = signed_receipt(store)
    store.sign_other(r["id"], r["terms_fingerprint"], "yes", "Ramesh", PHONE)
    both = memory.receipt_view(store.latest_receipt(r["deal_id"]), base="https://b.example")
    text = wa_text(both["whatsapp_other_url"])
    assert "Lender ne bhi QR link se haan kaha." in text and "Ramesh" not in text and "9876543210" not in text
    r2 = signed_receipt(store, owner="owner-y")
    store.sign_other(r2["id"], r2["terms_fingerprint"], "no", "", "")
    refused = wa_text(memory.receipt_view(store.latest_receipt(r2["deal_id"]), base="https://b.example")["whatsapp_other_url"])
    assert "Lender ne mana kiya." in refused and "Lender ne bhi" not in refused


@pytest.mark.parametrize("lang,phrase", [("hi", "पूरी रसीद"), ("en", "Full receipt"), ("bn", "পুরো রসিদ")])
def test_whatsapp_text_is_in_the_deals_language(lang, phrase):
    from backend import memory
    store = store_mod.get_store()
    deal = store.create_deal("owner-x", "", lang)
    r = store.save_user_signed(deal, TERMS, "…", lang, salt=store_mod.new_fp_salt())
    rv = memory.receipt_view(r, base="https://b.example")
    assert phrase in wa_text(rv["whatsapp_other_url"]) and phrase in wa_text(rv["whatsapp_trusted_url"])


def test_links_without_a_public_address_stay_on_this_site():
    from backend import memory
    store = store_mod.get_store()
    r = signed_receipt(store)
    rv = memory.receipt_view(r)
    assert rv["agreement_url"] == f"/agreement/{r['share_token']}"
    assert rv["check_url"] == f"/check/{r['terms_fingerprint']}"
    text = wa_text(rv["whatsapp_other_url"])
    assert "/agreement/" not in text and "/check/" not in text  # a link WhatsApp can't open is left out


def test_older_receipts_have_no_agreement_or_check_link():
    from backend import memory
    store = store_mod.get_store()
    deal = store.create_deal("owner-x", "", "hi-Latn")
    old = store.add_receipt(deal, TERMS, "Toh tay hua...", "hi-Latn", "2026-11-01T10:00:00+00:00",
                            "2026-11-01T10:00:00+00:00")
    rv = memory.receipt_view(old, base="https://b.example")
    assert rv["agreement_url"] is None and rv["check_url"] is None
    text = wa_text(rv["whatsapp_other_url"])
    assert "Purani rasid: bolkar haan kaha gaya." in text and "teen baar tap" not in text


def test_my_deals_carries_absolute_links():
    client = TestClient(app)
    client.get("/")
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
    deals = client.get("/api/deals").json()["deals"]
    mine = next(d for d in deals if d["id"] == card["receipt"]["deal_id"])
    assert mine["receipt"]["agreement_url"].startswith("http://testserver/agreement/")
    assert "share_token" not in json.dumps(deals)


def test_the_owners_screen_hears_the_signature_with_links(events):
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
        tok = card["sign_url"].rsplit("/", 1)[1]
        TestClient(app).post(f"/api/sign/{tok}", json={
            "fingerprint": card["receipt"]["fingerprint"], "answer": "yes", "name": "Ramesh", "phone": PHONE})
        pushed = ws.receive_json()["whisper"]["receipt"]
    assert pushed["agreement_url"] == card["receipt"]["agreement_url"]
    assert "Lender ne bhi" in wa_text(pushed["whatsapp_other_url"])


# --- Task 4 fix round 1 ------------------------------------------------------------------------------


def test_pushed_card_links_never_come_from_the_signers_host():
    """I1: the lender's request headers can't choose where the borrower's links point."""
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
        tok = card["sign_url"].rsplit("/", 1)[1]
        res = TestClient(app).post(f"/api/sign/{tok}", headers={"host": "evil.example"}, json={
            "fingerprint": card["receipt"]["fingerprint"], "answer": "yes", "name": "Ramesh", "phone": ""})
        assert res.status_code == 200
        pushed = ws.receive_json()["whisper"]["receipt"]
    assert "evil.example" not in json.dumps(pushed)
    assert pushed["agreement_url"].startswith("http://testserver/agreement/")
    assert "http://testserver/agreement/" in wa_text(pushed["whatsapp_trusted_url"])


@pytest.mark.parametrize("public_url,start", [(None, "/agreement/"), ("https://birbal.example", "https://birbal.example/agreement/")])
def test_a_screen_without_its_own_address_gets_public_url_or_paths(fresh_store, monkeypatch, public_url, start):
    if public_url:
        monkeypatch.setenv("PUBLIC_URL", public_url)
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    q = asyncio.Queue()
    off = signing.register("owner-x", q)  # a screen that recorded no address of its own
    try:
        TestClient(app).post(f"/api/sign/{tok}", headers={"host": "evil.example"}, json=body(r))
    finally:
        off()
    rv = q.get_nowait()["whisper"]["receipt"]
    assert rv["agreement_url"].startswith(start) and "evil.example" not in json.dumps(rv)


def test_each_screen_gets_links_for_its_own_address():
    a, b = asyncio.Queue(), asyncio.Queue()
    off_a = signing.register("owner-z", a, base="http://192.168.1.5:3000")
    off_b = signing.register("owner-z", b, base="")
    try:
        assert signing.notify("owner-z", lambda base: {"base": base}) == 2
    finally:
        off_a()
        off_b()
    assert a.get_nowait() == {"base": "http://192.168.1.5:3000"} and b.get_nowait() == {"base": ""}


def test_agreement_with_thousands_of_instalments_has_no_dates(fresh_store):
    """I2: the reviewer's 9,000 yearly payments: 200, the cost, and no schedule."""
    terms = {"principal": 20000, "instalment": 500, "instalment_period": "year", "duration_months": 108000}
    r = signed_receipt(fresh_store, terms=terms)
    res = TestClient(app).get(f"/api/agreement/{share_of(fresh_store, r)}")
    assert res.status_code == 200
    figures = res.json()["figures"]
    assert figures["count"] == 9000 and "first_due" not in figures and "last_due" not in figures


def test_agreement_schedule_is_worked_out_without_the_whole_list(fresh_store):
    from backend import calculator
    terms = {"principal": 15000, "instalment": 50, "instalment_period": "day", "instalment_count": 520}
    r = signed_receipt(fresh_store, terms=terms)
    figures = TestClient(app).get(f"/api/agreement/{share_of(fresh_store, r)}").json()["figures"]
    start = datetime.fromisoformat(r["created_at"]).astimezone(main.memory.IST).date()
    dues = calculator.due_dates(start, "day", 520)
    assert figures["first_due"] == dues[0].isoformat() and figures["last_due"] == dues[-1].isoformat()


@pytest.mark.parametrize("period", ["day", "week", "month", "quarter", "half_year", "year"])
def test_nth_due_date_matches_the_list(period):
    from datetime import date
    from backend import calculator
    start = date(2026, 1, 31)
    dues = calculator.due_dates(start, period, 30)
    assert [calculator.nth_due_date(start, period, k) for k in (1, 17, 30)] == [dues[0], dues[16], dues[29]]
    assert calculator.nth_due_date(start, "fortnight", 3) is None


def test_agreement_figures_leave_out_the_bargaining_target(fresh_store):
    """M1: the borrower's counter-offer is coaching, not part of the record."""
    from backend import calculator
    r = signed_receipt(fresh_store)
    figures = TestClient(app).get(f"/api/agreement/{share_of(fresh_store, r)}").json()["figures"]
    cost = calculator.deal_cost(TERMS)
    assert cost["counter_rate"] is not None and "counter_rate" not in figures
    assert {k: v for k, v in cost.items() if k != "counter_rate"}.items() <= figures.items()


def test_naya_qr_retires_the_older_qr():
    """S10: a new QR revokes the receipt's older links, so they can't pile up."""
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        card = tap_a_receipt(ws)
        ws.send_json({"type": "sign_qr", "id": 4})
        fresh = ws.receive_json()["whisper"]
    old, new = (c["sign_url"].rsplit("/", 1)[1] for c in (card, fresh))
    assert client.get(f"/api/sign/{old}").status_code == 410
    assert client.get(f"/api/sign/{new}").status_code == 200


def test_issuing_a_token_purges_expired_ones(fresh_store):
    r = signed_receipt(fresh_store)
    other = signed_receipt(fresh_store, owner="owner-y")
    old = datetime.now(timezone.utc) - timedelta(minutes=10)
    stale = [fresh_store.issue_sign_token(x["id"], x["terms_fingerprint"], now=old) for x in (r, other)]
    live_other = fresh_store.issue_sign_token(other["id"], other["terms_fingerprint"])
    fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    rows = {row[0] for row in fresh_store.conn.execute("SELECT token FROM sign_tokens")}
    assert not set(stale) & rows
    assert fresh_store.peek_sign_token(live_other) is not None  # another receipt's live link stays


def test_new_qr_address_limit_groups_ipv6_by_48(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    seen = []
    real = main.handle_message

    def spy(session, msg):
        seen.append(session.get("client_key"))
        return real(session, msg)

    monkeypatch.setattr(main, "handle_message", spy)
    with TestClient(app).websocket_connect("/ws", headers={"x-forwarded-for": "2001:db8:1:2::1"}) as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
    assert set(seen) == {"2001:db8:1::/48"}


def test_public_page_limits_group_ipv6_by_48(fresh_store, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    for n in range(main.PUBLIC_PAGE_PER_MINUTE):  # a different /64 each time, the same /48
        assert c.get(f"/check/{r['terms_fingerprint']}", headers={"x-forwarded-for": f"2001:db8:1:{n:x}::1"}).status_code == 200
    assert c.get(f"/check/{r['terms_fingerprint']}", headers={"x-forwarded-for": "2001:db8:1:ffff::1"}).status_code == 429
    assert c.get(f"/check/{r['terms_fingerprint']}", headers={"x-forwarded-for": "2001:db8:2::1"}).status_code == 200


def test_a_full_limiter_table_still_admits_a_new_visitor(fresh_store, monkeypatch):
    """M5: filling the table evicts the oldest entries instead of refusing everyone new."""
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    monkeypatch.setattr(main, "_check_limiter", main._public_limiter(main.PUBLIC_PAGE_PER_MINUTE, max_keys=50))
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    for n in range(80):  # many /48s: the table fills
        c.get(f"/check/{r['terms_fingerprint']}", headers={"x-forwarded-for": f"2001:db8:{n:x}::1"})
    assert c.get(f"/check/{r['terms_fingerprint']}", headers={"x-forwarded-for": "192.0.2.200"}).status_code == 200


def test_rate_limiter_that_evicts_when_full():
    now = [0.0]
    rl = stt_wispr.RateLimiter(limit=1, global_limit=None, max_keys=2, evict_when_full=True, clock=lambda: now[0])
    assert rl.allow("a") and rl.allow("b")
    assert not rl.allow("b")      # "b" is the most recently seen
    assert rl.allow("c")          # full: "a", the oldest, makes room
    assert len(rl.calls) == 2 and "a" not in rl.calls
    assert not rl.allow("b") and not rl.allow("c")  # live limits kept


def test_client_key_can_group_ipv6_by_48():
    assert stt_wispr.client_key("2001:db8:1:2::1", v6_prefix=48) == "2001:db8:1::/48"
    assert stt_wispr.client_key("10.0.0.1", v6_prefix=48) == "10.0.0.1"
    assert stt_wispr.client_key("::ffff:10.0.0.1", v6_prefix=48) == "10.0.0.1"


def test_rate_limited_public_pages_say_when_to_retry(fresh_store, monkeypatch):
    for name in ("_agreement_limiter", "_check_limiter", "_sign_limiter", "_sign_peek_limiter"):
        monkeypatch.setattr(main, name, main._public_limiter(0))
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    for res in (c.get(f"/api/agreement/{share_of(fresh_store, r)}"), c.get(f"/check/{r['terms_fingerprint']}"),
                c.get(f"/api/sign/{tok}"), c.post(f"/api/sign/{tok}", json=body(r))):
        assert res.status_code == 429 and res.headers["retry-after"] == "60"


def test_public_pages_with_a_trailing_slash(fresh_store):
    r = signed_receipt(fresh_store)
    c = TestClient(app)
    res = c.get(f"/check/{r['terms_fingerprint']}/")
    assert res.status_code == 200 and "Sirf borrower ne" in res.text
    if (main.FRONTEND_DIR / "agreement.html").is_file():
        assert c.get(f"/agreement/{share_of(fresh_store, r)}/").status_code == 200
        tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
        assert c.get(f"/sign/{tok}/").status_code == 200


def test_public_pages_set_no_owner_cookie(fresh_store):
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    share = share_of(fresh_store, r)
    for path in (f"/check/{r['terms_fingerprint']}", f"/agreement/{share}", f"/api/agreement/{share}",
                 f"/sign/{tok}", f"/api/sign/{tok}"):
        assert "set-cookie" not in TestClient(app).get(path).headers, path
    assets = TestClient(app).get("/fonts/Anton.woff2", headers={"sec-fetch-dest": "font"})
    assert "set-cookie" not in assets.headers
    assert main.OWNER_COOKIE in TestClient(app).get("/").headers.get("set-cookie", "")
    assert main.OWNER_COOKIE in TestClient(app).get("/api/deals").headers.get("set-cookie", "")


# --- final review fixes ------------------------------------------------------------------------------


LOAN_KINDS = ["gold loan", "karz", "ऋण"]


@pytest.mark.parametrize("kind", LOAN_KINDS)
def test_a_loan_of_another_loan_kind_keeps_its_figures_and_translation(fresh_store, kind):
    """I1: the AI may record "gold loan", "karz" or "ऋण": the receipt is saved as a loan."""
    from backend import calculator, memory, whispers

    s = {"id": "s", "owner": "owner-kind", "lang": "hi-Latn", "memory": {}, "deal": {**TERMS, "kind": kind}}
    shown = memory.handle("make_receipt", "", s, fresh_store)
    assert shown["event"] == "receipt_readback"
    card = memory.handle("tap_user", "", s, fresh_store, fingerprint=shown["receipt"]["fingerprint"])
    saved = fresh_store.latest_receipt(card["receipt"]["deal_id"])
    assert saved["kind"] == "loan"
    tok = fresh_store.issue_sign_token(saved["id"], saved["terms_fingerprint"])
    c = TestClient(app)
    view = c.get(f"/api/sign/{tok}?lang=bn").json()
    assert view["lang"] == "bn" and view["readback"] == whispers.readback(TERMS, "bn")
    assert c.post(f"/api/sign/{tok}", json={**body(saved), "lang": "bn"}).status_code == 200
    data = c.get(f"/api/agreement/{saved['share_token']}").json()
    assert data["figures"]["interest"] == calculator.deal_cost(TERMS)["interest"]
    assert data["other_lang"] == "bn" and data["other_readback"] == whispers.readback(TERMS, "bn")


@pytest.mark.parametrize("kind", LOAN_KINDS)
def test_older_rows_saved_with_another_loan_kind_still_work(fresh_store, kind):
    """Rows saved before the fix kept the raw kind: the pages read them as loans too."""
    from backend import calculator, whispers

    deal = fresh_store.create_deal("owner-x", "", "hi-Latn")
    r = fresh_store.save_user_signed(deal, TERMS, whispers.readback(TERMS, "hi-Latn"), "hi-Latn",
                                     kind=kind, salt=store_mod.new_fp_salt())
    assert r["kind"] == kind
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    assert c.get(f"/api/sign/{tok}?lang=bn").json()["lang"] == "bn"
    assert c.post(f"/api/sign/{tok}", json={**body(r), "lang": "bn"}).status_code == 200
    data = c.get(f"/api/agreement/{share_of(fresh_store, r)}").json()
    assert data["figures"]["interest"] == calculator.deal_cost(TERMS)["interest"]
    assert data["other_lang"] == "bn"


def test_the_lenders_page_and_its_api_have_no_shared_cap(fresh_store, monkeypatch):
    """M3 (ruling S8): only per-address limits; no shared cap one visitor can use up."""
    assert all(limiter.global_limit is None for limiter in main.make_public_limiters().values())
    assert not hasattr(main, "SIGN_GLOBAL_LIMIT")
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    r = signed_receipt(fresh_store)
    tok = fresh_store.issue_sign_token(r["id"], r["terms_fingerprint"])
    c = TestClient(app)
    junk = "A" * 32  # shaped like a token, but unknown: each address spends its own limit
    for n in range(21):
        for _ in range(30):
            c.get(f"/api/sign/{junk}", headers={"x-forwarded-for": f"203.0.113.{n}"})
    for n in range(61):
        for _ in range(10):
            c.post(f"/api/sign/{junk}", json=body(r), headers={"x-forwarded-for": f"198.51.100.{n}"})
    lender = {"x-forwarded-for": "192.0.2.7"}
    assert c.get(f"/api/sign/{tok}", headers=lender).status_code == 200
    assert c.post(f"/api/sign/{tok}", json=body(r), headers=lender).json()["status"] == "signed_both"
    # Each address is still limited on its own.
    assert c.get(f"/api/sign/{junk}", headers={"x-forwarded-for": "203.0.113.0"}).status_code == 429


def test_lender_refusal_has_one_hinglish_word():
    """M5: "mana", as on the check page; never "inkaar"."""
    from backend import whispers

    hinglish = whispers.MEMORY_TEMPLATES["hi-Latn"]
    assert hinglish["lender_refused"].startswith("Lender ne mana kiya.")
    assert whispers.CHECK_PAGE["hi-Latn"]["lender_refused"] == "Lender ne mana kiya"
    i18n = (main.FRONTEND_DIR.parent / "src" / "lib" / "i18n.js") if (main.FRONTEND_DIR.parent / "src").is_dir() \
        else None
    texts = [hinglish[k] for k in hinglish]
    assert not any("inkaar" in t.lower() for t in texts)
    if i18n is not None:
        assert "inkaar" not in i18n.read_text(encoding="utf-8").lower()


def test_dead_receipt_wording_is_gone():
    """M6: the old "saved" line and the lender's spoken confirmation are gone."""
    from backend import whispers

    assert all("saved" not in lines for lines in whispers.MEMORY_TEMPLATES.values())


def frontend_source(*parts):
    path = main.FRONTEND_DIR.parent.joinpath("src", *parts)
    if not path.is_file():
        pytest.skip("frontend source not in this image")
    return path.read_text(encoding="utf-8")


def test_triple_tap_is_not_eaten_by_double_tap_zoom():
    """M4: quick taps on a phone must not be read as double-tap zoom."""
    assert "touch-manipulation" in frontend_source("components", "TripleTap.jsx")


def test_screens_show_an_earlier_version_signed_by_both():
    """S15 (c): the receipt card and My deals say when an earlier version was signed by both."""
    i18n = frontend_source("lib", "i18n.js")
    assert i18n.count("earlierSignedBoth:") == 4 and "Pichla version: dono ne sign kiya" in i18n
    assert "earlier_signed_both" in frontend_source("components", "Cards.jsx")
    assert "earlier_signed_both" in frontend_source("components", "Deals.jsx")
    assert "receipt_already_saved" in frontend_source("components", "Cards.jsx")
    assert "msg.readback" in frontend_source("App.jsx")


# --- the deal's recording fingerprint on the agreement page, My deals and the check page --------

REC = "f" * 64


def test_agreement_shows_the_recording_fingerprint(fresh_store):
    r = signed_receipt(fresh_store)
    client = TestClient(app)
    assert client.get(f"/api/agreement/{r['share_token']}").json()["recording"] is None
    assert fresh_store.set_recording("owner-x", r["deal_id"], REC, 754)
    rec = client.get(f"/api/agreement/{r['share_token']}").json()["recording"]
    assert rec["sha256"] == REC and rec["seconds"] == 754 and rec["added_at"]


def test_my_deals_show_the_recording_fingerprint(fresh_store):
    r = signed_receipt(fresh_store, owner="owner-rec-deals")
    fresh_store.set_recording("owner-rec-deals", r["deal_id"], REC, 60)
    client = TestClient(app, cookies={main.OWNER_COOKIE: "owner-rec-deals"})
    deals = client.get("/api/deals").json()["deals"]
    mine = next(d for d in deals if d["id"] == r["deal_id"])
    assert mine["recording"] == {"sha256": REC, "seconds": 60, "added_at": mine["recording"]["added_at"]}
    assert all(d["recording"] is None for d in deals if d["id"] != r["deal_id"])


def test_check_page_says_whether_a_recording_fingerprint_is_on_file(fresh_store):
    r = signed_receipt(fresh_store)
    client = TestClient(app)
    page = client.get(f"/check/{r['terms_fingerprint']}").text
    assert "Recording ka fingerprint nahi hai" in page and "No recording fingerprint on file" in page
    fresh_store.set_recording("owner-x", r["deal_id"], REC, 60)
    page = client.get(f"/check/{r['terms_fingerprint']}").text
    assert "Recording ka fingerprint rakha gaya hai" in page and "Recording fingerprint on file" in page
    assert REC not in page
