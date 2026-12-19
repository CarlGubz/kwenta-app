import hashlib
import hmac
import io
import json

from openpyxl import load_workbook

from kuwenta.worker import run_once

from .conftest import SAMPLES, register


def _client(api, auth, name="Aling Nena Store"):
    r = api.post("/clients", json={"name": name}, headers=auth)
    assert r.status_code == 201
    return r.json()


def _upload(api, auth, client_id, sample):
    path = SAMPLES / sample
    r = api.post(f"/clients/{client_id}/documents", headers=auth,
                 files={"file": (path.name, path.read_bytes(), "text/plain")})
    assert r.status_code == 201, r.text
    return r.json()


def test_full_flow_upload_review_approve_export(api, auth):
    c = _client(api, auth)
    _upload(api, auth, c["id"], "01_hardware.txt")
    _upload(api, auth, c["id"], "03_sales_notebook.txt")
    assert run_once() == 2

    queue = api.get("/review-queue", headers=auth).json()
    assert len(queue) == 2
    hw = next(e for e in queue if e["kind"] == "expense")
    assert float(hw["amount"]) == 1040.0 and hw["account_name"] == "Repairs and maintenance"
    assert hw["field_confidence"]["total"] > 0.8

    # Reviewer fixes the vendor name, then approves both.
    r = api.patch(f"/entries/{hw['id']}", json={"counterparty": "Sample Hardware"}, headers=auth)
    assert r.json()["counterparty"] == "Sample Hardware"
    for e in queue:
        assert api.post(f"/entries/{e['id']}/approve", headers=auth).status_code == 200
    assert api.get("/review-queue", headers=auth).json() == []

    ledger = api.get(f"/clients/{c['id']}/ledger", headers=auth).json()
    assert len(ledger) == 2

    x = api.get(f"/clients/{c['id']}/export?format=xlsx", headers=auth)
    ws = load_workbook(io.BytesIO(x.content)).active
    assert ws.max_row == 3 and ws["A1"].value == "Date"

    # Original file is viewable by the firm
    doc = api.get(f"/documents/{hw['document_id']}", headers=auth).json()
    assert doc["status"] == "approved" and doc["extraction"]["pipeline"]["structuring"] == "rules"
    assert api.get(f"/documents/{hw['document_id']}/file", headers=auth).content.startswith(b"SAMPLE")


def test_duplicate_is_flagged(api, auth):
    c = _client(api, auth)
    _upload(api, auth, c["id"], "02_meralco.txt")
    second = _upload(api, auth, c["id"], "02_meralco.txt")
    assert second["duplicate_of"] is not None
    run_once()
    flagged = [e for e in api.get("/review-queue", headers=auth).json() if "possible_duplicate" in e["flags"]]
    assert len(flagged) == 1


def test_vendor_memory_learns_from_approval(api, auth):
    c = _client(api, auth)
    accounts = {a["code"]: a["id"] for a in api.get("/accounts", headers=auth).json()}
    _upload(api, auth, c["id"], "06_globe_load.txt")
    run_once()
    e = api.get("/review-queue", headers=auth).json()[0]
    api.patch(f"/entries/{e['id']}", json={"account_id": accounts["6990"]}, headers=auth)
    api.post(f"/entries/{e['id']}/approve", headers=auth)

    # Same vendor again → learned account wins over the keyword rule.
    path = SAMPLES / "06_globe_load.txt"
    api.post(f"/clients/{c['id']}/documents", headers=auth,
             files={"file": ("again.txt", path.read_bytes() + b"\n", "text/plain")})
    run_once()
    e2 = api.get("/review-queue", headers=auth).json()[0]
    assert e2["account_id"] == accounts["6990"]


def test_cannot_approve_without_date(api, auth):
    c = _client(api, auth)
    r = api.post(f"/clients/{c['id']}/documents", headers=auth,
                 files={"file": ("x.txt", b"SOME SHOP\nWidget 100.00\nTOTAL 100.00", "text/plain")})
    run_once()
    e = api.get("/review-queue", headers=auth).json()[0]
    assert "missing_date" in e["flags"]
    assert api.post(f"/entries/{e['id']}/approve", headers=auth).status_code == 422
    api.patch(f"/entries/{e['id']}", json={"date": "2026-12-01"}, headers=auth)
    assert api.post(f"/entries/{e['id']}/approve", headers=auth).status_code == 200


def test_tenancy_isolation(api, auth):
    c = _client(api, auth)
    _upload(api, auth, c["id"], "01_hardware.txt")
    run_once()
    other = register(api, email="other@example.com", firm="Other Firm")
    assert api.get(f"/clients/{c['id']}", headers=other).status_code == 404
    assert api.get("/review-queue", headers=other).json() == []
    e = api.get("/review-queue", headers=auth).json()[0]
    assert api.post(f"/entries/{e['id']}/approve", headers=other).status_code == 404
    assert api.get(f"/documents/{e['document_id']}/file", headers=other).status_code == 404


def test_public_upload_link(api, auth):
    c = _client(api, auth)
    info = api.get(f"/public/upload/{c['upload_token']}").json()
    assert info["business_name"] == "Aling Nena Store"
    r = api.post(f"/public/upload/{c['upload_token']}",
                 files={"file": ("r.txt", (SAMPLES / "05_fuel.txt").read_bytes(), "text/plain")})
    assert r.status_code == 201
    assert api.post("/public/upload/not-a-token", files={"file": ("r.txt", b"x", "text/plain")}).status_code == 404


def test_rejects_unsupported_files(api, auth):
    c = _client(api, auth)
    r = api.post(f"/clients/{c['id']}/documents", headers=auth,
                 files={"file": ("evil.exe", b"MZ\x90\x00binary", "application/octet-stream")})
    assert r.status_code == 415


def _signed(body: dict) -> tuple[bytes, dict]:
    raw = json.dumps(body).encode()
    sig = hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    return raw, {"X-Hub-Signature-256": f"sha256={sig}", "Content-Type": "application/json"}


def test_messenger_verify_and_link(api, auth):
    ok = api.get("/webhooks/messenger", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me",
                                                "hub.challenge": "42"})
    assert ok.text == "42"
    bad = api.get("/webhooks/messenger", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                                 "hub.challenge": "42"})
    assert bad.status_code == 403

    c = _client(api, auth)
    event = {"entry": [{"messaging": [{"sender": {"id": "PSID1"}, "message": {"text": f"hi {c['link_code']}"}}]}]}
    raw, headers = _signed(event)
    assert api.post("/webhooks/messenger", content=raw, headers=headers).status_code == 200
    assert api.get(f"/clients/{c['id']}", headers=auth).json()["messenger_linked"] is True

    # Unsigned requests are refused
    assert api.post("/webhooks/messenger", content=raw, headers={"Content-Type": "application/json"}).status_code == 403
